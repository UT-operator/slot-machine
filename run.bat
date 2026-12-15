@echo off
chcp 65001 >nul
cd /d "%~dp0"
python --version >nul 2>&1
if errorlevel 1 (
    echo Python이 없습니다. https://www.python.org/downloads/ 에서 설치하고
    echo 설치 첫 화면의 "Add python.exe to PATH"를 체크한 뒤 다시 실행하세요.
    pause
    exit /b 1
)
python -c "import pygame, serial" >nul 2>&1 || python -m pip install -r requirements.txt
python main.py
if errorlevel 1 pause
