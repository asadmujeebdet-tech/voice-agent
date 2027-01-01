@echo off
setlocal
cd /d "%~dp0frontend"
call npm ci --no-fund --no-audit
if errorlevel 1 goto fail
call npm run build
if errorlevel 1 goto fail
echo Build complete.
if /i not "%~1"=="setup" pause
exit /b 0
:fail
echo Build failed. Check Node 24 LTS and npm.
if /i not "%~1"=="setup" pause
exit /b 1
