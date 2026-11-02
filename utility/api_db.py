"""Reuse a database connection for the lifetime of one API request."""
from contextlib import closing, contextmanager

from flask import g, has_app_context

from utility.db import get_db_connection


@contextmanager
def query_connection():
    if not has_app_context():
        with closing(get_db_connection()) as connection:
            yield connection
        return
    if "query_connection" not in g:
        g.query_connection = get_db_connection()
    yield g.query_connection


def close_query_connection(error=None):
    connection = g.pop("query_connection", None)
    if connection is not None:
        # Closing rolls back the read transaction, including after query failures.
        connection.close()


def commit_query_connection():
    """Commit a mutation made through the request-scoped API connection."""
    if has_app_context() and "query_connection" in g:
        g.query_connection.commit()
