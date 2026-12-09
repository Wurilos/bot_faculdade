# NEXO Acadêmico — implantação web interna

## Situação da implantação
- Servidor: `kathur-vps-01`
- Código: `/opt/kathur/nexo-academico`
- Serviço Docker: `nexo-academico-web`
- URL local da VPS: `http://127.0.0.1:18095`
- Compose: `docker-compose.web.yml`
- Armazenamento: `webdata/nexo.db` (não deve ser versionado)
- Credenciais: arquivo `.env` local (não deve ser versionado)

## Acesso temporário seguro
Use túnel SSH a partir do Windows:

```powershell
ssh -L 18095:127.0.0.1:18095 USUARIO@IP_DA_VPS
```

Depois abra `http://127.0.0.1:18095` no Windows. O navegador solicitará o usuário/senha configurados no `.env` do servidor. Não compartilhe essas credenciais em chat.

## Operação

```bash
cd /opt/kathur/nexo-academico
docker compose -f docker-compose.web.yml ps
docker compose -f docker-compose.web.yml logs --tail 60
curl http://127.0.0.1:18095/healthz
```

## O que funciona
O painel web possui navegação entre cinco áreas; a API protegida permite cadastrar textos de estudo, registrar tarefas e gerar **resumos extrativos locais**, sem envio a serviços externos. Os resumos gerados ficam salvos no SQLite e podem ser consultados no painel. Outros tipos de tarefas ainda ficam aguardando motor.

## O que NÃO está implementado
A tarefa **Gerar resumo** já é executada diretamente sobre um material cadastrado. A fila web **não executa** o motor Playwright. A coleta na Estude Sem Fronteiras precisa de sessão autenticada segura no servidor, homologação no portal e controles de operação. Não há submissão automática de avaliações.

## Restrições de segurança
A implantação usa a rede do host exclusivamente para contornar o esgotamento das pools Docker existentes, porém o serviço escuta apenas em `127.0.0.1:18095`. **Não** altere o bind para `0.0.0.0` e não encaminhe a porta publicamente. Antes de configurar domínio: HTTPS, autenticação apropriada, restrição de acesso, política de backup e proteção das sessões do LMS.

**Importante:** não remover containers, networks ou regras de Caddy dos demais sistemas.

## Homologação de resumos
Teste integrado: `python3 -m unittest discover -s tests -p test_web_integration.py -v`. A execução cria um banco temporário e não modifica a base real. O resumo é extrativo, não utiliza ainda um modelo de linguagem.

## Catálogo e acompanhamento — atualização de 09/12/2026
- `GET /api/syllabus`: grade de Engenharia de Software (9 disciplinas, 36 aulas).
- `GET /api/progress`: acompanhamento de aulas marcadas manualmente.
- `POST /api/progress`: salva ou desfaz uma conclusão manual de aula, validando curso, disciplina e índice.
- Na página **Pós-graduações**, abra a disciplina, marque aulas ou clique em **Selecionar** para preencher uma tarefa.
- Progresso manual não equivale a confirmação oficial da plataforma acadêmica.
- Teste integrado ampliado: `python3 -m unittest discover -s tests -p test_web_integration.py -v`.
- As grades das outras três pós-graduações continuam pendentes de levantamento.
- A coleta web via Playwright permanece desativada até homologação de sessão e navegação.
