import queue
import tempfile
import unittest
from pathlib import Path
from engine import Worker, portal_stage
from playwright.sync_api import sync_playwright

class PortalStages(unittest.TestCase):
 def test_real_navigation_paths_from_screenshots(self):
  base='https://app.estudesemfronteiras.com/log_in/'
  self.assertEqual(portal_stage(base+'index.php'),'login')
  self.assertEqual(portal_stage(base+'indicacao.php'),'promotion')
  self.assertEqual(portal_stage(base+'my_courses.php'),'courses')
  self.assertEqual(portal_stage(base+'oferece_certificado_parcial.php'),'interstitial')
  self.assertEqual(portal_stage(base+'start_lessons_pos.php'),'subjects')
  self.assertEqual(portal_stage(base+'lesson.php',8),'lesson')
  self.assertEqual(portal_stage('https://fake.example/login.php'),'outside')

 def test_modal_dismissal_does_not_submit_review(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,args=['--no-sandbox'])
   try:
    page=browser.new_page()
    page.set_content("""<div class="modal show" role="dialog" aria-modal="true">
    <div class="modal-header"><h4 class="modal-title">Sua opinião é muito importante!</h4></div>
    <div class="modal-body">Avaliação da faculdade</div>
    <button onclick="document.querySelector('.modal').remove()">Agora não</button>
    <button onclick="window.didSubmit=true">Enviar avaliação</button>
    </div>""")
    worker=Worker(queue.Queue(),queue.Queue(),Path(tempfile.mkdtemp()))
    self.assertEqual(worker.dismiss_optional_popups(page),1)
    self.assertEqual(page.evaluate('window.didSubmit || false'),False)
    self.assertEqual(page.locator('.modal').count(),0)
   finally:browser.close()

if __name__=='__main__':unittest.main()
