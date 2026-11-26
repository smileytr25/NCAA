# March Lab stat discovery

`utility/scouting.py` produces factual observations from dated site data. It runs
locally without LLM calls, API keys, inference charges, or new dependencies.
Every team in the selected season gets a card in the searchable `teams` catalog,
including AP favorites, lower-ranked teams, and teams with missing KenPom coverage.
The Trapezoid reads each team's brief from this catalog. Missing ratings remain
explicitly unavailable.
Film defaults to the curated queue. A team, matchup, or date search requests
`film_search_results` from the API across all completed season games through the
cutoff, without appearance caps. The Trapezoid's film link uses the same
full-season search. Results are newest first, retain final deduplication,
and include full briefs. Search is debounced; full-season game briefs are not
shipped in the default response.
Team and film cards have one explanation, with extra numbers and sources under
an expandable link. There are no per-card study tabs or problem categories.

## Finding numbers that stand out

The catalog searches 19 rates: effective field-goal percentage, two-point and
three-point accuracy, three-point attempt share, free-throw accuracy and attempt
rate, turnover rate, offensive rebounding and opponent offensive rebounding,
opponent eFG%, opponent two- and three-point accuracy and attempt share, forced
turnovers, opponent free-throw rate, assists per made field goal, steals per
possession, blocks per opponent two-point attempt, and true-shooting percentage.

A metric must meet its minimum attempt denominator. Its priority increases with
its distance from the comparison sample's median, in either direction. Sample
weight is `games / (games + 3)` times `min(1, attempts / (2 * minimum))`.
Published percentiles require three team games and at least eight comparison
teams with three games and adequate attempts. With sparse data, observed peers
only prioritize facts; the UI makes no percentile claim. Equal values use the
midrank percentile. At most two observations per internal statistical family
keep related shooting percentages from crowding out other numbers. These
families are not displayed as problem labels.

Team briefs also consider named Top-75 results, unit rankings, close-game records
(three close finals among at least four games), and recent scoring margins
(six games needed). Film briefs compare the teams' actual game rates, tempo,
unit ranks, and confirmed neutral venues. Game rate comparisons prioritize
percentile separation when eight observed peers exist, otherwise the absolute
rate gap. Earlier baselines require three games strictly before the matchup date.
Result-specific facts are hidden with final scores.

## Playing style

Pace labels use the bottom and top quartiles of the selected KenPom snapshot.
Shot mix uses three-point attempt share: at least 40% or at most 25%, with 30
field-goal attempts. With three games, additional tendencies include assists per
made field goal of at least 60%, offensive rebounding of at least 35%, forced
turnovers of at least 22%, and free throws per field-goal attempt of at least 40%.
A unit-rank difference of 35 places supplies an offense-led or defense-led label.
Up to four labels appear. They describe numbers, not an observed tactical scheme.
Early shot-mix samples are identified.

## Selecting games

Stat discovery orders the observations within cards. Editorial selection scores
order the cards independently. Their component inputs remain in the API.

Film selection rewards Top-100 opposition, ranking-gap
results, close margins, tempo differences, confirmed neutral floors, measured
factor contrasts, and earlier comparison samples. No team appears more than
four times. These are study priorities, not calibrated tournament probabilities.

## Data boundaries and notebook

Season and cutoff guards apply to results, boxes, and rating snapshots. Canonical
finals supersede ESPN finals; box rows are mirrored for the opposing team as
needed. Missing fields do not become zero measurements. Percentages use pooled
numerators and denominators, rather than averaging individual percentages.
KenPom ranks are current at the selected cutoff, not necessarily at game time.
Raw box-score rates and margin trends are not opponent adjusted. No play-by-play,
lineup, injury, tracking, or film-analysis claims are generated.

Tracking a team or game saves its observation or summary to the browser notebook.
Personal notes, watched status, and previously saved study questions remain
intact. New cards no longer create question/challenge workflows. Replay links
search for the exact matchup and date; full-game availability is not verified.
