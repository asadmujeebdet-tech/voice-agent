@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONPATH="
if exist ".venv\voice-agent-ready-v2" del /q ".venv\voice-agent-ready-v2"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3.12 -m venv .venv
    )
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8"
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r speech.txt -c constraints.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m agent.setup init
if errorlevel 1 goto fail
if not exist "frontend\dist\index.html" (
    call Build.cmd setup
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m unittest discover -b -s tests -t .
if errorlevel 1 goto fail
>".venv\voice-agent-ready-v2" echo OK
echo Setup complete. Read README.md for credentials and voice models.
if /i not "%~1"=="first-start" pause
exit /b 0
:fail
echo Setup failed. Check CPython 3.12 x64, internet and the messages above.
pause
exit /b 1
