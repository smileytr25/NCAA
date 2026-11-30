"""Download SportsDataverse's ESPN men's college play-by-play (one parquet per season, 2006 on) to .local/bulk/pbp.

    python scripts/download_bulk_pbp.py [--first 2006] [--last 2027] [--refresh]

About 850 MB for every season. Used to fit models offline (``scripts/fit_late_game.py``); the app itself only reads
the fitted tables. Reading the files needs ``pyarrow`` (``pip install pyarrow``).
"""
import argparse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / '.local/bulk/pbp'
URL = ('https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_pbp/'
       'play_by_play_{season}.parquet')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--first', type=int, default=2006)
    parser.add_argument('--last', type=int, default=2027)
    parser.add_argument('--refresh', action='store_true', help='download seasons already here again (the current one grows)')
    args = parser.parse_args(argv)
    TARGET.mkdir(parents=True, exist_ok=True)
    for season in range(args.first, args.last + 1):
        path = TARGET / f'play_by_play_{season}.parquet'
        if path.exists() and path.stat().st_size and not args.refresh:
            continue
        try:
            urllib.request.urlretrieve(URL.format(season=season), path)
            print(f'{season}: {path.stat().st_size / 1e6:.0f} MB')
        except OSError as error:
            path.unlink(missing_ok=True)
            print(f'{season}: {error}')


if __name__ == '__main__':
    main()
