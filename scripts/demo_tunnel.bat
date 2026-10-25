@echo off
rem Makes the demo reachable over HTTPS with a temporary Cloudflare quick tunnel (no account needed).
where cloudflared >nul 2>nul
if errorlevel 1 (
  echo cloudflared is not installed. Run this once, then open a NEW window:
  echo     winget install --id Cloudflare.cloudflared
  pause
  exit /b 1
)
echo Share the https://....trycloudflare.com address printed below with your client.
echo The address changes every time you start this. Close this window to switch it OFF.
cloudflared tunnel --url http://127.0.0.1:8000
