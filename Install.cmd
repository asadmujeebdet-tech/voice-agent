@echo off
setlocal
cd /d "%~dp0"
echo === Voice Agent installer ===
where py >nul 2>nul || (echo Python launcher not found. Install 64-bit Python 3.12 first. & pause & exit /b 1)
py -3.12 --version || (echo Python 3.12 not found. & pause & exit /b 1)
where node >nul 2>nul || (echo Node.js not found. Install Node 22 first. & pause & exit /b 1)
where ollama >nul 2>nul || echo WARNING: Ollama not found. Install Ollama and run: ollama pull qwen3:4b
call Setup.cmd || exit /b 1
call Build.cmd || exit /b 1
call Health.cmd
echo.
echo Install complete. Run Start.cmd to launch Voice Agent.
pause
