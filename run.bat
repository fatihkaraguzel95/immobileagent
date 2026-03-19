@echo off
where python >nul 2>&1
if %ERRORLEVEL%==0 (
    python main.py %*
) else (
    py main.py %*
)
pause
