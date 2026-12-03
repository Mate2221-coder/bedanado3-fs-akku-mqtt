@echo off
cd /d %~dp0
start "broker" .venv\Scripts\python.exe broker.py
timeout /t 2 /nobreak >nul
start "feldolgozo" .venv\Scripts\python.exe feldolgozo.py
start "muszerfal" .venv\Scripts\python.exe muszerfal.py
timeout /t 1 /nobreak >nul
start "szimulator" .venv\Scripts\python.exe szimulator.py
timeout /t 3 /nobreak >nul
start http://127.0.0.1:5000/
