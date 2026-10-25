@echo off
rem ONE-TIME setup for a client demo: creates the client's login in a separate demo database.
cd /d "%~dp0.."
call venv\Scripts\activate
call scripts\demo_env.bat
echo Demo database: %MONGODB_NAME%     Demo media folder: %MEDIA_ROOT%
echo.
python manage.py collectstatic --noinput
echo.
echo Choose the CLIENT's password (min 8 characters). Send it to them separately from the link.
python manage.py create_admin --username client --role operator
echo.
echo Done. Now open two windows: scripts\demo_server.bat  and  scripts\demo_tunnel.bat
pause
