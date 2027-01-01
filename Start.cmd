@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONPATH="
if not exist ".venv\Scripts\python.exe" goto setup
if exist ".venv\voice-agent-ready-v2" goto launch
:setup
echo First start. Installing Python dependencies and running checks...
call Setup.cmd first-start
if errorlevel 1 exit /b 1
:launch
call :ensure_frontend
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m agent.launch
set "RESULT=%errorlevel%"
pause
exit /b %RESULT%

:ensure_frontend
set "BUILD_FRONTEND=0"
if not exist "frontend\dist\index.html" set "BUILD_FRONTEND=1"
if "%BUILD_FRONTEND%"=="0" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$built=(Get-Item 'frontend\dist\index.html').LastWriteTimeUtc; $paths=@('frontend\src','frontend\public','frontend\package.json','frontend\package-lock.json'); $newer=Get-ChildItem -Path $paths -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTimeUtc -gt $built } | Select-Object -First 1; if($newer){exit 1}"
  if errorlevel 1 set "BUILD_FRONTEND=1"
)
if "%BUILD_FRONTEND%"=="1" (
  echo Frontend is missing or out of date. Building the local UI...
  where npm >nul 2>&1
  if errorlevel 1 (
    echo Node.js and npm are required to build the frontend.
    exit /b 1
  )
  pushd frontend
  call npm ci
  if errorlevel 1 (
    popd
    exit /b 1
  )
  call npm run build
  set "BUILD_RESULT=!errorlevel!"
  popd
  if not "!BUILD_RESULT!"=="0" exit /b !BUILD_RESULT!
)
exit /b 0
