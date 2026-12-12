### THIS SCRIPT CONTAINS FUNCTIONS FOR LIVE (IN-SEASON) MVP PREDICTIONS USED IN THE STREAMLIT APP

# import libraries
import os
import time
from datetime import datetime

import numpy as np
import pandas as pd
from nba_api.stats.endpoints import leaguedashplayerstats, leaguedashteamstats

# the 18 features the model was trained on (order matters)
FEATURES = ['PTS', 'REB', 'AST', 'STL', 'BLK', 'MIN', 'GP',
            'FG_PCT', 'FG3_PCT', 'FT_PCT', 'PLUS_MINUS',
            'W_PCT', 'TEAM_W', 'PTS_RANK', 'AST_RANK',
            'REB_RANK', 'PLUS_MINUS_RANK', 'W_RANK']

# same eligibility rules used in training: 50+ games (of 82) and 20+ mpg
FULL_SEASON_GAMES = 82
MIN_GAME_FRACTION = 50 / FULL_SEASON_GAMES
MIN_MPG = 20

# define a function to find the season we are currently in (project convention: season = ending year)
def get_current_season(today=None):

    today = today or datetime.now()

    # season starts in october, so oct-dec belongs to the season that ends next calendar year
    return today.year + 1 if today.month >= 10 else today.year


# define a function to make an nba_api season string, e.g. 2027 -> '2026-27'
def season_to_str(season):
    return f'{season - 1}-{str(season)[-2:]}'


# define a function to pull raw current-season data from nba_api (totals mode, same as training)
def fetch_live_data(season, retries=3, timeout=60):

    season_str = season_to_str(season)

    last_error = None
    for attempt in range(retries):
        try:
            player_raw = leaguedashplayerstats.LeagueDashPlayerStats(
                season=season_str, timeout=timeout
            ).get_data_frames()[0]

            time.sleep(1)

            team_raw = leaguedashteamstats.LeagueDashTeamStats(
                season=season_str, timeout=timeout
            ).get_data_frames()[0]

            return player_raw, team_raw

        except Exception as e:
            last_error = e
            time.sleep(2 * (attempt + 1))

    raise RuntimeError(f'Could not reach the NBA stats API: {last_error}')


# define a function to turn raw nba_api tables into the exact feature set the model expects
def build_live_features(player_raw, team_raw, project_to_full_season=True):

    # one row per team: record, win pct, rank, and games played so far
    teams = team_raw[['TEAM_ID', 'TEAM_NAME', 'W', 'L', 'W_PCT', 'W_RANK']].copy()
    teams = teams.rename(columns={'W': 'TEAM_W', 'L': 'TEAM_L'})
    teams['TEAM_GP'] = teams['TEAM_W'] + teams['TEAM_L']

    # merge on TEAM_ID (more reliable than abbreviations, handles relocations/renames)
    df = player_raw.merge(teams, on='TEAM_ID', how='left', suffixes=('_p', ''))

    # games played so far by the team, used to measure how far into the season we are
    df = df[df['TEAM_GP'] > 0].copy()

    # apply the same eligibility filter as training, but relative to games played so far
    # (50 of 82 games = 61% of the team's games)
    df = df[(df['GP'] / df['TEAM_GP'] >= MIN_GAME_FRACTION) &
            (df['MIN'] / df['GP'] >= MIN_MPG)].copy()

    # convert totals to per game stats and round like notebook 02 did
    for col in ['MIN', 'PTS', 'AST', 'REB', 'STL', 'BLK']:
        df[col] = (df[col] / df['GP']).round(1)

    # model was trained on full-season totals for GP, TEAM_W and PLUS_MINUS,
    # so scale them to an 82-game pace or everyone looks artificially weak early on
    if project_to_full_season:
        pace = FULL_SEASON_GAMES / df['TEAM_GP']
        df['GP'] = (df['GP'] * pace).round()
        df['TEAM_W'] = (df['TEAM_W'] * pace).round()
        df['PLUS_MINUS'] = (df['PLUS_MINUS'] * pace).round()

    return df.reset_index(drop=True)


# define a function to predict mvp shares for the live feature set
def predict_live(model, live_df, top_n=5):

    if live_df.empty:
        return live_df

    live_df = live_df.copy()
    live_df['PREDICTED_SHARE'] = np.clip(model.predict(live_df[FEATURES]), 0, 1)

    return live_df.nlargest(top_n, 'PREDICTED_SHARE')[
        ['PLAYER_NAME', 'PLAYER_ID', 'TEAM_ID', 'TEAM_NAME', 'PREDICTED_SHARE',
         'GP', 'TEAM_GP', 'TEAM_W', 'TEAM_L']
    ].reset_index(drop=True)


# define helpers to save/load the raw nba.com pull as csv (csv avoids pickle/pandas version issues between machines)
def snapshot_files(snapshot_path):
    return (snapshot_path.replace('.pkl', '_players.csv'),
            snapshot_path.replace('.pkl', '_teams.csv'))


def save_snapshot(snapshot_path, player_raw, team_raw):
    p_path, t_path = snapshot_files(snapshot_path)
    os.makedirs(os.path.dirname(snapshot_path), exist_ok=True)
    player_raw.to_csv(p_path, index=False)
    team_raw.to_csv(t_path, index=False)


# define a function that does everything: fetch, build features, predict
# on failure it falls back to the last saved snapshot so the app doesn't go blank
def get_live_predictions(model, snapshot_path, season=None, top_n=5, retries=1, timeout=25):

    season = season or get_current_season()
    fetched_at = datetime.now()
    from_snapshot = False

    try:
        player_raw, team_raw = fetch_live_data(season, retries=retries, timeout=timeout)

        # save raw snapshot for fallback
        save_snapshot(snapshot_path, player_raw, team_raw)

    except RuntimeError:
        p_path, t_path = snapshot_files(snapshot_path)
        if not (os.path.exists(p_path) and os.path.exists(t_path)):
            raise
        player_raw, team_raw = pd.read_csv(p_path), pd.read_csv(t_path)
        fetched_at = datetime.fromtimestamp(os.path.getmtime(p_path))
        from_snapshot = True

    live_df = build_live_features(player_raw, team_raw)
    predictions = predict_live(model, live_df, top_n=top_n)

    # how far into the season are we (use the average team's games played)
    games_played = int(round(team_raw['W'].add(team_raw['L']).mean()))

    return {
        'predictions': predictions,
        'season': season,
        'games_played': games_played,
        'fetched_at': fetched_at,
        'from_snapshot': from_snapshot,
        'n_eligible': len(live_df),
    }