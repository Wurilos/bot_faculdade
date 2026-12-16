# NEXO Acadêmico 4.3 — Windows

Aplicativo desktop para **coleta de estudo assistida**, catálogo de aulas, relatórios e resumo opcional com IA local. Não envia provas, exercícios ou outras avaliações.

## Instalação

Windows 10/11, Python 3.11+:

1. Extraia o ZIP.
2. Execute `INICIAR_WINDOWS.bat` (instala dependências e Chromium na primeira vez).
3. Use **Abrir navegador** e faça login pessoalmente na plataforma.
4. Abra a grade para mapear links no Catálogo, ou uma aula para coletar suas seções.
5. Para coletar várias aulas, abra **Catálogo de aulas**, clique em **Mapear página atual**, escolha os links desejados e clique **+ Adicionar à fila** para cada aula; então **Coletar fila selecionada**. A fila processa até 30 links por execução e grava `dados/fila_ultimo_relatorio.json`.
6. Na fila, a opção **Retomar automaticamente** pula somente aulas cuja coleta anterior terminou com 8/8 seções e nenhuma pendência. O checkpoint fica em `dados/fila_checkpoints.json`; desmarque para repetir todas. O relatório é atualizado após cada aula.
7. Para uma única aula, escolha **Coleta de aulas** e inicie. Depois consulte **Arquivos e resumos**.

### IA local (opcional)

Instale o [Ollama](https://ollama.com/) no Windows e execute `ollama pull qwen2.5:3b` no terminal. Em **Arquivos e resumos**, selecione uma coleta e clique em **Gerar resumo com IA local**. A IA usa apenas `127.0.0.1:11434` e não faz upload para fornecedores externos. A execução requer capacidade de memória local e pode levar tempo. Os textos obtidos podem conter erros; confira com as capturas.

## Segurança e limitações

- Login manual. Nunca coloque senhas no código.
- `dados/` contém o perfil do navegador, informações de estudos e possivelmente dados privados: não envie ao GitHub e não compartilhe sem revisar.
- Não contorna CAPTCHA, bloqueios, autenticação nem restrições de acesso.
- Uma coleta com 0/8 seções é falha, não sucesso. Conteúdos repetidos são sinalizados como pendência.
- Capturas de imagem de vídeos, slides e conteúdos dinâmicos podem precisar de revisão.
- Testes locais não substituem testes na plataforma autenticada.

## Testes

`python -m unittest discover -s tests -v`

## Repositório

`.gitignore` exclui `dados/`, sessões do navegador, logs e ambientes virtuais. Crie um repositório **privado**, revise os arquivos e publique o código-fonte, sem materiais acadêmicos protegidos ou credenciais.

Veja `RELEASE_4_1.md` para os recursos novos, os limites da fila e os testes.

Veja `RELEASE_4_2.md` para o mecanismo de retomada, limitações e testes.

## Novidades da v4.3

No Catálogo de aulas, clique **Mapear abas abertas**. O NEXO examina as abas já abertas da plataforma, coleta apenas os links visíveis e deduplica. Consulte `dados/catalogo_aulas.json` se encontrar um catálogo vazio. Consulte também `RELEASE_4_3.md`.

## Biblioteca de estudos na VPS (v4.6)

No aplicativo Windows, abra **Biblioteca na VPS**, configure o endereço privado (túnel SSH) ou domínio HTTPS e as credenciais do NEXO Web. Teste a conexão e habilite a sincronização automática. Cada aula é classificada pelo curso, disciplina e título selecionados e recebe um resumo extrativo persistente. Se estiver offline, a coleta permanece no computador; tente novamente pela mesma tela. Veja [WEB_DEPLOY.md](WEB_DEPLOY.md) para o túnel e a configuração. Login da faculdade e códigos de verificação continuam manuais.


### Acesso ao painel web

Abra https://nexo.kathur.com.br e informe o usuário e a senha já configurados em NEXO_WEB_USER e NEXO_WEB_PASSWORD. O login do painel usa uma sessão privada de 12 horas e o botão Sair da conta invalida essa sessão. O coletor Windows continua usando autenticação HTTP Basic explicitamente nas chamadas da API de sincronização. Não armazene as credenciais no Git.

### Configuração privada de acesso

O responsável pela VPS pode emitir um link de configuração de uso único com um token aleatório de 32 bytes, gravando somente seu SHA-256 e a expiração na tabela account_setup. Envie o token no fragmento de /configurar-acesso#TOKEN, nunca nos logs ou no Git. O formulário permite cadastrar e-mail e senha de no mínimo 12 caracteres; após o uso, a senha é armazenada com PBKDF2-HMAC-SHA256 e sal aleatório, os tokens e sessões antigos são invalidados e as credenciais anteriores deixam de funcionar. Use também o novo e-mail e senha no coletor Windows. Não há cadastro público nem envio automático de e-mail de recuperação.


### Motor de coleta na VPS

Em Portal da faculdade, abra o navegador privado, faça login e confirme o código do WhatsApp manualmente, abra a grade do curso e expanda a disciplina. Registre a aula pelo catálogo e execute a tarefa correspondente. O motor coleta apenas a aula identificada pelos links visíveis e salva o resumo na biblioteca; se a aula não puder ser identificada, a tarefa permanece aguardando portal. O navegador usa uma sessão dedicada na VPS, sem acesso público direto ao motor. Não há submissão de avaliações, tentativa de contornar CAPTCHA, nem conclusão oficial automatizada.

### Fila e navegador integrado

O teclado do navegador aceita digitação direta, colagem, Tab e Enter; a entrada alternativa permanece disponível. Depois de autenticar manualmente o portal, use Executar pendentes. O motor tenta localizar a grade e expandir a disciplina pelo título exato, sem clicar em avaliações. Uma tarefa incompleta continua pendente ou parcial; se a navegação não puder ser confirmada, a sequência pausa e indica a intervenção necessária. A rede do motor usa a sub-rede exclusiva reservada na VPS, sem porta pública.
