@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [erro] Falta a pasta .venv. Corre primeiro o testar.cmd.
  pause
  exit /b 1
)

if not exist "sandbox\tenant.yaml" (
  echo A criar o cliente de ensaio primeiro...
  ".venv\Scripts\python.exe" -m agentdesk sandbox --dir sandbox
  echo.
)

set AGENTDESK_EDITOR_TOKEN=teste123

echo ============================================================
echo  EDITOR DO CLIENTE
echo.
echo  Abre no browser:  http://localhost:8000/api/
echo  Token de acesso:  teste123
echo.
echo  Para parar: fecha esta janela ou carrega Ctrl+C
echo ============================================================
echo.

start "" http://localhost:8000/api/
".venv\Scripts\python.exe" -m agentdesk serve --config sandbox\tenant.yaml --port 8000
