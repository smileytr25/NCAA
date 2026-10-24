from collections.abc import Mapping
import pandas as pd

def _apply_reference_mapping(names: pd.Series, reference_mapping: Mapping[str, str] | None) -> pd.Series:
    if not reference_mapping:
        return names
    return names.replace(dict(reference_mapping))

def normalize_net_school_names(names: pd.Series, reference_mapping: Mapping[str, str] | None = None) -> pd.Series:
    normalized = names.copy()
    for source, replacement in (
        (" Ky.", " Kentucky"),
        ("Ga.", "Georgia"),
        ("Fla.", "Florida"),
        ("Mich.", "Michigan"),
        ("IU Indy", "IU Indianapolis"),
        ("UC-Riverside", "UC Riverside"),
    ):
        normalized = normalized.str.replace(source, replacement, regex=False)

    normalized = normalized.str.replace(
        r"(?<=\w) St\.(?!\s+\w+[’']s\b)", " State", regex=True
    )
    
    return _apply_reference_mapping(normalized, reference_mapping)


def normalize_kenpom_team_names(names: pd.Series, reference_mapping: Mapping[str, str] | None = None) -> pd.Series:
    normalized = names.str.replace(" St.", " State", regex=False)
    return _apply_reference_mapping(normalized, reference_mapping)
