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
A configuração original usava rede do host. Na implantação HTTPS, o NEXO está ligado à rede Docker do proxy e o bind `0.0.0.0` fica restrito ao container. A porta publicada no host deve continuar em `127.0.0.1:18095`, nunca em todas as interfaces. O proxy HTTPS exige autenticação do NEXO e não recebe a sessão acadêmica.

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

## Importação em lote e estudo por resumos

1. No aplicativo Windows do NEXO, colete uma aula usando seu login legítimo.
2. No painel web, abra **Materiais** → **Importar aulas coletadas no Windows**.
3. Selecione os JSON da pasta `paginas` da coleta, escolha o curso e importe.
4. O sistema grava até 36 seções por envio, validando conteúdo e eliminando repetidos por hash.
5. No mesmo painel, selecione o curso e clique **Gerar resumos pendentes**.
6. O resultado é **extrativo**: contém trechos originais organizados, sem modelo de IA. Confira tudo antes de estudar ou utilizar em atividades.

O login no portal ocorre no navegador Windows. **Não** envie seu perfil do Chromium, cookies ou senhas ao GitHub nem ao painel de materiais.

## Testes e limites
- Testes da API web: `python3 -m unittest discover -s tests -p test_web_integration.py -v`.
- Testes completos de engine e navegador: workflow `.github/workflows/validate.yml` executa em ambiente com Chromium.
- A coleta autônoma do portal a partir da VPS **não está habilitada**; falta homologação com sessão autenticada. Não existe envio de provas.
- `/healthz` é público somente na interface local (loopback da VPS); demais endpoints exigem credenciais.
- Os dados de estudo permanecem no SQLite local `webdata/nexo.db` e não são enviados a serviços de IA.

## Biblioteca de estudos — atualização de 09/12/2026

Nova página **Biblioteca de estudos** com navegação:
**Pós-graduação → disciplina → material/aula → tópicos e resumo salvo**.

- Cards de todas as quatro pós-graduações e das disciplinas conhecidas.
- A grade cadastrada de Engenharia de Software contém nove disciplinas; as demais aguardam descoberta sem inventar conteúdos.
- Cada card mostra quantos materiais e resumos realmente existem no SQLite.
- A tela de disciplina apresenta os tópicos da grade e os materiais capturados.
- O leitor exibe trechos/tópicos extraídos do texto original, o resumo extrativo salvo e o conteúdo original para conferência.
- Materiais antigos sem disciplina associada permanecem em **Não classificados**. Podem ser classificados manualmente pelo painel.
- Novos materiais podem receber disciplina e título de aula no cadastro/importação.
- A relação entre material e resumo permanece no banco; **o resumo não é perdido ao fechar a tela**.
- Não são inventados conteúdos, resumos ou status de aulas que ainda não tenham sido estudadas/coletadas.
- API interna protegida: `GET /api/library` e `POST /api/material-meta`.
- Migração de banco compatível: acrescenta `subject` e `lesson_title` em `materials` sem apagar registros existentes.
- Teste com Chromium: `tests/test_library_browser.py`; suíte completa: 28 testes aprovados.

A biblioteca web não comprova, por si, que a coleta autenticada da Estude Sem Fronteiras está homologada.


## Sincronização do coletor Windows com a biblioteca — v4.6

1. Atualize o repositório no Windows e abra o NEXO Acadêmico.
2. Mantenha o túnel SSH descrito acima aberto (ou use o futuro domínio HTTPS).
3. Abra **Biblioteca na VPS**. Informe o endereço, usuário e senha do NEXO Web; estes não são os dados da faculdade. A senha permanece somente em memória nesta sessão. Clique em **Testar conexão** e ative a sincronização após cada coleta.
4. Em **Coleta de aulas**, selecione o curso, a disciplina e o título correto da aula; autentique-se com o portal manualmente. Na fila, o título vem do link explicitamente selecionado.
5. A aula coletada (inclusive coleta parcial com texto válido) é automaticamente enviada à biblioteca. O painel guarda um material e um resumo por aula, mesclando novas seções e mantendo os identificadores quando o mesmo conteúdo é reenviado.
6. Se a conexão falhar, os arquivos locais permanecem intactos. Clique em **Sincronizar coletas locais** para tentar novamente. O arquivo `sincronizacao.json` registra o identificador recebido, sem credenciais.

O envio inclui apenas curso, disciplina, título, nomes das seções e textos aceitos na coleta. Não inclui URL do portal, cookies, códigos de WhatsApp, capturas, imagens, links, perfil Chromium, tokens acadêmicos ou diagnóstico. O resumo é extrativo e produzido automaticamente no servidor privado; as seções disponíveis são declaradas no resumo. Nenhum progresso oficial ou avaliação é alterado. A versão nova reconhece o título e as seções válidas no manifesto. Coletas antigas sem esses dados podem continuar sendo importadas manualmente, e não são classificadas por adivinhação.

API autenticada: `GET /api/sync-status`, `POST /api/sync-lesson`. A conexão é HTTPS ou loopback por túnel SSH; redirecionamentos e proxies herdados são recusados. A VPS não precisa receber a sessão do portal e a porta 18095 permanece privada. A homologação com conteúdo real depende de sua sessão autenticada no Windows.

## Publicação HTTPS (nexo.kathur.com.br)

O Compose conecta o NEXO à rede Docker externa `kathur-proxy` existente. A porta do host continua publicada apenas em `127.0.0.1:18095` (o bind 0.0.0.0 é somente interno ao container). Caddy termina TLS e encaminha as solicitações ao nome privado `nexo-academico-web:18095`. O fragmento versionado está em `deploy/Caddyfile.nexo`; o DNS A deve apontar para a VPS e o administrador deve validar o Caddy antes de recarregar. Não exponha diretamente a porta 18095. A autenticação do NEXO Web continua obrigatória para a biblioteca, os materiais e a sincronização. O endereço preferencial do coletor é `https://nexo.kathur.com.br`; a URL local por túnel SSH continua disponível como alternativa. O login acadêmico e o WhatsApp permanecem no navegador do usuário.
