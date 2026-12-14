@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" py -3 -m venv .venv
if not exist "%PY%" python -m venv .venv
if not exist "%PY%" goto fail
"%PY%" -c "import sys; sys.exit(sys.version_info < (3, 10))" || goto fail
if exist .venv\robin-1.0.ok goto run
"%PY%" -m pip install -r requirements.txt || goto fail
echo ready>.venv\robin-1.0.ok
:run
if /i "%~1"=="--check" goto check
"%PY%" -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
if not errorlevel 1 exit /b 0
goto fail
:check
"%PY%" -c "import streamlit, writing, robin_skills, pypdf, workspace_ui" || goto fail
exit /b 0
:fail
echo Check Python 3.10+ and your internet connection. See the error above.
if /i not "%~1"=="--check" pause
exit /b 1
