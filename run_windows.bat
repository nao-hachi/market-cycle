@echo off
setlocal
chcp 65001 > nul
cd /d "%~dp0"
echo ============================================
echo Market Cycle - start
echo ============================================
if not exist ".venv\Scripts\python.exe" (
    echo Creating local Python environment...
    py -3.12 -m venv .venv
    if errorlevel 1 goto :failed
)
if not exist ".venv\installed.ok" (
    echo Installing required libraries...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
    type nul > ".venv\installed.ok"
)
echo.
echo Open http://localhost:8502 in your browser.
echo Keep this black window OPEN while using the app.
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8502 --server.address 127.0.0.1
if errorlevel 1 goto :failed
goto :done
:failed
echo.
echo Something failed. Please capture the ERROR lines.
:done
pause
