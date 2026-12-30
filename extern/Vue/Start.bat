@echo off
setlocal
python "%~dp0tools\serve.py" %*
exit /b %errorlevel%
