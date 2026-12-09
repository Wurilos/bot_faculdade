import queue
import tempfile
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from engine import Worker, SECTION_NAMES


class SimulatedLessonBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright=sync_playwright().start()
        try:
            cls.browser=cls.playwright.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        except Exception as exc:
            cls.playwright.stop()
            raise unittest.SkipTest(f'Chromium indisponível: {exc}')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def test_eight_sections_click_and_different_text(self):
        page=self.browser.new_page()
        buttons=''.join(f'<button onclick="document.getElementById(\'lesson\').textContent=\'{idx} - {name}: exemplo com requisitos e desenvolvimento de software, incluindo explicações extensas e justificativas em linguagem natural para cada fase do projeto.\'">{name}</button>' for idx,name in enumerate(SECTION_NAMES))
        page.set_content(f'<div id="menu">{buttons}</div><main id="lesson">Selecione um conteúdo.</main>')
        worker=Worker(queue.Queue(),queue.Queue(),Path(tempfile.mkdtemp()))
        seen=set()
        for name in SECTION_NAMES:
            self.assertTrue(worker.click_section(page,name),name)
            text=page.locator('#lesson').inner_text()
            self.assertNotIn(text,seen)
            seen.add(text)
        page.close()

    def test_button_expansion_safe(self):
        page=self.browser.new_page()
        page.set_content('<button onclick="document.getElementById(\'extra\').textContent=\'Conteúdo expandido\'">Ver conteúdo</button><button onclick="document.getElementById(\'extra\').textContent=\'AVALIAÇÃO ENVIADA\'">Enviar resposta</button><p id="extra">---</p>')
        worker=Worker(queue.Queue(),queue.Queue(),Path(tempfile.mkdtemp()))
        self.assertEqual(worker.expand_safe(page),1)
        self.assertEqual(page.locator('#extra').inner_text(),'Conteúdo expandido')
        page.close()

if __name__=='__main__':unittest.main()