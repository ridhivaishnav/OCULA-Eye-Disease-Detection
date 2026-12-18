@echo off
title OCULA - Eye Disease Detection System
color 0b

echo =====================================================================
echo                OCULA - EYE DISEASE DETECTION ENGINE
echo =====================================================================
echo.

chcp 65001 >nul 2>&1
set PYTHONIOENCODING=utf-8
set PYTHONLEGACYWINDOWSSTDIO=0

set "ROOT_DIR=%~dp0"
if exist "%ROOT_DIR%app\server.py" goto found_server

echo [ERROR] Could not locate app\server.py in "%ROOT_DIR%"
pause
exit /b 1

:found_server
cd /d "%ROOT_DIR%"
echo Project Folder: "%ROOT_DIR%"

echo Freeing port 8501 if previously occupied...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8501 ^| findstr LISTENING') do taskkill /f /pid %%a >nul 2>nul
timeout /t 1 /nobreak >nul 2>&1

set "PY_CMD="
if exist "%ROOT_DIR%venv\Scripts\python.exe" set "PY_CMD=%ROOT_DIR%venv\Scripts\python.exe"
if not defined PY_CMD if exist "C:\Users\admin\AppData\Local\Programs\Python\Python311\python.exe" set "PY_CMD=C:\Users\admin\AppData\Local\Programs\Python\Python311\python.exe"
if not defined PY_CMD where python >nul 2>nul && set "PY_CMD=python"
if not defined PY_CMD where py >nul 2>nul && set "PY_CMD=py"

if defined PY_CMD goto found_python

echo [ERROR] Python was not found. Please ensure Python is installed.
pause
exit /b 1

:found_python
echo Python interpreter: %PY_CMD%
echo.
echo =====================================================================
echo  Starting OCULA Server at http://localhost:8501
echo  Please wait... Your browser will open as soon as the server is ready!
echo =====================================================================
echo.

"%PY_CMD%" app\server.py

if %errorlevel% neq 0 goto app_error
exit /b 0

:app_error
echo.
echo [ERROR] Application stopped or encountered an error.
pause
exit /b 1
