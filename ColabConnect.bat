@echo off
rem Lance CyColabConnect (interface web + serveur MCP) sur http://127.0.0.1:8420
cd /d "%~dp0"
if not exist "frontend\dist\index.html" (
  echo Construction de l'interface...
  pushd frontend
  call npm install || exit /b 1
  call npm run build || exit /b 1
  popd
)
uv run --directory backend colabconnect serve %*
exit /b %ERRORLEVEL%
