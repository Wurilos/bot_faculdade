import json
import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock
from engine import Worker

class DiscoveryV43Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.worker=Worker(queue.Queue(),queue.Queue(),Path(self.temp.name))
    def tearDown(self):self.temp.cleanup()
    def test_scans_multiple_tabs_and_deduplicates(self):
        def page(path, items):
            frame=MagicMock()
            frame.evaluate.return_value=items
            return MagicMock(url='https://www.estudesemfronteiras.com/'+path,frames=[frame])
        a={'text':'Conhecer os modelos tradicionais','href':'https://www.estudesemfronteiras.com/aulas/modelos'}
        b={'text':'Conhecer Modelo Incremental','href':'https://www.estudesemfronteiras.com/aulas/incremental'}
        self.worker.candidate_pages=lambda:[page('grade',[a]),page('disciplina',[a,b])]
        self.worker.dismiss_optional_popups=lambda page:0
        self.worker.discover()
        data=json.loads((self.worker.output/'catalogo_aulas.json').read_text(encoding='utf-8'))
        self.assertEqual(len(data['pages_scanned']),2)
        self.assertEqual(len(data['entries']),2)
        self.assertEqual(self.worker.events.get()['kind'],'catalog')
    def test_no_open_tabs_explains_failure(self):
        self.worker.candidate_pages=lambda:[]
        self.worker.discover()
        self.assertEqual(self.worker.events.get()['kind'],'error')
        self.assertFalse((self.worker.output/'catalogo_aulas.json').exists())

if __name__=='__main__':unittest.main()