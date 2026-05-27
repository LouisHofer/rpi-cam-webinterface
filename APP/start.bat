@echo off
REM Quick Start Script for Multimeter Web App (Windows)
REM Starts Raspberry Pi camera stream, local backend, and frontend

set RASPBERRY_IP=dietpi.local
set RASPBERRY_SSH_USER=root
set RASPBERRY_SCRIPT_DIR=Documents/CAM_readIN
set RASPBERRY_SCRIPT=CAM_live_raspberry.py
set START_RASPBERRY=1

echo.
echo ======================================
echo  Multimeter Web App - Quick Start
echo ======================================
echo.

if "%START_RASPBERRY%"=="1" (
    echo Starting Raspberry Pi camera stream over SSH...
    echo ssh %RASPBERRY_SSH_USER%@%RASPBERRY_IP% "cd %RASPBERRY_SCRIPT_DIR%; python3 %RASPBERRY_SCRIPT%"
    start "Raspberry Camera" cmd /k ssh %RASPBERRY_SSH_USER%@%RASPBERRY_IP% "cd %RASPBERRY_SCRIPT_DIR%; python3 %RASPBERRY_SCRIPT%"
    timeout /t 15 /nobreak
)

REM Start Backend in new window
echo Starting Backend (Flask on :5000)...
start "Backend" cmd /k "set CAMERA_STREAM_URL=http://%RASPBERRY_IP%:8080/stream&& set CAMERA_FPS_URL=http://%RASPBERRY_IP%:8080/set_fps&& cd /d ""%~dp0server"" && python backend.py"

REM Wait a moment
timeout /t 2 /nobreak

REM Start Frontend in new window
echo Starting Frontend (React on :3000)...
start "Frontend" cmd /k "set VITE_STREAM_URL=http://%RASPBERRY_IP%:8080/stream&& set VITE_FRAME_URL=http://%RASPBERRY_IP%:8080/frame.jpg&& cd /d ""%~dp0client"" && npm run dev"

echo.
echo Done! 
echo  - Raspberry: http://%RASPBERRY_IP%:8080/stream
echo  - Backend:  http://localhost:5000
echo  - Frontend: http://localhost:3000
echo.
echo Close the terminal windows to stop the services.
pause
