@echo off
setlocal
rem Let the generator resolve the project's engine independently of Python.
where python >nul 2>nul
if not errorlevel 1 goto system_python
where py >nul 2>nul
if not errorlevel 1 goto python_launcher
echo Error: Python 3 was not found. Install Python 3 or add it to PATH.
set "NDISPLAY_RESULT=1"
goto finish

:python_launcher
py -3 "%~dp0generate_config.py" %*
set "NDISPLAY_RESULT=%errorlevel%"
goto finish

:system_python
python "%~dp0generate_config.py" %*
set "NDISPLAY_RESULT=%errorlevel%"

:finish
if not "%NDISPLAY_RESULT%"=="0" pause
exit /b %NDISPLAY_RESULT%
