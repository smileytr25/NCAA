"""Deterministic single-game analytics engine for Pivot (build plan, Stage 1).

ESPN play-by-play plus box-score history become one versioned store of exact,
cited metrics. Python computes every number here; a language model only ever
reads the finished store. Season comparisons use games strictly before the
assessed date, and metrics that cannot be computed honestly are omitted and
flagged instead of guessed.

Pipeline: ``pbp`` (typed events) -> ``possessions`` -> ``lineups`` (stints,
on/off, pairs, trios, units) -> ``team``/``players``/``creative``/``season``
metric modules -> ``store`` (assembly, flags, evidence). ``catalog`` is the
metric registry and ``inputs`` reads one game's data from SQLite.
"""
from utility.analytics.store import ANALYTICS_VERSION, build_store, store_evidence

__all__ = ['ANALYTICS_VERSION', 'build_store', 'store_evidence']
