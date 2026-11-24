"""The metric registry: every metric group in the build plan's catalog.

Each group has a stable key (metric ids start with it), its section, label,
source tags, build stage, minimum sample and the module that computes it.
Sources: B box scores, P this game's play-by-play, S season box-score history,
SP season play-by-play, K KenPom, F our forecast, E ESPN win probability and
lines. Stage 2 groups are registered so the store can say why they are absent.
"""
from dataclasses import dataclass, field

SECTIONS = (
    ('game_shape', 'Game shape'), ('efficiency', 'Efficiency'), ('shot_profile', 'Shot profile'),
    ('pace_style', 'Pace and style'), ('runs', 'Runs and droughts'), ('stretch', 'Down the stretch'),
    ('balance', 'Balance'), ('players', 'Players'), ('lineups', 'Lineups'), ('possession', 'Possession battles'),
    ('impact', 'Impact'), ('playmaking', 'Playmaking'), ('scoring_style', 'Scoring style'), ('hustle', 'Hustle'),
    ('timing', 'Timing and pressure'), ('indexes', 'Team indexes'), ('forecast', 'Forecast'), ('resume', 'Résumé'),
    ('march', 'March lens'), ('quality', 'Data quality'),
)
SECTION_LABELS = dict(SECTIONS)
SOURCE_LABELS = {'B': 'box score', 'P': "this game's ESPN play-by-play", 'S': 'season box-score history before this game',
                 'SP': 'season play-by-play', 'K': 'KenPom snapshot before this game', 'F': 'our pregame forecast',
                 'E': 'ESPN win probability and lines'}


@dataclass(frozen=True)
class Group:
    key: str
    section: str
    label: str
    sources: tuple
    stage: int = 1
    min_sample: dict = field(default_factory=dict)
    owner: str = 'team'
    core: bool = False  # Always offered to Claude, regardless of salience.


def _g(key, section, label, sources, stage=1, owner='team', core=False, **min_sample):
    return Group(key, section, label, tuple(sources.split()), stage, min_sample, owner, core)


GROUPS = (
    _g('shape.result', 'game_shape', 'Margin, game type and overtime', 'B', core=True),
    _g('shape.leads', 'game_shape', 'Lead changes, ties, largest leads, time ahead', 'P', core=True),
    _g('shape.halves', 'game_shape', 'Halftime score and scoring by half', 'P', core=True),
    _g('shape.winner_path', 'game_shape', "Winner's largest deficit, last time trailing, wire to wire", 'P', core=True),
    _g('shape.decisive', 'game_shape', 'Last time the loser was within one possession', 'P', core=True),
    _g('eff.ppp', 'efficiency', 'Points per possession and per 100, overall and by half', 'B P', core=True),
    _g('eff.four_factors', 'efficiency', 'Four factors, team against opponent', 'B', core=True),
    _g('eff.factors_vs_season', 'efficiency', "Each factor against season average and opponent's KenPom rank", 'B S K', games=3),
    _g('eff.deciding', 'efficiency', 'Which factors decided the game', 'B', core=True),
    _g('shots.zone_mix', 'shot_profile', 'Shot mix by zone', 'P', attempts=10),
    _g('shots.zone_pct', 'shot_profile', 'Shooting by zone', 'P', attempts=5),
    _g('shots.zone_vs_season', 'shot_profile', 'Shooting by zone against season', 'P SP', stage=2),
    _g('shots.assisted', 'shot_profile', 'Assisted against unassisted makes', 'P', makes=5),
    _g('shots.types', 'shot_profile', 'Dunks, layups, tips, hooks and jumpers', 'P'),
    _g('shots.putbacks', 'shot_profile', 'Putbacks and second-chance points', 'P'),
    _g('shots.transition', 'shot_profile', 'Transition points', 'P'),
    _g('shots.three_rate', 'shot_profile', 'Three-point rate and paint share against season profile', 'B S', games=3),
    _g('shots.luck', 'shot_profile', 'Three-point and free-throw shooting far from season rate', 'B S', games=3, attempts=10),
    _g('pace.tempo', 'pace_style', "Possessions against each team's KenPom tempo", 'B K'),
    _g('pace.labels', 'pace_style', 'Style labels coming in and this game against them', 'S K'),
    _g('pace.length', 'pace_style', 'Average possession length by half', 'P'),
    _g('pace.dominance', 'pace_style', "Style dominance: how far the game ran on each team's terms", 'B S K', games=3),
    _g('runs.runs', 'runs', 'Runs of 8-0 or more', 'P'),
    _g('runs.droughts', 'runs', 'Longest stretch without a field goal and without a point', 'P'),
    _g('runs.response', 'runs', "Response to runs: the other team's next five possessions", 'P'),
    _g('runs.timeouts', 'runs', 'Scoring before and after each timeout', 'P', possessions=3),
    _g('runs.wp_swings', 'runs', 'Biggest win-probability swings', 'E'),
    _g('late.entering', 'stretch', 'Score entering the final 5 and 2 minutes, and scoring in each', 'P'),
    _g('late.team', 'stretch', 'Late points, turnovers, free throws and field goals by team', 'P'),
    _g('late.players', 'stretch', "Each player's late-game line and who took the late shots", 'P', owner='players'),
    _g('late.ft_vs_season', 'stretch', 'Late free throws against season free-throw rate', 'P S', attempts=4),
    _g('late.close_record', 'stretch', 'Season close-game record coming in', 'S'),
    _g('late.wp_at_5', 'stretch', 'ESPN win probability at the 5-minute mark', 'E'),
    _g('balance.shares', 'balance', 'Top scorer and top-three share, double-figure scorers', 'B'),
    _g('balance.bench', 'balance', 'Bench points and minutes against season', 'B S'),
    _g('balance.gini', 'balance', 'Scoring Gini against season', 'B S'),
    _g('balance.assist_network', 'balance', 'Assist network: who set up whom', 'P'),
    _g('players.line', 'players', 'Player line against his season', 'B S', owner='players', minutes=5),
    _g('players.swings', 'players', 'Largest Game Score swings against season', 'B S', owner='players', games=2),
    _g('players.role', 'players', 'Minutes and scoring rate against usual role', 'B S', owner='players', games=2),
    _g('players.foul_trouble', 'players', 'Foul trouble and minutes lost', 'P', owner='players'),
    _g('players.turnovers_usage', 'players', 'Turnovers against usage', 'B', owner='players', minutes=10),
    _g('players.highs', 'players', 'Season-high flags', 'S', owner='players', games=2),
    _g('lineups.onoff', 'lineups', 'Player plus-minus and net per 100, on and off the floor', 'P', owner='lineups', minutes=3),
    _g('lineups.onoff_vs_season', 'lineups', 'On/off against season on/off', 'SP', stage=2, owner='lineups'),
    _g('lineups.units', 'lineups', 'Best and worst five-man units', 'P', owner='lineups', minutes=2),
    _g('lineups.pairs', 'lineups', 'Two-man pairs', 'P', owner='lineups', minutes=3),
    _g('lineups.trios', 'lineups', 'Three-man trios', 'P', owner='lineups', minutes=3),
    _g('lineups.synergy', 'lineups', 'Pair synergy: together against each player apart', 'P', owner='lineups', minutes=3),
    _g('lineups.starters_bench', 'lineups', 'Starters against bench units', 'P', owner='lineups', minutes=2),
    _g('lineups.rotation', 'lineups', 'Rotation size and stagger of the top two players', 'B S P', owner='lineups'),
    _g('lineups.closing', 'lineups', 'Closing lineup', 'P', owner='lineups'),
    _g('lineups.size', 'lineups', 'Two-big against small-ball units', 'P S', stage=2, owner='lineups'),
    _g('poss.turnovers', 'possession', 'Live-ball and dead-ball turnovers; points off turnovers', 'P B'),
    _g('poss.rebounds', 'possession', 'Offensive rebounds, second-chance points, defensive rebound rate', 'P B'),
    _g('poss.fouls', 'possession', 'Fouls, the bonus and free throws from it', 'P'),
    _g('poss.defense', 'possession', 'And-ones, blocks and steals by player', 'P', owner='players'),
    _g('impact.pm_per_point', 'impact', 'Plus-minus per point scored', 'P B', owner='creative', minutes=10),
    _g('impact.hidden_value', 'impact', 'Hidden-value gap: plus-minus against scoring rate', 'P B', owner='creative', minutes=10),
    _g('impact.hidden_vs_season', 'impact', 'Hidden-value gap against season', 'SP S', stage=2, owner='creative'),
    _g('impact.rank_vs_usage', 'impact', 'Impact rank against usage rank', 'P B', owner='creative', minutes=10),
    _g('impact.dependency', 'impact', 'Net rating when the top player sits', 'P', owner='creative', minutes=3),
    _g('play.ast_vs_season', 'playmaking', 'Assist rate and assist-to-turnover against season', 'B S', owner='creative', games=2),
    _g('play.assist_points', 'playmaking', 'Assist points created', 'P', owner='creative'),
    _g('play.load', 'playmaking', 'Playmaking load while on the floor', 'P', owner='creative', minutes=10),
    _g('play.turnover_cost', 'playmaking', 'Opponent points directly off his turnovers', 'P', owner='creative'),
    _g('play.concentration', 'playmaking', 'Assist concentration', 'P', owner='creative', makes=5),
    _g('style.self_created', 'scoring_style', 'Self-created against assisted share of points', 'P', owner='creative', makes=3),
    _g('style.zone_efficiency', 'scoring_style', 'Points per shot and true shooting by zone for top scorers', 'P', owner='creative', attempts=3),
    _g('style.zone_vs_season', 'scoring_style', 'Shot-making above season rate by zone', 'P SP', stage=2, owner='creative'),
    _g('style.ft_dependence', 'scoring_style', 'Free-throw dependence', 'B', owner='creative', points=8),
    _g('style.streaks', 'scoring_style', 'Make and miss streaks; longest stretch without a basket', 'P', owner='creative', attempts=5),
    _g('hustle.rebound_share', 'hustle', 'Share of available rebounds while on the floor', 'P', owner='creative', minutes=10),
    _g('hustle.putbacks', 'hustle', 'Putback points per offensive rebound', 'P', owner='creative'),
    _g('hustle.per40', 'hustle', 'Steals plus blocks and fouls per 40 minutes', 'B', owner='creative', minutes=10),
    _g('hustle.steal_transition', 'hustle', 'Steals that led to transition points', 'P', owner='creative'),
    _g('timing.clutch_share', 'timing', 'Share of team points in the final 5 minutes against overall', 'P', owner='creative'),
    _g('timing.half_swing', 'timing', 'Half-to-half swing per player', 'P', owner='creative'),
    _g('timing.run_roles', 'timing', 'Run starter and run stopper', 'P', owner='creative'),
    _g('timing.after_lead_change', 'timing', 'Scoring in the 2 minutes after each lead change', 'P', owner='creative'),
    _g('timing.foul_sit', 'timing', 'Team net while a player sat with fouls', 'P', owner='creative', minutes=2),
    _g('index.possession_value', 'indexes', 'Possession value by half and in the final 5 minutes', 'P', owner='creative'),
    _g('index.lead_protection', 'indexes', 'Lead protection: play with a lead of 8+ against within one possession', 'P', owner='creative', possessions=5),
    _g('index.bounce_back', 'indexes', 'Bounce-back to open the second half after trailing at the break', 'P', owner='creative'),
    _g('index.consistency', 'indexes', 'Consistency: spread of efficiency this season', 'S', owner='creative', games=3),
    _g('forecast.ours', 'forecast', 'Our median, ranges and win probability against the result', 'F'),
    _g('forecast.espn', 'forecast', 'ESPN pregame spread and total against the result', 'E'),
    _g('forecast.compare', 'forecast', 'Which forecast missed more, and on which team', 'F E'),
    _g('resume.opponent', 'resume', 'Opponent tier, venue and result value', 'K B'),
    _g('resume.rest', 'resume', 'Rest days and schedule density', 'S'),
    _g('resume.form', 'resume', 'Streaks and last-5 form', 'S'),
    _g('resume.tiers', 'resume', 'Record against top 50 and top 100, neutral and road', 'S K'),
    _g('resume.season_rank', 'resume', "Where this game ranks in the team's season", 'S', games=3),
    _g('march.profile', 'march', 'March profile: free throws, turnovers, offensive rebounds, threes, guard ball security', 'S', games=3),
    _g('march.results', 'march', 'Results in close games, against the top 50 and at neutral sites', 'S K'),
    _g('march.pattern', 'march', "Fits or breaks the team's season pattern", 'S', games=3),
    _g('quality.flags', 'quality', 'Data-quality flags', 'B P S SP K F E', core=True),
)
BY_KEY = {group.key: group for group in GROUPS}
assert len(BY_KEY) == len(GROUPS), 'duplicate catalog keys'
assert {group.section for group in GROUPS} <= set(SECTION_LABELS)


def group(key):
    return BY_KEY[key]
