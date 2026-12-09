@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
 echo Python 3 nao encontrado. Instale em https://www.python.org/downloads/
 pause
 exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
 echo [1/3] Preparando ambiente Python...
 %PY% -m venv .venv || goto :error
)
echo [2/3] Preparando bibliotecas...
 ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto :error
echo [3/3] Preparando navegador Chromium...
 ".venv\Scripts\python.exe" -m playwright install chromium || goto :error
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto :error
exit /b 0
:error
echo.
echo Falha ao iniciar. Copie o texto deste terminal para diagnostico.
pause
exit /b 1