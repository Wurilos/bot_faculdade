import os
import unittest
import tempfile
from pathlib import Path
from queue import Queue
from unittest.mock import patch
os.environ.setdefault("NEXO_MOTOR_TOKEN","test-token-"+"a"*48)
os.environ.setdefault("NEXO_MOTOR_DATA",tempfile.mkdtemp(prefix="motor-test-"))
from motor import Portal, choose_lesson
from engine import SECTION_NAMES
from playwright.sync_api import sync_playwright

GRADE="https://app.estudesemfronteiras.com/log_in/start_lessons_pos.php?curso=Engenharia+de+Software"
LAUNCH="https://app.estudesemfronteiras.com/log_in/assistirAulaSagah.php?curso=Engenharia+de+Software&aula_id=123"
READER="https://metropolitanasp.grupoa.education/sagah/object/default/123456"
TARGET={"course":"Engenharia de Software","subject":"ENGENHARIA DE REQUISITOS I","lesson_title":"Análise de Requisitos"}

class MotorTests(unittest.TestCase):
    def test_unique_visible_lesson_only(self):
        entry={"title":"#4 - Análise de Requisitos","url":LAUNCH}
        self.assertEqual(choose_lesson([entry],TARGET["course"],TARGET["lesson_title"]),LAUNCH)
        self.assertIsNone(choose_lesson([entry], "Outro curso",TARGET["lesson_title"]))
        self.assertIsNone(choose_lesson([entry,dict(entry,url=LAUNCH.replace("123","124"))],TARGET["course"],TARGET["lesson_title"]))
        self.assertIsNone(choose_lesson([dict(entry,url=GRADE)],TARGET["course"],TARGET["lesson_title"]))
    def test_simulated_grade_and_reader(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
            context=browser.new_context()
            # Avoid using inline escaped quote syntax in HTML: event handlers are attached by a script.
            buttons="".join(f'<button data-section="{i}">{name}</button>' for i,name in enumerate(SECTION_NAMES,1))
            reader="<h1>Análise de Requisitos</h1><aside>"+buttons+"</aside><main><article>Apresentação inicial com conteúdo didático simulado sobre requisitos de software. O objetivo é organizar necessidades e validar as expectativas das partes interessadas.</article></main><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>document.querySelector('article').textContent='Seção '+b.dataset.section+' '+b.textContent+'. '+('Conteúdo de aula simulado para revisão dos conceitos de desenvolvimento, validação e comunicação de requisitos. ').repeat(2))</script>"
            def route(r):
                u=r.request.url
                if u==GRADE:
                    return r.fulfill(content_type="text/html; charset=utf-8",body='<a href="'+LAUNCH+'">#4 - Análise de Requisitos</a>')
                if u==LAUNCH:
                    return r.fulfill(content_type="text/html; charset=utf-8",body=f"""<a href="{READER}">Clique aqui para abrir o conteúdo</a>""")
                if u==READER:return r.fulfill(content_type="text/html; charset=utf-8",body=reader)
                return r.abort()
            context.route("**/*",route)
            page=context.new_page();page.goto(GRADE)
            portal=Portal(pw);portal.worker.browser=context;portal.page=page
            result=portal.collect(TARGET)
            self.assertIn(result["status"],("done","partial"),result)
            self.assertEqual(result["payload"]["lesson_title"],TARGET["lesson_title"])
            self.assertGreaterEqual(len(result["payload"]["sections"]),1)
            browser.close()

if __name__=="__main__":unittest.main()
