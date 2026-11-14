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
   evidence packet from local data, **freezes it on the job**, sends it to a
   hosted Hugging Face model, validates the JSON reply, and stores the result.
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

### Validation (server-side; failures trigger corrective retries)

Wrong or duplicate team coverage, unknown or empty citations, numbers that do not
appear in the evidence (rounding allowed), explicit causal wording ("because",
"led to", ...), comparing non-scoring stats with a points median, and calling a
reconstructed forecast verified or omitting that it was reconstructed all fail
validation. The schema also restricts team names and evidence IDs to the packet.

## Rule engine (no API, automatic fallback)

`utility/rule_assessment.py` writes the full report (headline, summary, forecast
comparison, two to four observations per team, film questions, limitations)
locally from the same frozen evidence packet, with no network or model. It uses:

- **Game shape:** margin band, overtime, upset (winner's pregame win
  probability under 35%), comebacks (the loser's largest lead), wire-to-wire
  games, and the late-game score.
- **The forecast:** medians, the 80% intervals and the combined total, worded
  for verified, reconstructed or missing forecasts.
- **Box-score deltas against pregame averages:** ranked by size relative to each
  stat's "notable" threshold, discounted for small samples, and grouped by
  family (shooting, perimeter, turnovers, glass, tempo and so on).
- **Style and rating checks:** for example a "three-point heavy" team that took
  few threes, or a top-75 KenPom defense that allowed an unusually high eFG.
- **Player notes:** top scorer and their share of team points, inefficient
  volume, double-doubles, playmaking and turnovers.
- **ESPN play-by-play:** runs, largest leads and final-five-minute scoring.
  When there is no canonical box score, ESPN team totals (paint, fast-break and
  turnover points, rebounds) are used instead.
- **Your question:** matched to topics, which raises matching notes and answers
  them in the summary. Questions about injuries, lineups or coaching are
  answered as "not in the data".

Phrasing is chosen by hashing the game key, the question and a slot name, so a
game always gets the same report while different games read differently.
Every sentence is screened by the validator's own rules, and the finished report
must pass `validate_assessment`. Reports are labeled **Rule-based report** (not
AI-generated) in Pivot, the notebook and Team notes.

It runs automatically when the model call fails with `rate_limited`,
`quota_exceeded`, `provider_unavailable`, `generation_timeout`, `missing_token`
or `invalid_output` (`GAME_ASSESSMENT_FALLBACK` overrides the list). On a 429
the client does not wait unless `GAME_ASSESSMENT_RATE_LIMIT_WAIT` (seconds) is
at least the provider's retry-after. Set `GAME_ASSESSMENT_ENGINE=rules` to skip
the model entirely. After a fallback, Pivot offers **Try the AI model again**.

## Free-tier providers

Any HTTPS OpenAI-compatible API works. Without Hugging Face credits, set in `.env`:

```sh
# Groq (free tier): https://console.groq.com/keys
GAME_ASSESSMENT_BASE_URL=https://api.groq.com/openai/v1
GAME_ASSESSMENT_MODEL=openai/gpt-oss-120b
GAME_ASSESSMENT_API_KEY=gsk_...

# or Google Gemini (free tier; may be used to improve Google products): https://aistudio.google.com/apikey
GAME_ASSESSMENT_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
GAME_ASSESSMENT_MODEL=gemini-2.5-flash
GAME_ASSESSMENT_API_KEY=AIza...
```

`GAME_ASSESSMENT_API_KEY` takes precedence over `HF_TOKEN`. Groq's free tier allows about
8,000 tokens per minute for `gpt-oss-120b`; one assessment uses about 6,000, so run one per minute.
The client waits on Groq's rate-limit reset and sends `reasoning_effort=low` for gpt-oss models
(`GAME_ASSESSMENT_REASONING_EFFORT` overrides it).

## Setup

Hugging Face Inference Providers runs the model, so no weights or GPU memory are
needed on this machine. Requests contain public game statistics only.

1. Create a Hugging Face token (fine-grained, with **Make calls to Inference
   Providers**) at <https://huggingface.co/settings/tokens>.
2. Add it to the ignored `.env` in the repo root:

   ```sh
   HF_TOKEN=hf_...
   # optional:
   GAME_ASSESSMENT_MODEL=openai/gpt-oss-120b   # any router model that supports json_schema output
   ```

3. Start the API as usual: `venv/bin/python api.py`. The migration runs at
   startup and the worker starts automatically. Check the configuration with
   `venv/bin/python -m utility.assessment_jobs status` or `GET /api/assessments/status`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `HF_TOKEN` | (none) | Required. Used only by the API process. |
| `GAME_ASSESSMENT_MODEL` | `openai/gpt-oss-120b` | Router model ID, optionally `model:provider`. |
| `GAME_ASSESSMENT_BASE_URL` | `https://router.huggingface.co/v1` | Any HTTPS OpenAI-compatible endpoint, e.g. a private Inference Endpoint serving your fine-tune (`https://<endpoint>/v1`). |
| `GAME_ASSESSMENT_TIMEOUT` | `360` | Seconds for all generation attempts of one job. |
| `GAME_ASSESSMENT_ATTEMPTS` | `3` | Generation attempts per job (corrective retries on invalid output). |
| `GAME_ASSESSMENT_MAX_QUEUE` | `6` | Max queued + running jobs. |
| `GAME_ASSESSMENT_STRICT_SCHEMA` | `0` | Set `1` for providers that support strict JSON schema. |
| `GAME_ASSESSMENT_WORKER_ENABLED` | `1` | Set `0` to run the worker separately (below). |

Separate worker process (optional): `GAME_ASSESSMENT_WORKER_ENABLED=0 venv/bin/python api.py`
plus `venv/bin/python -m utility.assessment_jobs worker`. A machine-wide file
lock (`.local/locks/game-assessment-worker.lock`) keeps it to one active worker.
Job claims are conditional updates, and a partial unique index allows only one
active job per game, question and model.

## Fine-tuning your own model

1. Collect validated assessments (aim for 50+; edit weak ones in your notebook first).
2. `venv/bin/python -m utility.assessment_jobs export-training` writes
   `.local/training/game_assessments.jsonl` (chat rows: rules + evidence →
   validated answer). Review it, then upload it as a **private** Hub dataset.
3. Train a LoRA on Hugging Face Jobs (billed to your HF account):

   ```sh
   hf jobs uv run --flavor a10g-large --timeout 2h --secrets HF_TOKEN \
     modeling/finetune_game_assessment.py \
     --dataset <you>/courtside-game-assessments --output <you>/courtside-assessor-lora
   ```

4. Deploy `<you>/courtside-assessor-lora-merged` to a private Inference Endpoint
   (TGI/vLLM, OpenAI-compatible), then set `GAME_ASSESSMENT_BASE_URL=https://<endpoint>/v1`
   and `GAME_ASSESSMENT_MODEL=<you>/courtside-assessor-lora-merged`.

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
| `missing_token` | Set `HF_TOKEN` in `.env`, restart the API. |
| `auth_failed` | Token invalid or lacks Inference Providers permission. |
| `model_unavailable` | Pick a model that supports chat completions with `json_schema` output on your enabled providers. |
| `quota_exceeded` / `rate_limited` | Add credits or wait, then Retry. |
| `generation_timeout` | Retry, or raise `GAME_ASSESSMENT_TIMEOUT`. |
| `invalid_output` | The model failed validation every attempt. Retry, or use a stronger model. The message names the last problem. |
| `interrupted` | The API stopped twice mid-job. Retry. |
| `game_not_final` / `game_not_found` | Only finished games in the local database can be assessed. |

Server logs hold full details; the browser only gets safe messages.
`venv/bin/python -m utility.assessment_jobs status` lists recent jobs.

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
