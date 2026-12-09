import json
import tempfile
import unittest
import queue
from pathlib import Path
from unittest.mock import patch
from engine import Worker, allowed, clean_url, catalog_entries


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.worker=Worker(queue.Queue(), queue.Queue(), self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_unsafe_urls_rejected(self):
        self.assertFalse(allowed('https://evil.example/'))
        self.assertIsNone(clean_url('javascript:alert(1)'))
        self.assertIsNone(clean_url('https://estudesemfronteiras.com.evil.example/'))
        self.assertIsNone(clean_url('https://user:secret@estudesemfronteiras.com/test'))

    def test_catalog_filters_submissions(self):
        result=catalog_entries([
            {'text':'Conhecer modelos tradicionais','href':'/aula/3'},
            {'text':'Finalizar avaliação','href':'/prova'},
            {'text':'Conhecer modelos tradicionais','href':'/aula/3'},
        ],'https://www.estudesemfronteiras.com/')
        self.assertEqual(len(result),1)

    def test_record_validation_and_duplicate_fingerprints(self):
        record={'texto':'O ciclo de vida do software inclui etapas de planejamento, implementação, teste e manutenção. '*3}
        self.assertTrue(self.worker.useful_content(record))
        self.assertEqual(self.worker.content_fingerprint(record),self.worker.content_fingerprint(record.copy()))
        self.assertFalse(self.worker.useful_content({'texto':'Pouco conteúdo'}))

    def test_ai_no_pages_returns_error(self):
        folder=self.root/'coletas'/'engenharia'/'ciclo'/'20261209_090000'
        folder.mkdir(parents=True)
        self.worker.ai_summary(str(folder),'qwen2.5:3b')
        self.assertEqual(self.worker.events.get()['kind'],'error')

    def test_ai_path_outside_data_rejected(self):
        self.worker.ai_summary(str(self.root),'qwen2.5:3b')
        self.assertEqual(self.worker.events.get()['kind'],'error')

    def test_ai_ollama_mock(self):
        folder=self.root/'coletas'/'engenharia'/'ciclo'/'20261209_090001'
        (folder/'paginas').mkdir(parents=True)
        (folder/'paginas'/'1.json').write_text(json.dumps({'secao':'Apresentação','texto':'A engenharia de software envolve planejamento, projeto, implementação, testes e manutenção.'}),encoding='utf-8')
        class FakeResponse:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,*args):return b'{"response":"Resumo de estudo local."}'
        with patch('engine.urllib.request.urlopen', return_value=FakeResponse()) as mock:
            self.worker.ai_summary(str(folder),'qwen2.5:3b')
        self.assertTrue((folder/'resumo_ia.md').exists())
        self.assertEqual(self.worker.events.get()['kind'],'ai_done')
        self.assertEqual(mock.call_args[0][0].full_url,'http://127.0.0.1:11434/api/generate')

if __name__=='__main__':unittest.main()