import base64
import http.client
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.parse import urlencode

SERVER=pathlib.Path(__file__).resolve().parents[1]/"web"/"server.py"

class LoginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.port=18767
        cls.password="test_login_password_123456789!"
        cls.host=f"127.0.0.1:{cls.port}"
        cls.origin="http://"+cls.host
        env=dict(os.environ,NEXO_DATA_DIR=cls.tmp.name,NEXO_WEB_USER="test",NEXO_WEB_PASSWORD=cls.password,NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(cls.port))
        cls.proc=subprocess.Popen([sys.executable,str(SERVER)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(80):
            try:
                if cls.request("GET","/healthz")[0]==200:break
            except OSError:time.sleep(.1)
        else:raise RuntimeError("Processo indisponível")
    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate();cls.proc.wait(timeout=5);cls.tmp.cleanup()
    @classmethod
    def request(cls,method,path,body=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",cls.port,timeout=5)
        try:
            c.request(method,path,body=body,headers=headers or {})
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read().decode()
        finally:c.close()
    def test_login_flow(self):
        status,head,_=self.request("GET","/")
        self.assertEqual(status,303);self.assertEqual(head["Location"],"/login")
        status,head,body=self.request("GET","/login")
        self.assertEqual(status,200);self.assertIn("Entrar no NEXO",body);self.assertNotIn("WWW-Authenticate",head)
        status,head,_=self.request("GET","/api/library")
        self.assertEqual(status,401);self.assertNotIn("WWW-Authenticate",head)
        auth="Basic "+base64.b64encode(("test:"+self.password).encode()).decode()
        self.assertEqual(self.request("GET","/api/sync-status",headers={"Authorization":auth})[0],200)
        form={"Origin":self.origin,"Content-Type":"application/x-www-form-urlencoded"}
        self.assertEqual(self.request("POST","/login",urlencode({"username":"test","password":self.password}),dict(form,Origin="https://evil.example"))[0],403)
        status,head,body=self.request("POST","/login",urlencode({"username":"test","password":"errada"}),form)
        self.assertEqual(status,401);self.assertIn("incorretos",body);self.assertNotIn("Set-Cookie",head);self.assertNotIn("WWW-Authenticate",head)
        status,head,_=self.request("POST","/login",urlencode({"username":"test","password":self.password}),form)
        self.assertEqual(status,303)
        self.assertIn("Secure",head["Set-Cookie"]);self.assertIn("HttpOnly",head["Set-Cookie"]);self.assertIn("SameSite=Strict",head["Set-Cookie"])
        cookie=head["Set-Cookie"].split(";")[0]
        self.assertEqual(self.request("GET","/",headers={"Cookie":cookie})[0],200)
        self.assertEqual(self.request("GET","/api/library",headers={"Cookie":cookie})[0],200)
        self.assertEqual(self.request("POST","/api/progress","{}",{"Cookie":cookie,"Content-Type":"application/json"})[0],403)
        self.assertEqual(self.request("POST","/logout","",{"Cookie":cookie,"Origin":"https://evil.example"})[0],403)
        status,head,_=self.request("POST","/logout","",{"Cookie":cookie,"Origin":self.origin})
        self.assertEqual(status,303);self.assertIn("Max-Age=0",head["Set-Cookie"])
        self.assertEqual(self.request("GET","/api/library",headers={"Cookie":cookie})[0],401)
        self.assertEqual(self.request("GET","/",headers={"Cookie":cookie})[0],303)
if __name__=="__main__":unittest.main()

