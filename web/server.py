import base64, hmac, json, os, sqlite3, re, hashlib, secrets, time, threading
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
ROOT=Path(os.environ.get("NEXO_DATA_DIR","/data"));ROOT.mkdir(parents=True,exist_ok=True)
DB=ROOT/"nexo.db"
USERNAME=os.environ.get("NEXO_WEB_USER","admin")
PASSWORD=os.environ.get("NEXO_WEB_PASSWORD","")
if len(PASSWORD)<20:raise RuntimeError("NEXO_WEB_PASSWORD requer 20 caracteres ou mais")
MOTOR_URL=os.environ.get("NEXO_MOTOR_URL","")
MOTOR_TOKEN=os.environ.get("NEXO_MOTOR_TOKEN","")
motor_job_lock=threading.Lock()
SESSION_COOKIE="__Host-nexo_session"
SESSION_TTL=12*60*60
LOGIN_WINDOW=60
LOGIN_LIMIT=8
PASSWORD_ROUNDS=600000
password_slots=threading.BoundedSemaphore(2)
login_lock=threading.Lock()
login_attempts=[]
COURSES=["Engenharia de Software","Ciência de Dados e Big Data Analytics","Inteligência Artificial na Prática","MBA em Social Media e Tráfego Pago"]
def connect():
 c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row;return c
with connect() as db:
 db.execute("CREATE TABLE IF NOT EXISTS web_sessions(token_hash TEXT PRIMARY KEY, expires INTEGER NOT NULL)")
 db.execute("CREATE TABLE IF NOT EXISTS web_account(id INTEGER PRIMARY KEY CHECK(id=1), email TEXT NOT NULL, salt TEXT NOT NULL, password_hash TEXT NOT NULL)")
 db.execute("CREATE TABLE IF NOT EXISTS account_setup(token_hash TEXT PRIMARY KEY, expires INTEGER NOT NULL)")
 db.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, course TEXT, subject TEXT, kind TEXT, status TEXT, created TEXT)")
 job_cols={row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
 if "detail" not in job_cols:db.execute("ALTER TABLE jobs ADD COLUMN detail TEXT NOT NULL DEFAULT ''")
 if "summary_id" not in job_cols:db.execute("ALTER TABLE jobs ADD COLUMN summary_id INTEGER")
 db.execute("UPDATE jobs SET status='aguardando portal',detail='Autentique-se no portal do NEXO e execute a fila.' WHERE kind='Coletar aula' AND status IN ('aguardando motor','coletando','preparando coleta')")
 db.execute("CREATE TABLE IF NOT EXISTS materials(id INTEGER PRIMARY KEY, course TEXT, title TEXT, content TEXT, created TEXT)")
with connect() as db:
 db.execute("CREATE TABLE IF NOT EXISTS summaries(id INTEGER PRIMARY KEY, material_id INTEGER NOT NULL, job_id INTEGER NOT NULL, text TEXT NOT NULL, created TEXT)")
with connect() as db:
 db.execute("CREATE TABLE IF NOT EXISTS lesson_progress(course TEXT NOT NULL, subject TEXT NOT NULL, lesson INTEGER NOT NULL, done INTEGER NOT NULL DEFAULT 0, changed TEXT NOT NULL, PRIMARY KEY(course,subject,lesson))")
 db.execute("CREATE TABLE IF NOT EXISTS imports(fingerprint TEXT PRIMARY KEY, material_id INTEGER NOT NULL, imported_at TEXT NOT NULL)")
 db.execute("CREATE TABLE IF NOT EXISTS synced_lessons(lesson_key TEXT PRIMARY KEY, material_id INTEGER NOT NULL, summary_id INTEGER NOT NULL, sections TEXT NOT NULL)")
 columns={row["name"] for row in db.execute("PRAGMA table_info(materials)")}
 if "subject" not in columns:db.execute("ALTER TABLE materials ADD COLUMN subject TEXT NOT NULL DEFAULT ''")
 if "lesson_title" not in columns:db.execute("ALTER TABLE materials ADD COLUMN lesson_title TEXT NOT NULL DEFAULT ''")

def syllabus():
 return json.loads((Path(__file__).parent/"syllabus.json").read_text(encoding="utf-8"))
def study_library():
 """Lista cursos e disciplinas com vínculos explícitos, sem associar por adivinhação."""
 catalog=syllabus()
 with connect() as db:
  materials=[dict(row) for row in db.execute("SELECT id,course,title,subject,lesson_title,created FROM materials ORDER BY id DESC")]
  summaries=[dict(row) for row in db.execute("SELECT id,material_id,created FROM summaries ORDER BY id DESC")]
 by_material={}
 for entry in summaries:
  by_material.setdefault(entry["material_id"],entry)
 by_course={name:[] for name in COURSES}
 for material in materials:
  material["summary_id"]=by_material.get(material["id"],{}).get("id")
  by_course.setdefault(material["course"],[]).append(material)
 result=[]
 for course in COURSES:
  course_materials=by_course.get(course,[])
  known=catalog.get(course,[])
  grouped=[]
  for item in known:
   its=[m for m in course_materials if m["subject"]==item["name"]]
   grouped.append({"name":item["name"],"lessons":item["lessons"],"materials":its,
                   "summary_count":sum(m["summary_id"] is not None for m in its)})
  extras=sorted(set(m["subject"] for m in course_materials if m["subject"] and m["subject"] not in {x["name"] for x in known}))
  for subject in extras:
   its=[m for m in course_materials if m["subject"]==subject]
   grouped.append({"name":subject,"lessons":[],"materials":its,"summary_count":sum(m["summary_id"] is not None for m in its)})
  unknown=[m for m in course_materials if not m["subject"]]
  if unknown:grouped.append({"name":"Não classificados","lessons":[],"materials":unknown,
                             "summary_count":sum(m["summary_id"] is not None for m in unknown)})
  result.append({"course":course,"subjects":grouped,
                 "material_count":len(course_materials),
                 "summary_count":sum(m["summary_id"] is not None for m in course_materials)})
 return result

def summarize(source):
 """Resumo extrativo local, sem inferências ou chamadas externas."""
 blocks=[x.strip() for x in re.split(r'(?<=[.!?])\s+|\n+',source) if len(x.strip())>=35]
 result=[];seen=set()
 for block in blocks:
  norm=re.sub(r'\s+',' ',block).lower()
  if norm in seen:continue
  seen.add(norm);result.append(block[:600])
  if len(result)==12:break
 return "# Resumo extrativo preliminar\n\n"+"\n\n".join("- "+item for item in result)+"\n\n> Confira os trechos no material original. Não houve análise de IA.\n"

SYNC_SECTIONS=("Apresentação","Desafio","Infográfico","Conteúdo do Livro","Dica do Professor","Exercícios","Na prática","Saiba mais","Tela atual")

def sync_lesson(payload):
 """Atomically merge one lesson's collected sections and persist its study summary."""
 course=payload.get("course")
 subject=payload.get("subject")
 lesson=payload.get("lesson_title")
 sections=payload.get("sections")
 if course not in COURSES or not isinstance(subject,str) or not isinstance(lesson,str):
  raise ValueError("Curso, disciplina ou aula inválidos")
 subject=subject.strip();lesson=lesson.strip()
 if not 1<=len(subject)<=180 or not 1<=len(lesson)<=180 or subject.casefold() in ("não classificados","disciplina não mapeada"):
  raise ValueError("Identifique a disciplina e a aula")
 known=syllabus().get(course,[])
 if known:
  match=next((x["name"] for x in known if x["name"].casefold()==subject.casefold()),None)
  if not match:raise ValueError("Disciplina não cadastrada para este curso")
  subject=match
 if not isinstance(sections,list) or not 1<=len(sections)<=9:
  raise ValueError("Informe as seções coletadas")
 incoming={}
 for entry in sections:
  if not isinstance(entry,dict) or set(entry)!={"section","text"}:raise ValueError("Registro inválido")
  name=entry["section"];body=entry["text"]
  if name not in SYNC_SECTIONS or not isinstance(body,str) or not 90<=len(body.strip())<=160000 or name in incoming:
   raise ValueError("Seção ou texto inválido")
  incoming[name]=body.strip()
 key=hashlib.sha256(json.dumps([course,subject.casefold(),lesson.casefold()],ensure_ascii=False).encode()).hexdigest()
 at=datetime.now(timezone.utc).isoformat()
 with connect() as db:
  db.execute("BEGIN IMMEDIATE")
  old=db.execute("SELECT * FROM synced_lessons WHERE lesson_key=?",(key,)).fetchone()
  merged=json.loads(old["sections"]) if old else {}
  merged.update(incoming)
  order=[name for name in SYNC_SECTIONS if name in merged]
  complete=all(name in merged for name in SYNC_SECTIONS[:-1])
  content="\n\n".join("## "+name+"\n\n"+merged[name] for name in order)
  summary=["# "+lesson,"","Resumo extrativo de estudo — "+str(sum(name in merged for name in SYNC_SECTIONS[:-1]))+"/8 seções da aula coletadas. Não equivale à conclusão oficial no portal."]
  for name in order:
   summary.extend(["","## "+name,""])
   parts=[x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+",merged[name]) if len(x.strip())>=35]
   if not parts:parts=[merged[name]]
   summary.extend("- "+x[:600] for x in list(dict.fromkeys(parts))[:4])
  summary.extend(["","> Confira os materiais originais; imagens e vídeos não foram transferidos. Resumo extrativo, sem IA."])
  result="\n".join(summary)
  if old:
   mid=old["material_id"];sid=old["summary_id"]
   db.execute("UPDATE materials SET content=?,subject=?,lesson_title=?,title=? WHERE id=?",(content,subject,lesson,lesson,mid))
   db.execute("UPDATE summaries SET text=? WHERE id=?",(result,sid))
   db.execute("UPDATE synced_lessons SET sections=? WHERE lesson_key=?",(json.dumps(merged,ensure_ascii=False),key))
  else:
   mid=db.execute("INSERT INTO materials(course,title,content,created,subject,lesson_title) VALUES(?,?,?,?,?,?)",(course,lesson,content,at,subject,lesson)).lastrowid
   job=db.execute("INSERT INTO jobs(course,subject,kind,status,created) VALUES(?,?,?,?,?)",(course,subject,"Gerar resumo","concluído",at)).lastrowid
   sid=db.execute("INSERT INTO summaries(material_id,job_id,text,created) VALUES(?,?,?,?)",(mid,job,result,at)).lastrowid
   db.execute("INSERT INTO synced_lessons(lesson_key,material_id,summary_id,sections) VALUES(?,?,?,?)",(key,mid,sid,json.dumps(merged,ensure_ascii=False)))
 return {"material_id":mid,"summary_id":sid,"sections_saved":len(order),"complete":complete,"updated":bool(old)}

def read(sql):
 with connect() as db:return [dict(x) for x in db.execute(sql)]
def motor_call(path,payload=None,timeout=12):
 if not MOTOR_URL or not MOTOR_TOKEN:raise ValueError("Motor da VPS não configurado.")
 if path not in ("/state","/frame","/action","/collect"):raise ValueError("Comando inválido.")
 class NoRedirect(HTTPRedirectHandler):
  def redirect_request(self,req,fp,code,msg,headers,newurl):return None
 data=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None
 req=Request(MOTOR_URL+path,data=data,headers={"Authorization":"Bearer "+MOTOR_TOKEN,"Content-Type":"application/json"})
 try:
  with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=timeout) as r:
   body=r.read(8000001)
   if len(body)>8000000:raise ValueError("Resposta excedeu o limite.")
   return body if path=="/frame" else json.loads(body)
 except HTTPError as e:
  try:message=json.loads(e.read(4096)).get("error","Motor indisponível.")
  except Exception:message="Motor indisponível."
  raise ValueError(message) from None
 except (URLError,OSError,TimeoutError):raise ValueError("Motor indisponível. Tente novamente.") from None

def target_for(course,subject):
 for discipline in syllabus().get(course,[]):
  for idx,title in enumerate(discipline["lessons"],1):
   expected=discipline["name"]+" — #"+str(idx)+" "+title
   if subject.strip().casefold()==expected.casefold():
    return {"course":course,"subject":discipline["name"],"lesson_title":title}
 return None

def update_job(job,status,detail,summary_id=None):
 with connect() as db:
  db.execute("UPDATE jobs SET status=?,detail=?,summary_id=COALESCE(?,summary_id) WHERE id=?",(status,detail,summary_id,job))

def perform_job(job,target):
 try:
  result=motor_call("/collect",target,timeout=250)
  status=result.get("status")
  if status in ("done","partial"):
   payload=result.get("payload")
   if not isinstance(payload,dict) or any(payload.get(k)!=target[k] for k in target):raise ValueError("O motor não confirmou os dados da aula.")
   stored=sync_lesson(payload)
   complete=stored["complete"]
   update_job(job,"concluído" if complete else "parcial",str(stored["sections_saved"])+"/8 seções salvas; resumo disponível na biblioteca.",stored["summary_id"])
   return "concluído" if complete else "parcial"
  elif status=="waiting":
   update_job(job,"aguardando portal",str(result.get("message","Abra a aula e tente novamente."))[:420])
   return "aguardando portal"
  else:
   update_job(job,"falha",str(result.get("message","Coleta não confirmada."))[:420])
   return "falha"
 except Exception as e:
  update_job(job,"falha",str(e)[:420] if isinstance(e,ValueError) else "Não foi possível confirmar a coleta.")
  return "falha"

def execute_job(job,target):
 try:perform_job(job,target)
 finally:motor_job_lock.release()

def execute_queue(items):
 try:
  for job,target in items:
   update_job(job,"coletando","Localizando a aula no portal.")
   status=perform_job(job,target)
   if status in ("aguardando portal","falha"):break
 finally:motor_job_lock.release()

def start_queue():
 if not MOTOR_URL:return 503,{"error":"Motor não configurado."}
 if not motor_job_lock.acquire(blocking=False):return 409,{"error":"Outra coleta está em execução."}
 try:
  motor=motor_call("/state")
  if not motor.get("opened") or motor.get("stage")=="login":
   motor_job_lock.release()
   return 409,{"error":"Abra o Portal da faculdade e faça login antes de executar a fila."}
  with connect() as db:
   rows=db.execute("SELECT * FROM jobs WHERE kind='Coletar aula' AND status IN ('aguardando portal','parcial','falha') ORDER BY id LIMIT 30").fetchall()
  items=[(r["id"],target_for(r["course"],r["subject"])) for r in rows]
  items=[item for item in items if item[1]]
  if not items:
   motor_job_lock.release()
   return 400,{"error":"Não há aulas pendentes na fila."}
  threading.Thread(target=execute_queue,args=(items,),daemon=True).start()
  return 202,{"status":"coletando","total":len(items)}
 except Exception:
  motor_job_lock.release()
  return 503,{"error":"Não foi possível iniciar a fila."}

def start_job(job_id):
 if type(job_id) is not int:return 400,{"error":"Tarefa inválida."}
 with connect() as db:row=db.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
 if not row:return 404,{"error":"Tarefa inexistente."}
 if row["kind"]!="Coletar aula" or row["status"]=="concluído":return 400,{"error":"Esta tarefa não exige nova coleta."}
 target=target_for(row["course"],row["subject"])
 if not target:return 400,{"error":"Selecione a aula exata na página Pós-graduações."}
 if not MOTOR_URL:return 503,{"error":"Motor não configurado."}
 if not motor_job_lock.acquire(blocking=False):return 409,{"error":"Outra coleta está em execução."}
 try:
  update_job(job_id,"coletando","Localizando a aula no portal.")
  threading.Thread(target=execute_job,args=(job_id,target),daemon=True).start()
 except Exception:
  motor_job_lock.release()
  return 503,{"error":"Não foi possível iniciar a coleta."}
 return 202,{"status":"coletando","id":job_id}

def active_account():
 with connect() as db:return db.execute("SELECT email,salt,password_hash FROM web_account WHERE id=1").fetchone()

def password_digest(password,salt):
 return hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),bytes.fromhex(salt),PASSWORD_ROUNDS).hex()

def session_digest(token,account):
 marker=account["email"]+":"+account["password_hash"] if account else USERNAME
 return hmac.new(PASSWORD.encode("utf-8"),(marker+":"+token).encode("utf-8"),hashlib.sha256).hexdigest()

class Web(BaseHTTPRequestHandler):
 def log_message(self,fmt,*args):print(fmt%args,flush=True)
 def basic_authorized(self):
  value=self.headers.get("Authorization","")
  try:
   if not value.startswith("Basic "):return False
   u,p=base64.b64decode(value[6:],validate=True).decode().split(":",1)
   return self.credentials_match(u,p)
  except (ValueError,UnicodeError):return False
 def credentials_match(self,u,p,account=...):
  if not isinstance(u,str) or not isinstance(p,str) or len(u)>254 or len(p)>512:return False
  if account is ...:account=active_account()
  if account:
   if not hmac.compare_digest(u.strip().casefold().encode("utf-8"),account["email"].encode("utf-8")):return False
   if not password_slots.acquire(blocking=False):return False
   try:return hmac.compare_digest(password_digest(p,account["salt"]),account["password_hash"])
   finally:password_slots.release()
  return hmac.compare_digest(u.encode("utf-8"),USERNAME.encode("utf-8")) & hmac.compare_digest(p.encode("utf-8"),PASSWORD.encode("utf-8"))
 def session_hash(self):
  try:
   cookies=SimpleCookie(self.headers.get("Cookie",""))
   token=cookies[SESSION_COOKIE].value
   if not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):return None
   return session_digest(token,active_account())
  except (CookieError,KeyError,ValueError):return None
 def session_authorized(self):
  digest=self.session_hash()
  if not digest:return False
  with connect() as db:return db.execute("SELECT 1 FROM web_sessions WHERE token_hash=? AND expires>?",(digest,int(time.time()))).fetchone() is not None
 def authorized(self):
  return self.session_authorized() or self.basic_authorized()
 def same_origin(self):
  origin=self.headers.get("Origin","")
  try:
   parsed=urlparse(origin)
   return parsed.scheme in ("http","https") and parsed.netloc==self.headers.get("Host") and not parsed.path and not parsed.params and not parsed.query and not parsed.fragment
  except ValueError:return False
 def session_cookie(self,token="",age=0):
  return SESSION_COOKIE+"="+token+"; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age="+str(age)
 def redirect(self,path,cookie=None):
  self.send_response(303);self.send_header("Location",path);self.send_header("Cache-Control","no-store")
  if cookie:self.send_header("Set-Cookie",cookie)
  self.send_header("Content-Length","0");self.end_headers()
 def login_page(self,status=200,error=""):
  page=(Path(__file__).parent/"login.html").read_text(encoding="utf-8")
  if active_account():
   page=page.replace('>Usuário</label>','>E-mail</label>').replace('type="text" autocomplete="username" placeholder="Seu usuário do NEXO"','type="email" autocomplete="username" placeholder="Seu e-mail"')
  if error:
   page=page.replace('class="feedback" hidden','class="feedback"').replace("{{LOGIN_ERROR}}",error)
  else:page=page.replace("{{LOGIN_ERROR}}","")
  self.respond(status,page.encode("utf-8"),"text/html; charset=utf-8")
 def login(self):
  if not self.same_origin():return self.login_page(403,"Não foi possível validar a origem. Reabra a página e tente novamente.")
  try:
   n=int(self.headers.get("Content-Length","0"))
   if not 1<=n<=8192 or self.headers.get_content_type()!="application/x-www-form-urlencoded":raise ValueError()
   values=parse_qs(self.rfile.read(n).decode("utf-8"),strict_parsing=True,keep_blank_values=True,max_num_fields=2)
   u,p=values["username"][0],values["password"][0]
   if len(values["username"])!=1 or len(values["password"])!=1:raise ValueError()
  except (ValueError,UnicodeError,KeyError):return self.login_page(400,"Preencha o usuário e a senha.")
  now=time.monotonic()
  with login_lock:
   login_attempts[:]=[t for t in login_attempts if now-t<LOGIN_WINDOW]
   if len(login_attempts)>=LOGIN_LIMIT:return self.login_page(429,"Muitas tentativas. Aguarde um minuto e tente novamente.")
   account=active_account()
   valid=self.credentials_match(u,p,account)
   if not valid:login_attempts.append(now)
   else:login_attempts.clear()
  if not valid:return self.login_page(401,"Usuário ou senha incorretos. Tente novamente.")
  token=secrets.token_urlsafe(32)
  digest=session_digest(token,account)
  old=self.session_hash()
  with connect() as db:
   db.execute("DELETE FROM web_sessions WHERE expires<=?",(int(time.time()),))
   if old:db.execute("DELETE FROM web_sessions WHERE token_hash=?",(old,))
   db.execute("INSERT INTO web_sessions(token_hash,expires) VALUES(?,?)",(digest,int(time.time())+SESSION_TTL))
  self.redirect("/",self.session_cookie(token,SESSION_TTL))
 def setup_account(self):
  if not self.same_origin():return self.js(403,{"error":"Origem rejeitada. Reabra o link."})
  try:
   n=int(self.headers.get("Content-Length","0"))
   if not 1<=n<=8192 or self.headers.get_content_type()!="application/json":raise ValueError()
   values=json.loads(self.rfile.read(n))
   if not isinstance(values,dict) or set(values)!={"token","email","password","confirmation"}:raise ValueError()
   token,email,password,confirmation=(values[k] for k in ("token","email","password","confirmation"))
   if not all(isinstance(x,str) for x in (token,email,password,confirmation)):raise ValueError()
  except (ValueError,UnicodeError,KeyError,TypeError):return self.js(400,{"error":"Dados inválidos."})
  if not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):return self.js(403,{"error":"Link inválido, usado ou expirado."})
  email=email.strip().casefold()
  if len(email)>254 or not re.fullmatch(r"[^@\s:]+@[^@\s:]+\.[^@\s:]+",email):return self.js(400,{"error":"Informe um e-mail válido."})
  if not 12<=len(password)<=128:return self.js(400,{"error":"Escolha uma senha de 12 a 128 caracteres."})
  if not hmac.compare_digest(password.encode("utf-8"),confirmation.encode("utf-8")):return self.js(400,{"error":"As senhas não coincidem."})
  digest=hashlib.sha256(token.encode("ascii")).hexdigest()
  with connect() as db:
   db.execute("BEGIN IMMEDIATE")
   found=db.execute("SELECT 1 FROM account_setup WHERE token_hash=? AND expires>?",(digest,int(time.time()))).fetchone()
   if not found:return self.js(403,{"error":"Link inválido, usado ou expirado. Solicite outro."})
   if not password_slots.acquire(blocking=False):return self.js(429,{"error":"Tente novamente em instantes."})
   try:
    salt=secrets.token_hex(16)
    hashed=password_digest(password,salt)
   finally:password_slots.release()
   db.execute("INSERT INTO web_account(id,email,salt,password_hash) VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET email=excluded.email,salt=excluded.salt,password_hash=excluded.password_hash",(email,salt,hashed))
   db.execute("DELETE FROM account_setup")
   db.execute("DELETE FROM web_sessions")
  return self.js(200,{"status":"configured"})
 def logout(self):
  if not self.same_origin():return self.js(403,{"error":"Origem rejeitada"})
  digest=self.session_hash()
  if digest:
   with connect() as db:db.execute("DELETE FROM web_sessions WHERE token_hash=?",(digest,))
  self.redirect("/login",self.session_cookie())
 def respond(self,code,content,ctype):
  self.send_response(code);self.send_header("Content-Type",ctype);self.send_header("Cache-Control","no-store")
  self.send_header("X-Frame-Options","DENY");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","same-origin")
  self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; frame-ancestors 'none'")
  self.send_header("Content-Length",str(len(content)));self.end_headers();self.wfile.write(content)
 def js(self,code,value):self.respond(code,json.dumps(value,ensure_ascii=False).encode(),"application/json; charset=utf-8")
 def guard(self):
  if self.authorized():return True
  self.js(401,{"error":"Autenticação necessária"});return False
 def do_GET(self):
  path=urlparse(self.path).path
  if path=="/healthz":return self.js(200,{"status":"ok"})
  if path=="/configurar-acesso":return self.respond(200,(Path(__file__).parent/"setup.html").read_bytes(),"text/html; charset=utf-8")
  if path=="/setup.js":return self.respond(200,(Path(__file__).parent/"setup.js").read_bytes(),"text/javascript; charset=utf-8")
  if path=="/login":
   return self.redirect("/") if self.session_authorized() else self.login_page()
  if path=="/login.js":return self.respond(200,(Path(__file__).parent/"login.js").read_bytes(),"text/javascript; charset=utf-8")
  if path=="/":
   if not self.session_authorized():return self.redirect("/login")
   return self.respond(200,(Path(__file__).parent/"index.html").read_bytes(),"text/html; charset=utf-8")
  if path in ("/api/motor/state","/api/motor/frame"):
   if not self.session_authorized():return self.js(401,{"error":"Entre na conta para usar o portal."})
   try:
    if path.endswith("/frame"):return self.respond(200,motor_call("/frame",timeout=22),"image/jpeg")
    return self.js(200,motor_call("/state"))
   except ValueError as e:return self.js(503,{"online":False,"error":str(e)})
  if not self.guard():return
  if path=="/motor.js":return self.respond(200,(Path(__file__).parent/"motor.js").read_bytes(),"text/javascript; charset=utf-8")
  if path=="/library.js":return self.respond(200,(Path(__file__).parent/"library.js").read_bytes(),"text/javascript; charset=utf-8")
  if path=="/app.js":return self.respond(200,(Path(__file__).parent/"app.js").read_bytes(),"text/javascript; charset=utf-8")
  if path=="/api/sync-status":return self.js(200,{"status":"ok","protocol":1})
  if path=="/api/library":return self.js(200,study_library())
  if path=="/api/syllabus":
   return self.js(200,syllabus())
  if path=="/api/progress":
   return self.js(200,read("SELECT course,subject,lesson,done,changed FROM lesson_progress"))
  if path=="/api/state":return self.js(200,{"courses":COURSES,"jobs":read("SELECT * FROM jobs ORDER BY id DESC LIMIT 100"),"materials":read("SELECT id,course,title,created FROM materials ORDER BY id DESC LIMIT 100"),"summaries":read("SELECT id,material_id,job_id,created FROM summaries ORDER BY id DESC LIMIT 100"),"worker":"Motor privado da VPS; use Portal da faculdade para autenticar e acompanhar a sessão."})
  if path.startswith("/api/material/"):
   try: mid=int(path.rsplit("/",1)[1])
   except ValueError:return self.js(400,{"error":"ID inválido"})
   with connect() as db:item=db.execute("SELECT id,course,title,content,created FROM materials WHERE id=?",(mid,)).fetchone()
   return self.js(200,dict(item)) if item else self.js(404,{"error":"Material inexistente"})
  if path.startswith("/api/summary/"):
   try: sid=int(path.rsplit("/",1)[1])
   except ValueError:return self.js(400,{"error":"ID inválido"})
   with connect() as db:item=db.execute("SELECT id,material_id,job_id,text,created FROM summaries WHERE id=?",(sid,)).fetchone()
   return self.js(200,dict(item)) if item else self.js(404,{"error":"Resumo inexistente"})
  self.js(404,{"error":"Não encontrado"})
 def do_POST(self):
  path=urlparse(self.path).path
  if path=="/login":return self.login()
  if path=="/configurar-acesso":return self.setup_account()
  if path=="/logout":return self.logout()
  if path in ("/api/motor/action","/api/motor/run","/api/motor/run-queue"):
   if not self.session_authorized():return self.js(401,{"error":"Entre na conta."})
   if not self.same_origin():return self.js(403,{"error":"Origem rejeitada."})
   try:
    n=int(self.headers.get("Content-Length","0"))
    if not 1<=n<=8192 or self.headers.get_content_type()!="application/json":raise ValueError()
    data=json.loads(self.rfile.read(n))
    if not isinstance(data,dict):raise ValueError()
   except (ValueError,TypeError,UnicodeError):return self.js(400,{"error":"Comando inválido."})
   if path.endswith("/run-queue"):
    status,result=start_queue()
    return self.js(status,result)
   if path.endswith("/run"):
    status,result=start_job(data.get("job_id"))
    return self.js(status,result)
   try:return self.js(200,motor_call("/action",data,timeout=50))
   except ValueError as e:return self.js(503,{"error":str(e)})
  if not self.guard():return
  if path not in ("/api/jobs","/api/materials","/api/progress","/api/import","/api/summarize-batch","/api/material-meta","/api/sync-lesson"):return self.js(404,{"error":"Não encontrado"})
  origin=self.headers.get("Origin","")
  if (origin and not self.same_origin()) or (not origin and not self.basic_authorized()):return self.js(403,{"error":"Origem rejeitada"})
  try:
   n=int(self.headers.get("Content-Length","0"))
   limit=4000000 if path=="/api/sync-lesson" else 1100000 if path=="/api/import" else 150000 if path=="/api/materials" else 4096
   if not 1<=n<=limit:return self.js(413,{"error":"Tamanho inválido"})
   o=json.loads(self.rfile.read(n))
   if not isinstance(o,dict):return self.js(400,{"error":"JSON inválido"})
   course=o.get("course")
   if path=="/api/sync-lesson":
    try:return self.js(200,sync_lesson(o))
    except ValueError as ex:return self.js(400,{"error":str(ex)})
   if path=="/api/material-meta":
    mid=o.get("material_id");subject=o.get("subject");lesson_title=o.get("lesson_title","")
    if type(mid) is not int or not isinstance(subject,str) or not isinstance(lesson_title,str) or len(lesson_title)>180:
     return self.js(400,{"error":"Dados de classificação inválidos"})
    if subject and (len(subject)>180 or subject=="Não classificados"):return self.js(400,{"error":"Disciplina inválida"})
    with connect() as db:
     row=db.execute("SELECT course FROM materials WHERE id=?",(mid,)).fetchone()
     if not row:return self.js(404,{"error":"Material inexistente"})
     course=row["course"]
     known=syllabus().get(course,[])
     if subject and subject not in [item["name"] for item in known]:
      return self.js(400,{"error":"Disciplina não cadastrada; mantenha sem classificação"})
     db.execute("UPDATE materials SET subject=?,lesson_title=? WHERE id=?",(subject,lesson_title.strip(),mid))
    return self.js(200,{"material_id":mid,"course":course,"subject":subject,"lesson_title":lesson_title.strip()})
   if path=="/api/summarize-batch":
    if course not in COURSES:return self.js(400,{"error":"Curso inválido"})
    with connect() as db:
     materials=db.execute("SELECT m.id,m.title,m.content FROM materials m WHERE m.course=? AND NOT EXISTS (SELECT 1 FROM summaries s WHERE s.material_id=m.id) ORDER BY m.id LIMIT 36",(course,)).fetchall()
     produced=[]
     for material in materials:
      at=datetime.now(timezone.utc).isoformat()
      job=db.execute("INSERT INTO jobs(course,subject,kind,status,created) VALUES(?,?,?,?,?)",(course,material["title"],"Gerar resumo","concluído",at)).lastrowid
      sid=db.execute("INSERT INTO summaries(material_id,job_id,text,created) VALUES(?,?,?,?)",(material["id"],job,summarize(material["content"]),at)).lastrowid
      produced.append(sid)
    return self.js(200,{"generated":len(produced),"summary_ids":produced,"limit_per_run":36})
   if path=="/api/import":
    if course not in COURSES:return self.js(400,{"error":"Curso inválido"})
    records=o.get("records")
    if not isinstance(records,list) or not 1<=len(records)<=36:
     return self.js(400,{"error":"Informe entre 1 e 36 seções"})
    prepared=[]
    for record in records:
     if not isinstance(record,dict):return self.js(400,{"error":"Registro inválido"})
     section=record.get("secao",record.get("section",""))
     body=record.get("texto",record.get("text",""))
     if not isinstance(section,str) or not 1<=len(section.strip())<=180 or not isinstance(body,str) or not 60<=len(body.strip())<=100000:
      return self.js(400,{"error":"Seção sem conteúdo suficiente ou tamanho excessivo"})
     digest=hashlib.sha256((course+"\\0"+section.strip()+"\\0"+body.strip()).encode("utf-8")).hexdigest()
     subject=record.get("disciplina",record.get("subject",""))
     lesson_title=record.get("aula",record.get("lesson_title",""))
     if not isinstance(subject,str) or not isinstance(lesson_title,str) or len(lesson_title)>180:
      return self.js(400,{"error":"Metadados da aula inválidos"})
     known=[x["name"] for x in syllabus().get(course,[])]
     if subject not in known:subject=""
     prepared.append((section.strip(),body.strip(),digest,subject,lesson_title.strip()))
    imported=[];skipped=0
    with connect() as db:
     for section,body,digest,subject,lesson_title in prepared:
      existing=db.execute("SELECT material_id FROM imports WHERE fingerprint=?",(digest,)).fetchone()
      if existing:skipped+=1;continue
      mid=db.execute("INSERT INTO materials(course,title,content,created,subject,lesson_title) VALUES(?,?,?,?,?,?)",(course,section,body,datetime.now(timezone.utc).isoformat(),subject,lesson_title)).lastrowid
      db.execute("INSERT INTO imports(fingerprint,material_id,imported_at) VALUES(?,?,?)",(digest,mid,datetime.now(timezone.utc).isoformat()))
      imported.append(mid)
    return self.js(201,{"imported":len(imported),"skipped":skipped,"material_ids":imported})
   if path=="/api/progress":
    subject=o.get("subject");lesson=o.get("lesson");done=o.get("done")
    data=syllabus().get(course,[])
    found=next((x for x in data if x["name"]==subject),None)
    if not found or type(lesson) is not int or not 1<=lesson<=len(found["lessons"]) or type(done) is not bool:
     return self.js(400,{"error":"Aula ou estado inválido"})
    with connect() as db:
     db.execute("INSERT INTO lesson_progress(course,subject,lesson,done,changed) VALUES(?,?,?,?,?) ON CONFLICT(course,subject,lesson) DO UPDATE SET done=excluded.done,changed=excluded.changed",(course,subject,lesson,int(done),datetime.now(timezone.utc).isoformat()))
    return self.js(200,{"course":course,"subject":subject,"lesson":lesson,"done":done})
   if course not in COURSES:return self.js(400,{"error":"Curso inválido"})
   if path=="/api/materials":
    title=o.get("title");content=o.get("content");subject=o.get("subject","");lesson_title=o.get("lesson_title","")
    if not isinstance(title,str) or not 1<=len(title.strip())<=180 or not isinstance(content,str) or not 60<=len(content.strip())<=100000:return self.js(400,{"error":"Título ou conteúdo inválido"})
    if not isinstance(subject,str) or not isinstance(lesson_title,str) or len(lesson_title)>180 or (subject and subject not in [x["name"] for x in syllabus().get(course,[])]):
     return self.js(400,{"error":"Disciplina ou aula inválida"})
    with connect() as db:
     item=db.execute("INSERT INTO materials(course,title,content,created,subject,lesson_title) VALUES(?,?,?,?,?,?)",(course,title.strip(),content.strip(),datetime.now(timezone.utc).isoformat(),subject,lesson_title.strip())).lastrowid
    return self.js(201,{"id":item,"status":"salvo"})
   subject=o.get("subject");kind=o.get("kind")
   if not isinstance(subject,str) or not 1<=len(subject.strip())<=180 or kind not in ("Coletar aula","Gerar resumo","Revisar exercícios"):return self.js(400,{"error":"Dados inválidos"})
   material=None
   if kind=="Gerar resumo":
    mid=o.get("material_id")
    if type(mid) is not int:return self.js(400,{"error":"Selecione material para resumir"})
    with connect() as db:material=db.execute("SELECT id,course,content FROM materials WHERE id=?",(mid,)).fetchone()
    if not material or material["course"]!=course:return self.js(400,{"error":"Material não pertence ao curso"})
   status="concluído" if kind=="Gerar resumo" else "aguardando portal" if kind=="Coletar aula" else "revisão manual"
   if kind=="Coletar aula" and not target_for(course,subject):
    return self.js(400,{"error":"Selecione uma aula exata na página Pós-graduações para coletar."})
   with connect() as db:
    detail="Autentique-se no portal e execute a tarefa. O motor tenta localizar a disciplina automaticamente." if kind=="Coletar aula" else ""
    item=db.execute("INSERT INTO jobs(course,subject,kind,status,created,detail) VALUES(?,?,?,?,?,?)",(course,subject.strip(),kind,status,datetime.now(timezone.utc).isoformat(),detail)).lastrowid
    summary_id=None
    if material:
     summary_id=db.execute("INSERT INTO summaries(material_id,job_id,text,created) VALUES(?,?,?,?)",(material["id"],item,summarize(material["content"]),datetime.now(timezone.utc).isoformat())).lastrowid
   return self.js(201,{"id":item,"status":status,"summary_id":summary_id})
  except (ValueError,TypeError,json.JSONDecodeError):
   return self.js(400,{"error":"JSON inválido"})
if __name__=="__main__":
 ThreadingHTTPServer((os.environ.get("NEXO_WEB_BIND","127.0.0.1"),int(os.environ.get("NEXO_WEB_PORT","18095"))),Web).serve_forever()

