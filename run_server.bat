@echo off
REM Frees the webcam and port 8765, then starts the gaze server.
taskkill /IM python.exe /F >nul 2>&1
call venv\Scripts\activate.bat
python gaze_server.py %*
pause
