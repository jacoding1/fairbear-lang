@echo off
rem Run Fairbear on Windows without installing:  fairbear run hello.farrin
where py >nul 2>nul && (py -3 "%~dp0fairbear.py" %* & exit /b %errorlevel%)
python "%~dp0fairbear.py" %*
exit /b %errorlevel%
