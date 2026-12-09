import json
import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from engine import Worker, queue_key, load_checkpoints, save_checkpoints

URL='https://www.estudesemfronteiras.com/aula/123'

class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.worker=Worker(queue.Queue(),queue.Queue(),self.root)
    def tearDown(self):
        self.tmp.cleanup()
    def test_queue_key_context(self):
        self.assertEqual(queue_key(URL,'A','B'),queue_key(URL,'A','B'))
        self.assertNotEqual(queue_key(URL,'A','B'),queue_key(URL,'A','C'))
        with self.assertRaises(ValueError):queue_key('https://evil.example/', 'A','B')
    def test_checkpoint_roundtrip_corrupt_file(self):
        file=self.root/'fila_checkpoints.json'
        self.assertEqual(load_checkpoints(file),{})
        save_checkpoints(file,{'abc':{'status':'done'}})
        self.assertEqual(load_checkpoints(file)['abc']['status'],'done')
        file.write_text('nao e json',encoding='utf-8')
        self.assertEqual(load_checkpoints(file),{})
    def test_resume_skips_only_done(self):
        entries=[{'title':'Aula 1','url':URL}, {'title':'Aula 2','url':'https://www.estudesemfronteiras.com/aula/456'}]
        save_checkpoints(self.root/'fila_checkpoints.json',{
            queue_key(URL,'Curso','Disciplina'):{'status':'done'},
            queue_key(entries[1]['url'],'Curso','Disciplina'):{'status':'partial'}})
        with patch.object(self.worker,'navigate',return_value=True) as navigate,\
             patch.object(self.worker,'pick_page',return_value=type('Page',(),{'url':entries[1]['url']})()),\
             patch.object(self.worker,'run_task',return_value={'status':'done','count':8,'pending':0}) as task:
            self.worker.run_batch(entries,'Curso','Disciplina',False,True)
        self.assertEqual(navigate.call_count,1)
        self.assertEqual(task.call_count,1)
        report=json.loads((self.root/'fila_ultimo_relatorio.json').read_text(encoding='utf-8'))
        self.assertEqual([r['status'] for r in report['results']],['skipped_completed','done'])
    def test_interrupted_before_first_item_persists_report(self):
        self.worker.stopped=True
        self.worker.run_batch([{'title':'Aula 1','url':URL}],'Curso','Disciplina',False)
        report=json.loads((self.root/'fila_ultimo_relatorio.json').read_text(encoding='utf-8'))
        self.assertTrue(report['interrupted'])
        self.assertEqual(report['processed'],0)
    def test_partial_never_skipped(self):
        with patch.object(self.worker,'navigate',return_value=True),\
             patch.object(self.worker,'pick_page',return_value=type('Page',(),{'url':URL})()),\
             patch.object(self.worker,'run_task',return_value={'status':'partial','count':3,'pending':5}) as task:
            self.worker.run_batch([{'title':'Aula 1','url':URL}],'Curso','Disciplina',False)
            self.worker.run_batch([{'title':'Aula 1','url':URL}],'Curso','Disciplina',False)
        self.assertEqual(task.call_count,2)

if __name__=='__main__':unittest.main()