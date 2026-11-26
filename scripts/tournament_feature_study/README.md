# Tournament feature study (Nov 2026)

The research behind the tournament model in `modeling/tournament_history.py`: about 80 pre-tournament
features screened on every NCAA tournament game 2008-2026 (1,133 games), selected on 2008-2022 by
leave-one-year-out log loss, and tested on 2023-2026 held out. Run from this folder with the repo's venv:

    python build_data.py          # Kaggle march-madness-data + local 2026 bracket + coach_seasons -> .local/feature_study/games.pkl
    python audit.py               # leak check: features whose signal vanishes in the clean 2025/2026 snapshots
    python exp1_screen.py         # base rating systems, then margin + each candidate (paired)
    python exp2_forward.py        # forward selection and stability across resampled years
    python exp3_nested_holdout.py # holdout 2023-26 and nested CV of the selection procedure
    python exp4_gbm.py            # gradient-boosted trees (needs lightgbm)
    python exp5_strategy.py       # bracket strategies: max expected points with first-round upset quotas
    python exp6_detail.py         # picked upsets by seed line, per-year scores
    python exp7_madness.py        # deep-upset and Cinderella counts: what realistic chaos costs
    python exp8_matchups.py       # play-style matchup interactions (offense vs defense)

Findings are summarized in the `modeling/tournament_history.py` docstring.
