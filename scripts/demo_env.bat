@echo off
rem Settings for a client demo. They apply to THIS window only and override .env.
rem Separate database + media folder so none of your own test data is shared with the client.
set DEBUG=False
set ALLOWED_HOSTS=localhost,127.0.0.1,.trycloudflare.com
set CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com
set BEHIND_PROXY=True
set MONGODB_NAME=crimesketch_demo
set MEDIA_ROOT=%CD%\media_demo
rem YOLO is copyleft-licensed; the demo uses YuNet (falls back to Haar if the model is missing).
set FACE_DETECTOR=yunet
