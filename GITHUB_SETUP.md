# Repositório privado NEXO Acadêmico

1. No GitHub crie um repositório **Private**, chamado `nexo-academico`, sem README inicial.
2. Abra o PowerShell nesta pasta e execute:

```powershell
git init
git branch -M main
git add .
git commit -m "feat: painel NEXO Academico v3.2"
git remote add origin https://github.com/Wurilos/nexo-academico.git
git push -u origin main
```

A URL só funcionará após criar o repositório. Se o Git pedir autenticação, use o fluxo seguro Git Credential Manager; não cole tokens no código.

## Proteção

O `.gitignore` impede o versionamento usual de `dados/`, perfis Chromium, arquivos de ambiente e logs. Confirme sempre `git status` antes de `git add .`.

## Situação do software

As quatro páginas têm navegação e ações locais, mas **a coleta na plataforma não está homologada** e a IA não está integrada. O teste CI verifica apenas sintaxe.