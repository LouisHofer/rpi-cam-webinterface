@echo off
REM Quick Start Script for Multimeter Web App (Windows)
REM Starts Raspberry Pi camera stream, local backend, and frontend

set RASPBERRY_HOST=dietpi.local
set RASPBERRY_IP=%RASPBERRY_HOST%
set RASPBERRY_SSH_USER=root
set RASPBERRY_SCRIPT_DIR=Documents/CAM_readIN
set RASPBERRY_SCRIPT=CAM_live_raspberry.py
set START_RASPBERRY=1
set CONFIGURE_WINDOWS_ETHERNET=1
set WINDOWS_ETHERNET_ALIAS=
set WINDOWS_ETHERNET_IP=192.168.20.85
set WINDOWS_ETHERNET_PREFIX=24
set RUN_DIR=%~dp0.run
set SCRIPT_PATH=%~f0
set SCRIPT_DIR=%~dp0

if not exist "%RUN_DIR%" mkdir "%RUN_DIR%"

if /i "%~1"=="--configure-ethernet" (
    call :configure_windows_ethernet
    exit /b %errorlevel%
)

if "%CONFIGURE_WINDOWS_ETHERNET%"=="1" (
    net session >nul 2>nul
    if errorlevel 1 (
        echo Requesting Administrator rights for Windows Ethernet configuration...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $p = Start-Process -Verb RunAs -Wait -PassThru -FilePath $env:SCRIPT_PATH -ArgumentList '--configure-ethernet' -WorkingDirectory $env:SCRIPT_DIR; exit $p.ExitCode } catch { exit 1223 }"
        if errorlevel 1 (
            echo WARNING: Ethernet configuration skipped or failed. Continuing without changing Windows network settings.
        )
    ) else (
        call :configure_windows_ethernet
        if errorlevel 1 (
            echo WARNING: Ethernet configuration failed. Continuing without changing Windows network settings.
        )
    )
    echo.
)

for /f "usebackq delims=" %%i in (`powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $ips = [System.Net.Dns]::GetHostAddresses('%RASPBERRY_HOST%') | Where-Object { $_.AddressFamily -eq 'InterNetwork' } | ForEach-Object { $_.IPAddressToString }; $linkLocal = $ips | Where-Object { $_ -like '169.254.*' } | Select-Object -First 1; if ($linkLocal) { $linkLocal } elseif ($ips) { $ips | Select-Object -First 1 } } catch { }"`) do set RASPBERRY_IP=%%i

echo.
echo  Multimeter Web App - Quick Start
echo.
echo Raspberry host: %RASPBERRY_HOST%
echo Raspberry IP:   %RASPBERRY_IP%
echo.

if "%START_RASPBERRY%"=="1" (
    echo Starting Raspberry Pi camera stream over SSH...
    echo ssh %RASPBERRY_SSH_USER%@%RASPBERRY_IP% "cd %RASPBERRY_SCRIPT_DIR%; python3 %RASPBERRY_SCRIPT%"
    start "Raspberry Camera" cmd /k ssh %RASPBERRY_SSH_USER%@%RASPBERRY_IP% "cd %RASPBERRY_SCRIPT_DIR%; python3 %RASPBERRY_SCRIPT%"
    timeout /t 20 /nobreak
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
exit /b 0

:configure_windows_ethernet
echo Configuring Windows Ethernet adapter: static %WINDOWS_ETHERNET_IP%/%WINDOWS_ETHERNET_PREFIX%...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $runDir=$env:RUN_DIR; $alias=$env:WINDOWS_ETHERNET_ALIAS; if ([string]::IsNullOrWhiteSpace($alias)) { $adapter = Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and ($_.Name -match 'Ethernet|LAN' -or $_.InterfaceDescription -match 'Ethernet|LAN|GbE|2.5G|Realtek|Intel') } | Select-Object -First 1; if (-not $adapter) { $adapter = Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and ($_.Name -match 'Ethernet|LAN') } | Select-Object -First 1 }; if (-not $adapter) { throw 'No active Ethernet adapter found. Set WINDOWS_ETHERNET_ALIAS in start.bat.' }; $alias=$adapter.Name }; Set-Content -Path (Join-Path $runDir 'windows_ethernet_alias.txt') -Value $alias; Set-NetIPInterface -InterfaceAlias $alias -AddressFamily IPv4 -Dhcp Disabled; Get-NetIPAddress -InterfaceAlias $alias -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceAlias $alias -IPAddress $env:WINDOWS_ETHERNET_IP -PrefixLength ([int]$env:WINDOWS_ETHERNET_PREFIX) | Out-Null; Set-DnsClientServerAddress -InterfaceAlias $alias -ResetServerAddresses; Write-Host ('Configured ' + $alias + ' as ' + $env:WINDOWS_ETHERNET_IP + '/' + $env:WINDOWS_ETHERNET_PREFIX)"
exit /b %errorlevel%
