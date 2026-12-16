import base64
import hashlib
import http.client
import json
import os
import pathlib
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.parse import urlencode

SERVER=pathlib.Path(__file__).resolve().parents[1]/"web"/"server.py"

class AccountSetupTests(unittest.TestCase):
    def test_setup_and_login(self):
        with tempfile.TemporaryDirectory() as tmp:
            port=18769
            origin=f"http://127.0.0.1:{port}"
            old="teste_antigo_123456789_xyz"
            env=dict(os.environ,NEXO_DATA_DIR=tmp,NEXO_WEB_USER="admin",NEXO_WEB_PASSWORD=old,NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(port))
            proc=subprocess.Popen([sys.executable,str(SERVER)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            def request(method,path,data=None,headers=None):
                c=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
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
                else:self.fail("Servidor indisponível.")
                token=secrets.token_urlsafe(32)
                expired=secrets.token_urlsafe(32)
                dbpath=pathlib.Path(tmp)/"nexo.db"
                with sqlite3.connect(dbpath) as db:
                    db.executemany("INSERT INTO account_setup(token_hash,expires) VALUES(?,?)",[(hashlib.sha256(token.encode()).hexdigest(),int(time.time())+300),(hashlib.sha256(expired.encode()).hexdigest(),int(time.time())-1)])
                form={"Origin":origin,"Content-Type":"application/x-www-form-urlencoded"}
                code,head,_=request("POST","/login",urlencode({"username":"admin","password":old}),form)
                self.assertEqual(code,303)
                oldcookie=head["Set-Cookie"].split(";")[0]
                payload={"token":token,"email":"Aluno@Example.com","password":"nova_senha_longa_123!","confirmation":"nova_senha_longa_123!"}
                headers={"Origin":origin,"Content-Type":"application/json"}
                def setup(obj,head=headers):return request("POST","/configurar-acesso",json.dumps(obj),head)[0]
                self.assertEqual(request("GET","/configurar-acesso")[0],200)
                self.assertEqual(setup(dict(payload,token=expired)),403)
                self.assertEqual(setup(payload,dict(headers,Origin="https://evil.example")),403)
                self.assertEqual(setup(dict(payload,confirmation="diferente")),400)
                self.assertEqual(setup(payload),200)
                self.assertEqual(setup(payload),403)
                self.assertEqual(request("GET","/api/library",headers={"Cookie":oldcookie})[0],401)
                self.assertEqual(request("POST","/login",urlencode({"username":"admin","password":old}),form)[0],401)
                code,head,_=request("POST","/login",urlencode({"username":"aluno@example.com","password":payload["password"]}),form)
                self.assertEqual(code,303)
                cookie=head["Set-Cookie"].split(";")[0]
                self.assertEqual(request("GET","/api/library",headers={"Cookie":cookie})[0],200)
                basic="Basic "+base64.b64encode(("aluno@example.com:"+payload["password"]).encode()).decode()
                self.assertEqual(request("GET","/api/sync-status",headers={"Authorization":basic})[0],200)
                oldbasic="Basic "+base64.b64encode(("admin:"+old).encode()).decode()
                self.assertEqual(request("GET","/api/sync-status",headers={"Authorization":oldbasic})[0],401)
                with sqlite3.connect(dbpath) as db:
                    account=db.execute("SELECT email,salt,password_hash FROM web_account").fetchone()
                    self.assertEqual(account[0],"aluno@example.com")
                    self.assertNotIn(payload["password"],account)
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM account_setup").fetchone()[0],0)
            finally:
                proc.terminate();proc.wait(timeout=5)

if __name__=="__main__":unittest.main()
