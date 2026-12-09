import base64
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

SERVER = pathlib.Path(__file__).resolve().parents[1] / "web" / "server.py"

class WebIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.password="local_test_password_123456789_xyz"
        cls.port=18761
        env=dict(os.environ,NEXO_DATA_DIR=cls.tmp.name,NEXO_WEB_USER="test",
                 NEXO_WEB_PASSWORD=cls.password,NEXO_WEB_BIND="127.0.0.1",NEXO_WEB_PORT=str(cls.port))
        cls.proc=subprocess.Popen([sys.executable,str(SERVER)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        for _ in range(80):
            try:
                with urlopen(f"http://127.0.0.1:{cls.port}/healthz",timeout=1):
                    break
            except Exception:
                if cls.proc.poll() is not None:raise RuntimeError("Web worker exited")
                time.sleep(.1)
        else:raise RuntimeError("Web worker unavailable")
    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate();cls.proc.wait(timeout=5);cls.tmp.cleanup()
    def request(self,path,data=None,authenticate=True):
        headers={}
        if authenticate:
            token=base64.b64encode(("test:"+self.password).encode()).decode()
            headers["Authorization"]="Basic "+token
        if data is not None:headers["Content-Type"]="application/json"
        r=Request(f"http://127.0.0.1:{self.port}"+path,headers=headers,data=json.dumps(data).encode() if data is not None else None)
        try:
            with urlopen(r,timeout=6) as res:
                return res.status,json.loads(res.read()) if path!="/" else {}
        except HTTPError as ex:return ex.code,{}
    def test_end_to_end(self):
        self.assertEqual(self.request("/api/state",authenticate=False)[0],401)
        status,data=self.request("/api/state")
        self.assertEqual(status,200)
        self.assertEqual(len(data["courses"]),4)
        status,catalog=self.request("/api/syllabus")
        self.assertEqual(status,200)
        self.assertEqual(len(catalog["Engenharia de Software"]),9)
        self.assertEqual(sum(len(s["lessons"]) for s in catalog["Engenharia de Software"]),36)
        progress={"course":"Engenharia de Software","subject":"CICLO DE VIDA DE SOFTWARE","lesson":1,"done":True}
        status,done=self.request("/api/progress",progress)
        self.assertEqual(status,200)
        self.assertTrue(done["done"])
        status,entries=self.request("/api/progress")
        self.assertTrue(any(x["lesson"]==1 and x["done"]==1 for x in entries))
        bad=dict(progress,lesson=999)
        self.assertEqual(self.request("/api/progress",bad)[0],400)
        payload={"course":"Engenharia de Software","title":"Modelos de desenvolvimento",
                 "content":"A prototipação permite validar uma representação inicial do sistema com os usuários. O modelo em cascata organiza o desenvolvimento em etapas sequenciais. O modelo espiral incorpora análise de riscos a cada iteração."}
        status,material=self.request("/api/materials",payload)
        self.assertEqual(status,201)
        mid=material["id"]
        self.assertEqual(self.request("/api/material/"+str(mid))[0],200)
        status,job=self.request("/api/jobs",{"course":"Engenharia de Software","subject":"Modelos","kind":"Gerar resumo","material_id":mid})
        self.assertEqual(status,201)
        self.assertEqual(job["status"],"concluído")
        status,summary=self.request("/api/summary/"+str(job["summary_id"]))
        self.assertEqual(status,200)
        self.assertIn("prototipação",summary["text"])
        status,data=self.request("/api/state")
        self.assertEqual(len(data["materials"]),1)
        self.assertEqual(len(data["summaries"]),1)
        self.assertEqual(self.request("/api/jobs",{"course":"Curso falso","subject":"x","kind":"Gerar resumo","material_id":mid})[0],400)
        import_payload={"course":"Engenharia de Software","records":[
            {"secao":"Conceitos de Software","texto":"O ciclo de vida descreve as etapas de um produto de software, desde o levantamento de requisitos até manutenção e evolução do sistema."},
            {"secao":"Prototipação","texto":"Um protótipo é uma representação preliminar do produto que permite obter comentários dos usuários antes da entrega definitiva."}
        ]}
        status,first=self.request("/api/import",import_payload)
        self.assertEqual(status,201)
        self.assertEqual(first["imported"],2)
        status,second=self.request("/api/import",import_payload)
        self.assertEqual(second["imported"],0)
        self.assertEqual(second["skipped"],2)
        self.assertEqual(self.request("/api/import",dict(import_payload,records=[]))[0],400)
        self.assertEqual(self.request("/api/import",dict(import_payload,course="Curso falso"))[0],400)
        status,final=self.request("/api/state")
        self.assertEqual(len(final["materials"]),3)
        status,batch=self.request("/api/summarize-batch",{"course":"Engenharia de Software"})
        self.assertEqual(status,200)
        self.assertEqual(batch["generated"],2)
        status,repeated=self.request("/api/summarize-batch",{"course":"Engenharia de Software"})
        self.assertEqual(repeated["generated"],0)
        status,final=self.request("/api/state")
        self.assertEqual(len(final["summaries"]),3)
        status,library=self.request("/api/library")
        self.assertEqual(status,200)
        eng=next(c for c in library if c["course"]=="Engenharia de Software")
        self.assertEqual(eng["material_count"],3)
        self.assertEqual(eng["summary_count"],3)
        unknown=next(d for d in eng["subjects"] if d["name"]=="Não classificados")
        self.assertEqual(len(unknown["materials"]),3)
        self.assertEqual(self.request("/api/library",authenticate=False)[0],401)
        status,mapped=self.request("/api/material-meta",{"material_id":mid,
            "subject":"CICLO DE VIDA DE SOFTWARE","lesson_title":"Conhecer os modelos tradicionais"})
        self.assertEqual(status,200)
        status,library=self.request("/api/library")
        eng=next(c for c in library if c["course"]=="Engenharia de Software")
        discipline=next(d for d in eng["subjects"] if d["name"]=="CICLO DE VIDA DE SOFTWARE")
        self.assertEqual(len(discipline["materials"]),1)
        self.assertEqual(discipline["materials"][0]["summary_id"],job["summary_id"])
        self.assertEqual(discipline["materials"][0]["lesson_title"],"Conhecer os modelos tradicionais")
        unknown=next(d for d in eng["subjects"] if d["name"]=="Não classificados")
        self.assertEqual(len(unknown["materials"]),2)
        status,bad=self.request("/api/material-meta",{"material_id":mid,
            "subject":"Uma disciplina não existente","lesson_title":"Teste"})
        self.assertEqual(status,400)
        status,still=self.request("/api/library")
        eng=next(c for c in still if c["course"]=="Engenharia de Software")
        discipline=next(d for d in eng["subjects"] if d["name"]=="CICLO DE VIDA DE SOFTWARE")
        self.assertEqual(len(discipline["materials"]),1)
        second_payload={"course":"Engenharia de Software",
            "title":"Conhecer requisitos",
            "content":"Um requisito descreve uma capacidade que o sistema precisa oferecer e deve ser validado com os participantes e gestores envolvidos no projeto.",
            "subject":"ENGENHARIA DE REQUISITOS I","lesson_title":"Conhecer requisitos"}
        status,new_material=self.request("/api/materials",second_payload)
        self.assertEqual(status,201)
        status,library=self.request("/api/library")
        engineering=next(c for c in library if c["course"]=="Engenharia de Software")
        requirements=next(d for d in engineering["subjects"] if d["name"]=="ENGENHARIA DE REQUISITOS I")
        self.assertEqual(requirements["materials"][0]["lesson_title"],"Conhecer requisitos")
        status,invalid=self.request("/api/materials",dict(second_payload,subject="Matéria inexistente"))
        self.assertEqual(status,400)



if __name__=="__main__":unittest.main()
