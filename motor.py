"""Private server-side study browser. Authentication and portal navigation are human-assisted."""
import hashlib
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
from playwright.sync_api import sync_playwright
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
KEYS = {"Tab", "Enter", "Backspace", "Escape", "Delete", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight", "Home", "End", "PageDown", "PageUp"}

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

    def pages(self):
        ctx = self.worker.browser
        return [p for p in ctx.pages if not p.is_closed() and allowed(p.url)] if ctx else []

    def active(self):
        pages = self.pages()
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
            def route(r):
                req = r.request
                if req.is_navigation_request() and req.frame.parent_frame is None:
                    if urlsplit(req.url).scheme != 'https' or not allowed(req.url) or forbidden_path(req.url):
                        return r.abort()
                return r.continue_()
            self.worker.browser.route("**/*", route)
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

    def control(self, data):
        op = data.get("action")
        if op == "open":
            return self.open()
        p = self.active()
        if p is None:
            raise ValueError("Abra o portal primeiro.")
        before = set(self.pages())
        if op == "click":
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
        p.wait_for_timeout(350) if not p.is_closed() else None
        new = [x for x in self.pages() if x not in before]
        if new:
            self.page = new[-1]
        self.refresh()
        return snapshot()

    def collect(self, target):
        course, subject, title = (target.get(k, "") for k in ("course", "subject", "lesson_title"))
        if not all(isinstance(x, str) and 1 <= len(x) <= 180 for x in (course, subject, title)):
            return {"status": "waiting", "message": "Selecione uma aula válida no catálogo."}
        if self.active() is None:
            return {"status": "waiting", "message": "Abra o portal no NEXO, faça login e acesse a grade do curso."}
        entries = []
        # Read only visible links on the actual course list. A collapsed discipline must be opened by the user.
        for p in self.pages():
            if portal_stage(p.url) != "subjects" or not course_matches(p.url, course):
                continue
            try:
                values = p.locator("a[href]").evaluate_all("""els => els.filter(a => a.getClientRects().length)
                    .map(a => ({title:(a.innerText||a.title||'').trim(),url:a.href}))""")
                entries.extend(values[:500])
            except Exception:
                pass
        url = choose_lesson(entries, course, title)
        if not url:
            return {"status": "waiting", "message": "No portal, abra a grade do curso e expanda a disciplina "+subject+". A aula exata precisa aparecer na lista."}
        self.worker._target_page = None
        self.worker.page = next((p for p in self.pages() if portal_stage(p.url)=="subjects" and course_matches(p.url,course)), self.active())
        # Use a new tab for the verified launcher so the grade stays open.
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
                    return {"status":result["status"],"payload":payload,"count":result["count"],"pending":result["pending"]}
                finally:
                    self.worker.output = old_output
        except Exception:
            return {"status": "failed", "message": "A leitura foi interrompida. Confira o portal e tente novamente."}
        finally:
            self.worker._target_page = None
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
