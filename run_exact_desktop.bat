@echo off
setlocal EnableExtensions EnableDelayedExpansion

set "ROOT=%~dp0"
set "URL=http://localhost:8080/index.html"
set "PORT=8080"
set "TITLE=SLOPE_LOCAL_SERVER_8080"
set "BROWSER="

for %%P in (
  "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
  "%LocalAppData%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%LocalAppData%\Google\Chrome\Application\chrome.exe"
) do (
  if exist "%%~P" (
    set "BROWSER=%%~P"
    goto :found_browser
  )
)

echo Could not find Edge or Chrome.
echo Install one of them, then run this file again.
exit /b 1

:found_browser
for /f "tokens=5" %%A in ('netstat -ano ^| findstr /R /C:":%PORT% .*LISTENING"') do (
  tasklist /FI "PID eq %%A" | find /I "python.exe" >nul
  if not errorlevel 1 goto :server_ready
)

start "%TITLE%" /min cmd /c "cd /d "%ROOT%" && python -m http.server %PORT%"
timeout /t 2 /nobreak >nul

:server_ready
start "" "%BROWSER%" --app="%URL%" --window-size=1280,720 --disable-features=msExperimentalScrolling
exit /b 0

