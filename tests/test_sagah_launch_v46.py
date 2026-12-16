import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from types import SimpleNamespace
from playwright.sync_api import sync_playwright
from engine import Worker, SECTION_NAMES, prepare_queue, forbidden_path

BASE='https://metropolitanasp.grupoa.education/sagah/object/default/'
LAUNCH='https://app.estudesemfronteiras.com/log_in/assistirAulaSagah.php?aula_id=2'
TEXT='Conceitos de engenharia de software e qualidade dos sistemas, incluindo requisitos, planejamento, desenvolvimento, testes e manutenção.'

class SagahLaunchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        import os
        options={'headless': True,'args':['--no-sandbox']}
        if os.environ.get('NEXO_TEST_CHROMIUM'): options['executable_path']=os.environ['NEXO_TEST_CHROMIUM']
        try:cls.browser=cls.pw.chromium.launch(**options)
        except Exception:
            cls.pw.stop()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.context=self.browser.new_context()
        self.worker=Worker(queue.Queue(),queue.Queue(),Path(self.tmp.name))
        self.worker.browser=self.context

    def tearDown(self):
        self.context.close()
        self.tmp.cleanup()

    def route(self, mode):
        def handler(route):
            url=route.request.url
            if url.startswith(LAUNCH):
                if mode=='same':
                    html=f'<button onclick="location.href=\'{BASE}2\'">Clique aqui para abrir o conteúdo</button>'
                elif mode=='new':
                    html=f'<button onclick="window.open(\'{BASE}2\')">Clique aqui para abrir o conteúdo</button>'
                else:
                    html='<button onclick="window.nop=true">Clique aqui para abrir o conteúdo</button>'
            elif url.startswith(BASE):
                item=url.split('/')[-1]
                buttons=''.join(f'<button onclick="document.getElementById(\'text\').innerText=\'{item} {i} {name}: {TEXT}\'">{name.title()}</button>' for i,name in enumerate(SECTION_NAMES))
                html=f'<aside>{buttons}<button onclick="window.submitted=true">Avalie esta aula</button></aside><main><article id="text">{item} inicial: {TEXT}</article></main>'
            else:html='<p>Não autorizado</p>'
            route.fulfill(status=200,content_type='text/html; charset=utf-8',body=html)
        self.context.route('**/*',handler)

    def test_new_tab_selects_new_lesson_not_old(self):
        self.route('new')
        old=self.context.new_page()
        old.goto(BASE+'1')
        portal=self.context.new_page()
        portal.goto(LAUNCH)
        new=self.worker.launch_lesson(portal)
        self.assertIsNotNone(new)
        self.assertNotEqual(new,old)
        self.assertEqual(new.url,BASE+'2')
        self.worker._target_page=new
        self.assertIs(self.worker.pick_page(),new)
        self.assertTrue(self.worker.click_section(new,'Na prática'))
        self.assertIn('2 6 Na prática',new.locator('article').inner_text())
        self.assertFalse(new.evaluate('Boolean(window.submitted)'))
        new.close()
        self.assertIsNone(self.worker.pick_page())

    def test_same_tab_launcher(self):
        self.route('same')
        page=self.context.new_page()
        page.goto(LAUNCH)
        self.assertIs(self.worker.launch_lesson(page),page)
        self.assertEqual(page.url,BASE+'2')

    def test_no_new_lesson_never_captures_stale_tab(self):
        self.route('none')
        old=self.context.new_page()
        old.goto(BASE+'1')
        page=self.context.new_page()
        page.goto(LAUNCH)
        with patch('engine.time',SimpleNamespace(monotonic=Mock(side_effect=[0,19]))):
            self.assertIsNone(self.worker.launch_lesson(page))
        self.assertEqual(old.url,BASE+'1')

    def test_evaluation_is_not_catalogued(self):
        self.assertTrue(forbidden_path('https://app.estudesemfronteiras.com/log_in/avaliacao.php'))
        self.assertFalse(prepare_queue([{'title':'Avaliação','url':LAUNCH}]))

if __name__=='__main__':unittest.main()
