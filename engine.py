"""NEXO Acadêmico 4.3: coleta local assistida e fila de aulas, sem submissão de avaliações."""
from __future__ import annotations
import html
import json
import re
import time
import hashlib
import urllib.request
import urllib.error
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, urljoin, urlsplit, urlunsplit
from playwright.sync_api import sync_playwright

HOME = 'https://app.estudesemfronteiras.com/log_in/index.php'
SAGAH_HOST = 'metropolitanasp.grupoa.education'
SAGAH_PATH = re.compile(r'^/sagah/object/default/[0-9]+/?
SECTION_NAMES = ['Apresentação', 'Desafio', 'Infográfico', 'Conteúdo do Livro', 'Dica do Professor', 'Exercícios', 'Na prática', 'Saiba mais']
FORBIDDEN = re.compile(r'(enviar|submeter|confirmar|finalizar|concluir|salvar|responder|corrigir|entregar|realizar prova|iniciar prova|fazer prova|pagar|comprar|excluir|deletar|logout|sair|matricular)', re.I)
SAFE_EXPAND = re.compile(r'^(?:ver (?:mais|conteúdo|conteudo|imagem|detalhes)|ler mais|mostrar mais|expandir|ampliar|abrir (?:imagem|conteúdo|conteudo|infográfico|infografico)|visualizar|próximo slide|proximo slide)$', re.I)
RE_SECTION = re.compile('|'.join(re.escape(s) for s in SECTION_NAMES), re.I)


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()).strip('-')[:70] or 'pagina'

def allowed(url):
    try:
        host = (urlparse(url).hostname or '').lower()
        if host == 'estudesemfronteiras.com' or host.endswith('.estudesemfronteiras.com'):
            return True
        parts=urlsplit(url)
        return (host == SAGAH_HOST and parts.scheme == 'https' and
                bool(SAGAH_PATH.fullmatch(parts.path)) and not parts.username and not parts.password)
    except Exception:
        return False


# O catálogo é construído apenas com links navegáveis já expostos pela plataforma.
# Não acessa páginas em lote nem envia formulários.
def clean_url(raw, base=HOME):
    if not isinstance(raw,str) or not raw or raw.lower().startswith(('javascript:', 'data:', 'mailto:', '#')):
        return None
    url = urljoin(base, raw)
    parts = urlsplit(url)
    if parts.scheme != 'https' or not allowed(url) or parts.username or parts.password:
        return None
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ''))

LOGIN_PAGES = {'index.php','login.php','auth.php'}
SAFE_PORTAL_PROMPTS = {'Agora não','Fechar','Não, obrigado','Não obrigado','Dispensar'}

def portal_stage(url, section_count=0):
    """Classifica páginas sem interpretar todo /log_in/ como tela de login."""
    path=urlsplit(url).path.casefold()
    filename=path.rsplit('/',1)[-1]
    if not allowed(url):
        return 'outside'
    if '/log_in/' in path and filename in LOGIN_PAGES:
        return 'login'
    if filename=='indicacao.php':
        return 'promotion'
    if filename=='my_courses.php':
        return 'courses'
    if filename=='oferece_certificado_parcial.php':
        return 'interstitial'
    if filename=='start_lessons_pos.php':
        return 'subjects'
    if filename=='assistirAulaSagah.php'.casefold():
        return 'launch_lesson'
    if urlsplit(url).hostname == SAGAH_HOST and SAGAH_PATH.fullmatch(path):
        return 'lesson'
    if section_count >= 2 and 'estudesemfronteiras.com' in (urlsplit(url).hostname or ''):
        return 'lesson'
    return 'unknown'

def forbidden_path(url):
    """Conservative blocklist for evaluation and state-changing destinations.
    This is NOT a guarantee that an arbitrary LMS page is read-only.
    """
    path=urlsplit(url).path.lower()
    return bool(re.search(r'/(?:provas?|exames?|quiz(?:zes)?|avaliac(?:ao|oes)|checkout|pagamento|logout|delete|submit)(?:/|$)',path))


def prepare_queue(entries, limit=30):
    """Validate a user's explicit selection; never infer consent to collect whole site."""
    results=[];seen=set()
    for item in entries[:limit]:
        title=re.sub(r'\s+',' ',str(item.get('title',''))).strip()
        url=clean_url(str(item.get('url','')))
        if not url or forbidden_path(url) or FORBIDDEN.search(title) or not title or url in seen:continue
        seen.add(url)
        results.append({'title':title[:130],'url':url})
    return results

def catalog_entries(raw_entries, base):
    entries=[];seen=set()
    for item in raw_entries:
        title=re.sub(r'\s+', ' ', str(item.get('text') or item.get('title') or '')).strip()
        url=clean_url(str(item.get('href') or ''), base)
        if not title or not url or len(title)<3 or FORBIDDEN.search(title) or forbidden_path(url):continue
        if re.search(r'(?i)(boleto|contrato|pagamento|perfil|conta|suporte|privacidade)',title):continue
        key=(url,title.casefold())
        if key in seen:continue
        seen.add(key);entries.append({'title':title[:130],'url':url})
    return entries[:250]

def queue_key(url, course, subject):
    """A URL e o contexto acadêmico definem uma coleta, sem depender do título exibido."""
    canonical=clean_url(url)
    if not canonical or forbidden_path(canonical):
        raise ValueError('Aula não permitida')
    raw=json.dumps([canonical,course.strip(),subject.strip()],ensure_ascii=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def load_checkpoints(path):
    """Recupera checkpoints locais; dados antigos/corrompidos não causam falso sucesso."""
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data,dict) and data.get('schema')==1 and isinstance(data.get('items'),dict):
            return data['items']
    except (OSError,ValueError,TypeError):
        pass
    return {}


def save_checkpoints(path,items):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps({'schema':1,'items':items},ensure_ascii=False,indent=2),encoding='utf-8')
    temporary.replace(path)


def extract(frame):
    return frame.evaluate('''() => {
      const root = document.querySelector('main,[role="main"],article,.content,#content,.container-fluid') || document.body;
      if (!root) return {text:'',images:[],links:[]};
      const clone = root.cloneNode(true);
      clone.querySelectorAll('script,style,noscript,svg').forEach(n=>n.remove());
      const text = (root.innerText || clone.textContent || '').replace(/\\n{3,}/g,'\\n\\n').trim();
      const images = [...root.querySelectorAll('img')].slice(0,100).map(i=>({alt:i.alt||'',src:i.currentSrc||i.src||''}));
      const links = [...root.querySelectorAll('a[href]')].slice(0,150).map(a=>({text:(a.innerText||'').trim().slice(0,120),href:a.href}));
      return {text,images,links};
    }''')

def summary(records):
    lines=['# Resumo preliminar — revisar com os materiais originais', '', '> Extrativo, sem IA externa. Capturas ajudam a conferir diagramas e imagens.', '']
    for r in records:
        parts=[p.strip() for p in re.split(r'(?<=[.!?])\s+|\n+',r['texto']) if len(p.strip())>45]
        unique=[]; seen=set()
        for p in parts:
            key=p[:120]
            if key not in seen:
                seen.add(key);unique.append(p[:340])
            if len(unique)==7:break
        lines += [f"## {r['secao']}", f"Origem: {r['url']}", ''] + [f'- {x}' for x in unique] + ['']
    return '\n'.join(lines)

class Worker:
    def __init__(self, commands, events, output:Path):
        self.commands=commands;self.events=events;self.output=output
        self.browser=None;self.page=None;self.stopped=False;self.pw=None

    def emit(self,kind,message,**extra):
        self.events.put({'kind':kind,'message':message,**extra})

    def candidate_pages(self):
        if not self.browser:return []
        return [p for p in self.browser.pages if not p.is_closed() and allowed(p.url)]

    def section_matches(self,frame):
        """Conta itens com texto de menu, em qualquer frame, sem usar o texto de toda a página."""
        n=0
        for name in SECTION_NAMES:
            try:
                if frame.get_by_text(name,exact=True).count():n+=1
            except Exception:pass
        return n

    def page_score(self,page):
        score=0
        if portal_stage(page.url)=='lesson' and urlsplit(page.url).hostname==SAGAH_HOST:
            score+=20
        try:
            for f in page.frames:
                score=max(score,self.section_matches(f))
            body=page.locator('body').inner_text(timeout=1200)[:5000].lower()
            if 'iniciar aulas' in body:score-=2
            if 'log in' in page.url.lower():score-=3
        except Exception:pass
        if self.page is page:score+=0.25
        return score

    def pick_page(self):
        candidates=self.candidate_pages()
        if not candidates:return None
        scored=sorted(candidates,key=self.page_score,reverse=True)
        if self.page in candidates and self.page_score(scored[0])<=0 and self.page_score(self.page)<=0:
            return self.page
        self.page=scored[0]
        return self.page

    def open(self):
        if self.browser:
            self.sync();return
        self.output.mkdir(parents=True,exist_ok=True)
        self.browser=self.pw.chromium.launch_persistent_context(str(self.output/'perfil_chromium'),headless=False,viewport={'width':1440,'height':900},accept_downloads=False)
        pages=[p for p in self.browser.pages if not p.is_closed()]
        self.page=pages[0] if pages else self.browser.new_page()
        if not allowed(self.page.url):self.page.goto(HOME,wait_until='domcontentloaded',timeout=45000)
        self.emit('status','Navegador aberto. Faça login e abra uma aula antes de coletar.')

    def dismiss_optional_popups(self, page):
        """Fecha somente modais opcionais conhecidos; nunca envia formulários."""
        closed=0
        for _ in range(4):
            found=False
            try:
                # Os pop-ups observados usam modais Bootstrap.
                dialogs=page.locator('.modal.show, .modal.in, [role="dialog"][aria-modal="true"]')
                for idx in range(min(dialogs.count(),8)):
                    modal=dialogs.nth(idx)
                    if not modal.is_visible():continue
                    title=(modal.locator('.modal-title').first.inner_text(timeout=500) if modal.locator('.modal-title').count() else '').strip()
                    body=modal.inner_text(timeout=700)[:700].casefold()
                    optional=(any(v in title.casefold() for v in ('opinião','novidade','parabéns','acesso premiado','bolsa')) or
                              any(v in body for v in ('avalie','avaliação da faculdade','certificado extra','desconto especial','pós-graduação em nutrição','seja bem-vindo')))
                    if not optional:continue
                    for label in ('Agora não','Fechar'):
                        btn=modal.get_by_role('button',name=label,exact=True)
                        if btn.count() and btn.first.is_visible():
                            btn.first.click(timeout=1800);closed+=1;found=True;break
                    if found:break
                    # X apenas no cabeçalho de modal promocional identificado.
                    close=modal.locator('.modal-header button.close, .modal-header [data-dismiss="modal"], .modal-header .btn-close')
                    if close.count() and close.first.is_visible():
                        close.first.click(timeout=1800);closed+=1;found=True;break
            except Exception as exc:
                self.emit('log',f'Pop-up: {type(exc).__name__}; intervenção manual possível.')
            if not found:break
            page.wait_for_timeout(250)
        if closed:self.emit('status',f'{closed} aviso(s) promocional(is) dispensado(s), sem envio de formulário.')
        return closed

    def portal_status(self, page):
        matches=max((self.section_matches(f) for f in page.frames), default=0)
        stage=portal_stage(page.url,matches)
        if stage=='login':
            return stage,'Faça login no portal e confirme manualmente o código recebido pelo WhatsApp.'
        if stage=='promotion':
            return stage,'Página de indicação: use «Ir para meus cursos» manualmente.'
        if stage=='courses':
            return stage,'Meus cursos: clique em «Iniciar aulas» no curso escolhido.'
        if stage=='interstitial':
            return stage,'Aviso de certificado: selecione «Ir para minhas aulas» para continuar.'
        if stage=='subjects':
            return stage,'Lista de disciplinas: selecione «Aulas» (verde), nunca «Avaliação».'
        if stage=='launch_lesson':
            return stage,'Página intermediária da aula: clique em «Clique aqui para abrir o conteúdo» para abrir o material SAGAH.''
        if stage=='lesson':
            return stage,f'Aula detectada: {matches}/8 seções identificadas.'
        return stage,'Aula ainda não reconhecida; abra uma seção no navegador antes de coletar.'

    def discover(self):
        """Descobre links em TODAS as abas autorizadas abertas, sem avançar nem enviar formulários."""
        pages=self.candidate_pages()
        if not pages:
            self.emit('error','Nenhuma aba da plataforma está aberta.');return
        for page in pages:
            self.dismiss_optional_popups(page)
        if not any(self.portal_status(p)[0] in ('lesson','subjects','unknown') for p in pages):
            self.emit('error','Abra uma disciplina e selecione Aulas antes de catalogar.');return
        raw=[];scanned=[];errors=[]
        for page in pages:
            scanned.append({'page_path':urlsplit(page.url).path,'frames':len(page.frames)})
            for frame in list(page.frames):
                try:
                    found=frame.evaluate('''() => [...document.querySelectorAll('a[href]')]
                        .filter(x => x.getClientRects().length && (x.innerText || x.title || x.getAttribute('aria-label')))
                        .map(x=>({text:(x.innerText||x.title||x.getAttribute('aria-label')||'').trim(),href:x.href}))''')
                    raw.extend(found)
                except Exception as exc:
                    errors.append(type(exc).__name__)
        # Links de aulas são deduplicados por URL, inclusive entre abas diferentes.
        entries=catalog_entries(raw,HOME)
        unique=[];seen=set()
        for item in entries:
            if item['url'] not in seen:
                seen.add(item['url']);unique.append(item)
        self.output.mkdir(parents=True,exist_ok=True)
        target=self.output/'catalogo_aulas.json'
        payload={'updated_at':datetime.now().isoformat(timespec='seconds'),'pages_scanned':scanned,
                 'frame_errors':errors[:20],'entries':unique}
        target.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
        self.emit('catalog',f'{len(unique)} links encontrados em {len(pages)} abas abertas. Alguns podem não ser aulas; confira os títulos.',entries=unique)

    def navigate(self,url):
        safe=clean_url(url)
        if not safe or safe!=url or forbidden_path(url):
            self.emit('error','Endereço inválido ou não permitido para coleta.');return False
        p=self.pick_page()
        if p is None:self.emit('error','Abra o navegador e autentique-se antes de selecionar uma aula.');return False
        try:
            p.goto(safe,wait_until='domcontentloaded',timeout=35000)
            self.page=p
            if not allowed(p.url) or forbidden_path(p.url):
                self.emit('error','A navegação redirecionou para uma página não autorizada.');return False
            self.dismiss_optional_popups(p)
            stage,note=self.portal_status(p)
            self.emit('status',f'Página selecionada: {note}')
            return True
        except Exception as exc:
            self.emit('error',f'Não foi possível abrir o endereço: {type(exc).__name__}')
            return False

    def sync(self):
        p=self.pick_page()
        if p:
            self.dismiss_optional_popups(p)
            stage,note=self.portal_status(p)
            self.emit('status',f'{note} | {len(p.frames)} frame(s)',url=p.url,stage=stage)
        else:self.emit('error','Nenhuma aba da plataforma encontrada. Abra uma aula no navegador.')
        return p

    def save_diagnostics(self,folder):
        """Metadata only: never exports page body, forms, secrets or full query strings."""
        report=[]
        for p in self.candidate_pages():
            item={'page_path':urlsplit(p.url).path,'frames':[]}
            for f in p.frames:
                try:
                    texts=f.evaluate("""() => [...document.querySelectorAll('a,button,[role=tab],[role=button]')].filter(e=>e.getClientRects().length).map(e=>(e.innerText||e.getAttribute('aria-label')||'').trim()).filter(Boolean).slice(0,80)""")
                    sections=[x for x in SECTION_NAMES if any(t.casefold()==x.casefold() for t in texts)]
                except Exception: sections=[]
                item['frames'].append({'origin':urlsplit(f.url).hostname,'path':urlsplit(f.url).path,'sections':sections})
            report.append(item)
        (folder/'diagnostico.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        self.emit('log',f'Diagnóstico: {len(report)} aba(s), sem dados pessoais ou textos de aula.')
        return report

    def find_section(self,page,label):
        """Busca o item por texto visível nos frames da aba, preferindo menu lateral."""
        variants=[label, label.lower(), label.upper()]
        for frame in page.frames:
            for name in variants:
                try:
                    matched=frame.get_by_text(name,exact=True)
                    for i in range(min(matched.count(),15)):
                        el=matched.nth(i)
                        if not el.is_visible():continue
                        # Também aceita li/div clicáveis, comuns em menus LMS.
                        outer=el.locator('xpath=ancestor-or-self::*[self::a or self::button or @role="tab" or @role="menuitem" or @role="button" or @onclick][1]')
                        target=outer.first if outer.count() else el
                        return frame,target
                except Exception:pass
        return None,None

    def click_section(self,page,label):
        frame,target=self.find_section(page,label)
        if target is None:return False
        try:
            target.click(timeout=3500)
            page.wait_for_timeout(850)
            return True
        except Exception as ex:
            self.emit('log',f'{label}: encontrado, mas clique falhou: {str(ex)[:130]}')
            return False

    def expand_safe(self,page):
        count=0
        for frame in list(page.frames):
            try:items=frame.locator('button,a,[role="button"]').all()[:120]
            except Exception:continue
            for x in items:
                if count>=12:return count
                try:
                    if not x.is_visible():continue
                    title=(x.inner_text(timeout=400) or x.get_attribute('aria-label') or '').strip()
                    if not SAFE_EXPAND.fullmatch(title) or FORBIDDEN.search(title):continue
                    href=x.get_attribute('href') or ''
                    if href and not href.startswith(('#','javascript:','/')) and not allowed(href):continue
                    x.click(timeout=1200);page.wait_for_timeout(220);count+=1
                except Exception:continue
        return count

    def extract_sagah_section(self,page):
        """Lê somente o artigo da seção no leitor SAGAH; exclui menu e ações."""
        try:
            return page.evaluate("""() => {
              const candidates=['main article','[role="main"] article',
                'main .content','main .lesson-content','main',
                '[role="main"]','.container-content','article'];
              let nodes=candidates.map(s=>document.querySelector(s)).filter(Boolean);
              nodes=nodes.filter(n=>!n.closest('aside,nav,header'));
              let root=nodes.find(n=>(n.innerText||'').trim().length>100) ||
                [...document.querySelectorAll('section,div')].filter(n=>
                  !n.closest('aside,nav,header') && (n.innerText||'').trim().length>100)
                  .sort((a,b)=>(a.innerText||'').length-(b.innerText||'').length)[0];
              if(!root) return {text:'',images:[],links:[]};
              const clone=root.cloneNode(true);
              clone.querySelectorAll('nav,aside,header,footer,button,script,style,noscript,[role="navigation"]').forEach(n=>n.remove());
              let text=(clone.innerText||clone.textContent||'').replace(/\\n{3,}/g,'\\n\\n').trim();
              const images=[...root.querySelectorAll('img')].slice(0,80).map(i=>({alt:i.alt||'',src:i.currentSrc||i.src||''}));
              const links=[...root.querySelectorAll('a[href]')].slice(0,120)
                .filter(a=>!a.closest('nav,aside,header')).map(a=>({text:(a.innerText||'').trim().slice(0,120),href:a.href}));
              return {text,images,links};
            }""")
        except Exception:
            return {'text':'','images':[],'links':[]}

    def extract_frames(self,page):
        """Escolhe frames com texto útil; inclui iframe com material externo somente para leitura."""
        if urlsplit(page.url).hostname==SAGAH_HOST:
            data=self.extract_sagah_section(page)
            if len(data['text'])>30:
                return data,[page.url]
        found=[]
        for f in list(page.frames):
            try:
                data=extract(f)
                if len(data['text'])>30:
                    found.append((f,data))
            except Exception:continue
        if not found:return {'text':'','images':[],'links':[]},[]
        # Mantém os frames com maior conteúdo, sem repetir textos inteiros aninhados.
        found.sort(key=lambda x:len(x[1]['text']),reverse=True)
        parts=[];imgs=[];links=[];used=set()
        for frame,data in found:
            txt=data['text']
            sig=txt[:200]
            if sig in used:continue
            if any(txt in existing for existing in parts):continue
            used.add(sig);parts.append(txt)
            imgs.extend(data['images']);links.extend(data['links'])
            if len(parts)>=5:break
        return {'text':'\n\n--- CONTEÚDO INCORPORADO ---\n\n'.join(parts)[:160000], 'images':imgs[:130], 'links':links[:150]}, [f.url for f,_ in found]

    @staticmethod
    def content_fingerprint(record):
        # Fingerprint only the extracted text, not private URLs or screenshots.
        normalized=re.sub(r'\s+',' ',record.get('texto','')).strip().casefold()
        return hashlib.sha256(normalized.encode('utf-8')).hexdigest()

    @staticmethod
    def useful_content(record):
        text=record.get('texto','')
        return len(text.strip())>=90

    def capture(self,page,folder,label,n):
        if not allowed(page.url):raise RuntimeError('Endereço fora da plataforma autorizada.')
        page.wait_for_timeout(400)
        contents,frame_urls=self.extract_frames(page)
        name=f'{n:02d}_{slug(label)}'
        shot=folder/'capturas'/f'{name}.png'
        try:page.screenshot(path=str(shot),full_page=True,timeout=12000)
        except Exception as e:
            self.emit('log',f'Captura de imagem indisponível ({label}): {str(e)[:100]}');shot=None
        rec={'secao':label,'titulo':page.title(),'url':page.url,'frames':frame_urls,'texto':contents['text'],
             'imagens':contents['images'],'links':contents['links'],'captura':f'capturas/{name}.png' if shot else ''}
        (folder/'paginas'/f'{name}.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2),encoding='utf-8')
        self.emit('log',f'{label}: {len(rec["texto"])} caracteres, {len(frame_urls)} frames lidos.')
        return rec

    def run_task(self,mode,course,subject,expand):
        p=self.sync()
        if p is None:return
        stage,note=self.portal_status(p)
        if stage != 'lesson' and not (mode=='Tela atual' and stage=='unknown'):
            self.emit('error',note)
            return {'status':'navigation_required','count':0,'pending':8}
        folder=self.output/'coletas'/slug(course)/slug(subject)/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        (folder/'capturas').mkdir(parents=True,exist_ok=True)
        (folder/'paginas').mkdir(parents=True,exist_ok=True)
        report=self.save_diagnostics(folder)
        records=[];pending=[];fingerprints=set();baseline=self.content_fingerprint({'texto':self.extract_frames(p)[0]['text']})
        try:
            if mode=='Tela atual':
                if expand:self.expand_safe(p)
                rec=self.capture(p,folder,'Tela atual',1)
                if self.useful_content(rec):records.append(rec)
                else:pending.append('Página atual sem texto suficiente para resumo; confira a captura.')
            else:
                score=max((self.section_matches(f) for f in p.frames),default=0)
                if score<2:
                    pending.append('Nenhuma estrutura de aula reconhecida. Confira a aba selecionada no diagnostico.json e abra uma aula.')
                    self.emit('log','Aba sem menu reconhecível. Salvando diagnóstico; evitando cliques aleatórios.')
                else:
                    for idx,name in enumerate(SECTION_NAMES,1):
                        if self.stopped:
                            pending.append('Coleta interrompida pelo usuário.');break
                        p=self.pick_page() or p
                        if not self.click_section(p,name):
                            pending.append(f'{name}: seção não localizada ou não clicável')
                            self.emit('log',f'Pendente: {name}')
                        else:
                            p=self.pick_page() or p
                            if expand:self.expand_safe(p)
                            rec=self.capture(p,folder,name,idx)
                            fingerprint=self.content_fingerprint(rec)
                            if not self.useful_content(rec):
                                pending.append(f'{name}: nenhum texto relevante identificado; confira imagem.')
                            elif fingerprint == baseline and idx != 1:
                                pending.append(f'{name}: a página não mudou após o clique (conteúdo idêntico ao inicial).')
                            elif fingerprint in fingerprints:
                                pending.append(f'{name}: conteúdo duplicado de outra seção; confira se a navegação funcionou.')
                            else:
                                fingerprints.add(fingerprint);records.append(rec)
                        self.emit('progress',f'{idx}/8 seções examinadas',value=idx/8)
        except Exception as e:
            pending.append(f'Erro inesperado durante coleta: {type(e).__name__}: {e}')
            self.emit('log',pending[-1])
        (folder/'resumo_preliminar.md').write_text(summary(records),encoding='utf-8')
        (folder/'pendencias.txt').write_text('\n'.join(pending) or 'Nenhuma pendência detectada automaticamente.',encoding='utf-8')
        markup=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Coleta de estudo</title>',
          '<style>body{background:#0b1426;color:#edf2ff;font:15px/1.6 system-ui;max-width:1040px;margin:50px auto;padding:0 22px}section{background:#17233a;border:1px solid #30425e;border-radius:15px;margin:20px 0;padding:22px}a{color:#76d9cc}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 system-ui}</style>',
          '<h1>Material coletado</h1><p>Capturas e diagramas podem precisar de revisão.</p>']
        for r in records:
            link=f'<p><a href="{html.escape(r["captura"])}">Abrir captura</a></p>' if r['captura'] else ''
            markup.append(f'<section><h2>{html.escape(r["secao"])}</h2>{link}<pre>{html.escape(r["texto"])}</pre></section>')
        markup.append('</html>')
        (folder/'indice.html').write_text('\n'.join(markup),encoding='utf-8')
        (folder/'manifesto.json').write_text(json.dumps({'curso':course,'disciplina':subject,'modo':mode,'capturadas':len(records),'pendencias':pending,'iniciado_em':datetime.now().isoformat(timespec='seconds')},ensure_ascii=False,indent=2),encoding='utf-8')
        with (self.output/'historico.jsonl').open('a',encoding='utf-8') as history:
            history.write(json.dumps({'at':datetime.now().isoformat(timespec='seconds'),'curso':course,'disciplina':subject,'capturadas':len(records),'pendencias':len(pending),'pasta':str(folder.relative_to(self.output))},ensure_ascii=False)+'\n')
        # Sucesso parcial ou falha são tratados como tal, nunca barra de progresso cheia para zero coleta.
        result=f'Coleta: {len(records)}/'+('1' if mode=='Tela atual' else '8')+f' seções; {len(pending)} pendências.'
        status='done' if records and not pending else 'partial' if records else 'failed'
        self.emit(status,result,folder=str(folder),count=len(records),pending=len(pending))
        return {'status':status,'folder':str(folder),'count':len(records),'pending':len(pending)}

    def run_batch(self, raw_entries, course, subject, expand, resume=True):
        """Processa uma seleção explícita e persiste checkpoints após CADA aula.

        Apenas sucesso completo (8/8 sem pendências) pode ser pulado na retomada.
        """
        items=prepare_queue(raw_entries)
        if not items:
            self.emit('error','Fila vazia ou com links não permitidos.');return
        checkpoint_file=self.output/'fila_checkpoints.json'
        checkpoints=load_checkpoints(checkpoint_file)
        report=self.output/'fila_ultimo_relatorio.json'
        results=[]

        def persist():
            self.output.mkdir(parents=True,exist_ok=True)
            temporary=report.with_suffix('.tmp')
            temporary.write_text(json.dumps({'at':datetime.now().isoformat(timespec='seconds'),
                'total':len(items),'processed':len(results),
                'interrupted':bool(self.stopped),'results':results},
                ensure_ascii=False,indent=2),encoding='utf-8')
            temporary.replace(report)

        persist()
        for index,item in enumerate(items,1):
            if self.stopped:
                self.emit('log','Fila interrompida por solicitação do usuário.')
                break
            key=queue_key(item['url'],course,subject)
            self.emit('batch_progress',f'Aula {index}/{len(items)}: {item["title"]}',index=index,total=len(items))
            if resume and checkpoints.get(key,{}).get('status')=='done':
                results.append({'title':item['title'],'status':'skipped_completed'})
                self.emit('log',f'Já concluída (checkpoint): {item["title"]}')
                persist()
                continue
            outcome={'title':item['title'],'status':'navigation_failed'}
            if self.navigate(item['url']):
                p=self.pick_page()
                if not p or not allowed(p.url):
                    outcome['status']='invalid_page'
                elif portal_stage(p.url)=='login':
                    outcome['status']='login_required'
                    self.emit('error','Sessão expirou ou voltou ao login. Fila interrompida.')
                else:
                    try:
                        result=self.run_task('Aula completa',course,subject+' - '+item['title'],expand)
                        if not result: result={'status':'failed','count':0,'pending':8}
                        outcome={'title':item['title'],'status':result['status'],
                                 'captured':result['count'],'pending':result['pending']}
                    except Exception as exc:
                        outcome={'title':item['title'],'status':'error','error_type':type(exc).__name__}
                        self.emit('error',f'Falha ao coletar {item["title"]}: {type(exc).__name__}')
            results.append(outcome)
            # Só a coleta integral é considerada concluída no checkpoint.
            checkpoints[key]={'status':outcome['status'],'at':datetime.now().isoformat(timespec='seconds'),
                              'captured':outcome.get('captured',0)}
            save_checkpoints(checkpoint_file,checkpoints)
            persist()
            if outcome['status']=='login_required':break
        persist()
        completed=sum(x['status'] in ('done','skipped_completed') for x in results)
        self.emit('batch_done',f'Fila: {len(results)}/{len(items)} aulas examinadas; {completed} concluídas. Confira o relatório.',
                  processed=len(results),total=len(items),completed=completed,report=str(report))

    def ai_summary(self,folder_name,model):
        """Explicitly requested local Ollama only; never auto-upload content."""
        folder=Path(folder_name).resolve()
        root=(self.output/'coletas').resolve()
        if root not in folder.parents or not folder.is_dir():
            self.emit('error','Coleta selecionada inválida.');return
        pages=sorted((folder/'paginas').glob('*.json'))
        if not pages:
            self.emit('error','Não há conteúdos coletados para resumir.');return
        corpus=[]
        for file in pages:
            data=json.loads(file.read_text(encoding='utf-8'))
            corpus.append(f"### {data.get('secao','')}\n{data.get('texto','')[:8500]}")
        prompt='Resuma em português brasileiro apenas as informações do material a seguir. Organize por seção, conceitos fundamentais, exemplos e pontos que merecem revisão. Não invente fatos. Se houver lacunas, informe-as. Não responda provas ou tarefas avaliativas em nome do aluno.\n\n'+ '\n\n'.join(corpus)[:30000]
        payload=json.dumps({'model':model,'prompt':prompt,'stream':False,'options':{'temperature':0.2}},ensure_ascii=False).encode()
        try:
            request=urllib.request.Request('http://127.0.0.1:11434/api/generate',payload,{'Content-Type':'application/json'},method='POST')
            with urllib.request.urlopen(request,timeout=180) as response:
                result=json.load(response).get('response','').strip()
            if not result:raise ValueError('Resposta da IA veio vazia')
            target=folder/'resumo_ia.md'
            target.write_text('# Resumo de estudos — IA local\n\n'+result+'\n',encoding='utf-8')
            self.emit('ai_done','Resumo com IA local gerado.',folder=str(folder),file=str(target))
        except (urllib.error.URLError,TimeoutError,ValueError,KeyError) as exc:
            self.emit('error',f'IA local indisponível: {exc}. Instale o Ollama, baixe um modelo e tente novamente.')

    def loop(self):
        try:
            with sync_playwright() as self.pw:
                while True:
                    cmd=self.commands.get()
                    if cmd['action']=='exit':break
                    try:
                        if cmd['action']=='open':self.open()
                        elif cmd['action']=='sync':self.sync()
                        elif cmd['action']=='discover':self.discover()
                        elif cmd['action']=='navigate':self.navigate(cmd['url'])
                        elif cmd['action']=='collect':
                            self.stopped=False
                            self.run_task(cmd['mode'],cmd['course'],cmd['subject'],cmd['expand'])
                        elif cmd['action']=='stop':self.stopped=True
                        elif cmd['action']=='batch':
                            self.stopped=False
                            self.run_batch(cmd['entries'],cmd['course'],cmd['subject'],cmd['expand'],cmd.get('resume',True))
                        elif cmd['action']=='ai_summary':self.ai_summary(cmd['folder'],cmd.get('model','qwen2.5:3b'))
                    except Exception as e:self.emit('error',f'{type(e).__name__}: {e}')
                if self.browser:self.browser.close()
        except Exception as e:self.emit('error',f'Falha no navegador: {e}'))
SECTION_NAMES = ['Apresentação', 'Desafio', 'Infográfico', 'Conteúdo do Livro', 'Dica do Professor', 'Exercícios', 'Na prática', 'Saiba mais']
FORBIDDEN = re.compile(r'(enviar|submeter|confirmar|finalizar|concluir|salvar|responder|corrigir|entregar|realizar prova|iniciar prova|fazer prova|pagar|comprar|excluir|deletar|logout|sair|matricular)', re.I)
SAFE_EXPAND = re.compile(r'^(?:ver (?:mais|conteúdo|conteudo|imagem|detalhes)|ler mais|mostrar mais|expandir|ampliar|abrir (?:imagem|conteúdo|conteudo|infográfico|infografico)|visualizar|próximo slide|proximo slide)$', re.I)
RE_SECTION = re.compile('|'.join(re.escape(s) for s in SECTION_NAMES), re.I)


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()).strip('-')[:70] or 'pagina'

def allowed(url):
    try:
        host = (urlparse(url).hostname or '').lower()
        return host == 'estudesemfronteiras.com' or host.endswith('.estudesemfronteiras.com')
    except Exception:
        return False


# O catálogo é construído apenas com links navegáveis já expostos pela plataforma.
# Não acessa páginas em lote nem envia formulários.
def clean_url(raw, base=HOME):
    if not isinstance(raw,str) or not raw or raw.lower().startswith(('javascript:', 'data:', 'mailto:', '#')):
        return None
    url = urljoin(base, raw)
    parts = urlsplit(url)
    if parts.scheme != 'https' or not allowed(url) or parts.username or parts.password:
        return None
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ''))

LOGIN_PAGES = {'index.php','login.php','auth.php'}
SAFE_PORTAL_PROMPTS = {'Agora não','Fechar','Não, obrigado','Não obrigado','Dispensar'}

def portal_stage(url, section_count=0):
    """Classifica páginas sem interpretar todo /log_in/ como tela de login."""
    path=urlsplit(url).path.casefold()
    filename=path.rsplit('/',1)[-1]
    if not allowed(url):
        return 'outside'
    if '/log_in/' in path and filename in LOGIN_PAGES:
        return 'login'
    if filename=='indicacao.php':
        return 'promotion'
    if filename=='my_courses.php':
        return 'courses'
    if filename=='oferece_certificado_parcial.php':
        return 'interstitial'
    if filename=='start_lessons_pos.php':
        return 'subjects'
    if section_count >= 2:
        return 'lesson'
    return 'unknown'

def forbidden_path(url):
    """Conservative blocklist for evaluation and state-changing destinations.
    This is NOT a guarantee that an arbitrary LMS page is read-only.
    """
    path=urlsplit(url).path.lower()
    return bool(re.search(r'/(?:provas?|exames?|quiz(?:zes)?|avaliac(?:ao|oes)|checkout|pagamento|logout|delete|submit)(?:/|$)',path))


def prepare_queue(entries, limit=30):
    """Validate a user's explicit selection; never infer consent to collect whole site."""
    results=[];seen=set()
    for item in entries[:limit]:
        title=re.sub(r'\s+',' ',str(item.get('title',''))).strip()
        url=clean_url(str(item.get('url','')))
        if not url or forbidden_path(url) or FORBIDDEN.search(title) or not title or url in seen:continue
        seen.add(url)
        results.append({'title':title[:130],'url':url})
    return results

def catalog_entries(raw_entries, base):
    entries=[];seen=set()
    for item in raw_entries:
        title=re.sub(r'\s+', ' ', str(item.get('text') or item.get('title') or '')).strip()
        url=clean_url(str(item.get('href') or ''), base)
        if not title or not url or len(title)<3 or FORBIDDEN.search(title) or forbidden_path(url):continue
        if re.search(r'(?i)(boleto|contrato|pagamento|perfil|conta|suporte|privacidade)',title):continue
        key=(url,title.casefold())
        if key in seen:continue
        seen.add(key);entries.append({'title':title[:130],'url':url})
    return entries[:250]

def queue_key(url, course, subject):
    """A URL e o contexto acadêmico definem uma coleta, sem depender do título exibido."""
    canonical=clean_url(url)
    if not canonical or forbidden_path(canonical):
        raise ValueError('Aula não permitida')
    raw=json.dumps([canonical,course.strip(),subject.strip()],ensure_ascii=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def load_checkpoints(path):
    """Recupera checkpoints locais; dados antigos/corrompidos não causam falso sucesso."""
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data,dict) and data.get('schema')==1 and isinstance(data.get('items'),dict):
            return data['items']
    except (OSError,ValueError,TypeError):
        pass
    return {}


def save_checkpoints(path,items):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps({'schema':1,'items':items},ensure_ascii=False,indent=2),encoding='utf-8')
    temporary.replace(path)


def extract(frame):
    return frame.evaluate('''() => {
      const root = document.querySelector('main,[role="main"],article,.content,#content,.container-fluid') || document.body;
      if (!root) return {text:'',images:[],links:[]};
      const clone = root.cloneNode(true);
      clone.querySelectorAll('script,style,noscript,svg').forEach(n=>n.remove());
      const text = (root.innerText || clone.textContent || '').replace(/\\n{3,}/g,'\\n\\n').trim();
      const images = [...root.querySelectorAll('img')].slice(0,100).map(i=>({alt:i.alt||'',src:i.currentSrc||i.src||''}));
      const links = [...root.querySelectorAll('a[href]')].slice(0,150).map(a=>({text:(a.innerText||'').trim().slice(0,120),href:a.href}));
      return {text,images,links};
    }''')

def summary(records):
    lines=['# Resumo preliminar — revisar com os materiais originais', '', '> Extrativo, sem IA externa. Capturas ajudam a conferir diagramas e imagens.', '']
    for r in records:
        parts=[p.strip() for p in re.split(r'(?<=[.!?])\s+|\n+',r['texto']) if len(p.strip())>45]
        unique=[]; seen=set()
        for p in parts:
            key=p[:120]
            if key not in seen:
                seen.add(key);unique.append(p[:340])
            if len(unique)==7:break
        lines += [f"## {r['secao']}", f"Origem: {r['url']}", ''] + [f'- {x}' for x in unique] + ['']
    return '\n'.join(lines)

class Worker:
    def __init__(self, commands, events, output:Path):
        self.commands=commands;self.events=events;self.output=output
        self.browser=None;self.page=None;self.stopped=False;self.pw=None

    def emit(self,kind,message,**extra):
        self.events.put({'kind':kind,'message':message,**extra})

    def candidate_pages(self):
        if not self.browser:return []
        return [p for p in self.browser.pages if not p.is_closed() and allowed(p.url)]

    def section_matches(self,frame):
        """Conta itens com texto de menu, em qualquer frame, sem usar o texto de toda a página."""
        n=0
        for name in SECTION_NAMES:
            try:
                if frame.get_by_text(name,exact=True).count():n+=1
            except Exception:pass
        return n

    def page_score(self,page):
        score=0
        try:
            for f in page.frames:
                score=max(score,self.section_matches(f))
            body=page.locator('body').inner_text(timeout=1200)[:5000].lower()
            if 'iniciar aulas' in body:score-=2
            if 'log in' in page.url.lower():score-=3
        except Exception:pass
        if self.page is page:score+=0.25
        return score

    def pick_page(self):
        candidates=self.candidate_pages()
        if not candidates:return None
        scored=sorted(candidates,key=self.page_score,reverse=True)
        if self.page in candidates and self.page_score(scored[0])<=0 and self.page_score(self.page)<=0:
            return self.page
        self.page=scored[0]
        return self.page

    def open(self):
        if self.browser:
            self.sync();return
        self.output.mkdir(parents=True,exist_ok=True)
        self.browser=self.pw.chromium.launch_persistent_context(str(self.output/'perfil_chromium'),headless=False,viewport={'width':1440,'height':900},accept_downloads=False)
        pages=[p for p in self.browser.pages if not p.is_closed()]
        self.page=pages[0] if pages else self.browser.new_page()
        if not allowed(self.page.url):self.page.goto(HOME,wait_until='domcontentloaded',timeout=45000)
        self.emit('status','Navegador aberto. Faça login e abra uma aula antes de coletar.')

    def dismiss_optional_popups(self, page):
        """Fecha somente modais opcionais conhecidos; nunca envia formulários."""
        closed=0
        for _ in range(4):
            found=False
            try:
                # Os pop-ups observados usam modais Bootstrap.
                dialogs=page.locator('.modal.show, .modal.in, [role="dialog"][aria-modal="true"]')
                for idx in range(min(dialogs.count(),8)):
                    modal=dialogs.nth(idx)
                    if not modal.is_visible():continue
                    title=(modal.locator('.modal-title').first.inner_text(timeout=500) if modal.locator('.modal-title').count() else '').strip()
                    body=modal.inner_text(timeout=700)[:700].casefold()
                    optional=(any(v in title.casefold() for v in ('opinião','novidade','parabéns','acesso premiado','bolsa')) or
                              any(v in body for v in ('avalie','avaliação da faculdade','certificado extra','desconto especial','pós-graduação em nutrição','seja bem-vindo')))
                    if not optional:continue
                    for label in ('Agora não','Fechar'):
                        btn=modal.get_by_role('button',name=label,exact=True)
                        if btn.count() and btn.first.is_visible():
                            btn.first.click(timeout=1800);closed+=1;found=True;break
                    if found:break
                    # X apenas no cabeçalho de modal promocional identificado.
                    close=modal.locator('.modal-header button.close, .modal-header [data-dismiss="modal"], .modal-header .btn-close')
                    if close.count() and close.first.is_visible():
                        close.first.click(timeout=1800);closed+=1;found=True;break
            except Exception as exc:
                self.emit('log',f'Pop-up: {type(exc).__name__}; intervenção manual possível.')
            if not found:break
            page.wait_for_timeout(250)
        if closed:self.emit('status',f'{closed} aviso(s) promocional(is) dispensado(s), sem envio de formulário.')
        return closed

    def portal_status(self, page):
        matches=max((self.section_matches(f) for f in page.frames), default=0)
        stage=portal_stage(page.url,matches)
        if stage=='login':
            return stage,'Faça login no portal e confirme manualmente o código recebido pelo WhatsApp.'
        if stage=='promotion':
            return stage,'Página de indicação: use «Ir para meus cursos» manualmente.'
        if stage=='courses':
            return stage,'Meus cursos: clique em «Iniciar aulas» no curso escolhido.'
        if stage=='interstitial':
            return stage,'Aviso de certificado: selecione «Ir para minhas aulas» para continuar.'
        if stage=='subjects':
            return stage,'Lista de disciplinas: selecione «Aulas» (verde), nunca «Avaliação».'
        if stage=='lesson':
            return stage,f'Aula detectada: {matches}/8 seções identificadas.'
        return stage,'Aula ainda não reconhecida; abra uma seção no navegador antes de coletar.'

    def discover(self):
        """Descobre links em TODAS as abas autorizadas abertas, sem avançar nem enviar formulários."""
        pages=self.candidate_pages()
        if not pages:
            self.emit('error','Nenhuma aba da plataforma está aberta.');return
        for page in pages:
            self.dismiss_optional_popups(page)
        if not any(self.portal_status(p)[0] in ('lesson','subjects','unknown') for p in pages):
            self.emit('error','Abra uma disciplina e selecione Aulas antes de catalogar.');return
        raw=[];scanned=[];errors=[]
        for page in pages:
            scanned.append({'page_path':urlsplit(page.url).path,'frames':len(page.frames)})
            for frame in list(page.frames):
                try:
                    found=frame.evaluate('''() => [...document.querySelectorAll('a[href]')]
                        .filter(x => x.getClientRects().length && (x.innerText || x.title || x.getAttribute('aria-label')))
                        .map(x=>({text:(x.innerText||x.title||x.getAttribute('aria-label')||'').trim(),href:x.href}))''')
                    raw.extend(found)
                except Exception as exc:
                    errors.append(type(exc).__name__)
        # Links de aulas são deduplicados por URL, inclusive entre abas diferentes.
        entries=catalog_entries(raw,HOME)
        unique=[];seen=set()
        for item in entries:
            if item['url'] not in seen:
                seen.add(item['url']);unique.append(item)
        self.output.mkdir(parents=True,exist_ok=True)
        target=self.output/'catalogo_aulas.json'
        payload={'updated_at':datetime.now().isoformat(timespec='seconds'),'pages_scanned':scanned,
                 'frame_errors':errors[:20],'entries':unique}
        target.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
        self.emit('catalog',f'{len(unique)} links encontrados em {len(pages)} abas abertas. Alguns podem não ser aulas; confira os títulos.',entries=unique)

    def navigate(self,url):
        safe=clean_url(url)
        if not safe or safe!=url or forbidden_path(url):
            self.emit('error','Endereço inválido ou não permitido para coleta.');return False
        p=self.pick_page()
        if p is None:self.emit('error','Abra o navegador e autentique-se antes de selecionar uma aula.');return False
        try:
            p.goto(safe,wait_until='domcontentloaded',timeout=35000)
            self.page=p
            if not allowed(p.url) or forbidden_path(p.url):
                self.emit('error','A navegação redirecionou para uma página não autorizada.');return False
            self.dismiss_optional_popups(p)
            stage,note=self.portal_status(p)
            self.emit('status',f'Página selecionada: {note}')
            return True
        except Exception as exc:
            self.emit('error',f'Não foi possível abrir o endereço: {type(exc).__name__}')
            return False

    def sync(self):
        p=self.pick_page()
        if p:
            self.dismiss_optional_popups(p)
            stage,note=self.portal_status(p)
            self.emit('status',f'{note} | {len(p.frames)} frame(s)',url=p.url,stage=stage)
        else:self.emit('error','Nenhuma aba da plataforma encontrada. Abra uma aula no navegador.')
        return p

    def save_diagnostics(self,folder):
        """Metadata only: never exports page body, forms, secrets or full query strings."""
        report=[]
        for p in self.candidate_pages():
            item={'page_path':urlsplit(p.url).path,'frames':[]}
            for f in p.frames:
                try:
                    texts=f.evaluate("""() => [...document.querySelectorAll('a,button,[role=tab],[role=button]')].filter(e=>e.getClientRects().length).map(e=>(e.innerText||e.getAttribute('aria-label')||'').trim()).filter(Boolean).slice(0,80)""")
                    sections=[x for x in SECTION_NAMES if any(t.casefold()==x.casefold() for t in texts)]
                except Exception: sections=[]
                item['frames'].append({'origin':urlsplit(f.url).hostname,'path':urlsplit(f.url).path,'sections':sections})
            report.append(item)
        (folder/'diagnostico.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        self.emit('log',f'Diagnóstico: {len(report)} aba(s), sem dados pessoais ou textos de aula.')
        return report

    def find_section(self,page,label):
        """Busca o item por texto visível nos frames da aba, preferindo menu lateral."""
        variants=[label, label.lower(), label.upper()]
        for frame in page.frames:
            for name in variants:
                try:
                    matched=frame.get_by_text(name,exact=True)
                    for i in range(min(matched.count(),15)):
                        el=matched.nth(i)
                        if not el.is_visible():continue
                        # Também aceita li/div clicáveis, comuns em menus LMS.
                        outer=el.locator('xpath=ancestor-or-self::*[self::a or self::button or @role="tab" or @role="menuitem" or @role="button" or @onclick][1]')
                        target=outer.first if outer.count() else el
                        return frame,target
                except Exception:pass
        return None,None

    def click_section(self,page,label):
        frame,target=self.find_section(page,label)
        if target is None:return False
        try:
            target.click(timeout=3500)
            page.wait_for_timeout(850)
            return True
        except Exception as ex:
            self.emit('log',f'{label}: encontrado, mas clique falhou: {str(ex)[:130]}')
            return False

    def expand_safe(self,page):
        count=0
        for frame in list(page.frames):
            try:items=frame.locator('button,a,[role="button"]').all()[:120]
            except Exception:continue
            for x in items:
                if count>=12:return count
                try:
                    if not x.is_visible():continue
                    title=(x.inner_text(timeout=400) or x.get_attribute('aria-label') or '').strip()
                    if not SAFE_EXPAND.fullmatch(title) or FORBIDDEN.search(title):continue
                    href=x.get_attribute('href') or ''
                    if href and not href.startswith(('#','javascript:','/')) and not allowed(href):continue
                    x.click(timeout=1200);page.wait_for_timeout(220);count+=1
                except Exception:continue
        return count

    def extract_frames(self,page):
        """Escolhe frames com texto útil; inclui iframe com material externo somente para leitura."""
        found=[]
        for f in list(page.frames):
            try:
                data=extract(f)
                if len(data['text'])>30:
                    found.append((f,data))
            except Exception:continue
        if not found:return {'text':'','images':[],'links':[]},[]
        # Mantém os frames com maior conteúdo, sem repetir textos inteiros aninhados.
        found.sort(key=lambda x:len(x[1]['text']),reverse=True)
        parts=[];imgs=[];links=[];used=set()
        for frame,data in found:
            txt=data['text']
            sig=txt[:200]
            if sig in used:continue
            if any(txt in existing for existing in parts):continue
            used.add(sig);parts.append(txt)
            imgs.extend(data['images']);links.extend(data['links'])
            if len(parts)>=5:break
        return {'text':'\n\n--- CONTEÚDO INCORPORADO ---\n\n'.join(parts)[:160000], 'images':imgs[:130], 'links':links[:150]}, [f.url for f,_ in found]

    @staticmethod
    def content_fingerprint(record):
        # Fingerprint only the extracted text, not private URLs or screenshots.
        normalized=re.sub(r'\s+',' ',record.get('texto','')).strip().casefold()
        return hashlib.sha256(normalized.encode('utf-8')).hexdigest()

    @staticmethod
    def useful_content(record):
        text=record.get('texto','')
        return len(text.strip())>=90

    def capture(self,page,folder,label,n):
        if not allowed(page.url):raise RuntimeError('Endereço fora da plataforma autorizada.')
        page.wait_for_timeout(400)
        contents,frame_urls=self.extract_frames(page)
        name=f'{n:02d}_{slug(label)}'
        shot=folder/'capturas'/f'{name}.png'
        try:page.screenshot(path=str(shot),full_page=True,timeout=12000)
        except Exception as e:
            self.emit('log',f'Captura de imagem indisponível ({label}): {str(e)[:100]}');shot=None
        rec={'secao':label,'titulo':page.title(),'url':page.url,'frames':frame_urls,'texto':contents['text'],
             'imagens':contents['images'],'links':contents['links'],'captura':f'capturas/{name}.png' if shot else ''}
        (folder/'paginas'/f'{name}.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2),encoding='utf-8')
        self.emit('log',f'{label}: {len(rec["texto"])} caracteres, {len(frame_urls)} frames lidos.')
        return rec

    def run_task(self,mode,course,subject,expand):
        p=self.sync()
        if p is None:return
        stage,note=self.portal_status(p)
        if stage != 'lesson' and not (mode=='Tela atual' and stage=='unknown'):
            self.emit('error',note)
            return {'status':'navigation_required','count':0,'pending':8}
        folder=self.output/'coletas'/slug(course)/slug(subject)/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        (folder/'capturas').mkdir(parents=True,exist_ok=True)
        (folder/'paginas').mkdir(parents=True,exist_ok=True)
        report=self.save_diagnostics(folder)
        records=[];pending=[];fingerprints=set();baseline=self.content_fingerprint({'texto':self.extract_frames(p)[0]['text']})
        try:
            if mode=='Tela atual':
                if expand:self.expand_safe(p)
                rec=self.capture(p,folder,'Tela atual',1)
                if self.useful_content(rec):records.append(rec)
                else:pending.append('Página atual sem texto suficiente para resumo; confira a captura.')
            else:
                score=max((self.section_matches(f) for f in p.frames),default=0)
                if score<2:
                    pending.append('Nenhuma estrutura de aula reconhecida. Confira a aba selecionada no diagnostico.json e abra uma aula.')
                    self.emit('log','Aba sem menu reconhecível. Salvando diagnóstico; evitando cliques aleatórios.')
                else:
                    for idx,name in enumerate(SECTION_NAMES,1):
                        if self.stopped:
                            pending.append('Coleta interrompida pelo usuário.');break
                        p=self.pick_page() or p
                        if not self.click_section(p,name):
                            pending.append(f'{name}: seção não localizada ou não clicável')
                            self.emit('log',f'Pendente: {name}')
                        else:
                            p=self.pick_page() or p
                            if expand:self.expand_safe(p)
                            rec=self.capture(p,folder,name,idx)
                            fingerprint=self.content_fingerprint(rec)
                            if not self.useful_content(rec):
                                pending.append(f'{name}: nenhum texto relevante identificado; confira imagem.')
                            elif fingerprint == baseline and idx != 1:
                                pending.append(f'{name}: a página não mudou após o clique (conteúdo idêntico ao inicial).')
                            elif fingerprint in fingerprints:
                                pending.append(f'{name}: conteúdo duplicado de outra seção; confira se a navegação funcionou.')
                            else:
                                fingerprints.add(fingerprint);records.append(rec)
                        self.emit('progress',f'{idx}/8 seções examinadas',value=idx/8)
        except Exception as e:
            pending.append(f'Erro inesperado durante coleta: {type(e).__name__}: {e}')
            self.emit('log',pending[-1])
        (folder/'resumo_preliminar.md').write_text(summary(records),encoding='utf-8')
        (folder/'pendencias.txt').write_text('\n'.join(pending) or 'Nenhuma pendência detectada automaticamente.',encoding='utf-8')
        markup=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Coleta de estudo</title>',
          '<style>body{background:#0b1426;color:#edf2ff;font:15px/1.6 system-ui;max-width:1040px;margin:50px auto;padding:0 22px}section{background:#17233a;border:1px solid #30425e;border-radius:15px;margin:20px 0;padding:22px}a{color:#76d9cc}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 system-ui}</style>',
          '<h1>Material coletado</h1><p>Capturas e diagramas podem precisar de revisão.</p>']
        for r in records:
            link=f'<p><a href="{html.escape(r["captura"])}">Abrir captura</a></p>' if r['captura'] else ''
            markup.append(f'<section><h2>{html.escape(r["secao"])}</h2>{link}<pre>{html.escape(r["texto"])}</pre></section>')
        markup.append('</html>')
        (folder/'indice.html').write_text('\n'.join(markup),encoding='utf-8')
        (folder/'manifesto.json').write_text(json.dumps({'curso':course,'disciplina':subject,'modo':mode,'capturadas':len(records),'pendencias':pending,'iniciado_em':datetime.now().isoformat(timespec='seconds')},ensure_ascii=False,indent=2),encoding='utf-8')
        with (self.output/'historico.jsonl').open('a',encoding='utf-8') as history:
            history.write(json.dumps({'at':datetime.now().isoformat(timespec='seconds'),'curso':course,'disciplina':subject,'capturadas':len(records),'pendencias':len(pending),'pasta':str(folder.relative_to(self.output))},ensure_ascii=False)+'\n')
        # Sucesso parcial ou falha são tratados como tal, nunca barra de progresso cheia para zero coleta.
        result=f'Coleta: {len(records)}/'+('1' if mode=='Tela atual' else '8')+f' seções; {len(pending)} pendências.'
        status='done' if records and not pending else 'partial' if records else 'failed'
        self.emit(status,result,folder=str(folder),count=len(records),pending=len(pending))
        return {'status':status,'folder':str(folder),'count':len(records),'pending':len(pending)}

    def run_batch(self, raw_entries, course, subject, expand, resume=True):
        """Processa uma seleção explícita e persiste checkpoints após CADA aula.

        Apenas sucesso completo (8/8 sem pendências) pode ser pulado na retomada.
        """
        items=prepare_queue(raw_entries)
        if not items:
            self.emit('error','Fila vazia ou com links não permitidos.');return
        checkpoint_file=self.output/'fila_checkpoints.json'
        checkpoints=load_checkpoints(checkpoint_file)
        report=self.output/'fila_ultimo_relatorio.json'
        results=[]

        def persist():
            self.output.mkdir(parents=True,exist_ok=True)
            temporary=report.with_suffix('.tmp')
            temporary.write_text(json.dumps({'at':datetime.now().isoformat(timespec='seconds'),
                'total':len(items),'processed':len(results),
                'interrupted':bool(self.stopped),'results':results},
                ensure_ascii=False,indent=2),encoding='utf-8')
            temporary.replace(report)

        persist()
        for index,item in enumerate(items,1):
            if self.stopped:
                self.emit('log','Fila interrompida por solicitação do usuário.')
                break
            key=queue_key(item['url'],course,subject)
            self.emit('batch_progress',f'Aula {index}/{len(items)}: {item["title"]}',index=index,total=len(items))
            if resume and checkpoints.get(key,{}).get('status')=='done':
                results.append({'title':item['title'],'status':'skipped_completed'})
                self.emit('log',f'Já concluída (checkpoint): {item["title"]}')
                persist()
                continue
            outcome={'title':item['title'],'status':'navigation_failed'}
            if self.navigate(item['url']):
                p=self.pick_page()
                if not p or not allowed(p.url):
                    outcome['status']='invalid_page'
                elif '/log_in/' in urlsplit(p.url).path:
                    outcome['status']='login_required'
                    self.emit('error','Sessão expirou ou voltou ao login. Fila interrompida.')
                else:
                    try:
                        result=self.run_task('Aula completa',course,subject+' - '+item['title'],expand)
                        if not result: result={'status':'failed','count':0,'pending':8}
                        outcome={'title':item['title'],'status':result['status'],
                                 'captured':result['count'],'pending':result['pending']}
                    except Exception as exc:
                        outcome={'title':item['title'],'status':'error','error_type':type(exc).__name__}
                        self.emit('error',f'Falha ao coletar {item["title"]}: {type(exc).__name__}')
            results.append(outcome)
            # Só a coleta integral é considerada concluída no checkpoint.
            checkpoints[key]={'status':outcome['status'],'at':datetime.now().isoformat(timespec='seconds'),
                              'captured':outcome.get('captured',0)}
            save_checkpoints(checkpoint_file,checkpoints)
            persist()
            if outcome['status']=='login_required':break
        persist()
        completed=sum(x['status'] in ('done','skipped_completed') for x in results)
        self.emit('batch_done',f'Fila: {len(results)}/{len(items)} aulas examinadas; {completed} concluídas. Confira o relatório.',
                  processed=len(results),total=len(items),completed=completed,report=str(report))

    def ai_summary(self,folder_name,model):
        """Explicitly requested local Ollama only; never auto-upload content."""
        folder=Path(folder_name).resolve()
        root=(self.output/'coletas').resolve()
        if root not in folder.parents or not folder.is_dir():
            self.emit('error','Coleta selecionada inválida.');return
        pages=sorted((folder/'paginas').glob('*.json'))
        if not pages:
            self.emit('error','Não há conteúdos coletados para resumir.');return
        corpus=[]
        for file in pages:
            data=json.loads(file.read_text(encoding='utf-8'))
            corpus.append(f"### {data.get('secao','')}\n{data.get('texto','')[:8500]}")
        prompt='Resuma em português brasileiro apenas as informações do material a seguir. Organize por seção, conceitos fundamentais, exemplos e pontos que merecem revisão. Não invente fatos. Se houver lacunas, informe-as. Não responda provas ou tarefas avaliativas em nome do aluno.\n\n'+ '\n\n'.join(corpus)[:30000]
        payload=json.dumps({'model':model,'prompt':prompt,'stream':False,'options':{'temperature':0.2}},ensure_ascii=False).encode()
        try:
            request=urllib.request.Request('http://127.0.0.1:11434/api/generate',payload,{'Content-Type':'application/json'},method='POST')
            with urllib.request.urlopen(request,timeout=180) as response:
                result=json.load(response).get('response','').strip()
            if not result:raise ValueError('Resposta da IA veio vazia')
            target=folder/'resumo_ia.md'
            target.write_text('# Resumo de estudos — IA local\n\n'+result+'\n',encoding='utf-8')
            self.emit('ai_done','Resumo com IA local gerado.',folder=str(folder),file=str(target))
        except (urllib.error.URLError,TimeoutError,ValueError,KeyError) as exc:
            self.emit('error',f'IA local indisponível: {exc}. Instale o Ollama, baixe um modelo e tente novamente.')

    def loop(self):
        try:
            with sync_playwright() as self.pw:
                while True:
                    cmd=self.commands.get()
                    if cmd['action']=='exit':break
                    try:
                        if cmd['action']=='open':self.open()
                        elif cmd['action']=='sync':self.sync()
                        elif cmd['action']=='discover':self.discover()
                        elif cmd['action']=='navigate':self.navigate(cmd['url'])
                        elif cmd['action']=='collect':
                            self.stopped=False
                            self.run_task(cmd['mode'],cmd['course'],cmd['subject'],cmd['expand'])
                        elif cmd['action']=='stop':self.stopped=True
                        elif cmd['action']=='batch':
                            self.stopped=False
                            self.run_batch(cmd['entries'],cmd['course'],cmd['subject'],cmd['expand'],cmd.get('resume',True))
                        elif cmd['action']=='ai_summary':self.ai_summary(cmd['folder'],cmd.get('model','qwen2.5:3b'))
                    except Exception as e:self.emit('error',f'{type(e).__name__}: {e}')
                if self.browser:self.browser.close()
        except Exception as e:self.emit('error',f'Falha no navegador: {e}')