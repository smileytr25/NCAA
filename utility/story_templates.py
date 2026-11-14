"""Mix-and-match sentence templates for the rule engine's game story.

Each slot holds interchangeable phrasings. The engine fills named fields with
values taken from the frozen evidence packet; a template is eligible only when
every field it names is available, and every rendered sentence is screened by
the validator's rules (evidence-only numbers, no causal claims, correct
forecast provenance). Choice among eligible templates is a deterministic hash
of the game, the question and the slot, so stories vary across games but never
change for the same game.

Wording guardrails: describe what happened and what separated the teams; never
say a stat caused a result ("because", "led to", "resulted in", ...). Only
points are compared with forecast medians.
"""
from string import Formatter

TEMPLATES = {
    # ------------------------------------------------------------ coming in
    'intro': [
        '{away} visited {home}{venue} on {date}.',
        '{away} went on the road to face {home}{venue} on {date}.',
        'On {date}, {home} hosted {away}{venue}.',
        '{home} welcomed {away}{venue} on {date}.',
        '{away} and {home} met{venue} on {date}.',
    ],
    'intro_neutral': [
        '{away} and {home} met on a neutral floor{venue} on {date}.',
        'On {date}, {away} and {home} squared off at a neutral site{venue}.',
        'Neither team was at home on {date}: {away} and {home} played{venue}.',
    ],
    'records': [
        '{away} came in at {away_record}, {home} at {home_record}.',
        'Entering the game, {away} was {away_record} and {home} was {home_record}.',
        '{home} brought a {home_record} record into the night; {away} arrived at {away_record}.',
        'The records going in: {away} {away_record}, {home} {home_record}.',
    ],
    'records_unbeaten': [
        '{team} was still unbeaten at {record}, while {other} came in {other_record}.',
        '{team} arrived without a loss ({record}); {other} was {other_record}.',
    ],
    'ranks_ap': [
        '{team} entered ranked {ap} in the AP poll.',
        'The AP poll had {team} at {ap} coming in.',
        '{team} carried an AP ranking of {ap} into the game.',
    ],
    'kenpom_pair': [
        'KenPom had {better} at #{better_rank} and {worse} at #{worse_rank}, a gap of {rank_gap} spots.',
        'By KenPom, this was #{better_rank} {better} against #{worse_rank} {worse}.',
        '{better} rated well ahead on KenPom (#{better_rank} to #{worse_rank} for {worse}).',
        'The KenPom snapshot before tipoff put {better} at #{better_rank} and {worse} at #{worse_rank}.',
    ],
    'kenpom_close': [
        'The two were close on KenPom: {better} #{better_rank}, {worse} #{worse_rank}.',
        'KenPom saw little between them, with {better} at #{better_rank} and {worse} at #{worse_rank}.',
    ],
    'kenpom_units': [
        "{team}'s profile leaned on its {strength}, rated #{strength_rank} by KenPom against #{weakness_rank} for its {weakness}.",
        '{team} came in with the {strength} doing the heavy lifting: #{strength_rank} on KenPom, versus #{weakness_rank} on {weakness}.',
    ],
    'style': [
        "{team}'s pregame profile read {style}.",
        '{team} arrived with a {style} profile.',
        'Stylistically, {team} profiled as {style}.',
        '{team} had played a {style} brand of basketball so far.',
    ],
    'style_same': [
        'Both teams came in with a {style} profile.',
        'On paper the styles matched, both teams {style}.',
        '{away} and {home} shared a {style} profile coming in.',
    ],
    'style_pair': [
        'The styles: {away} {away_style}; {home} {home_style}.',
        '{away} brought a {away_style} profile, {home} a {home_style} one.',
    ],
    'forecast_favorite': [
        'The {forecast} made {fav} {fav_article} {fav_pct} favorite.',
        'The {forecast} gave {fav} {fav_article} {fav_pct} chance to win.',
        '{fav} was the pick of the {forecast}, at {fav_pct} to win.',
        'The {forecast} leaned {fav}, with {dog} given {dog_article} {dog_pct} chance.',
        'Going by the {forecast}, {fav} won this game {fav_pct} of the time.',
    ],
    'forecast_heavy': [
        'The {forecast} saw this as a clear mismatch: {fav} at {fav_pct}.',
        '{fav} was a heavy favorite in the {forecast} ({fav_pct}).',
        'The {forecast} left {dog} with only {dog_article} {dog_pct} chance.',
    ],
    'forecast_tossup': [
        'The {forecast} had it close to a coin flip: {fav} {fav_pct}, {dog} {dog_pct}.',
        'The {forecast} barely separated them, with {fav} at {fav_pct}.',
        'Little to choose between them in the {forecast}: {fav_pct} for {fav}.',
        'The {forecast} called it nearly even, {fav} by a hair at {fav_pct}.',
    ],
    'forecast_medians': [
        'Its medians had {fav} scoring {fav_median} and {dog} {dog_median}, a margin of about {spread} points.',
        'At the medians, the projected score was {fav} {fav_median}, {dog} {dog_median}.',
        'The median projection was {fav} {fav_median} to {dog_median}, or roughly {spread} points.',
        'The middle of the distribution put {fav} at {fav_median} points and {dog} at {dog_median}.',
    ],
    'forecast_total': [
        'Together the medians implied about {total} total points.',
        'That pointed to a game in the neighborhood of {total} combined points.',
        'The two medians added up to {total} points.',
    ],
    'provenance_verified': [
        'That forecast was archived before tipoff.',
        'The forecast was captured before tipoff.',
        'This forecast was saved ahead of tipoff, so it reflects only pregame information.',
    ],
    'provenance_reconstructed': [
        'This forecast is a reconstruction, built later from data dated before the game rather than archived at tipoff.',
        'No pre-tipoff archive exists for this game, so the forecast here is a reconstruction from pregame data.',
        'Treat it as a reconstruction: it was rebuilt from pregame data after the fact, not saved before tipoff.',
    ],
    'forecast_none': [
        'There is no usable pregame forecast for this game, so the story starts at tipoff.',
        'No pregame score distribution was available for this one.',
        'This game has no pregame forecast to measure against.',
    ],

    # ------------------------------------------------------------ halves
    'half_lead': [
        '{leader} took a {lead_score} lead into halftime.',
        'At the break it was {leader} {lead_score}.',
        '{leader} went to the locker room up {lead_score}.',
        '{leader} led {lead_score} at halftime.',
        'By halftime {leader} had a {lead_margin}-point cushion, {lead_score}.',
        'The first 20 minutes ended with {leader} in front, {lead_score}.',
    ],
    'half_tied': [
        'It was tied {tie_score} at halftime.',
        'The teams went to the break level at {tie_score}.',
        'Twenty minutes in, nothing separated them: {tie_score}.',
    ],
    'second_won_by_winner': [
        '{seg_winner} won the second half {seg_score} to close it out, {final_score}.',
        'After the break, {seg_winner} outscored {seg_loser} {seg_score}, and the final was {final_score}.',
        '{seg_winner} took the second half {seg_score}.',
        'The second half belonged to {seg_winner}, {seg_score}, for {final_article} {final_score} final.',
        '{seg_winner} was better again after halftime, {seg_score}.',
    ],
    'second_won_by_loser': [
        '{seg_winner} won the second half {seg_score}, but it was not enough; the final was {final_score} {game_winner}.',
        '{seg_winner} outscored {seg_loser} {seg_score} after the break and still came up short, {final_score}.',
        '{seg_winner} took the second half {seg_score}, closing some of the gap but not all of it.',
    ],
    'second_flip': [
        '{game_winner} flipped the game after halftime, outscoring {game_loser} {seg_score}.',
        'The second half turned the scoreboard around: {game_winner} {seg_score}, then {final_article} {final_score} final.',
        'Down at the break, {game_winner} won the second half {seg_score} and the game {final_score}.',
    ],
    'second_even': [
        'The second half was split {seg_score}, which left the final at {final_score}.',
        'Neither team won the second half by much ({seg_score}); the final was {final_score}.',
    ],
    'overtime': [
        'Regulation could not settle it. In overtime, {seg_winner} outscored {seg_loser} {seg_score}.',
        'Overtime went to {seg_winner}, {seg_score}, for the {final_score} final.',
        'The extra period was {seg_winner}, {seg_score}.',
    ],
    'run': [
        '{run_team} put together {run_article} {run_points}-0 run from {run_start} to {run_end}.',
        '{run_article_cap} {run_points}-0 {run_team} run ({run_start} to {run_end}) was the biggest swing of the {half}.',
        'From {run_start} to {run_end}, {run_team} scored {run_points} straight points.',
        '{run_team} ripped off {run_points} unanswered points between {run_start} and {run_end}.',
        'The {half} featured {run_article} {run_points}-0 burst by {run_team}, {run_start} to {run_end}.',
    ],
    'run_answer': [
        '{run_team} had its own {run_points}-0 spurt ({run_start} to {run_end}).',
        '{run_team} answered at one point with {run_points} in a row, {run_start} to {run_end}.',
        'There was also {run_article} {run_points}-0 stretch for {run_team} from {run_start} to {run_end}.',
    ],
    'lead_changes_many': [
        'The lead changed hands {changes} times in the {half}.',
        'It was a back-and-forth {half}, with {changes} lead changes.',
        'Neither side could hold the lead for long: {changes} lead changes in the {half}.',
    ],
    'largest_lead': [
        '{big_team} built its lead to {big_points} at {big_when}.',
        '{big_team} was up by as many as {big_points} ({big_when}).',
        "{big_team}'s biggest lead of the {half} was {big_points}, at {big_when}.",
    ],
    'sep_fg': [
        'What separated the teams in the {half} was shot making: {a_team} went {a_fg} from the field, {b_team} {b_fg}.',
        '{a_team} shot {a_fg} in the {half}; {b_team} managed {b_fg}.',
        'The shooting gap was plain in the {half}: {a_fg} for {a_team} against {b_fg} for {b_team}.',
        '{a_team} was the more accurate team in the {half}, {a_fg} to {b_fg}.',
        'From the field, {a_team} went {a_fg} in the {half} while {b_team} went {b_fg}.',
    ],
    'sep_three': [
        'The three-point line told a story in the {half}: {a_team} hit {a_three}, {b_team} {b_three}.',
        '{a_team} made {a_threes} threes in the {half} to {b_threes} for {b_team}.',
        'Beyond the arc, {a_team} went {a_three} and {b_team} {b_three} in the {half}.',
        '{a_team} won the three-point battle in the {half}, {a_three} to {b_three}.',
        '{a_team} knocked down {a_threes} threes in the {half}; {b_team} hit {b_threes}.',
    ],
    'sep_turnovers': [
        '{a_team} took better care of the ball in the {half}: {a_tov} turnovers to {b_tov} for {b_team}.',
        '{b_team} gave it away {b_tov} times in the {half}, {a_team} only {a_tov}.',
        'Turnovers were lopsided in the {half}, {b_tov} by {b_team} against {a_tov} by {a_team}.',
        '{b_team} had {b_tov} turnovers in the {half}; {a_team} had {a_tov}.',
    ],
    'sep_glass': [
        '{a_team} owned the offensive glass in the {half}, {a_oreb} offensive rebounds to {b_oreb}.',
        'Second chances favored {a_team} in the {half}: {a_oreb} offensive boards to {b_oreb} for {b_team}.',
        '{a_team} grabbed {a_reb} rebounds in the {half} ({a_oreb} offensive) to {b_reb} for {b_team}.',
        'On the boards, {a_team} had the edge in the {half}, {a_reb} to {b_reb}.',
    ],
    'sep_line': [
        '{a_team} got to the line more in the {half}, going {a_ft} on free throws to {b_ft} for {b_team}.',
        'Free throws favored {a_team} in the {half}: {a_ft} against {b_ft}.',
        '{a_team} went {a_ft} at the line in the {half}; {b_team} went {b_ft}.',
    ],
    'sep_fouls': [
        '{b_team} was whistled for {b_fouls} fouls in the {half}, {a_team} for {a_fouls}.',
        'The foul count in the {half} ran {b_fouls} on {b_team} to {a_fouls} on {a_team}.',
    ],
    'scorer': [
        '{player} led all scorers in the {half} with {points} for {team}.',
        '{player} had {points} in the {half} for {team}.',
        '{team} got {points} from {player} in the {half}.',
        '{player} carried {team} in the {half} with {points} points.',
        '{player} paced {team} with {points} in the {half}.',
    ],
    'scorer_other': [
        '{player} kept {team} afloat with {points}.',
        'For {team}, {player} scored {points}.',
        "{player} was {team}'s best answer, with {points}.",
        '{player} chipped in {points} for {team}.',
    ],
    'late': [
        'Entering the final five minutes it was {late_lead}; from there {late_team} outscored {late_other} {late_score}.',
        'Over the last five minutes, {late_team} won the scoring {late_score}, after the score stood at {late_lead}.',
        'The final five minutes went {late_team} {late_score}, starting from {late_lead}.',
        'With five minutes to go it was {late_lead}, and {late_team} finished {late_score} the rest of the way.',
    ],
    'late_even': [
        'The final five minutes were even at {late_score}, starting from {late_lead}.',
        'Nobody pulled away late: {late_score} over the last five minutes.',
    ],

    # ------------------------------------------------------------ reflection
    'upset_big': [
        'This was a real upset: {winner} won with only {w_article} {w_pct} pregame chance.',
        'By the forecast, {loser} wins this game most nights. {winner} won it anyway, from {w_pct}.',
        'Call it an upset. The forecast gave {winner} {w_article} {w_pct} chance, and {winner} won.',
        '{winner} beat the odds here; the forecast had it at {w_pct}.',
    ],
    'upset_mild': [
        'A mild surprise: {winner} won as {w_article} {w_pct} underdog.',
        'Not a shock, but {winner} was the underdog at {w_pct} and won.',
        '{winner} came in as a slight underdog ({w_pct}) and won.',
    ],
    'upset_rank': [
        'On paper this was an upset: KenPom #{w_kp} {winner} beat #{l_kp} {loser}.',
        'By the rankings, {winner} (#{w_kp}) was not supposed to beat {loser} (#{l_kp}).',
    ],
    'no_upset': [
        'No upset here: the favorite, {winner}, won.',
        'The favorite held serve. {winner} was the pick at {w_pct} and won.',
        'This went the way the forecast expected, with {winner} winning as {w_article} {w_pct} favorite.',
        '{winner} did what the forecast expected ({w_pct}).',
        'The result matched the pregame pick: {winner}, the {w_pct} favorite, won.',
    ],
    'margin_close': [
        'The margin was close to the forecast too: {actual_margin} points against roughly {spread} at the medians.',
        'Even the margin landed near the projection, {actual_margin} versus about {spread}.',
        'The {actual_margin}-point margin was almost exactly the {spread} the medians implied.',
    ],
    'margin_wide': [
        'The margin was wider than projected: {actual_margin} points against about {spread} at the medians.',
        '{winner} won by more than expected, {actual_margin} instead of about {spread}.',
        'The {actual_margin}-point margin blew past the {spread} the medians suggested.',
    ],
    'margin_narrow': [
        'It was tighter than projected: {actual_margin} points rather than about {spread}.',
        'The margin came in under the projection, {actual_margin} versus roughly {spread}.',
    ],
    'margin_wrong': [
        'The medians had favored {fav} by {spread}; {winner} won by {actual_margin} instead.',
        'The projection called for {fav} by about {spread}. It went {winner} by {actual_margin}.',
    ],
    'team_vs_median': [
        '{team} scored {actual}, {gap} points {direction} its median of {median}.',
        "{team}'s {actual} was {gap} {direction} the {median} its median projected.",
        'Against a median of {median}, {team} finished with {actual} ({gap} {direction}).',
        '{team} put up {actual} points; the median had it at {median}.',
    ],
    'intervals_inside': [
        'Both final scores fell inside their 80% intervals, so this was well within the range the distribution expected.',
        'Neither score was a shock to the distribution: both landed inside the 80% intervals.',
        'Both teams finished inside their 80% ranges.',
    ],
    'interval_outside': [
        "{team}'s {actual} fell outside its 80% interval of {low}–{high}, the least expected number of the night.",
        '{team} landed outside its 80% range ({low}–{high}) with {actual}.',
        'The outlier was {team}: {actual} points, outside the {low}–{high} band the forecast gave 80% odds.',
    ],
    'total_vs_median': [
        'The combined {actual_total} came in {over_under} the {total} the medians implied.',
        'At {actual_total} total points, the game ran {over_under} the projected {total}.',
        'Scoring overall landed {over_under} expectations: {actual_total} against {total}.',
    ],
    'stat_above': [
        "{team}'s {stat} was {game}, above its {average} average over {sample}.",
        'One number above the pregame norm: {team} at {game} for {stat}, against {average} over {sample}.',
        "{team}'s {stat} came in at {game}, higher than the {average} it averaged over {sample}.",
        'Compared with {sample}, {team} was up on {stat}: {game} against {average}.',
        '{team} finished at {game} for {stat}, above its {average} norm over {sample}.',
    ],
    'stat_below': [
        "{team}'s {stat} was {game}, below its {average} average over {sample}.",
        'One number below the pregame norm: {team} at {game} for {stat}, against {average} over {sample}.',
        "{team}'s {stat} came in at {game}, lower than the {average} it averaged over {sample}.",
        'Compared with {sample}, {team} was down on {stat}: {game} against {average}.',
        '{team} finished at {game} for {stat}, below its {average} norm over {sample}.',
    ],
    'stat_espn': [
        '{team} finished {a_fg} from the field and {a_three} from three; {other} went {b_fg} and {b_three}.',
        'For the game, {team} shot {a_fg} from the field and {a_three} from deep, against {b_fg} and {b_three} for {other}.',
        'Full-game shooting: {team} {a_fg}, {other} {b_fg}; from three, {a_three} to {b_three}.',
    ],
    'performer': [
        '{player} was the top performer: {points} points on {fg} shooting{extras} for {team}.',
        'The best line belonged to {player} of {team}: {points} points, {fg} from the field{extras}.',
        '{player} led the way for {team} with {points} points on {fg} shooting{extras}.',
        'Top performer: {player}, {points} points on {fg}{extras} for {team}.',
        '{team} leaned on {player}, who scored {points} on {fg} shooting{extras}.',
        '{player} was the headliner with {points} points for {team}{extras}.',
        'Nobody scored more than {player}, who had {points} for {team}{extras}.',
    ],
    'performer_second': [
        '{player} added {points} for {team}{extras}.',
        'Behind that, {player} had {points} for {team}{extras}.',
        '{player} was next best with {points} for {team}{extras}.',
        '{team} also got {points} from {player}{extras}.',
    ],
    'performer_loser': [
        'In defeat, {player} scored {points} for {team}{extras}.',
        "{player} did what {team} could with {points}{extras}.",
        "{team}'s best was {player}: {points} points{extras}.",
    ],
    'closing': [
        'For the film room, the {half_focus} is where to start.',
        'If you watch one stretch, make it the {half_focus}.',
        'The {half_focus} is the part of this game worth a second look.',
        'Start any rewatch with the {half_focus}.',
        'On a rewatch, spend the most time on the {half_focus}.',
    ],

    # ------------------------------------------------------------ fallback narrative (no play-by-play)
    'flow_unknown': [
        'Play-by-play was not available, so the half-by-half story is missing; the game-level numbers follow.',
        'Without play-by-play, there is no half-by-half account; here is what the full-game numbers show.',
        'The play log for this game is unavailable, so the game-level numbers have to carry the story.',
    ],
    'halftime_only': [
        'At halftime it was {away} {away_half}, {home} {home_half}.',
        'The halftime score was {away} {away_half}, {home} {home_half}.',
    ],
}


def fields(template):
    return {name for _, name, _, _ in Formatter().parse(template) if name}


def eligible(slot, values):
    """Templates in a slot whose every field has a value."""
    available = {key for key, value in values.items() if value is not None}  # '' is a valid optional part.
    return [template for template in TEMPLATES[slot] if fields(template) <= available]


def template_count():
    return sum(len(options) for options in TEMPLATES.values())
