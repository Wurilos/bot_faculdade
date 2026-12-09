import json
import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock
from engine import Worker, prepare_queue, clean_url, forbidden_path

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.w=Worker(queue.Queue(),queue.Queue(),Path(self.tmp.name))
    def tearDown(self):self.tmp.cleanup()

    def test_secure_queue_explicit_selection(self):
        entries=[{'title':'Aula 1','url':'https://www.estudesemfronteiras.com/aula/1'},
                 {'title':'Aula 1 duplicada','url':'https://www.estudesemfronteiras.com/aula/1'},
                 {'title':'Enviar resposta','url':'https://www.estudesemfronteiras.com/aula/2'},
                 {'title':'Prova','url':'https://www.estudesemfronteiras.com/prova'},
                 {'title':'Site externo','url':'https://outro.example/aula'}]
        self.assertEqual(len(prepare_queue(entries)),1)
        self.assertTrue(forbidden_path('https://www.estudesemfronteiras.com/quiz/'))
        self.assertIsNone(clean_url('http://estudesemfronteiras.com/aula'))

    def test_batch_runs_only_selected_and_writes_report(self):
        entries=[{'title':'Aula A','url':'https://www.estudesemfronteiras.com/aula/a'},
                 {'title':'Aula B','url':'https://www.estudesemfronteiras.com/aula/b'}]
        self.w.navigate=MagicMock(return_value=True)
        self.w.pick_page=MagicMock(return_value=MagicMock(url='https://www.estudesemfronteiras.com/aula/a'))
        self.w.run_task=MagicMock(return_value={'status':'partial','folder':'x','count':5,'pending':3})
        self.w.run_batch(entries,'Curso','Disciplina',False)
        data=json.loads((self.w.output/'fila_ultimo_relatorio.json').read_text(encoding='utf-8'))
        self.assertEqual(data['processed'],2)
        self.assertEqual(self.w.run_task.call_count,2)
        self.assertEqual(data['results'][0]['captured'],5)

    def test_stopped_batch_does_not_navigate(self):
        self.w.stopped=True
        self.w.navigate=MagicMock()
        self.w.run_batch([{'title':'Aula A','url':'https://www.estudesemfronteiras.com/aula/a'}],'Curso','Disciplina',False)
        self.w.navigate.assert_not_called()
        self.assertEqual(json.loads((self.w.output/'fila_ultimo_relatorio.json').read_text())['processed'],0)

    def test_invalid_batch_never_navigates(self):
        self.w.navigate=MagicMock()
        self.w.run_batch([{'title':'Avaliação','url':'https://www.estudesemfronteiras.com/prova'}],'C','D',False)
        self.w.navigate.assert_not_called()
        self.assertEqual(self.w.events.get()['kind'],'error')

if __name__=='__main__':unittest.main()