"""Teste de navegação real do painel de biblioteca com Chromium, base descartável."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

class LibraryBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.port=18773
        cls.user="studytest"
        cls.password="temporary_study_browser_pass_123456"
        env=dict(os.environ,NEXO_DATA_DIR=cls.tmp.name,NEXO_WEB_USER=cls.user,
                 NEXO_WEB_PASSWORD=cls.password,NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(cls.port))
        cls.process=subprocess.Popen([sys.executable,str(ROOT/"web"/"server.py")],env=env,
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                with urlopen(f"http://127.0.0.1:{cls.port}/healthz",timeout=1):break
            except Exception:time.sleep(.1)
        else:raise RuntimeError("Server failed to start")
        cls.pw=sync_playwright().start()
        try:cls.browser=cls.pw.chromium.launch(headless=True,args=["--no-sandbox"])
        except Exception:
            cls.pw.stop();cls.process.terminate();cls.tmp.cleanup()
            raise
        cls.context=cls.browser.new_context()
    @classmethod
    def tearDownClass(cls):
        cls.context.close()
        cls.browser.close()
        cls.pw.stop()
        cls.process.terminate()
        cls.process.wait(timeout=5)
        cls.tmp.cleanup()

    def post(self,path,payload):
        encoded=base64.b64encode((self.user+":"+self.password).encode()).decode()
        req=Request(f"http://127.0.0.1:{self.port}"+path,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Authorization":"Basic "+encoded,"Content-Type":"application/json"})
        with urlopen(req,timeout=5) as result:return json.load(result)

    def test_course_to_summary_reader(self):
        course="Engenharia de Software"
        material=self.post("/api/materials",{
            "course":course,"subject":"CICLO DE VIDA DE SOFTWARE",
            "lesson_title":"Conhecer os modelos tradicionais",
            "title":"Modelos tradicionais",
            "content":"No modelo em cascata, as etapas seguem uma ordem definida. A prototipação permite validar interfaces preliminares com os usuários e obter comentários sobre requisitos. A abordagem incremental divide a entrega em versões sucessivas."
        })
        self.post("/api/jobs",{"course":course,"subject":"Modelos tradicionais","kind":"Gerar resumo","material_id":material["id"]})
        page=self.context.new_page()
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{self.port}/",wait_until="domcontentloaded")
        page.get_by_label("Usuário").fill(self.user)
        page.get_by_label("Senha",exact=True).fill(self.password)
        page.get_by_role("button",name="Entrar no NEXO").click()
        page.wait_for_url(f"http://127.0.0.1:{self.port}/")
        page.locator('[data-page="library"]').click()
        page.locator("#library-courses button.library-tile").filter(has_text=course).click()
        page.locator("#library-subjects button.library-tile").filter(has_text="CICLO DE VIDA DE SOFTWARE").click()
        page.get_by_role("button",name="Abrir material").click()
        page.locator("#library-summary-text").get_by_text("prototipação",exact=False).wait_for(timeout=7000)
        self.assertIn("prototipação",page.locator("#library-summary-text").inner_text())
        page.wait_for_function("document.getElementById('library-original-text').textContent.includes('cascata')",timeout=6000)
        self.assertIn("cascata",page.locator("#library-original-text").text_content())
        self.assertFalse(errors,"; ".join(errors))
        page.get_by_role("button",name="Sair da conta").click()
        page.wait_for_url("**/login")
        self.assertTrue(page.get_by_label("Usuário").is_visible())
        page.close()

if __name__=="__main__":unittest.main()
