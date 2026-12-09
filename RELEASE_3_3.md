# NEXO Acadêmico v3.3 — Catálogo de aulas

## O que mudou
- Quinta página funcional: **Catálogo de aulas**.
- Botão **Mapear página atual**: extrai apenas links visíveis da aba da plataforma já autenticada, incluindo links em frames acessíveis.
- Seleção de link no painel e botão **Abrir link selecionado**.
- Catálogo persistente local em `dados/catalogo_aulas.json` (não incluído no Git).
- Bloqueio de endereços externos e de textos associados a ações de envio, prova, compra e exclusão.
- Testes unitários do filtro de endereços e catálogo; CI GitHub Actions com testes.

## Uso
1. Execute `INICIAR_WINDOWS.bat` e abra o navegador.
2. Faça login manualmente na plataforma e navegue até a página com a **grade de aulas/disciplinas**.
3. No painel, abra **Catálogo de aulas** e clique em **Mapear página atual**.
4. Escolha o link identificado e clique em **Abrir link selecionado no navegador**.
5. Vá para **Coleta de aulas**, escolha a disciplina e faça a coleta da aula aberta.

## Limitações verificadas
- O catálogo só enxerga links presentes e visíveis na página/frame atual. Itens de menus feitos inteiramente em JavaScript sem links ainda não são catalogados.
- O sistema não percorre sozinho todas as disciplinas. O passo de mapear ainda depende de estar na grade correta.
- A coleta das oito seções não foi validada contra uma sessão real autenticada.
- Resumos continuam extrativos, sem LLM/visão multimodal.
- Aulas não são concluídas, atividades não são enviadas, e nenhum captcha é contornado.
- A interface Windows não foi validada em computador Windows nesta execução. O teste automatizado verifica a lógica isolada e a sintaxe do projeto.

## Segurança
`dados/`, o perfil do navegador, tokens, cookies, relatórios e resumos do aluno não devem ser commitados. Use um repositório privado. Revise especialmente arquivos de diagnóstico antes de compartilhá-los.