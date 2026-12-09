@echo off
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "D:\Xvente\X_event"
"D:\Xvente\X_event\venv\Scripts\python.exe" manage.py expire_orders >> logs\expire_orders.log 2>&1