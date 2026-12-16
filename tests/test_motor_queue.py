import base64
import http.client
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode

SERVER=pathlib.Path(__file__).resolve().parents[1]/"web"/"server.py"
TARGET={"course":"Engenharia de Software","subject":"ENGENHARIA DE REQUISITOS I","lesson_title":"Análise de Requisitos"}
TOKEN="test-internal-"+"x"*48

class FakeMotor(BaseHTTPRequestHandler):
    ready=False
    def log_message(self,*args):pass
    def do_GET(self):
        response={"online":True,"opened":True,"busy":False,"stage":"subjects"}
        body=json.dumps(response).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        assert self.headers.get("Authorization")=="Bearer "+TOKEN
        request=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert request["course"]==TARGET["course"] and request["lesson_title"] in (TARGET["lesson_title"],"Conceitos da engenharia de software")
        if not FakeMotor.ready:
            response={"status":"waiting","message":"Autentique o portal."}
        else:
            response={"status":"partial","payload":dict(request,sections=[{"section":"Apresentação","text":"Texto simulado da aula sobre análise de requisitos. A identificação das necessidades dos usuários orienta a especificação de funcionalidades e a validação da solução de software."}])}
        body=json.dumps(response).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)

class QueueTests(unittest.TestCase):
    def test_queue_waits_then_saves_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake=ThreadingHTTPServer(("127.0.0.1",0),FakeMotor)
            threading.Thread(target=fake.serve_forever,daemon=True).start()
            port=18771
            origin=f"http://127.0.0.1:{port}"
            password="test_long_password_1234567"
            env=dict(os.environ,NEXO_DATA_DIR=tmp,NEXO_WEB_USER="admin",NEXO_WEB_PASSWORD=password,NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(port),NEXO_MOTOR_URL=f"http://127.0.0.1:{fake.server_port}",NEXO_MOTOR_TOKEN=TOKEN)
            proc=subprocess.Popen([sys.executable,str(SERVER)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            def request(method,path,data=None,headers=None):
                c=http.client.HTTPConnection("127.0.0.1",port,timeout=6)
                try:
                    c.request(method,path,body=data,headers=headers or {})
                    r=c.getresponse()
                    return r.status,dict(r.getheaders()),r.read()
                finally:c.close()
            try:
                for _ in range(80):
                    try:
                        if request("GET","/healthz")[0]==200:break
                    except OSError:time.sleep(.1)
                else:self.fail("Servidor indisponível")
                login,h,_=request("POST","/login",urlencode({"username":"admin","password":password}),{"Origin":origin,"Content-Type":"application/x-www-form-urlencoded"})
                self.assertEqual(login,303)
                headers={"Origin":origin,"Content-Type":"application/json","Cookie":h["Set-Cookie"].split(";")[0]}
                status,_,body=request("POST","/api/jobs",json.dumps({"course":TARGET["course"],"subject":TARGET["subject"]+" — #4 "+TARGET["lesson_title"],"kind":"Coletar aula"}),headers)
                self.assertEqual(status,201)
                job=json.loads(body)
                self.assertEqual(job["status"],"aguardando portal")
                def run():return request("POST","/api/motor/run",json.dumps({"job_id":job["id"]}),headers)[0]
                def wait(state):
                    for _ in range(50):
                        _,_,body=request("GET","/api/state",headers=headers)
                        item=next(j for j in json.loads(body)["jobs"] if j["id"]==job["id"])
                        if item["status"]==state:return item
                        time.sleep(.1)
                    self.fail("Tarefa não alcançou "+state)
                self.assertEqual(run(),202)
                self.assertEqual(wait("aguardando portal")["detail"],"Autentique o portal.")
                FakeMotor.ready=True
                self.assertEqual(run(),202)
                self.assertIsInstance(wait("parcial")["summary_id"],int)
                _,_,body=request("GET","/api/library",headers=headers)
                self.assertEqual(json.loads(body)[0]["summary_count"],1)
                self.assertEqual(request("POST","/api/motor/run",json.dumps({"job_id":job["id"]}),{"Origin":"https://example.com","Content-Type":"application/json","Cookie":headers["Cookie"]})[0],403)
                code,_,body=request("POST","/api/jobs",json.dumps({"course":TARGET["course"],"subject":"CICLO DE VIDA DE SOFTWARE — #1 Conceitos da engenharia de software","kind":"Coletar aula"}),headers)
                self.assertEqual(code,201)
                second=json.loads(body)["id"]
                self.assertEqual(request("POST","/api/motor/run-queue","{}",headers)[0],202)
                for _ in range(80):
                    _,_,body=request("GET","/api/state",headers=headers)
                    matching=next(j for j in json.loads(body)["jobs"] if j["id"]==second)
                    if matching["status"]=="parcial":break
                    time.sleep(.1)
                else:self.fail("Fila não executou a segunda aula")
                self.assertIsInstance(matching["summary_id"],int)
                _,_,body=request("GET","/api/library",headers=headers)
                self.assertEqual(json.loads(body)[0]["summary_count"],2)
            finally:
                proc.terminate();proc.wait(timeout=5);fake.shutdown();fake.server_close();FakeMotor.ready=False

if __name__=="__main__":unittest.main()
