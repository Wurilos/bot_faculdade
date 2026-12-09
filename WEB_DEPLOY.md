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
O painel web possui navegação entre cinco áreas; a API protegida permite consultar cursos, materiais e tarefas. Possui banco SQLite local e cadastro de tarefas para execução futura.

## O que NÃO está implementado
A fila web **não executa** o motor Playwright. A coleta na Estude Sem Fronteiras precisa de sessão autenticada segura no servidor, homologação no portal e controles de operação. Não há submissão automática de avaliações.

## Restrições de segurança
A implantação usa a rede do host exclusivamente para contornar o esgotamento das pools Docker existentes, porém o serviço escuta apenas em `127.0.0.1:18095`. **Não** altere o bind para `0.0.0.0` e não encaminhe a porta publicamente. Antes de configurar domínio: HTTPS, autenticação apropriada, restrição de acesso, política de backup e proteção das sessões do LMS.

**Importante:** não remover containers, networks ou regras de Caddy dos demais sistemas.
