"""Browser regression: click, direct typing, paste and key commands reach the motor in order."""
import base64
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=pathlib.Path(__file__).resolve().parents[1]
# 1x1 GIF is enough to create a real clickable rendered frame.
FRAME=base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
ACTIONS=[]
INLINE=False
MOTOR_STATE={"online":True,"opened":True,"busy":False,"stage":"login","message":"Login simulado","progress":0}

class MotorFixture(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,value,ctype="application/json"):
        data=value if isinstance(value,bytes) else json.dumps(value).encode()
        self.send_response(200);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path=="/state":return self.respond(MOTOR_STATE)
        return self.respond(FRAME,"image/gif")
    def do_POST(self):
        obj=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ACTIONS.append(obj)
        if INLINE and obj.get("action")=="click":
            return self.respond(dict(MOTOR_STATE,field={"x":120,"y":80,"width":290,"height":40,"type":"password","filled":False,"token":"fixture-token"}))
        self.respond(MOTOR_STATE)

class DirectKeyboardTests(unittest.TestCase):
    def test_remote_keyboard_and_click_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake=ThreadingHTTPServer(("127.0.0.1",0),MotorFixture)
            threading.Thread(target=fake.serve_forever,daemon=True).start()
            port=18772
            base=f"http://127.0.0.1:{port}"
            password="test_long_pass_1234567890"
            env=dict(os.environ,NEXO_DATA_DIR=tmp,NEXO_WEB_USER="admin",NEXO_WEB_PASSWORD=password,NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(port),NEXO_MOTOR_URL=f"http://127.0.0.1:{fake.server_port}",NEXO_MOTOR_TOKEN="mock_token_"+"x"*48)
            proc=subprocess.Popen([sys.executable,str(ROOT/"web/server.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            ACTIONS.clear()
            try:
                for _ in range(80):
                    try:
                        with urlopen(base+"/healthz",timeout=1):break
                    except Exception:time.sleep(.1)
                else:self.fail("Servidor indisponível")
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":1280,"height":800})
                    page.goto(base)
                    page.get_by_label("Usuário").fill("admin")
                    page.get_by_label("Senha",exact=True).fill(password)
                    page.get_by_role("button",name="Entrar no NEXO").click()
                    page.locator('[data-page="portal"]').click()
                    page.locator("#portal-frame[src^='blob:']").wait_for(state="visible",timeout=10000)
                    page.wait_for_timeout(300)
                    page.locator("#portal-frame").click(position={"x":100,"y":50})
                    page.keyboard.type("123456")
                    page.keyboard.press("Tab")
                    page.keyboard.insert_text("senha-teste")
                    page.keyboard.press("Enter")
                    page.get_by_text("Teclado conectado — digite normalmente").wait_for(timeout=5000)
                    for _ in range(100):
                        if any(a.get("key")=="Enter" for a in ACTIONS):break
                        time.sleep(.1)
                    actions=[a for a in ACTIONS if a.get("action") in ("click","text","key")]
                    self.assertEqual(actions[0]["action"],"click",actions)
                    text1="".join(a["text"] for a in actions[1:actions.index({"action":"key","key":"Tab"})] if a["action"]=="text")
                    self.assertEqual(text1,"123456",actions)
                    index=actions.index({"action":"key","key":"Tab"})
                    self.assertEqual("".join(a["text"] for a in actions[index+1:] if a["action"]=="text"),"senha-teste")
                    self.assertEqual(actions[-1],{"action":"key","key":"Enter"})
                    self.assertEqual(page.locator("#portal-keyboard").input_value(),"")
                    browser.close()
            finally:
                proc.terminate();proc.wait(timeout=5);fake.shutdown();fake.server_close()

    def test_native_input_at_selected_field(self):
        global INLINE
        INLINE=True
        with tempfile.TemporaryDirectory() as tmp:
            fake=ThreadingHTTPServer(("127.0.0.1",0),MotorFixture)
            threading.Thread(target=fake.serve_forever,daemon=True).start()
            reserve=ThreadingHTTPServer(("127.0.0.1",0),MotorFixture)
            port=reserve.server_port;reserve.server_close()
            base=f"http://127.0.0.1:{port}"
            password="test_long_pass_1234567890"
            env=dict(os.environ,NEXO_DATA_DIR=tmp,NEXO_WEB_USER="admin",NEXO_WEB_PASSWORD=password,NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(port),NEXO_MOTOR_URL=f"http://127.0.0.1:{fake.server_port}",NEXO_MOTOR_TOKEN="mock_token_"+"x"*48)
            proc=subprocess.Popen([sys.executable,str(ROOT/"web/server.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            ACTIONS.clear()
            try:
                for _ in range(80):
                    try:
                        with urlopen(base+"/healthz",timeout=1):break
                    except Exception:time.sleep(.1)
                else:self.fail("Servidor indisponível")
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":1896,"height":915})
                    page.goto(base)
                    page.get_by_label("Usuário").fill("admin")
                    page.get_by_label("Senha",exact=True).fill(password)
                    page.get_by_role("button",name="Entrar no NEXO").click()
                    page.locator('[data-page="portal"]').click()
                    frame=page.locator("#portal-frame[src^='blob:']")
                    frame.wait_for(timeout=10000)
                    frame.click(position={"x":120,"y":80})
                    field=page.locator(".portal-inline-editor")
                    field.wait_for(timeout=5000)
                    self.assertEqual(field.get_attribute("type"),"password")
                    page.keyboard.type("test-only")
                    self.assertEqual(field.input_value(),"test-only")
                    page.keyboard.press("Tab")
                    for _ in range(100):
                        if any(a.get("key")=="Tab" for a in ACTIONS):break
                        time.sleep(.05)
                    self.assertIn({"action":"fill_field","token":"fixture-token","text":"test-only"},ACTIONS)
                    self.assertLess(ACTIONS.index({"action":"fill_field","token":"fixture-token","text":"test-only"}),ACTIONS.index({"action":"key","key":"Tab"}))
                    self.assertEqual(field.count(),0)
                    browser.close()
            finally:
                INLINE=False
                proc.terminate();proc.wait(timeout=5);fake.shutdown();fake.server_close()

if __name__=="__main__":unittest.main()

