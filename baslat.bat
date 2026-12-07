@echo off
chcp 65001 >nul
title Akademik Ofis - Cift Akisli Baslatici
if not exist ".venv\Scripts\python.exe" (
    python main.py --flow menu
) else (
    .venv\Scripts\python.exe main.py --flow menu
)
pause
