# NEXO Acadêmico 4.2 — retomada de aulas

## Alterações
- Checkpoints persistidos automaticamente em `dados/fila_checkpoints.json` após cada aula.
- Retomada opcional na tela **Catálogo de aulas**, marcada por padrão. Pula exclusivamente aulas com status `done` (8/8 sem pendências).
- Reprocessa aulas `partial`, `failed`, `navigation_failed`, `login_required` e outras falhas.
- `dados/fila_ultimo_relatorio.json` é salvo após cada resultado, inclusive se a execução for interrompida.
- Checkpoints são específicos para URL, curso e disciplina. O relatório registra itens ignorados como `skipped_completed`.
- Adicionados cinco testes para retomada, corrupção de arquivo, separação por disciplina e interrupção.

## Atenção
- O checkpoint indica sucesso **segundo a lógica automática**, não comprova que o conteúdo da plataforma foi lido corretamente. Verifique capturas e resumos.
- Para forçar a repetição de uma aula, desmarque “Retomar automaticamente” na tela do catálogo.
- Os dados são locais, não versionados no GitHub; não copie `dados/` para repositórios.
- Persistência é realizada após cada aula; caso haja encerramento durante uma aula, ela poderá ser reprocessada.

## Validação
- 22 testes automatizados aprovados em ambiente Linux, incluindo navegador simulado.
- Sintaxe Python validada.
- Interface CustomTkinter e site autenticado não puderam ser testados neste ambiente.