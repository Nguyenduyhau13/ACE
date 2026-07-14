@echo off
echo ============================================
echo   ACE-MATH System Startup
echo   Khoa luan 2026 - Math Reasoning AI
echo ============================================
echo.

REM Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python chua duoc cai dat!
    pause
    exit /b 1
)

REM Install dependencies
echo [1/4] Cai dat thu vien Python...
cd /d "%~dp0backend"
pip install flask flask-cors python-dotenv --quiet
echo     Done!

REM Create .env if not exists
if not exist ".env" (
    echo [2/4] Tao file .env...
    copy ".env.example" ".env" >nul
    echo     Done!
) else (
    echo [2/4] File .env da ton tai
)

REM Kill any old process on port 5000
echo [3/4] Don dep he thong (Giai phong cong 5000)...
FOR /F "tokens=5" %%a IN ('netstat -aon ^| find ":5000 " ^| find "LISTENING"') DO taskkill /F /PID %%a >nul 2>&1
timeout /t 1 /nobreak >nul
echo     Done!

REM Start server
echo [4/4] Khoi dong server...
echo.
echo ============================================
echo   Server: http://localhost:5000
echo   Mo trinh duyet va truy cap dia chi tren
echo   Nhan Ctrl+C de dung server
echo ============================================
echo.
python app.py
pause
