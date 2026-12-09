# NEXO Acadêmico 4.3 — confiabilidade da descoberta

- **Catálogo multiabas**: mapeia os links visíveis de todas as abas autorizadas da Estude Sem Fronteiras, inclusive frames acessíveis, sem percorrer links automaticamente.
- **Remoção de duplicatas** de links que aparecem em mais de uma aba.
- **Diagnóstico do mapeamento**: registra quantidade de abas examinadas e tipos de erros de acesso a frames em `dados/catalogo_aulas.json`.
- **Verificação de login**: não inicia uma coleta quando a página selecionada ainda é a tela de login.
- **Conteúdo não alterado**: após clicar uma seção, sinaliza suspeita de conteúdo repetido em vez de declarar a seção coletada com sucesso.
- **Robustez da fila**: trata uma tentativa de coleta que não produz resultado.
- **Interface**: instruções e botão de descoberta atualizados para refletir o mapeamento multiabas.

## Testes e limitações

24 testes unitários e simulados executados neste pacote. Testes na sessão real da plataforma e execução da interface Windows **não foram realizados aqui**. A detecção de aulas por links depende de a plataforma disponibilizar links visíveis; controles JavaScript sem links podem não aparecer. O navegador permanece dependente do login feito pelo usuário. Avaliações não são enviadas automaticamente.