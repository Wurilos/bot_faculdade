import os
import unittest
import tempfile
from pathlib import Path
from queue import Queue
from unittest.mock import Mock, PropertyMock, patch
os.environ.setdefault("NEXO_MOTOR_TOKEN","test-token-"+"a"*48)
os.environ.setdefault("NEXO_MOTOR_DATA",tempfile.mkdtemp(prefix="motor-test-"))
from motor import Portal, choose_lesson, portal_route
from engine import SECTION_NAMES
from playwright.sync_api import Error as PlaywrightError, sync_playwright

COURSES="https://app.estudesemfronteiras.com/log_in/my_courses.php"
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
    def test_initial_popup_navigation_guard(self):
        for url, permitted in [(LAUNCH, True), (READER, True),
                               ("https://example.invalid/", False),
                               ("https://app.estudesemfronteiras.com/log_in/avaliacao.php", False),
                               ("http://app.estudesemfronteiras.com/log_in/index.php", False)]:
            with self.subTest(url=url):
                route = Mock()
                route.request.url = url
                route.request.is_navigation_request.return_value = True
                type(route.request).frame = PropertyMock(side_effect=PlaywrightError("Frame for this navigation request is not available"))
                portal_route(route)
                (route.continue_ if permitted else route.abort).assert_called_once_with()
                (route.abort if permitted else route.continue_).assert_not_called()

    def test_delayed_popup_and_launcher(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
            context=browser.new_context(viewport={"width":1280,"height":800})
            def route(r):
                pages = {
                    GRADE: f"""<button style="position:absolute;left:20px;top:20px;width:240px;height:40px" onclick="setTimeout(()=>window.open('{LAUNCH}','_blank'),900)">#4 - Análise de Requisitos</button>""",
                    LAUNCH: f'<a href="{READER}" target="_blank">Clique aqui para abrir o conteúdo</a>',
                    READER: '<h1>Análise de Requisitos</h1><button>Apresentação</button><button>Desafio</button>',
                }
                adapter = Mock()
                adapter.request = r.request
                adapter.abort = r.abort
                adapter.continue_.side_effect = lambda: r.fulfill(content_type="text/html; charset=utf-8",body=pages[r.request.url]) if r.request.url in pages else r.abort()
                portal_route(adapter)
            context.route("**/*",route)
            page=context.new_page();page.goto(GRADE)
            portal=Portal(pw);portal.worker.browser=context;portal.page=page
            portal.control({"action":"click","x":60,"y":40})
            page.wait_for_timeout(1800)
            launcher=portal.active()
            self.assertEqual(launcher.url,LAUNCH)
            reader=portal.worker.launch_lesson(launcher)
            self.assertIsNotNone(reader)
            self.assertEqual(reader.url,READER)
            browser.close()

    def test_simulated_grade_and_reader(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
            context=browser.new_context()
            # Avoid using inline escaped quote syntax in HTML: event handlers are attached by a script.
            buttons="".join(f'<button data-section="{i}">{name}</button>' for i,name in enumerate(SECTION_NAMES,1))
            reader="<h1>Análise de Requisitos</h1><aside>"+buttons+"</aside><main><article>Apresentação inicial com conteúdo didático simulado sobre requisitos de software. O objetivo é organizar necessidades e validar as expectativas das partes interessadas.</article></main><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>document.querySelector('article').textContent='Seção '+b.dataset.section+' '+b.textContent+'. '+('Conteúdo de aula simulado para revisão dos conceitos de desenvolvimento, validação e comunicação de requisitos. ').repeat(2))</script>"
            def route(r):
                u=r.request.url
                if u==COURSES:
                    return r.fulfill(content_type="text/html; charset=utf-8",body=f"""<article><h2>Engenharia de Software</h2><a href="{GRADE}">Iniciar aulas</a></article><article><h2>Outro curso</h2><button>Iniciar aulas</button></article>""")
                if u==GRADE:
                    return r.fulfill(content_type="text/html; charset=utf-8",body=f"""<section><h2>ENGENHARIA DE REQUISITOS I</h2><button onclick="document.getElementById('lesson').hidden=false">Aulas</button><button>Avaliação</button><div id="lesson" hidden><a href="{LAUNCH}">#4 - Análise de Requisitos</a></div></section>""")
                if u==LAUNCH:
                    return r.fulfill(content_type="text/html; charset=utf-8",body=f"""<a href="{READER}" target="_blank">Clique aqui para abrir o conteúdo</a>""")
                if u==READER:return r.fulfill(content_type="text/html; charset=utf-8",body=reader)
                return r.abort()
            context.route("**/*",route)
            page=context.new_page();page.goto(COURSES)
            portal=Portal(pw);portal.worker.browser=context;portal.page=page
            result=portal.collect(TARGET)
            self.assertIn(result["status"],("done","partial"),result)
            self.assertEqual(result["payload"]["lesson_title"],TARGET["lesson_title"])
            self.assertGreaterEqual(len(result["payload"]["sections"]),1)
            self.assertEqual(portal.active().url,GRADE)
            self.assertEqual(len(portal.pages()),1)
            browser.close()

    def test_keyboard_updates_real_chromium_field(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
            context=browser.new_context(viewport={"width":1280,"height":800})
            url="https://app.estudesemfronteiras.com/log_in/index.php"
            context.route("**/*",lambda r:r.fulfill(content_type="text/html; charset=utf-8",body='<input id="login" style="position:absolute;left:20px;top:20px;width:260px;height:40px"><input id="password" type="password">'))
            page=context.new_page();page.goto(url)
            portal=Portal(pw);portal.worker.browser=context;portal.page=page
            portal.control({"action":"click","x":50,"y":40})
            portal.control({"action":"text","text":"123456"})
            self.assertEqual(page.locator("#login").input_value(),"123456")
            portal.control({"action":"key","key":"Control+a"})
            portal.control({"action":"text","text":"999"})
            self.assertEqual(page.locator("#login").input_value(),"999")
            browser.close()

    def test_inline_field_is_focused_bound_and_does_not_expose_values(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
            context=browser.new_context(viewport={"width":1280,"height":800})
            url="https://app.estudesemfronteiras.com/log_in/index.php"
            context.route("**/*",lambda r:r.fulfill(content_type="text/html",body='<input id="login" style="position:absolute;left:20px;top:20px;width:260px;height:40px"><input id="password" type="password" style="position:absolute;left:20px;top:80px;width:260px;height:40px">'))
            page=context.new_page();page.goto(url)
            portal=Portal(pw);portal.worker.browser=context;portal.page=page
            result=portal.control({"action":"click","x":50,"y":40})
            field=result["field"]
            self.assertEqual(field["type"],"text")
            self.assertNotIn("value",field)
            portal.control({"action":"fill_field","token":field["token"],"text":"example@example.invalid"})
            self.assertEqual(page.locator("#login").input_value(),"example@example.invalid")
            password=portal.control({"action":"click","x":50,"y":100})["field"]
            self.assertEqual(password["type"],"password")
            with self.assertRaises(ValueError):
                portal.control({"action":"fill_field","token":field["token"],"text":"wrong"})
            portal.control({"action":"fill_field","token":password["token"],"text":"test-only"})
            self.assertEqual(page.locator("#password").input_value(),"test-only")
            browser.close()

if __name__=="__main__":unittest.main()

