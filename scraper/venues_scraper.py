"""Geocode every game-site city not yet located (Open-Meteo, free, no key): coordinates, elevation, time zone.

    python -m scraper.venues_scraper [--limit 400]

Game sites themselves come from the broadcasts import (ESPN) and the CollegeBasketballData import; see
``utility.venues``. Each city is looked up once and kept, including the ones the geocoder cannot place.
"""
import argparse

from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.venues import ensure_schema, geocode_missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--limit', type=int, default=400)
    args = parser.parse_args(argv)
    load_dotenv()
    with get_db_connection() as connection:
        ensure_schema(connection)
        found, tried = geocode_missing(connection, limit=args.limit)
        with connection.cursor() as cursor:
            cursor.execute("SELECT city, state FROM places WHERE NOT resolved ORDER BY city")
            unresolved = [f'{city}, {state}'.strip(', ') for city, state in cursor.fetchall()]
    print(f'Geocoded {found} of {tried} new cities' + (f'; not placed: {unresolved[:15]}' if unresolved else ''), flush=True)


if __name__ == '__main__':
    main()
