@echo off
rem Starts the app for the client demo (production-style server, DEBUG off, local only).
cd /d "%~dp0.."
call venv\Scripts\activate
call scripts\demo_env.bat
python manage.py collectstatic --noinput >nul
echo CrimeSketch-ID demo server on http://127.0.0.1:8000   database: %MONGODB_NAME%
echo Keep this window open during the demo. Press Ctrl+C to stop.
waitress-serve --listen=127.0.0.1:8000 --threads=8 config.wsgi:application
