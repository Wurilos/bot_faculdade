# Homologação técnica — Estude Sem Fronteiras

Data: 09/12/2026  
Escopo: NEXO Acadêmico, portal acadêmico, conectividade da VPS e automação de aulas.

## Evidências verificadas

| Caso | Resultado | Evidência |
| --- | --- | --- |
| Conexão HTTPS ao portal | APROVADO | GET em `https://www.estudesemfronteiras.com/log_in/index.php` retornou HTTP 200 após redirecionar para `https://app.estudesemfronteiras.com/log_in/index.php`. |
| Estrutura pública de autenticação | APROVADO | HTML retornado com 2 formulários, 2 campos `type=password` e 2 iframes. |
| URL de login no NEXO | CORRIGIDO | O código passou a abrir diretamente o host acadêmico `app.estudesemfronteiras.com`. |
| Serviço web NEXO na VPS | APROVADO | Container `nexo-academico-web` em execução e `/healthz` respondeu HTTP 200. |
| Navegação em oito seções simuladas | APROVADO NO SIMULADOR | Suíte de 25 testes aprovada em ambiente com Chromium; não representa o portal autenticado real. |
| Sessão autenticada do aluno | NÃO REALIZADO | Nenhuma aba do portal acadêmico estava disponível no navegador conectado durante a verificação. Não houve acesso a senhas ou cookies. |
| Navegação real da grade e de aulas | PENDENTE | Requer sessão autenticada supervisionada e consentimento do titular. |
| Coleta 8/8 com inspeção do conteúdo | PENDENTE | Requer execução na aula real e checagem humana do relatório e capturas. |
| Coleta em lote das disciplinas | PENDENTE | Requer validar antes ao menos uma aula de cada estrutura encontrada. |
| Envio de provas / atividades avaliativas | NÃO HABILITADO | Não faz parte da automação permitida; respostas e submissões devem ser revisadas e confirmadas manualmente. |

## Critérios objetivos para homologação funcional

1. Usuário entra diretamente no portal acadêmico através de seu próprio navegador, sem compartilhar senha/cookies.
2. Após login, confirmar os quatro cursos disponíveis e abrir uma aula de Engenharia de Software.
3. Executar `Sincronizar aba` e `Coletar oito seções` no NEXO Windows.
4. Verificar os oito arquivos de seção: títulos, quantidade de texto útil, imagens e links sem duplicação por clique falho; confrontar com a tela original.
5. Inspecionar `pendencias.txt`, `manifesto.json` e `diagnostico.json`; **não aceitar** falso sucesso se houver seções vazias ou duplicadas.
6. Importar as seções aprovadas no NEXO Web e conferir resumo, persistência após reinício e histórico.
7. Repetir com outros modelos de aula, depois habilitar automação mais ampla com supervisão e limites.

## Observações

- Este documento comprova **homologação parcial**; não comprova coleta real de aulas protegidas por login.
- O host da página de login mudou por redirecionamento público, mas esse fato não garante estabilidade futura da plataforma.
- Não armazenar credenciais, histórico de sessão, capturas privadas ou materiais pessoais no GitHub.

## Evidências novas fornecidas pelo usuário — fluxo pós-login

Os prints documentam esta sequência de navegação:

1. Autenticação inicial; em determinados acessos, o portal exige código entregue via WhatsApp. A confirmação deve ser feita manualmente pelo aluno.
2. `/log_in/indicacao.php`: indicação de amigos, com botão `Ir para meus cursos` e formulário de terceiros que não deve ser enviado pelo robô.
3. `/log_in/my_courses.php`: janela de avaliação institucional (`Agora não`), aviso de bolsa e modal `NOVIDADE!`. São avisos opcionais, não avaliações acadêmicas.
4. Lista **Meus cursos**, contendo as quatro pós-graduações, com ação **Iniciar aulas**.
5. `/log_in/oferece_certificado_parcial.php`: anúncio de certificados extras, com `Ir para minhas aulas`.
6. `/log_in/start_lessons_pos.php`: lista de disciplinas de Engenharia de Software, com **Aulas** (verde) e **Avaliação** (azul), que deve permanecer fora da automação.

O motor do Windows agora distingue essas páginas apesar de estarem sob `/log_in/`, onde antes rejeitava incorretamente a coleta. Fechamento de modais está limitado a diálogos opcionais reconhecidos e seus botões `Agora não`, `Fechar` ou X do cabeçalho, nunca `Enviar avaliação`.

**Importante:** o screenshot inclui também `GERENCIAMENTO DE PROJETOS` e `GERÊNCIA DE CONFIGURAÇÃO` (esta última aparenta estar desabilitada). A grade local de 9 disciplinas ainda não foi reconciliada com a lista efetiva do portal; essa reconciliação exige navegação autenticada e não deve criar aulas desconhecidas.

### Verificação pós-ajuste
- Suíte completa de 27 testes automatizados, incluindo Playwright com Chromium: **27/27 aprovados**.
- **Não** comprova teste autenticado do site real; os novos testes validam rotas observadas e um modal representativo em HTML simulado.
