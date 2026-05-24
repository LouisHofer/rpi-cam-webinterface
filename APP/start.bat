@echo off
REM Quick Start Script for Multimeter Web App (Windows)
REM Runs both backend and frontend

echo.
echo ======================================
echo  Multimeter Web App - Quick Start
echo ======================================
echo.

REM Start Backend in new window
echo Starting Backend (Flask on :5000)...
start "Backend" python backend.py

REM Wait a moment
timeout /t 2 /nobreak

REM Start Frontend in new window
echo Starting Frontend (React on :3000)...
cd frontend
start "Frontend" npm run dev

echo.
echo Done! 
echo  - Backend:  http://localhost:5000
echo  - Frontend: http://localhost:3000
echo.
echo Close the terminal windows to stop the services.
pause
