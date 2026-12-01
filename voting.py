"""
voting.py
Written by: Member 3

Role of this file:
    The most important step of the system: accepting one vote.
    It checks the deadline, validates the token by its hash, encrypts the vote,
    and saves it while marking the token as used - all in ONE transaction.
"""

import secrets
from datetime import datetime

import config
import database
import encryption
import token_manager


def cast_vote(token, candidate_id, vote_key):
    """Try to record one vote.

    Returns (True/False, message).

    Why this is safe against double voting:
        BEGIN IMMEDIATE gives this connection the write lock. Any other
        submission (even with the same token, at the same moment) has to wait
        until we COMMIT or ROLLBACK. When it gets its turn, the token is
        already marked as used, so it is rejected.
        The vote and the "used" mark are saved together: either both happen
        or none of them.
    """
    if candidate_id not in config.CANDIDATES:
        return False, "Unknown candidate."

    # Encrypt before opening the transaction to keep the lock time short.
    encrypted_vote = encryption.encrypt_vote(vote_key, candidate_id)
    vote_id = secrets.token_hex(16)    # random id, not related to anything

    connection = database.get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")

        # 1) Deadline check (inside the transaction, so a late vote cannot slip in).
        deadline = database.load_deadline(connection)
        if deadline is None or datetime.now() > deadline:
            database.rollback_safely(connection)
            return False, "Voting is closed. Your vote was not accepted."

        # 2) Token check using its hash.
        status = token_manager.check_token(connection, token)
        if status == "invalid":
            database.rollback_safely(connection)
            return False, "Invalid token."
        if status == "used":
            database.rollback_safely(connection)
            return False, "This token has already been used."

        # 3) Mark the token as used. The condition "used = 0" is an extra
        #    safety check: it only succeeds for a token that is still unused.
        token_hash = token_manager.hash_token(token)
        cursor = connection.execute(
            "UPDATE tokens SET used = 1 WHERE token_hash = ? AND used = 0",
            (token_hash,),
        )
        if cursor.rowcount != 1:
            database.rollback_safely(connection)
            return False, "This token has already been used."

        # 4) Save the encrypted vote (nothing here links it to the token).
        connection.execute(
            "INSERT INTO votes (vote_id, encrypted_vote) VALUES (?, ?)",
            (vote_id, encrypted_vote),
        )

        # 5) Both changes become permanent together.
        connection.execute("COMMIT")
        return True, "Your vote was recorded successfully."

    except Exception:
        database.rollback_safely(connection)
        raise
    finally:
        connection.close()
