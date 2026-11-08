"""Season records from completed games, shared by standings and poll views."""
import re

from utility.game_broadcasts import name_key


def _team_key(name):
    # Expand State inside names too, preserving Saint in Mount St. Mary's.
    return name_key(re.sub(r"(?<=\w) St\.(?!\s+\w+[’']s\b)", " State", name or ""))


def team_resolver(directory, mappings):
    teams = {_team_key(row['team']): row['team'] for row in directory}
    from utility.seed_name_mappings import KENPOM_TEAM_MAPPINGS, LOGO_TEAM_MAPPINGS
    defaults = [dict(source_name=left, canonical_name=right)
                for left, right in {**KENPOM_TEAM_MAPPINGS, **LOGO_TEAM_MAPPINGS}.items()]
    aliases = {}
    for row in defaults + list(mappings):
        left, right = _team_key(row['source_name']), _team_key(row['canonical_name'])
        if left and right:
            aliases.setdefault(left, set()).add(right)
            aliases.setdefault(right, set()).add(left)

    def resolve(name):
        key = _team_key(name)
        if key in teams:
            return teams[key]
        pending, seen = [key], {key}
        matches = set()
        while pending:
            for alias in aliases.get(pending.pop(), ()):
                if alias in teams:
                    matches.add(teams[alias])
                if alias not in seen:
                    seen.add(alias)
                    pending.append(alias)
        return next(iter(matches)) if len(matches) == 1 else name

    return resolve


def build_standings(directory, games, finals, mappings, season, cutoff):
    resolve = team_resolver(directory, mappings)
    rows = {row['team']: dict(row, wins=0, losses=0, conference_wins=0, conference_losses=0)
            for row in directory}
    canonical, candidates = [], []
    for source, target in ((games, canonical), (finals, candidates)):
        for game in source:
            if (game['season'] != season or str(game['date'])[:10] > str(cutoff)[:10]
                    or game.get('away_points') is None or game.get('home_points') is None
                    or game['away_points'] == game['home_points']):
                continue
            target.append(dict(game, away_team=resolve(game['away_team']),
                               home_team=resolve(game['home_team'])))
    seen = set()
    # Canonical scores win; hash the date/pair so full-season requests stay linear.
    for game in canonical + candidates:
        if game.get('score_source') == 'espn' and game.get('score_status') != 'final':
            continue
        pair = tuple(sorted((_team_key(game['away_team']), _team_key(game['home_team']))))
        key = (str(game['date'])[:10], pair)
        if key in seen:
            continue
        seen.add(key)
        away, home = rows.get(game['away_team']), rows.get(game['home_team'])
        conference_game = bool(away and home and away['conference'] == home['conference'])
        for team, won in ((away, game['away_points'] > game['home_points']),
                          (home, game['home_points'] > game['away_points'])):
            if team is not None:
                team['wins' if won else 'losses'] += 1
                if conference_game:
                    team['conference_wins' if won else 'conference_losses'] += 1
    return sorted(rows.values(), key=lambda row: (
        -row['conference_wins'] / max(1, row['conference_wins'] + row['conference_losses']),
        row['conference_losses'], -row['wins'] / max(1, row['wins'] + row['losses']),
        -row['wins'], row['team']))
