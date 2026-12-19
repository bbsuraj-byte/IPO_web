@echo off
rem New React + Material UI dashboard, served by the FastAPI backend on http://127.0.0.1:8000
rem (the Streamlit dashboard, run_dashboard.bat, keeps working on port 8501).
cd /d "%~dp0"
if not exist "web\dist\index.html" (
  echo The web app is not built yet. Build it once with:  cd web  then  npm install  and  npm run build
  echo ^(Node.js is needed only for building; a portable copy can live in tools\node^).
  pause
  exit /b 1
)
start "" /min cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn api.main:app --host 127.0.0.1 --port 8000
