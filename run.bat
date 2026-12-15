@echo off
cd /d "%~dp0"

rem python or the py launcher, whichever exists
set PY=python
%PY% --version >nul 2>&1 || set PY=py
%PY% --version >nul 2>&1 || goto nopython

%PY% -c "import pygame, serial" >nul 2>&1 && goto run
echo Installing pygame and pyserial (first time only)...
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto failed

:run
%PY% main.py
if errorlevel 1 pause
exit /b

:nopython
echo Python was not found.
echo Install it from https://www.python.org/downloads/
echo and check "Add python.exe to PATH" on the first screen of the installer.
pause
exit /b 1

:failed
echo Could not install pygame. Check the internet connection.
echo If Python is very new, install Python 3.12 instead.
pause
exit /b 1
