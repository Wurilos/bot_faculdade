# NEXO Acadêmico 4.1 — Fila assistida de aulas

## Novo
- Fila visual no **Catálogo de aulas**: mapear a grade, escolher cada link, adicionar à fila, remover ou limpar.
- Processar até 30 links explicitamente selecionados, em sequência, sob a sessão autenticada do usuário.
- Mostrar progresso de cada aula, permitir interromper e salvar `dados/fila_ultimo_relatorio.json`.
- Cada aula recebe pasta individual; todas as capturas e pendências continuam acessíveis em **Arquivos e resumos**.
- Bloquear caminhos de provas, questionários e ações potencialmente sensíveis, além de links de outro domínio.
- Relatório diferencia falha de navegação, necessidade de login, falha de coleta e sucesso parcial.

## Limitações importantes
- **Não é rastreamento integral do portal**: mapeia links visíveis da grade aberta pelo usuário; só processa os itens adicionados por ele.
- O catálogo pode conter links gerais. Revise os títulos antes de adicioná-los à fila.
- Não envia respostas, não conclui avaliações, não bypassa CAPTCHA e não armazena senhas no código.
- Não houve validação na sessão autenticada da Estude Sem Fronteiras nem ensaio de interface Windows nesta execução.
- Resumos visuais e de vídeos dependem de inspeção manual; resumos de IA local requerem Ollama.

## Testes de versão
`python -m unittest discover -s tests -v`

Os 17 testes automatizados foram aprovados no ambiente de desenvolvimento (12/2026), incluindo simulação de navegador e lógica da fila. Eles não substituem a homologação real.