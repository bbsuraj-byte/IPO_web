@echo off
setlocal
title IPO Intelligence - Setup
cd /d "%~dp0"
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo ============================================================
echo   IPO Intelligence - one-time setup
echo   Folder: %ROOT%
echo ============================================================
echo.

rem ---------------------------------------------------------- 1. find Python
set "PY="
py -3.14 -c "import sys" >nul 2>&1 && set "PY=py -3.14"
if not defined PY py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY goto no_python

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 goto old_python
for /f "delims=" %%v in ('%PY% --version') do echo [1/5] Found %%v
echo.

rem ---------------------------------------------------------- 2. virtual environment
if exist ".venv\Scripts\python.exe" (
    echo [2/5] Python environment already exists - reusing it.
) else (
    echo [2/5] Creating Python environment in .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto failed
)
echo.

rem ---------------------------------------------------------- 3. packages
echo [3/5] Installing packages - this can take a few minutes ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet --disable-pip-version-check
".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt --disable-pip-version-check
if errorlevel 1 (
    echo.
    echo Exact package versions could not be installed on this Python.
    echo Trying the latest compatible versions instead ...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check
    if errorlevel 1 goto failed
)
echo.

rem ---------------------------------------------------------- 4. database
set "NEW_DB=0"
if not exist "data\ipo_tracker.db" set "NEW_DB=1"
echo [4/5] Preparing database and folders ...
".venv\Scripts\python.exe" -c "from database import init_db; init_db()"
if errorlevel 1 goto failed
echo       Done.
echo.

rem ---------------------------------------------------------- 5. daily schedule
echo [5/5] Daily automatic update
echo       Runs the monitor on weekdays at 8:00 AM and 5:30 PM, plus a quick
echo       subscription update every hour 10:50 AM - 3:50 PM on weekdays
echo       (the PC must be on and you must be logged in; missed runs start on next login).
choice /c YN /m "      Set up the daily schedule now"
if errorlevel 2 goto skip_task
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = '%ROOT%';" ^
  "$q = [char]34;" ^
  "$a = New-ScheduledTaskAction -Execute (Join-Path $d '.venv\Scripts\python.exe') -Argument ($q + (Join-Path $d 'daily_monitor.py') + $q) -WorkingDirectory $d;" ^
  "$t1 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 8:00am;" ^
  "$t2 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 5:30pm;" ^
  "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 30) -ExecutionTimeLimit (New-TimeSpan -Hours 2);" ^
  "Register-ScheduledTask -TaskName 'IPO Intelligence Daily Monitor' -Action $a -Trigger $t1,$t2 -Settings $s -Force | Out-Null;" ^
  "$a2 = New-ScheduledTaskAction -Execute (Join-Path $d '.venv\Scripts\python.exe') -Argument ($q + (Join-Path $d 'daily_monitor.py') + $q + ' --subscription-only') -WorkingDirectory $d;" ^
  "$t3 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 10:50am;" ^
  "$t3.Repetition = (New-ScheduledTaskTrigger -Once -At 10:50am -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Hours 5 -Minutes 5)).Repetition;" ^
  "$s2 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -WakeToRun -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30);" ^
  "Register-ScheduledTask -TaskName 'IPO Intelligence Hourly Subscription (bidding hours)' -Action $a2 -Trigger $t3 -Settings $s2 -Force | Out-Null"
if errorlevel 1 (
    echo       Could not create the scheduled tasks. You can still use the
    echo       "Run monitor now" button in the dashboard.
) else (
    echo       Scheduled tasks created: monitor 8:00 AM + 5:30 PM on weekdays,
    echo       and subscription-only every hour 10:50 AM - 3:50 PM on weekdays (closing-day trend^).
)
:skip_task
echo.

rem ---------------------------------------------------------- optional history load
if "%NEW_DB%"=="0" goto finish
echo No existing database was found, so the dashboard will start empty.
echo Loading the last 12 months of IPO history takes a while (can be 30+ minutes)
echo and is safe to stop and re-run later: .venv\Scripts\python.exe backfill_history.py
choice /c YN /m "Load 12 months of history now"
if errorlevel 2 goto finish
".venv\Scripts\python.exe" backfill_history.py

:finish
echo.
echo ============================================================
echo   Setup complete.
echo   Open the dashboard: double-click run_dashboard.bat
echo   (it opens http://localhost:8501 in your browser)
echo ============================================================
choice /c YN /m "Open the dashboard now"
if errorlevel 2 goto end
start "" "%ROOT%\run_dashboard.bat"
goto end

:no_python
echo Python was not found.
echo.
echo  1. Download Python 3.14 from https://www.python.org/downloads/windows/
echo  2. In the installer, tick "Add python.exe to PATH", then Install.
echo  3. Close this window and double-click setup.bat again.
goto end_pause

:old_python
for /f "delims=" %%v in ('%PY% --version') do echo Found %%v, but Python 3.11 or newer is required.
echo Install Python 3.14 from https://www.python.org/downloads/windows/
echo (tick "Add python.exe to PATH"), then run setup.bat again.
goto end_pause

:failed
echo.
echo Setup FAILED at the step above. Check your internet connection and run
echo setup.bat again - it continues from where it stopped.
goto end_pause

:end_pause
echo.
pause
:end
endlocal
