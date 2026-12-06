@echo off
chcp 65001 >nul
echo ==========================================================
echo   7/24 Otonom Akademik Sanal Arastirma Ofisi v3 Baslatiliyor
echo ==========================================================
pip install -r requirements.txt --quiet
python office_server.py
pause
