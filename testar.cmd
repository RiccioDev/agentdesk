@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo [erro] A pasta .venv nao existe. Instala primeiro com:
  echo   uv venv
  echo   uv pip install -e ".[api,dev]"
  echo.
  pause
  exit /b 1
)

echo ============================================================
echo  TESTE DO AGENTDESK - modo ensaio
echo  Nao envia nada: o canal e "echo" ^(so escreve no ecra^)
echo ============================================================
echo.
echo [1/5] a criar um cliente de ensaio com 6 clientes...
".venv\Scripts\python.exe" -m agentdesk sandbox --dir sandbox
echo.
echo [2/5] a validar a configuracao desse cliente...
".venv\Scripts\python.exe" -m agentdesk validate --config sandbox\tenant.yaml
echo.
echo [3/5] o que falta para ligar...
".venv\Scripts\python.exe" -m agentdesk onboard --config sandbox\tenant.yaml
echo.
echo [4/5] quem devia receber mensagem hoje...
".venv\Scripts\python.exe" -m agentdesk plan --config sandbox\tenant.yaml
echo.
echo [5/5] a escrever os rascunhos ^(sem enviar^)...
".venv\Scripts\python.exe" -m agentdesk run --config sandbox\tenant.yaml --limite 5
echo.
echo ============================================================
echo  FIM DO TESTE.
echo.
echo  O que devia ter acontecido:
echo   - passo 4: 4 linhas "OK" e 2 linhas "BLOQ"
echo   - passo 5: "0 enviados, 3 aguardam aprovacao, 2 bloqueados"
echo.
echo  Se foi isto, o motor esta a funcionar.
echo  Nada saiu para nenhum telefone.
echo ============================================================
echo.
pause
