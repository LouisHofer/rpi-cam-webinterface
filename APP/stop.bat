@echo off
REM Stop Script for Multimeter Web App (Windows)
REM Stops frontend, backend, and Raspberry Pi camera SSH session started by start.bat

set RASPBERRY_IP=dietpi.local
set RASPBERRY_SSH_USER=root

echo.
echo ======================================
echo  Multimeter Web App - Stop
echo ======================================
echo.

echo Stopping frontend on port 3000...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":3000" ^| findstr "LISTENING"') do (
    taskkill /f /pid %%a >nul 2>nul
)

echo Stopping backend on port 5000...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5000" ^| findstr "LISTENING"') do (
    taskkill /f /pid %%a >nul 2>nul
)

echo Stopping local start windows...
taskkill /f /fi "WINDOWTITLE eq Frontend*" /t >nul 2>nul
taskkill /f /fi "WINDOWTITLE eq Backend*" /t >nul 2>nul
taskkill /f /fi "WINDOWTITLE eq Raspberry Camera*" /t >nul 2>nul

echo Stopping local SSH session to Raspberry...
for /f "tokens=2 delims=," %%a in ('tasklist /v /fo csv ^| findstr /i "ssh %RASPBERRY_SSH_USER%@%RASPBERRY_IP%"') do (
    taskkill /f /pid %%~a /t >nul 2>nul
)

echo Requesting Raspberry camera process stop...
ssh %RASPBERRY_SSH_USER%@%RASPBERRY_IP% "pkill -f CAM_live_raspberry.py" >nul 2>nul

echo.
echo Done.
pause
