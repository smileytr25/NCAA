"""Local-only application database. Neon is never a runtime fallback."""
import os
from pathlib import Path

from utility.sqlite_compat import Connection
from utility.sqlite_sync import PERSONAL, RUNTIME, extract_personal, restore


def get_db_connection():
    configured = os.getenv('NCAA_SQLITE_PATH')
    path = Path(configured).expanduser().resolve() if configured else restore(RUNTIME)
    if not path.exists():
        raise FileNotFoundError(f'SQLite database missing: {path}. Run python -m utility.sqlite_sync restore.')
    personal = Path(os.getenv('NCAA_PERSONAL_SQLITE_PATH', str(PERSONAL))).expanduser().resolve()
    extract_personal(path, personal)
    return Connection(path, personal_path=personal)
