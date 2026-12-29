@echo off
rem Double-click this file on Windows to set up CERO (first time) and open the website.
setlocal
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe

if not exist "%PY%" (
  py -3.11 -m venv .venv
  if errorlevel 1 (
    echo.
    echo CERO needs Python 3.11. Install it from https://www.python.org/downloads/windows/ and run this file again.
    pause
    exit /b 1
  )
)
if not exist ".venv\installed.txt" (
  echo Installing packages. This happens once.
  "%PY%" -m pip install -r requirements.txt || goto failed
  echo done> ".venv\installed.txt"
)
if not exist "data\processed\msmarco_queries.jsonl" (
  echo Downloading the datasets. This happens once.
  "%PY%" -m cero prepare-data || goto failed
)
if not exist "data\index\hotpot-*.npy" (
  echo Preparing the HotpotQA search index. This happens once and takes several minutes.
  "%PY%" -m cero build-index --dataset hotpot || goto failed
)
echo.
echo CERO is starting. Your browser opens in a few seconds. Keep this window open; close it to stop CERO.
start "" cmd /c "timeout /t 8 /nobreak >nul & start http://localhost:8000"
"%PY%" -m cero serve
pause
exit /b 0

:failed
echo.
echo Something went wrong. Copy the text above and send it to Claude. Running this file again continues where it stopped.
pause
exit /b 1
