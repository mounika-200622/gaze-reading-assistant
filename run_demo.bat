@echo off
REM Simulation mode: runs the whole system with no webcam and no
REM calibration. Use this if the camera misbehaves during a demo.
taskkill /IM python.exe /F >nul 2>&1
call venv\Scripts\activate.bat
start "" reading_ui\index.html
python gaze_server.py --simulate
pause
