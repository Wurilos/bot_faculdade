import hashlib
import os
import pathlib
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

SERVER=pathlib.Path(__file__).resolve().parents[1]/"web"/"server.py"

class AccountSetupBrowser(unittest.TestCase):
    def test_enroll_through_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            port=18770
            base=f"http://127.0.0.1:{port}"
            env=dict(os.environ,NEXO_DATA_DIR=tmp,NEXO_WEB_USER="admin",NEXO_WEB_PASSWORD="password_antiga_123456789",NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(port))
            proc=subprocess.Popen([sys.executable,str(SERVER)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                for _ in range(80):
                    try:
                        with urlopen(base+"/healthz",timeout=1):break
                    except Exception:time.sleep(.1)
                else:self.fail("Servidor indisponível")
                token=secrets.token_urlsafe(32)
                with sqlite3.connect(pathlib.Path(tmp)/"nexo.db") as db:
                    db.execute("INSERT INTO account_setup(token_hash,expires) VALUES(?,?)",(hashlib.sha256(token.encode()).hexdigest(),int(time.time())+300))
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":390,"height":844})
                    page.goto(base+"/configurar-acesso#"+token)
                    page.get_by_label("E-mail").fill("aluno@example.com")
                    page.get_by_label("Nova senha").fill("UmaSenhaNova!2026")
                    page.get_by_label("Confirme a senha").fill("UmaSenhaNova!2026")
                    page.get_by_role("button",name="Cadastrar meu acesso").click()
                    page.get_by_text("Acesso cadastrado com sucesso.").wait_for(timeout=8000)
                    page.get_by_role("link",name="Entrar no NEXO").click()
                    page.get_by_label("E-mail").fill("aluno@example.com")
                    page.get_by_label("Senha",exact=True).fill("UmaSenhaNova!2026")
                    page.get_by_role("button",name="Entrar no NEXO").click()
                    page.locator('[data-page="library"]').wait_for(timeout=8000)
                    page.get_by_role("button",name="Sair da conta").click()
                    page.get_by_label("E-mail").wait_for(timeout=8000)
                    browser.close()
            finally:
                proc.terminate();proc.wait(timeout=5)

if __name__=="__main__":unittest.main()
