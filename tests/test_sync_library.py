import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from sync_client import endpoint, request, payload_for, sync_collection

ROOT=pathlib.Path(__file__).resolve().parents[1]
TEXT="A engenharia de software utiliza processos estruturados para planejar, desenvolver, testar e manter sistemas confiáveis e adequados às necessidades dos usuários."

class SyncLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        cls.config={'url':f'http://127.0.0.1:{port}','user':'test','password':'temporary_password_for_tests_1234'}
        env=dict(os.environ,NEXO_DATA_DIR=cls.tmp.name,NEXO_WEB_USER=cls.config['user'],
                 NEXO_WEB_PASSWORD=cls.config['password'],NEXO_WEB_BIND='127.0.0.1',NEXO_WEB_PORT=str(port))
        cls.proc=subprocess.Popen([sys.executable,str(ROOT/'web/server.py')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        for _ in range(60):
            try:
                if request(cls.config,'/api/sync-status')['protocol']==1:break
            except ValueError:
                if cls.proc.poll() is not None:raise RuntimeError('Servidor de teste encerrou')
                time.sleep(.1)
        else:raise RuntimeError('Servidor de teste indisponível')

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate();cls.proc.wait(timeout=5);cls.proc.stderr.close();cls.tmp.cleanup()

    def test_01_upload_merge_retry_and_library(self):
        with tempfile.TemporaryDirectory() as td:
            folder=pathlib.Path(td);(folder/'paginas').mkdir()
            manifest={'curso':'Engenharia de Software','disciplina':'Ciclo de Vida de Software',
                      'aula':'Conceitos da engenharia de software','registros':['01.json']}
            (folder/'manifesto.json').write_text(json.dumps(manifest),encoding='utf8')
            # Not included: page URL, personal metadata, linked files, screenshots.
            (folder/'paginas'/'01.json').write_text(json.dumps({'secao':'Apresentação','texto':TEXT,'url':'https://example.test/?token=PRIVATE','captura':'personal.png'}),encoding='utf8')
            (folder/'paginas'/'failed.json').write_text(json.dumps({'secao':'Desafio','texto':TEXT}),encoding='utf8')
            payload=payload_for(folder)
            self.assertNotIn('PRIVATE',json.dumps(payload))
            self.assertEqual(len(payload['sections']),1)
            result=sync_collection(self.config,folder)
            self.assertFalse(result['complete'])
            self.assertTrue((folder/'sincronizacao.json').exists())
            self.assertEqual(sync_collection(self.config,folder)['summary_id'],result['summary_id'])
            manifest['registros']=['02.json']
            (folder/'manifesto.json').write_text(json.dumps(manifest),encoding='utf8')
            (folder/'paginas'/'02.json').write_text(json.dumps({'secao':'Conteúdo do Livro','texto':TEXT+' O ciclo de vida é composto por fases.'}),encoding='utf8')
            updated=sync_collection(self.config,folder)
            self.assertEqual(updated['summary_id'],result['summary_id'])
            self.assertEqual(updated['sections_saved'],2)
            body=request(self.config,'/api/summary/'+str(result['summary_id']))['text']
            self.assertIn('Apresentação',body)
            self.assertIn('Conteúdo do Livro',body)
            self.assertNotIn('PRIVATE',body)
            library=request(self.config,'/api/library')
            course=next(x for x in library if x['course']=='Engenharia de Software')
            discipline=next(x for x in course['subjects'] if x['name']=='CICLO DE VIDA DE SOFTWARE')
            self.assertEqual(discipline['summary_count'],1)
            self.assertEqual(discipline['materials'][0]['lesson_title'],manifest['aula'])
            self.assertEqual(course['material_count'],1)
            self.assertEqual(request(self.config,'/api/progress'),[])
            wrong=dict(self.config,password='wrong')
            with self.assertRaises(ValueError):sync_collection(wrong,folder)
            self.assertTrue((folder/'paginas'/'02.json').exists())

    def test_03_collection_manifest_lists_only_accepted_sections(self):
        import queue
        from unittest.mock import MagicMock
        from engine import Worker, SECTION_NAMES, slug
        with tempfile.TemporaryDirectory() as td:
            worker=Worker(queue.Queue(),queue.Queue(),pathlib.Path(td))
            page=MagicMock(url='https://metropolitanasp.grupoa.education/sagah/object/default/42')
            page.is_closed.return_value=False
            page.frames=[MagicMock()]
            worker.sync=lambda:page
            worker.portal_status=lambda p:('lesson','')
            worker.section_matches=lambda p:8
            worker.save_diagnostics=lambda folder:[]
            worker.extract_frames=lambda p:({'text':'initial'},[])
            worker.click_section=lambda p,name:True
            def capture(p,folder,name,index):
                text=TEXT+" "+name if index==1 else "Sem texto suficiente"
                rec={'secao':name,'texto':text,'url':p.url,'captura':''}
                (folder/'paginas'/f'{index:02d}_{slug(name)}.json').write_text(json.dumps(rec),encoding='utf8')
                return rec
            worker.capture=capture
            result=worker.run_task('Aula completa','Engenharia de Software','Ciclo de Vida de Software',False,lesson_title='Conceitos da engenharia de software')
            self.assertEqual(result['status'],'partial')
            payload=payload_for(pathlib.Path(result['folder']))
            self.assertEqual(len(payload['sections']),1)
            self.assertEqual(payload['sections'][0]['section'],'Apresentação')

    def test_02_transport_validation_and_metadata(self):
        for url in ('http://external.test','https://user:pw@external.test','https://external.test/path','https://external.test?x=1'):
            with self.assertRaises(ValueError):endpoint(url)
        self.assertEqual(endpoint('https://nexo.example.test/'),'https://nexo.example.test')
        payload={'course':'Engenharia de Software','subject':'Disciplina não mapeada','lesson_title':'Aula','sections':[{'section':'Apresentação','text':TEXT}]}
        with self.assertRaises(ValueError):request(self.config,'/api/sync-lesson',payload)
        payload['course']='Inteligência Artificial na Prática';payload['subject']='Fundamentos de IA';payload['lesson_title']='Introdução'
        self.assertIsInstance(request(self.config,'/api/sync-lesson',payload)['summary_id'],int)
        course=next(x for x in request(self.config,'/api/library') if x['course']==payload['course'])
        self.assertEqual(course['subjects'][0]['name'],'Fundamentos de IA')

if __name__=='__main__':unittest.main()
