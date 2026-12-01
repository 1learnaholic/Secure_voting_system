"""
database.py
Written by: Member 1

Role of this file:
    Creates the SQLite database and gives the other files simple functions
    to connect to it and to read/write the voting deadline.

Tables:
    students  -> simulated student accounts (identity). Has NO link to votes.
    tokens    -> only the HASH of each voting token + a "used" flag.
                 It has no student id, so a token hash cannot be traced to a student.
    votes     -> only an encrypted vote with a random id.
                 No names, no ids, no tokens, no token hashes.
    settings  -> small values such as the voting deadline.

Why one database file?
    Saving a vote and marking its token as used must happen in ONE operation.
    SQLite can make that atomic with a single transaction, but only inside one file.
    The separation of identity and vote is done with separate tables that have
    no column connecting them.
"""

import os
import sqlite3
from datetime import datetime

import config


def get_connection():
    """Open a new connection to the database.

    isolation_level=None means Python will not start transactions by itself,
    so we write BEGIN / COMMIT / ROLLBACK ourselves where we need them.
    timeout=15 makes a connection wait (instead of failing) when another
    connection is writing at the same moment.
    """
    return sqlite3.connect(config.DATABASE_FILE, timeout=15, isolation_level=None)


def create_tables():
    """Create all the tables if they do not exist yet."""
    connection = get_connection()

    # Student accounts (only used for login and to give one token per student).
    connection.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id    TEXT PRIMARY KEY,
            name          TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            eligible      INTEGER NOT NULL,
            token_issued  INTEGER NOT NULL DEFAULT 0
        )
    """)

    # Token hashes. WITHOUT ROWID: rows are stored by the (random) hash, so the
    # order of the rows does not show the order in which tokens were created.
    connection.execute("""
        CREATE TABLE IF NOT EXISTS tokens (
            token_hash TEXT PRIMARY KEY,
            used       INTEGER NOT NULL DEFAULT 0
        ) WITHOUT ROWID
    """)

    # Encrypted votes. The id is random and there is no timestamp, so the order
    # of the votes is not stored either.
    connection.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            vote_id        TEXT PRIMARY KEY,
            encrypted_vote TEXT NOT NULL
        ) WITHOUT ROWID
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            name  TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    connection.close()


def database_exists():
    """Return True if the database file is already on the disk."""
    return os.path.exists(config.DATABASE_FILE)


def delete_election_files():
    """Delete the database file and the key file (used to start a new election)."""
    for file_name in (config.DATABASE_FILE, config.KEY_FILE):
        if os.path.exists(file_name):
            os.remove(file_name)


def rollback_safely(connection):
    """Undo the current transaction. Ignore the error if none is open."""
    try:
        connection.execute("ROLLBACK")
    except sqlite3.Error:
        pass


def save_deadline(deadline):
    """Store the closing time (a datetime object) of the voting."""
    connection = get_connection()
    connection.execute(
        "INSERT OR REPLACE INTO settings (name, value) VALUES ('deadline', ?)",
        (deadline.isoformat(),),
    )
    connection.close()


def load_deadline(connection=None):
    """Read the closing time from the database. Returns None if it is not set.

    A connection can be passed in, so the voting code can read the deadline
    inside its own transaction.
    """
    own_connection = connection is None
    if own_connection:
        connection = get_connection()

    row = connection.execute(
        "SELECT value FROM settings WHERE name = 'deadline'"
    ).fetchone()

    if own_connection:
        connection.close()

    if row is None:
        return None
    return datetime.fromisoformat(row[0])


def deadline_has_passed():
    """Return True if the voting time is over (or no deadline was set)."""
    deadline = load_deadline()
    if deadline is None:
        return True
    return datetime.now() > deadline
