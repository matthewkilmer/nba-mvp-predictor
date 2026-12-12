### RUN THIS ON YOUR OWN COMPUTER TO REFRESH THE LIVE-DATA SNAPSHOT USED BY THE STREAMLIT CLOUD APP
### usage (from the project root):  nba_env\Scripts\python.exe update_live_snapshot.py
### then commit and push data/live/ so the cloud app picks it up

import os
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(ROOT_DIR, 'src'))
from live import fetch_live_data, save_snapshot, get_current_season

SNAPSHOT_PATH = os.path.join(ROOT_DIR, 'data', 'live', 'snapshot.pkl')

season = get_current_season()
print(f'Pulling {season - 1}-{str(season)[-2:]} season stats from NBA.com...')
player_raw, team_raw = fetch_live_data(season, retries=3, timeout=60)
save_snapshot(SNAPSHOT_PATH, player_raw, team_raw)

games = int(round((team_raw['W'] + team_raw['L']).mean()))
print(f'Saved {len(player_raw)} players / {len(team_raw)} teams (~{games} games played) to data/live/')
print('Next: git add data/live && git commit -m "Update live snapshot" && git push')