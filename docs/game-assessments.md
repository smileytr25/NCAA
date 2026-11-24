# Pivot: AI postgame assessments

Pivot is the in-site companion (bottom-right of every page) that writes an
evidence-grounded assessment of a finished game. Start it from **Assess with
Pivot** on a game page or a Film Room / notebook card.

## How it works

1. The browser sends only a game ID (and an optional question) to
   `POST /api/assessments`.
2. The API validates that the game is final and creates or reuses a job in
   `game_assessment_jobs` (in `.local/personal.sqlite`, so jobs survive API
   restarts and data-snapshot pulls and are never published).
3. A single background worker in the API process claims the job, builds the
   evidence packet from local data, **freezes it on the job**, asks Claude for
   the report, validates the JSON reply, and stores the result with its token
   usage and cost.
4. Pivot polls `GET /api/assessments/<job_id>`. You review the result, inspect
   the evidence each claim cites, and choose **Add to notebook**.

Stages shown: `queued → building_context → generating → validating →
complete | failed | cancelled`. No percentage is shown because the model
does not report progress.

### Evidence packet (application-calculated, never by the model)

- Game metadata, final score, venue/neutral site, conferences, pregame AP ranks.
- Pregame score distributions and win probabilities, with provenance:
  - `verified_archive`: a `model_prediction_archive` row captured before
    scheduled tipoff with data strictly before game day.
  - `reconstructed`: no verified archive, so the site's model is rerun using only
    data dated before the game. It is always labeled as not captured pregame.
  - `unavailable`: neither is possible. Live/in-game forecasts are never used.
  Win probability is calculated deterministically from the two quantile
  distributions (independent scores, 199-point grid), so frozen evidence is
  reproducible.
- Pregame KenPom snapshot (latest `ranking_date` before the game) and March Lab
  `playing_style` labels computed from that snapshot and earlier box scores.
- Game box-score rates vs pooled same-season averages from games strictly before
  the game date, with sample sizes, small-sample flags and "notable" thresholds.
- Optional: player lines (canonical box score, or ESPN), and a compact digest of
  ESPN's public summary feed (halftime, lead changes, largest leads, 8+ point
  runs, turnovers/fouls by play type, late-game scoring), each with ESPN play IDs.
  The feed is undocumented, so it is fetched with short timeouts and a size cap,
  shape-checked, and checked against the stored final. It is skipped on any
  problem. Disable it with `GAME_ASSESSMENT_ESPN_ENABLED=0`.

### Validation (server-side; one corrective retry)

Wrong or duplicate team coverage, unknown or empty citations, numbers that do not
appear in the evidence (rounding allowed), explicit causal wording ("because",
"led to", ...), comparing non-scoring stats with a points median, and calling a
reconstructed forecast verified or omitting that it was reconstructed all fail
validation. The schema also restricts team names and evidence IDs to the packet.

## Analytics store (build plan Stage 1)

Every job's frozen context also carries `analytics`: a versioned store
(`analytics-v1`) of about 300–420 exact metrics, built by `utility/analytics/` from
the ESPN play-by-play and the box-score history. The Pivot card shows all of it
on a third tab, **Analytics**: team comparison, a margin timeline with runs, the
player table against each player's season, lineup units, pairs and trios, and
every metric grouped by the 20 catalog sections, with the reason for anything
missing.

- **Pipeline**: `pbp.py` (typed events, shot zones, ESPN to box-score names) →
  `possessions.py` → `lineups.py` (stints, on/off, pairs, trios, units) →
  `team.py`, `players.py`, `creative.py`, `season.py` (metrics) → `store.py`.
  `catalog.py` registers all 96 metric groups; Stage 2 groups (season
  play-by-play) appear as gaps.
- **Data-quality rules**: play-by-play points must equal the final, or no
  play-by-play metric is built. A team whose stints ever show other than five
  players gets `lineups_unreliable:<team>`, and its lineup metrics are dropped.
  Play-by-play possessions must be within 4% of the box estimate
  (FGA − ORB + TO + 0.475·FTA, from ESPN team totals because they include team
  rebounds), or rates use the estimate. Metrics below their minimum sample are
  marked `below_min_sample` and never become evidence.
- **No lookahead**: season rows are filtered to dates strictly before the game
  inside the engine, whatever the query returns.
- **Evidence**: `store_evidence(store)` turns the store into evidence items.
  When a job's context is frozen, every metric joins the evidence list: the
  standard cut (every core metric, then by salience, about 12K tokens) is tier
  `salient` and goes to Haiku; the rest is tier `extra` and goes only to deep
  dives.
- **Try it**: `python -m utility.analytics build "<gameid>"` prints every metric
  for a game in the local database. `PIVOT_ANALYTICS_ENABLED=0` turns the store off.
- **Tests**: `tests/test_analytics.py` runs the Stage 1 acceptance checks on three
  saved games in `tests/fixtures/espn/`. After a deliberate engine change, run
  `python -m utility.analytics stores` to refresh the stores the frontend test
  renders.

## Claude provider (build plan Stage 3)

`utility/claude_provider.py` writes every report with the official `anthropic`
Python SDK.

### Setup

Add one line to `.env`, then restart the API:

```sh
ANTHROPIC_API_KEY=sk-ant-...
```

Create the key in the Claude Console (<https://platform.claude.com>). Settings
shows whether it is configured, along with this month's spend.

### What each report costs and how it runs

| Setting | Default | Notes |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | (none) | Required. Used only by the API process. |
| `PIVOT_MODEL` | `claude-haiku-5-5` | Standard reports and their follow-up questions. |
| `PIVOT_DEEP_MODEL` | `claude-sonnet-5-5` | **Deep dive** button: full analytics store, more lineup detail. |
| `PIVOT_EFFORT` | `medium` | Adaptive thinking runs on both models; effort sets how much. |
| `PIVOT_MAX_TOKENS` | `16000` | Per call, non-streaming (the job runs in the background worker). |
| `PIVOT_MONTHLY_BUDGET_USD` | `90` | New reports stop once this UTC month's recorded spend reaches it. |
| `GAME_ASSESSMENT_MAX_QUEUE` | `6` | Max queued + running jobs. |
| `GAME_ASSESSMENT_WORKER_ENABLED` | `1` | Set `0` to run the worker separately (below). |

- **Request**: the frozen system prompt (persona, rules, gap handling) is marked
  `cache_control` and is byte-identical on every request. The user message holds
  the game header, forecast provenance, the fan's question, data-quality flags and
  the evidence list. Replies use structured outputs (`output_config.format`) with
  the report schema. Reports are notes only. The schema is flat and identical
  for every game (a list of paragraphs, each tagged with a section key and
  `away`, `home` or `game`), because the API compiles schemas into a size-limited
  grammar and caches identical ones. Section keys are fixed, so the frontend
  renders them in a fixed order: where it was decided, half by half, then per
  team: Keep in mind for March, Player by player, Lineups and impact, Strengths
  and weaknesses.
- **Stop reasons**: `refusal` fails the job with a clear message (Haiku has no
  server-side fallback). `max_tokens` retries once with a shorter-output
  instruction.
- **Validation**: the validator above checks the reply. On failure, one corrective
  turn sends back the rejected reply and the validator's exact problem. A second
  failure fails the job with that message.
- **Deep dives** run on Sonnet with the server-side refusal fallback
  (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`).
- **Retries**: the SDK retries 429, 5xx and connection errors twice before the
  job fails.
- **Cost**: every call's usage (input, cache read, cache write and output tokens)
  is priced from the table in `claude_provider.PRICES`. Haiku 5.5 costs $0.10
  input and $0.50 output per million tokens for prompts up to 100K tokens
  ($0.50 and $2.50 above that); Sonnet 5.5 costs $2 and $10. Each job stores
  `usage_json` and `cost_usd`, and reports that fail validation count too,
  because their tokens were spent. `GET /api/assessments/spend` returns this
  month's spend and report counts by model.

Separate worker process (optional): `GAME_ASSESSMENT_WORKER_ENABLED=0 venv/bin/python api.py`
plus `venv/bin/python -m utility.assessment_jobs worker`.
`venv/bin/python -m utility.assessment_jobs status` shows the provider, this
month's spend and recent jobs.

Reports saved before the move to Claude, including rule-engine reports and
notebook copies, stay readable and are labeled "Earlier Courtside report".

## Notebook behavior

The notebook stays in browser `localStorage` (`courtside-march-notebook:<season>`).
**Add to notebook** writes only an `ai_assessment` field on the game entry keyed
like March Lab's `gameId` (`game:<date>:<sorted teams>`). Notes, team notes,
confidence and studied status are untouched. If the stored notebook can't be
read, nothing is written. When the game is marked studied, Team notes shows the
assessment under both teams, labeled AI-generated, with Edit and Remove.

## Troubleshooting a failed job

| Message / code | Fix |
| --- | --- |
| `missing_token` | Add `ANTHROPIC_API_KEY` to `.env`, restart the API. |
| `sdk_missing` | `pip install -r requirements.txt` (adds `anthropic`). |
| `auth_failed` | The key is wrong or revoked. Create a new one in the Claude Console. |
| `model_unavailable` | `PIVOT_MODEL` / `PIVOT_DEEP_MODEL` names a model this key can't use. |
| `quota_exceeded` | The Anthropic account is out of credits. Add credits in the Console. |
| `rate_limited` | Wait a minute, then Retry. |
| `budget_exceeded` | This month's spend reached `PIVOT_MONTHLY_BUDGET_USD`. Wait for the reset (1st of the month, UTC) or raise the budget. |
| `refused` | Claude declined the request. Retry without a question, or ask a different one. |
| `invalid_output` | The report failed validation twice. Retry. The message names the last problem. |
| `interrupted` | The API stopped twice mid-job. Retry. |
| `game_not_final` / `game_not_found` | Only finished games in the local database can be assessed. |

Server logs hold full details; the browser only gets safe messages.

## Limitations

- An LLM can still mis-describe numbers it quotes correctly (for example calling
  a lower turnover rate "struggling"). Validation catches invented numbers, bad
  citations, causal phrasing and provenance errors, but not every misreading, so
  always check the cited sources.
- Box-score rates are raw and not opponent-adjusted. Early-season averages may
  rest on one or two games.
- ESPN-only finals have no season comparisons until box scores are imported.
- A running generation can't be cancelled; only queued jobs can.
- Reconstructed forecasts reflect the current model code, not the model that
  existed before the game.
