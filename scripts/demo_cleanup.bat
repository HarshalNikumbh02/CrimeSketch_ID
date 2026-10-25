@echo off
rem After the demo: deletes the DEMO database and demo media folder (refuses anything not named "demo").
cd /d "%~dp0.."
call venv\Scripts\activate
call scripts\demo_env.bat
python manage.py reset_demo
pause
