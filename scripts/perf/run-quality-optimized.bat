@echo off
REM ============================================================
REM  Retrieval-quality benchmark - OPTIMIZED / after-tuning run
REM  Mirrors the committed baseline: top_k=5, --no-chat,
REM  ks http://localhost:8080  /  mas http://localhost:8000
REM  Requires the Horus stack to be running (docker up).
REM  Output: scripts\perf\results-archive\quality-optimized-*.json
REM ============================================================
setlocal
cd /d "%~dp0\..\.."

REM Find a usable Python: project venv -> py launcher -> python
set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY ( where py     >nul 2>nul && set "PY=py" )
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo [ERROR] No Python interpreter found on PATH ^(tried .venv, py, python^).
  echo Open the terminal where you normally run the project and use:
  echo     python scripts\perf\quality-benchmark.py --label optimized --no-chat
  pause & exit /b 1
)

echo Using interpreter: %PY%
echo Ensuring httpx is available...
%PY% -m pip install --quiet httpx

echo Running retrieval-quality benchmark (label: optimized)...
%PY% scripts\perf\quality-benchmark.py --label optimized --no-chat
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo DONE. New file in scripts\perf\results-archive\  -^>  quality-optimized-*.json
) else (
  echo [FAILED] exit %RC%. Is the stack running and is localhost:8080 reachable?
  echo Copy the lines above and send them to Claude.
)
echo.
pause
endlocal
