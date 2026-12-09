@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>&1
if errorlevel 1 (
 echo ERRO: Git nao encontrado. Instale Git for Windows em https://git-scm.com/downloads/win
 pause
 exit /b 1
)
echo O repositorio remoto e PUBLICO. Nao publique informacoes particulares.
echo Apenas codigo e documentacao serao incluidos.
choice /c SN /m "Deseja continuar a publicacao"
if errorlevel 2 exit /b 0
if not exist .git git init
git branch -M main
git remote get-url origin >nul 2>&1
if errorlevel 1 (git remote add origin https://github.com/Wurilos/bot_faculdade.git) else (git remote set-url origin https://github.com/Wurilos/bot_faculdade.git)
git fetch origin main
if errorlevel 1 (
 echo ERRO: sem acesso ao repositorio. Verifique a autenticacao no GitHub.
 pause
 exit /b 1
)
git status --porcelain >nul
REM versionar arquivos permitidos explicitamente, evitando qualquer dado privado
git add README.md .gitignore GITHUB_SETUP.md RELEASE_*.md requirements.txt INICIAR_WINDOWS.bat app.py engine.py tests .github PUBLICAR_GITHUB_WINDOWS.bat
if errorlevel 1 (echo ERRO: falha ao adicionar arquivos & pause & exit /b 1)
git commit -m "feat: NEXO Academico v4.3 code and tests"
if errorlevel 1 (echo ERRO: nao foi possivel criar commit. Verifique nome e email do Git. & pause & exit /b 1)
git pull --rebase origin main
if errorlevel 1 (echo ERRO: conflito com o README inicial. Nao execute push ate resolver. & pause & exit /b 1)
git push -u origin main
if errorlevel 1 (echo ERRO: publicacao nao concluida. & pause & exit /b 1)
echo Publicacao concluida: https://github.com/Wurilos/bot_faculdade
pause