"""Private server-side study browser. Authentication and portal navigation are human-assisted."""
import hashlib
import secrets
import hmac
import json
import os
import queue
import re
import tempfile
import threading
import time
import unicodedata
from concurrent.futures import Future, TimeoutError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from playwright.sync_api import Error as PlaywrightError, sync_playwright
from engine import Worker, HOME, SAGAH_HOST, allowed, clean_url, forbidden_path, portal_stage
from sync_client import payload_for

PORT = 18096
WIDTH, HEIGHT = 1280, 800
TOKEN = os.environ.get("NEXO_MOTOR_TOKEN", "")
if len(TOKEN) < 40:
    raise RuntimeError("Motor privado sem chave interna")
ROOT = Path(os.environ.get("NEXO_MOTOR_DATA", "/motor-data"))
ROOT.mkdir(parents=True, exist_ok=True)
COMMANDS = queue.Queue(maxsize=12)
LOCK = threading.Lock()
STATE = {"online": True, "opened": False, "busy": False, "stage": "closed", "message": "Abra o portal e autentique-se.", "tabs": 0, "progress": 0}
KEYS = {"Tab", "Enter", "Backspace", "Escape", "Delete", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight", "Home", "End", "PageDown", "PageUp", "Shift+Tab", "Control+a", "Meta+a"}

def update(**values):
    with LOCK:
        STATE.update(values)

def snapshot():
    with LOCK:
        return dict(STATE)

def norm(value):
    return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())

def lesson_label(text):
    return norm(re.sub(r"^\s*#?\s*\d+\s*[-–—.:)]\s*", "", text))

def course_matches(url, course):
    return any(norm(value) == norm(course) for value in parse_qs(urlsplit(url).query).get("curso", []))

def choose_lesson(entries, course, title):
    """Only a unique, explicitly visible course lesson link may be followed."""
    result = set()
    for item in entries:
        url = clean_url(item.get("url", ""), item.get("base", HOME))
        if not url or forbidden_path(url) or portal_stage(url) != "launch_lesson":
            continue
        if course_matches(url, course) and lesson_label(item.get("title", "")) == norm(title):
            result.add(url)
    return next(iter(result)) if len(result) == 1 else None

def portal_route(route):
    """Fail closed for initial popup navigations, whose frame may not exist yet."""
    req = route.request
    if req.is_navigation_request():
        try:
            top_level = req.frame.parent_frame is None
        except PlaywrightError:
            # Chromium reports a popup's first navigation before creating its frame.
            # Apply the top-level restrictions instead of leaving the route suspended.
            top_level = True
        if top_level and (urlsplit(req.url).scheme != "https" or not allowed(req.url) or forbidden_path(req.url)):
            return route.abort()
    return route.continue_()


class Events:
    def put(self, event):
        if event.get("kind") == "progress":
            update(progress=event.get("value", 0), message=event.get("message", "Coleta em andamento"))
        # Never log page bodies, URLs, login inputs or screenshots.

class Portal:
    def __init__(self, pw):
        self.pw = pw
        self.worker = Worker(queue.Queue(), Events(), ROOT)
        self.worker.pw = pw
        self.page = None
        self.edit_field = None
        self.edit_token = None
        self.popup_watch = None

    def pages(self):
        ctx = self.worker.browser
        return [p for p in ctx.pages if not p.is_closed() and allowed(p.url)] if ctx else []

    def active(self):
        pages = self.pages()
        if self.popup_watch is not None:
            before, deadline = self.popup_watch
            if time.monotonic() >= deadline:
                self.popup_watch = None
            else:
                new = [p for p in pages if p not in before]
                if new:
                    self.page = new[-1]
                    self.popup_watch = None
        if self.page not in pages:
            self.page = pages[-1] if pages else None
        return self.page

    def open(self):
        if self.worker.browser is None:
            self.worker.browser = self.pw.chromium.launch_persistent_context(
                str(ROOT / "profile"), headless=True, viewport={"width": WIDTH, "height": HEIGHT},
                accept_downloads=False, service_workers="block")
            self.worker.browser.set_default_timeout(8000)
            # Only top-level navigation within the academic portal is allowed. No URL input is exposed.
            self.worker.browser.route("**/*", portal_route)
        self.popup_watch = None
        pages = self.pages()
        if not pages:
            self.page = self.worker.browser.pages[0] if self.worker.browser.pages else self.worker.browser.new_page()
            self.page.goto(HOME, wait_until="domcontentloaded", timeout=25000)
        else:
            self.page = pages[-1]
        self.worker.page = self.page
        self.refresh()
        return snapshot()

    def refresh(self):
        page = self.active()
        if not page:
            update(opened=False, stage="closed", message="Abra o portal.", tabs=0)
            return
        try:
            stage, note = self.worker.portal_status(page)
        except Exception:
            stage, note = "unknown", "Continue a navegação manual no portal."
        update(opened=True, stage=stage, message=note, tabs=len(self.pages()))

    def frame(self):
        p = self.active()
        if p is None:
            raise ValueError("Abra o portal primeiro.")
        data = p.screenshot(type="jpeg", quality=70, timeout=12000)
        self.refresh()
        return data

    def focused_field(self, page):
        """Return only geometry/type, never remote credentials or field values."""
        self.edit_field = None
        self.edit_token = None
        try:
            handle = page.locator(":focus").element_handle(timeout=300)
            if handle is None:
                return None
            info = handle.evaluate("""e => {
              const allowed = ['text','email','password','tel','number','search','url'];
              if(e.tagName !== 'INPUT' || !allowed.includes(e.type) || e.disabled || e.readOnly) return null;
              const r=e.getBoundingClientRect();
              if(r.width<1 || r.height<1 || r.x<0 || r.y<0 || r.right>innerWidth || r.bottom>innerHeight) return null;
              return {x:r.x,y:r.y,width:r.width,height:r.height,type:e.type,filled:!!e.value};
            }""")
            if not info:
                handle.dispose()
                return None
            self.edit_field = handle
            self.edit_token = secrets.token_urlsafe(18)
            return dict(info, token=self.edit_token)
        except Exception:
            return None

    def control(self, data):
        op = data.get("action")
        if op == "open":
            self.edit_field = self.edit_token = None
            return self.open()
        p = self.active()
        if p is None:
            raise ValueError("Abra o portal primeiro.")
        before = set(self.worker.browser.pages)
        if op in ("next_tab", "back", "home"):
            self.popup_watch = None
        if op == "click" or (op == "key" and data.get("key") == "Enter"):
            # Some links open a new tab only after an asynchronous portal request.
            self.popup_watch = (before, time.monotonic() + 10)
        p.bring_to_front()
        if op != "fill_field":
            self.edit_token = None
            if self.edit_field is not None:
                try:self.edit_field.dispose()
                except Exception:pass
                self.edit_field = None
        if op == "fill_field":
            value = data.get("text")
            if not isinstance(value,str) or len(value)>1024 or not self.edit_token or data.get("token") != self.edit_token:
                raise ValueError("Campo expirado. Clique nele novamente.")
            if self.edit_field is None or not self.edit_field.evaluate("e => e.isConnected && e === document.activeElement && !e.disabled && !e.readOnly"):
                raise ValueError("O campo selecionado mudou.")
            self.edit_field.fill(value,timeout=3000)
        elif op == "click":
            x, y = data.get("x"), data.get("y")
            if type(x) not in (int, float) or type(y) not in (int, float) or not 0 <= x < WIDTH or not 0 <= y < HEIGHT:
                raise ValueError("Posição inválida.")
            p.mouse.click(x, y)
        elif op == "text":
            value = data.get("text")
            if not isinstance(value, str) or not 1 <= len(value) <= 1024:
                raise ValueError("Texto inválido.")
            p.keyboard.insert_text(value)
        elif op == "key":
            if data.get("key") not in KEYS:
                raise ValueError("Tecla não permitida.")
            p.keyboard.press(data["key"])
        elif op == "scroll":
            dy = data.get("dy")
            if type(dy) is not int or not -1200 <= dy <= 1200:
                raise ValueError("Rolagem inválida.")
            x,y=data.get("x"),data.get("y")
            if type(x) in (int,float) and type(y) in (int,float) and 0<=x<WIDTH and 0<=y<HEIGHT:p.mouse.move(x,y)
            p.mouse.wheel(0, dy)
        elif op == "next_tab":
            pages = self.pages()
            self.page = pages[(pages.index(p) + 1) % len(pages)]
        elif op == "back":
            p.go_back(wait_until="domcontentloaded", timeout=15000)
        elif op == "home":
            p.goto(HOME, wait_until="domcontentloaded", timeout=25000)
        else:
            raise ValueError("Comando inválido.")
        # Let human-triggered popups and navigation settle without submitting anything automatically.
        if not p.is_closed() and op not in ("text","fill_field"):
            p.wait_for_timeout(120 if op=="click" else 350)
        new = [x for x in self.pages() if x not in before]
        if new:
            self.page = new[-1]
            self.popup_watch = None
        self.refresh()
        result=snapshot()
        if op=="click" or (op=="key" and data.get("key") in ("Tab","Shift+Tab")):
            current=self.active()
            result["field"]=self.focused_field(current) if current else None
        return result

    def unique_control(self, root, label):
        pattern=re.compile(r"^\s*"+re.escape(label)+r"\s*$",re.I)
        try:
            controls=root.get_by_role("button",name=pattern).or_(root.get_by_role("link",name=pattern))
            visible=[el for el in controls.all() if el.is_visible()]
            if not visible:
                visible=[el for el in root.get_by_text(pattern).all() if el.is_visible() and
                         el.evaluate("e => !!e.closest('a,button,[role=button],[onclick]')")]
            return visible[0] if len(visible)==1 else None
        except Exception:return None

    def named_control(self,page,heading,label):
        # Search the nearest bounded panel containing the exact academic title and a single action.
        try:
            matches=page.get_by_text(re.compile(r"^\s*"+re.escape(heading)+r"\s*$",re.I)).all()
            visible=[x for x in matches[:25] if x.is_visible()]
            if len(visible)!=1:return None
            anchor=visible[0]
            for level in range(1,7):
                container=anchor.locator("xpath="+"/".join([".."]*level))
                if not container.count():break
                tag=container.evaluate("el => el.tagName.toLowerCase()")
                if tag in ("body","html","main"):break
                action=self.unique_control(container,label)
                if action is not None:return action
                # Do not expand to a parent that includes multiple equally named controls.
                count=container.get_by_text(re.compile(r"^\s*"+re.escape(label)+r"\s*$",re.I)).count()
                if count>1:break
        except Exception:pass
        return None

    def follow_control(self,page,control):
        before=set(self.pages())
        control.click(timeout=7000)
        page.wait_for_timeout(700) if not page.is_closed() else None
        new=[p for p in self.pages() if p not in before]
        self.page=new[-1] if new else page
        return self.active()

    def grade_page(self,course):
        """Navigate only known, uniquely identified academic actions; never authenticate or submit an evaluation."""
        attempted=set()
        for _ in range(7):
            grades=[p for p in self.pages() if portal_stage(p.url)=="subjects" and course_matches(p.url,course)]
            if grades:return grades[-1]
            p=self.active()
            # Prefer a known courses or interstitial tab over an old reader.
            candidates=[q for q in reversed(self.pages()) if portal_stage(q.url) in ("courses","promotion","interstitial")]
            if candidates:p=candidates[0]
            if p is None:return None
            stage=portal_stage(p.url)
            key=(stage,p.url)
            if key in attempted:return None
            attempted.add(key)
            try:
                self.worker.dismiss_optional_popups(p)
                if stage=="promotion":
                    control=self.unique_control(p,"Ir para meus cursos")
                elif stage=="courses":
                    # The exact course name must be inside the same bounded container as the action.
                    control=self.named_control(p,course,"Iniciar aulas")
                elif stage=="interstitial":
                    # If the portal exposes course context, it must match the selected course.
                    values=parse_qs(urlsplit(p.url).query).get("curso",[])
                    if values and not course_matches(p.url,course):return None
                    control=self.unique_control(p,"Ir para minhas aulas")
                else:return None
                if control is None:return None
                self.follow_control(p,control)
            except Exception:return None
        return None

    def visible_lessons(self,p):
        try:
            return p.locator("a[href]").evaluate_all("""els => els.filter(a => { const r=a.getBoundingClientRect(); const s=getComputedStyle(a); return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'; })
                .map(a => ({title:(a.innerText||a.title||'').trim(),url:a.href}))""")[:500]
        except Exception:return []

    def collect(self, target):
        self.popup_watch = None
        course, subject, title = (target.get(k, "") for k in ("course", "subject", "lesson_title"))
        if not all(isinstance(x, str) and 1 <= len(x) <= 180 for x in (course, subject, title)):
            return {"status": "waiting", "message": "Selecione uma aula válida no catálogo."}
        if self.active() is None:
            return {"status": "waiting", "message": "Abra o portal no NEXO, faça login e acesse a grade do curso."}
        if portal_stage(self.active().url)=="login" and not any(portal_stage(p.url) in ("courses","subjects","promotion","interstitial") for p in self.pages()):
            return {"status":"waiting","message":"Autentique-se no Portal da faculdade e confirme manualmente o código recebido, se solicitado."}
        grade=self.grade_page(course)
        if grade is None:
            return {"status":"waiting","message":"Não localizei a grade de "+course+". Abra Meus cursos; a automação retoma a navegação a partir da lista conhecida."}
        self.page=grade
        url=choose_lesson(self.visible_lessons(grade),course,title)
        if not url:
            try:
                action=self.named_control(grade,subject,"Aulas")
                if action is not None:
                    self.follow_control(grade,action)
                    grade.wait_for_timeout(500)
                    url=choose_lesson(self.visible_lessons(grade),course,title)
            except Exception:pass
        if not url:
            return {"status":"waiting","message":"Não localizei a aula exata em "+subject+". Confirme a grade e, se necessário, expanda essa disciplina uma vez."}
        self.worker._target_page=None
        self.worker.page=grade
        # Use a new tab for the verified launcher so the grade stays open.
        original_pages=set(self.pages())
        completed=False
        tab = self.worker.browser.new_page()
        try:
            tab.goto(url, wait_until="domcontentloaded", timeout=35000)
            self.worker.page = tab
            if portal_stage(tab.url) == "launch_lesson":
                page = self.worker.launch_lesson(tab)
            else:
                page = tab if portal_stage(tab.url) == "lesson" else None
            if page is None:
                self.page = tab if not tab.is_closed() and allowed(tab.url) else self.active()
                return {"status":"waiting", "message":"O portal não abriu a aula; confira se solicita autenticação ou confirmação manual."}
            self.page = page
            self.worker.page = page
            # The exact selected lesson must be visible in the SAGAH reader.
            matches = page.get_by_text(re.compile(r"^\s*"+re.escape(title)+r"\s*$", re.I)).all()
            if not any(x.is_visible() for x in matches[:20]) or self.worker.portal_status(page)[0] != "lesson":
                return {"status":"waiting", "message":"O título da aula não foi confirmado no leitor. Nenhum conteúdo foi associado à tarefa."}
            self.worker._target_page = page
            self.worker.stopped = False
            with tempfile.TemporaryDirectory(dir=ROOT, prefix="capture-") as tmp:
                old_output = self.worker.output
                self.worker.output = Path(tmp)
                try:
                    result = self.worker.run_task("Aula completa", course, subject, False, title)
                    if not result or not result.get("count"):
                        return {"status":"failed", "message":"Nenhuma seção válida foi coletada. Confira a aula no portal."}
                    payload = payload_for(result["folder"])
                    completed=True
                    return {"status":result["status"],"payload":payload,"count":result["count"],"pending":result["pending"]}
                finally:
                    self.worker.output = old_output
        except Exception:
            return {"status": "failed", "message": "A leitura foi interrompida. Confira o portal e tente novamente."}
        finally:
            self.worker._target_page = None
            if completed:
                for page in self.pages():
                    if page not in original_pages:
                        try:page.close()
                        except Exception:pass
                self.page=grade
                self.worker.page=grade
            self.refresh()

def loop():
    with sync_playwright() as pw:
        portal = Portal(pw)
        while True:
            op, data, future = COMMANDS.get()
            busy = op == "collect"
            if not future.set_running_or_notify_cancel():
                if busy:update(busy=False)
                COMMANDS.task_done()
                continue
            if busy:
                update(busy=True, progress=0, message="Localizando a aula selecionada.")
            try:
                value = portal.collect(data) if busy else portal.frame() if op == "frame" else portal.control(data)
                future.set_result(value)
            except Exception:
                future.set_exception(RuntimeError("O navegador não respondeu. Abra ou atualize o portal."))
            finally:
                if busy:
                    update(busy=False)
                COMMANDS.task_done()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # No browser inputs or private portal URLs are written to logs.
        pass
    def authorized(self):
        return hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer "+TOKEN)
    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def run(self, op, data=None, timeout=45):
        f = Future()
        with LOCK:
            if STATE["busy"]:
                return self.send(409, {"error":"Coleta em andamento. Aguarde."})
            if op=="collect":STATE.update(busy=True,progress=0,message="Localizando a aula selecionada.")
            try:COMMANDS.put_nowait((op,data or {},f))
            except queue.Full:
                if op=="collect":STATE["busy"]=False
                return self.send(429, {"error":"Motor ocupado. Tente novamente."})
        try:
            value = f.result(timeout=timeout)
            return self.send(200, value, "image/jpeg" if op=="frame" else "application/json")
        except queue.Full:
            return self.send(429, {"error":"Motor ocupado. Tente novamente."})
        except TimeoutError:
            f.cancel()
            return self.send(504, {"error":"O comando excedeu o tempo de espera."})
        except Exception:
            return self.send(503, {"error":"Navegador indisponível. Abra o portal novamente."})
    def do_GET(self):
        if not self.authorized():return self.send(401,{"error":"Acesso interno necessário."})
        if self.path == "/state":return self.send(200,snapshot())
        if self.path == "/frame":return self.run("frame",timeout=18)
        return self.send(404,{"error":"Não encontrado."})
    def do_POST(self):
        if not self.authorized():return self.send(401,{"error":"Acesso interno necessário."})
        if self.path not in ("/action","/collect"):return self.send(404,{"error":"Não encontrado."})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 1<=n<=8192:raise ValueError()
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):raise ValueError()
        except (ValueError,TypeError):
            return self.send(400,{"error":"Dados inválidos."})
        return self.run("collect" if self.path=="/collect" else "action",data,240 if self.path=="/collect" else 45)

if __name__ == "__main__":
    threading.Thread(target=loop, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()

