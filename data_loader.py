#!/usr/bin/env python3
"""data_loader.py — Unified data source loader with caching.

Replaces repeated CSV file reading in every script with a singleton cache.
Used by all model modules to load matches, fixtures, and odds.
"""

import os
import json
from datetime import date, timedelta
from typing import List, Dict, Tuple
from collections import defaultdict

# Use the local module we already built (no silent fallback).
from football_etl import *

# Singleton loader instances
_loader_instance = None
_cache_instance = None


def get_match_cache() -> MatchCache:
    """Get the singleton MatchCache instance."""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = MatchCache()
    return _cache_instance


def get_loader() -> 'MatchLoader':
    """Get the singleton MatchLoader instance."""
    global _loader_instance
    if _loader_instance is None:
        _loader_instance = MatchLoader()
    return _loader_instance


class MatchLoader:
    """Unified data loader for the prediction pipeline.

    Features:
    - Singleton pattern (load once, use in all modules)
    - Automatic caching via MatchCache
    - Methods to load matches, fixtures, odds
    - Incremental loading (only load the data requested)
    """

    def __init__(self):
        self.cache = get_match_cache()
        self._fixtures_cache: Dict[str, List[Dict]] = {}
        self._odds_cache: Dict[str, Dict] = {}

    def get_all_matches(self) -> List[Dict]:
        """Get all matches from the cache."""
        return self.cache.matches

    def get_matches_by_div(self, div: str) -> List[Dict]:
        """Get matches for a specific division."""
        return self.cache.get_div_matches(div)

    def get_matches_in_season(self, div: str, season: str) -> List[Dict]:
        """Get matches for a specific division and season."""
        all_matches = self.get_matches_by_div(div)
        return [m for m in all_matches if m.get('season') == season and
                m.get('ftr') in ('H', 'D', 'A')]

    def get_matches_in_date_range(self, div: str, start: date,
                                   end: date) -> List[Dict]:
        """Get matches within a date range for a division."""
        return self.cache.get_matches_in_date_range(div, start, end)

    def get_team_history(self, div: str, team: str, cutoff: date,
                          max_matches: int = 1000) -> List[Dict]:
        """Get a team's match history up to a specific date."""
        # Use the cache for the team, then filter by division
        all_history = self.cache.get_team_history(team, cutoff)

        # Filter only matches in this division (for accuracy)
        team_history = [
            m for m in all_history
            if m.get('div') == div and m.get('date') < cutoff and
               m.get('ftr') in ('H', 'D', 'A')
        ]

        # Sort by date
        team_history.sort(key=lambda x: x['date'])
        return team_history[-max_matches:] if max_matches else team_history

    def get_walk_forward_groups(self, div: str, seasons: set, freq: str = "m") -> Dict:
        """Build match groups for walk-forward validation.

        freq: "m" = monthly, "w" = weekly
        """
        matches = self.get_matches_in_seasons(div, seasons)
        groups = defaultdict(list)

        for m in matches:
            d = m.get('date')
            if not d:
                continue

            if freq == "m":
                key = (m['div'], d.year, d.month)
            elif freq == "w":
                iso = d.isocalendar()
                key = (m['div'], iso[0], iso[1])
            else:  # daily
                key = (m['div'], d.year, d.month, d.day)

            groups[key].append(m)

        return dict(groups)

    def get_matches_in_seasons(self, div: str, seasons: set) -> List[Dict]:
        """Get all matches for a specific division & season."""
        all_matches = self.get_matches_by_div(div)
        return [
            m for m in all_matches
            if m.get('season') in seasons and m.get('ftr') in ('H', 'D', 'A')
        ]

    def load_fixtures(self, season: str = "2026") -> List[Dict]:
        """Load fixtures from xg_raw with caching."""
        cache_key = f"fixtures_{season}"
        if cache_key in self._fixtures_cache:
            return self._fixtures_cache[cache_key]

        fixtures = load_fixtures(season)
        self._fixtures_cache[cache_key] = fixtures
        return fixtures

    def load_fd_odds(self, div: str, season: str = "2627") -> Dict[Tuple, Dict]:
        """Load odds from a football-data CSV."""
        cache_key = f"odds_{div}_{season}"
        if cache_key in self._odds_cache:
            return self._odds_cache[cache_key]

        odds_map = load_fd_odds(div, season)
        self._odds_cache[cache_key] = odds_map
        return odds_map

    def get_config(self) -> dict:
        """Load the model configuration."""
        return get_config()

    def load_all_for_modeling(self, div: str, seasons: set,
                              freq: str = "m") -> Tuple[List[Dict], Dict]:
        """Load all data needed for walk-forward modeling.

        Returns:
            matches: List of all matches (sorted by date)
            groups: Dict of groups per (div, year, month) for test seasons
        """
        # Get all matches for this division
        matches = self.get_matches_in_seasons(div, seasons)

        # If no seasons specified, get all
        if not seasons:
            matches = self.get_matches_by_div(div)

        # Sort by date
        matches.sort(key=lambda x: (x['date'] or date.min))

        # Build walk-forward groups
        groups = defaultdict(list)
        for m in matches:
            d = m.get('date')
            if not d:
                continue

            if freq == "m":
                key = (m['div'], d.year, d.month)
            elif freq == "w":
                iso = d.isocalendar()
                key = (m['div'], iso[0], iso[1])
            else:
                key = (m['div'], d.year, d.month, d.day)

            groups[key].append(m)

        return matches, dict(groups)

    def get_team_matchup_history(self, div: str, home: str, away: str,
                                  cutoff: date) -> Dict:
        """Get head-to-head statistics between two teams.

        Returns a dict with:
        - h2h_home: scores when home was the host
        - h2h_away: scores when away was the visitor
        - last_n_home: home's last N matches as host
        - last_n_away: away's last N matches as visitor
        """
        all_matches = self.get_matches_by_div(div)

        h2h_home = []
        h2h_away = []
        recent_home = []
        recent_away = []

        for m in all_matches:
            if not m.get('date') or m['date'] >= cutoff:
                continue

            # Head-to-head
            if m['home'] == home and m['away'] == away:
                h2h_home.append((m['yh'], m['ya'], m['ftr']))
                recent_home.append(m)
            elif m['home'] == away and m['away'] == home:
                h2h_away.append((m['ya'], m['yh'],
                                'H' if m['ftr'] == 'A' else ('A' if m['ftr'] == 'H' else 'D')))
                recent_away.append(m)

            # Recent form (last 5 matches for each team)
            if len(recent_home) < 5 and (
                    (m['home'] == home and m['date'] < cutoff) or
                    (m['away'] == home and m['date'] < cutoff)):
                recent_home.append(m)
            if len(recent_away) < 5 and (
                    (m['home'] == away and m['date'] < cutoff) or
                    (m['away'] == away and m['date'] < cutoff)):
                recent_away.append(m)

        return {
            'h2h_home': h2h_home[-10:],  # Last 10 encounters
            'h2h_away': h2h_away[-10:],
            'recent_home': recent_home[-5:],
            'recent_away': recent_away[-5:],
            'total_h2h': len(h2h_home) + len(h2h_away)
        }

    def get_league_stats(self, div: str, cutoff: date,
                          lookback_days: int = 365) -> Dict:
        """Get league statistics (average goals, over rate, etc.).

        Useful for a baseline model or calibration.
        """
        start_date = cutoff - timedelta(days=lookback_days)
        matches = self.get_matches_in_date_range(div, start_date, cutoff)

        total_goals = 0
        over_25 = 0
        btts = 0
        n = 0

        for m in matches:
            yh = m.get('yh')
            ya = m.get('ya')
            if yh is None or ya is None:
                continue

            total_goals += yh + ya
            over_25 += 1 if (yh + ya) > 2 else 0
            btts += 1 if (yh > 0 and ya > 0) else 0
            n += 1

        return {
            'avg_goals_per_game': total_goals / max(n, 1),
            'over_25_pct': over_25 / max(n, 1),
            'btts_pct': btts / max(n, 1),
            'total_matches': n,
            'period_start': start_date.isoformat(),
            'period_end': cutoff.isoformat()
        }

    def reload_data(self, force: bool = True):
        """Reload the matches cache after the training data is refreshed (see
        run_daily_shadow.PipelineOrchestrator.step_refresh_training_data)."""
        self.cache = MatchCache(force_reload=force)
        self._fixtures_cache.clear()
        self._odds_cache.clear()

    def invalidate_fixture_cache(self, season: str = None):
        """Clear the fixtures cache (called when there is a schedule update)."""
        if season:
            keys_to_remove = [k for k in self._fixtures_cache if season in k]
            for k in keys_to_remove:
                del self._fixtures_cache[k]
        else:
            self._fixtures_cache.clear()

    def get_data_summary(self) -> dict:
        """Get a summary of the available data."""
        summary = {
            'total_matches': len(self.cache.matches),
            'divisions': list(self.cache.by_div.keys()),
            'season_range': None,
            'date_range': None,
            'top_teams': [],
            'cache_status': {}
        }

        # Date range
        dates = [m['date'] for m in self.cache.matches if m.get('date')]
        if dates:
            min_date = min(dates)
            max_date = max(dates)
            summary['date_range'] = {
                'start': min_date.isoformat(),
                'end': max_date.isoformat()
            }

            # Season range
            seasons = set(m.get('season', '') for m in self.cache.matches)
            summary['season_range'] = {
                'count': len(seasons),
                'seasons': sorted(seasons)
            }

        # Per-division breakdown
        div_summary = {}
        for div in self.cache.by_div:
            div_matches = self.cache.get_div_matches(div)
            teams = {
                team
                for m in div_matches
                for team in (m.get('home'), m.get('away'))
                if team
            }
            div_summary[div] = {
                'n_matches': len(div_matches),
                'seasons': sorted(set(m.get('season', '') for m in div_matches)),
                'teams': len(teams)
            }
        summary['per_division'] = div_summary

        # Cache info
        summary['cache_status'] = {
            'matches_cached': len(self.cache.matches) > 0,
            'cache_file': os.path.exists(self.cache._cache_file),
            'cache_dir': self.cache._cache_file
        }

        return summary


if __name__ == "__main__":
    # Test loader
    print("Testing data_loader module...")

    loader = get_loader()
    summary = loader.get_data_summary()
    print(f"\nData Summary:")
    print(json.dumps(summary, indent=2, default=str))

    # Test fixture loading
    fixtures = loader.load_fixtures("2026")
    print(f"\nUpcoming fixtures (2026): {len(fixtures)}")

    # Test match loading
    epl_matches = loader.get_matches_by_div("E0")
    print(f"EPL matches: {len(epl_matches)}")

    # Test team history
    team_hist = loader.get_team_history("E0", "arsenal", date(2020, 1, 1))
    print(f"Arsenal history (before 2020-01-01): {len(team_hist)} matches")

    print("\nDone!")
