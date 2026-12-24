@echo off
rem 店內電腦：執行辨識程式，結束或當掉 20 秒後自動重啟
cd /d C:\xmoto-queue\counter
:loop
for %%A in (store_counter.log) do if %%~zA GTR 10000000 move /Y store_counter.log store_counter.old.log >nul
venv\Scripts\python.exe store_counter.py --config store-config.json >nul 2>&1
timeout /t 20 /nobreak >nul
goto loop
