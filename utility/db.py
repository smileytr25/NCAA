import os 
import psycopg2 

def get_db_connection():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not set")

    # Never let a transient DNS/database outage leave the API process (and the
    # browser) waiting forever during startup or a request.
    return psycopg2.connect(database_url, connect_timeout=15)
