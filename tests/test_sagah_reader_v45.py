import queue
import tempfile
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from engine import Worker,SECTION_NAMES,portal_stage,allowed,clean_url

SAGAH="https://metropolitanasp.grupoa.education/sagah/object/default/123175636"
class SagahLessonTests(unittest.TestCase):
 def test_allowed_exact_read_only_reader(self):
  self.assertTrue(allowed(SAGAH))
  self.assertEqual(clean_url(SAGAH+"#presentation"),SAGAH)
  self.assertEqual(portal_stage(SAGAH),"lesson")
  self.assertEqual(portal_stage("https://app.estudesemfronteiras.com/log_in/assistirAulaSagah.php"),"launch_lesson")
  for url in ("https://metropolitanasp.grupoa.education.evil.test/sagah/object/default/123175636",
              "https://metropolitanasp.grupoa.education/assessment/submit",
              "https://metropolitanasp.grupoa.education/sagah/object/default/123175636/edit",
              "http://metropolitanasp.grupoa.education/sagah/object/default/123175636"):
   self.assertFalse(allowed(url),url)

 def test_left_menu_sections_and_reader_extract(self):
  with sync_playwright() as playwright:
   browser=playwright.chromium.launch(headless=True,args=["--no-sandbox"])
   try:
    page=browser.new_page()
    menu="".join('<button onclick="document.getElementById(\'lesson\').textContent=\'"+str(i)+" '+name+": A engenharia de software é organizada por etapas, processos e equipes, para melhorar a qualidade dos sistemas e assegurar que os produtos atendam aos requisitos dos usuários ao longo de seu ciclo de vida.\'">'+name+"</button>" for i,name in enumerate(SECTION_NAMES))
    page.goto(SAGAH,wait_until="domcontentloaded",timeout=4000) if False else None
    page.set_content('<aside>'+menu+'<button onclick="window.submitted=true">Avalie esta aula</button></aside><main><article id="lesson">Apresentação: introdução aos conceitos e métodos da engenharia de software, incluindo planejamento, implementação, testes e manutenção.</article></main>')
    worker=Worker(queue.Queue(),queue.Queue(),Path(tempfile.mkdtemp()))
    worker.extract_sagah_section(page)
    baseline=worker.extract_sagah_section(page)["text"]
    self.assertNotIn("Avalie esta aula",baseline)
    found=[]
    for section in SECTION_NAMES:
     self.assertTrue(worker.click_section(page,section))
     data=worker.extract_sagah_section(page)
     self.assertIn(section,data["text"])
     self.assertNotIn("Avalie esta aula",data["text"])
     found.append(data["text"])
    self.assertEqual(len(set(found)),8)
    self.assertFalse(page.evaluate("Boolean(window.submitted)"))
   finally:browser.close()
if __name__=="__main__":unittest.main()
