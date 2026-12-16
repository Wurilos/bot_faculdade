# NEXO Acadêmico — integração SAGAH

Fluxo identificado nos prints do portal:

1. Autenticação manual (incluindo código recebido pelo WhatsApp, quando solicitado).
2. Meus cursos → Iniciar aulas → Aulas (verde) → título da aula.
3. A página `assistirAulaSagah.php` oferece o botão “Clique aqui para abrir o conteúdo”.
4. O leitor oficial, `https://metropolitanasp.grupoa.education/sagah/object/default/<id>`, apresenta oito seções.

O coletor local, quando o usuário seleciona um link no catálogo ou fila, segue apenas o botão da página intermediária conhecida. A seleção é vinculada à aba resultante, inclusive quando a aula abre na mesma aba. Uma aba SAGAH antiga nunca substitui uma nova aula que não abriu. O coletor não envia respostas nem aciona avaliações; a autenticação e qualquer verificação permanecem manuais.

## Teste com a conta real

No aplicativo Windows, abra **Coleta de aulas → Abrir navegador**, autentique-se manualmente, acesse uma aula, abra o conteúdo e use **Sincronizar aba → Iniciar coleta** no modo Aula completa. Acesse **Arquivos e resumos** para conferir o resultado. Para a fila, expanda as disciplinas no portal, sincronize o catálogo e selecione apenas os títulos desejados.

Os testes automatizados usam conteúdo fictício e navegação interceptada, sem credenciais. Eles não comprovam a renderização dos livros, imagens ou vídeos reais do SAGAH. O resumo preliminar local é extrativo; a biblioteca Web continua requerendo importação do material coletado, até existir integração autorizada entre o coletor local e a VPS.
