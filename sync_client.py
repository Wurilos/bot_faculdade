"""Transfer text of completed local collections to the authenticated NEXO library."""
import base64
import json
import hashlib
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError

DEFAULT_URL = "https://nexo.kathur.com.br"
SECTION_NAMES = ("Apresentação", "Desafio", "Infográfico", "Conteúdo do Livro", "Dica do Professor", "Exercícios", "Na prática", "Saiba mais", "Tela atual")


def endpoint(value):
    value=value.strip().rstrip("/")
    try:
        p=urlsplit(value)
        if (not p.hostname or p.username or p.password or p.path or p.query or p.fragment
                or p.scheme not in ("http","https")
                or (p.scheme=="http" and p.hostname not in ("127.0.0.1","::1","localhost"))):
            raise ValueError
        _=p.port
    except ValueError:
        raise ValueError("Use HTTPS ou o endereço local do túnel SSH, sem caminho ou credenciais.") from None
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirecionamento bloqueado", headers, fp)


def request(config, path, payload=None):
    base=endpoint(config["url"])
    user=config["user"].strip()
    password=config["password"]
    if not user or ":" in user or not password:
        raise ValueError("Informe usuário e senha da biblioteca NEXO, não do portal.")
    credentials=base64.b64encode((user+":"+password).encode()).decode()
    data=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None
    r=Request(base+path,data=data,headers={"Authorization":"Basic "+credentials,"Content-Type":"application/json","Accept":"application/json"})
    # No inherited proxy or redirect can forward the credentials elsewhere.
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(r,timeout=20) as response:
            return json.loads(response.read(65536))
    except HTTPError as exc:
        if exc.code==401:raise ValueError("Credenciais da biblioteca recusadas.") from None
        raise ValueError(f"Biblioteca recusou a solicitação (HTTP {exc.code}).") from None
    except (URLError,TimeoutError,OSError):
        raise ValueError("Biblioteca inacessível. Verifique o túnel SSH ou o endereço HTTPS.") from None


def payload_for(folder):
    folder=Path(folder)
    manifest=json.loads((folder/"manifesto.json").read_text(encoding="utf-8"))
    course=manifest.get("curso","")
    subject=manifest.get("disciplina","")
    lesson=manifest.get("aula","")
    if not all(isinstance(v,str) and v.strip() for v in (course,subject,lesson)):
        raise ValueError("Coleta antiga sem título de aula identificado; mantenha o arquivo local.")
    # Only records accepted by the collector; not failed captures or diagnostic files.
    filenames=manifest.get("registros")
    if not isinstance(filenames,list) or not filenames:
        raise ValueError("Nenhuma seção válida para sincronizar.")
    sections=[]
    for name in filenames:
        if not isinstance(name,str) or Path(name).name!=name or not name.endswith(".json"):
            raise ValueError("Registro local inválido.")
        path=folder/"paginas"/name
        if path.is_symlink():raise ValueError("Registro local inválido.")
        item=json.loads(path.read_text(encoding="utf-8"))
        title=item.get("secao","")
        text=item.get("texto","")
        if title not in SECTION_NAMES or not isinstance(text,str) or not 90<=len(text.strip())<=160000:
            raise ValueError("Seção local sem texto válido.")
        sections.append({"section":title,"text":text.strip()})
    return {"course":course,"subject":subject,"lesson_title":lesson,"sections":sections}


def sync_collection(config,folder):
    folder=Path(folder)
    payload=payload_for(folder)
    fingerprint=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    result=request(config,"/api/sync-lesson",payload)
    if not isinstance(result,dict) or type(result.get("material_id")) is not int or type(result.get("summary_id")) is not int:
        raise ValueError("A biblioteca não confirmou o resumo.")
    receipt=folder/"sincronizacao.json"
    tmp=receipt.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fingerprint":fingerprint,"material_id":result["material_id"],"summary_id":result["summary_id"],"sections_saved":result.get("sections_saved"),"complete":result.get("complete")},ensure_ascii=False),encoding="utf-8")
    tmp.replace(receipt)
    return result
