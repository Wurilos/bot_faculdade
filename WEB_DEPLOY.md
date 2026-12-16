# NEXO Acadêmico — implantação VPS

## Serviços em produção

- URL pública: https://nexo.kathur.com.br (HTTPS pelo Caddy).
- Repositório: Wurilos/bot_faculdade; o checkout da VPS é /opt/kathur/nexo-academico.
- Compose: docker-compose.web.yml.
- Painel: nexo-academico-web, porta 18095 publicada somente em 127.0.0.1.
- Motor: nexo-academico-motor, porta 18096 exclusivamente na rede privada.
- Rede do motor: nexo-academico_nexo-motor-net, sub-rede 10.241.0.32/28 reservada na VPS. Não remover nem renumerar as redes de outros produtos.
- SQLite: webdata/nexo.db; o perfil do navegador fica em volume dedicado nexo_motor_data.
- Segredos do serviço: .env não versionado. Nunca publicar credenciais, banco ou perfil do navegador.

## Operação do usuário

1. Acesse o domínio e entre com seu e-mail e senha do NEXO.
2. Abra Portal da faculdade → Abrir portal. Clique diretamente nos campos da tela; o teclado remoto aceita digitação, colagem, Tab, Enter e `Ctrl+A`. A entrada alternativa de texto fica disponível.
3. Autentique-se manualmente no portal acadêmico e informe o código do WhatsApp se solicitado. A senha acadêmica não é armazenada pelo painel; a sessão é mantida pelo Chromium no volume privado.
4. Na página Pós-graduações, selecione aulas conhecidas e registre-as na fila. Em Fila de tarefas, escolha Executar ou Executar pendentes.
5. O motor tenta localizar o curso, abrir a grade, expandir a disciplina exata e ler a aula correspondente. Abre somente ações de navegação acadêmica reconhecidas, nunca avaliações. Se não encontrar uma ação única, interrompe e mostra a intervenção necessária.
6. Cada aula com texto válido gera material e resumo na Biblioteca de estudos. Uma coleta incompleta é marcada como parcial; nenhuma aula fictícia é criada. O resumo atual é extrativo, não gerado por modelo de IA.

O catálogo local atual contém nove disciplinas cadastradas de Engenharia de Software. A grade real das outras pós-graduações e a reconciliação do catálogo completo exigem uma sessão acadêmica autenticada. A biblioteca não equivale a comprovação de conclusão oficial de aulas no portal.

## Rotina administrativa

~~~bash
cd /opt/kathur/nexo-academico
git status --short --branch
docker compose -f docker-compose.web.yml ps
curl -fsS http://127.0.0.1:18095/healthz
~~~

Faça backup consistente do SQLite antes de atualizar (API sqlite3 backup, não cópia de banco aberto), preserve o volume do perfil e use git pull --ff-only somente com o checkout limpo. O serviço do motor monta arquivos do código individualmente; recrie apenas seu container após alterações. Não reinicie a instância Docker inteira ou altere outros sistemas. Mantenha a chave interna NEXO_MOTOR_TOKEN no .env e não exponha o serviço do motor publicamente.

## Homologação

Os testes de integração usam banco descartável, conteúdo simulado e navegador Chromium; não modificam o portal verdadeiro nem o banco de produção. Executar:

~~~bash
python -m unittest discover -s tests -v
~~~

Requer ambiente com Playwright e Chromium instalado. O login real, o eventual código por WhatsApp e a primeira coleta real dependem da sessão do titular no portal.
