@echo off
REM Stop Script for Multimeter Web App (Windows)
REM Stops frontend, backend, and Raspberry Pi camera SSH session started by start.bat

set RASPBERRY_IP=dietpi.local
set RASPBERRY_SSH_USER=root
set CONFIGURE_WINDOWS_ETHERNET=1
set WINDOWS_ETHERNET_ALIAS=
set WINDOWS_ETHERNET_IP=192.168.20.85
set RUN_DIR=%~dp0.run
set SCRIPT_PATH=%~f0
set SCRIPT_DIR=%~dp0

if /i "%~1"=="--reset-ethernet" (
    call :reset_windows_ethernet
    exit /b %errorlevel%
)

echo.
echo  Multimeter Web App - Stop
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

if "%CONFIGURE_WINDOWS_ETHERNET%"=="1" (
    net session >nul 2>nul
    if errorlevel 1 (
        echo Requesting Administrator rights to reset Windows Ethernet to DHCP...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $p = Start-Process -Verb RunAs -Wait -PassThru -FilePath $env:SCRIPT_PATH -ArgumentList '--reset-ethernet' -WorkingDirectory $env:SCRIPT_DIR; exit $p.ExitCode } catch { exit 1223 }"
        if errorlevel 1 (
            echo WARNING: DHCP reset skipped or failed. Reset the Ethernet adapter manually if needed.
        )
    ) else (
        call :reset_windows_ethernet
        if errorlevel 1 (
            echo WARNING: DHCP reset failed. Reset the Ethernet adapter manually if needed.
        )
    )
)

echo.
echo Done.
pause
exit /b 0

:reset_windows_ethernet
echo Resetting Windows Ethernet adapter to DHCP...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $runDir=$env:RUN_DIR; $alias=$env:WINDOWS_ETHERNET_ALIAS; $aliasFile=Join-Path $runDir 'windows_ethernet_alias.txt'; if ([string]::IsNullOrWhiteSpace($alias) -and (Test-Path $aliasFile)) { $alias=(Get-Content $aliasFile -ErrorAction Stop | Select-Object -First 1) }; if ([string]::IsNullOrWhiteSpace($alias)) { $adapter = Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and ($_.Name -match 'Ethernet|LAN' -or $_.InterfaceDescription -match 'Ethernet|LAN|GbE|2.5G|Realtek|Intel') } | Select-Object -First 1; if (-not $adapter) { $adapter = Get-NetAdapter | Where-Object { $_.Name -match 'Ethernet|LAN' } | Select-Object -First 1 }; if (-not $adapter) { throw 'No Ethernet adapter found. Set WINDOWS_ETHERNET_ALIAS in stop.bat.' }; $alias=$adapter.Name }; Get-NetIPAddress -InterfaceAlias $alias -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.PrefixOrigin -eq 'Manual' -or $_.IPAddress -eq $env:WINDOWS_ETHERNET_IP } | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue; Set-NetIPInterface -InterfaceAlias $alias -AddressFamily IPv4 -Dhcp Enabled; Set-DnsClientServerAddress -InterfaceAlias $alias -ResetServerAddresses; ipconfig /renew $alias | Out-Null; if (Test-Path $aliasFile) { Remove-Item $aliasFile -Force }; Write-Host ('Reset ' + $alias + ' to DHCP')"
exit /b %errorlevel%
