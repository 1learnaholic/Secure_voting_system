"""
token_manager.py
Written by: Member 3

Role of this file:
    Everything about voting tokens:
      - generating a random token,
      - hashing it (SHA-256),
      - giving ONE token to each eligible student,
      - checking a submitted token by comparing its hash.

    Only the hash of a token is stored in the database. The real token is shown
    to the student once and is never saved, so even someone who reads the
    database cannot vote with the stored values.
"""

import hashlib
import secrets

import authentication
import database


def generate_token():
    """Create a random token (10 random bytes = 20 hex characters).

    The 'secrets' module is made for security; 'random' must not be used here.
    """
    return secrets.token_hex(10)


def hash_token(token):
    """Return the SHA-256 hash (hex text) of a token.

    The token is already long and random, so a plain SHA-256 hash is enough
    (a slow password hash is only needed for short human-chosen passwords).
    """
    cleaned_token = token.strip().lower()
    return hashlib.sha256(cleaned_token.encode("utf-8")).hexdigest()


def issue_token(student_id, password):
    """Give one token to an eligible student.

    Returns (token, message). The token is None if the student was rejected.

    Marking the student as "token_issued" and saving the token hash happen in
    one transaction, so a student can never get two tokens, even if the
    request is sent twice at the same time.
    """
    is_valid, result = authentication.verify_student(student_id, password)
    if not is_valid:
        return None, result

    token = generate_token()
    token_hash = hash_token(token)

    connection = database.get_connection()
    try:
        # BEGIN IMMEDIATE locks the database for writing right away.
        connection.execute("BEGIN IMMEDIATE")

        cursor = connection.execute(
            "UPDATE students SET token_issued = 1 "
            "WHERE student_id = ? AND token_issued = 0",
            (student_id,),
        )
        if cursor.rowcount == 0:
            database.rollback_safely(connection)
            return None, "A token was already issued to this student."

        # Only the hash is saved, and it is NOT linked to the student id.
        connection.execute(
            "INSERT INTO tokens (token_hash, used) VALUES (?, 0)", (token_hash,)
        )
        connection.execute("COMMIT")
        return token, "Welcome " + result + ". Keep your token secret!"
    except Exception:
        database.rollback_safely(connection)
        raise
    finally:
        connection.close()


def check_token(connection, token):
    """Check a submitted token by its hash.

    Returns one of three texts: "valid", "invalid" or "used".
    The caller passes its own connection so this check can be part of the
    voting transaction.
    """
    token_hash = hash_token(token)
    row = connection.execute(
        "SELECT used FROM tokens WHERE token_hash = ?", (token_hash,)
    ).fetchone()

    if row is None:
        return "invalid"
    if row[0] == 1:
        return "used"
    return "valid"
