@echo off
rem Refreshes the live NBA snapshot and pushes it to GitHub so Streamlit Cloud picks it up.
cd /d "%~dp0"
echo ===== %date% %time% ===== >> refresh_log.txt

git pull --rebase --autostash >> refresh_log.txt 2>&1
nba_env\Scripts\python.exe update_live_snapshot.py >> refresh_log.txt 2>&1
if errorlevel 1 (
    echo Snapshot update failed, nothing pushed. >> refresh_log.txt
    exit /b 1
)

git add data/live >> refresh_log.txt 2>&1
git diff --cached --quiet
if not errorlevel 1 (
    echo No new data since last snapshot. >> refresh_log.txt
    exit /b 0
)

git commit -m "Update live snapshot" >> refresh_log.txt 2>&1
git push >> refresh_log.txt 2>&1
echo Done. >> refresh_log.txt
