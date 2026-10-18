from datetime import date, datetime
from zoneinfo import ZoneInfo


ARIZONA_TIMEZONE = ZoneInfo("America/Phoenix")


def arizona_today() -> date:
    """Return today's calendar date in Arizona time."""
    return datetime.now(ARIZONA_TIMEZONE).date()


def get_season(date_value=None) -> str:
    """Return the season label for a date, such as ``2025-26``."""
    if date_value is None:
        current_date = arizona_today()
    elif isinstance(date_value, datetime):
        current_date = date_value.date()
    elif isinstance(date_value, date):
        current_date = date_value
    else:
        current_date = date.fromisoformat(str(date_value)[:10])

    start_year = current_date.year if current_date.month >= 10 else current_date.year - 1
    return f"{start_year}-{str(start_year + 1)[-2:]}"
