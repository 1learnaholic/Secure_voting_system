"""
authentication.py
Written by: Member 2

Role of this file:
    Handles the simulated student accounts: creating them, storing their
    passwords safely (salted hash, never plain text), and checking that a
    student is allowed to vote (correct login + eligible).
"""

import hashlib
import hmac
import os

import database


def hash_password(password, salt_hex):
    """Return the PBKDF2-SHA256 hash of a password, using the given salt."""
    salt = bytes.fromhex(salt_hex)
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000).hex()


def add_student(student_id, name, password, eligible=True):
    """Add one student account to the database."""
    salt_hex = os.urandom(16).hex()          # a different random salt per student
    password_hash = hash_password(password, salt_hex)

    connection = database.get_connection()
    connection.execute(
        "INSERT OR IGNORE INTO students "
        "(student_id, name, password_salt, password_hash, eligible) "
        "VALUES (?, ?, ?, ?, ?)",
        (student_id, name, salt_hex, password_hash, 1 if eligible else 0),
    )
    connection.close()


def add_sample_students():
    """Create the simulated class list used for the demo and the tests.

    The last student is NOT eligible (for example, not enrolled in this class).
    """
    sample_students = [
        ("S1001", "Lina",   "pass1001", True),
        ("S1002", "Maha",   "pass1002", True),
        ("S1003", "Noura",  "pass1003", True),
        ("S1004", "Reem",   "pass1004", True),
        ("S1005", "Sara",   "pass1005", True),
        ("S1006", "Hind",   "pass1006", True),
        ("S1007", "Dana",   "pass1007", False),
    ]
    for student_id, name, password, eligible in sample_students:
        add_student(student_id, name, password, eligible)


def verify_student(student_id, password):
    """Check the login and the eligibility of a student.

    Returns (True, student_name) when the student may receive a token,
    or (False, reason) when not.
    """
    connection = database.get_connection()
    row = connection.execute(
        "SELECT name, password_salt, password_hash, eligible "
        "FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    connection.close()

    # Same message for "unknown id" and "wrong password", so nobody can use
    # the login screen to find out which student ids exist.
    if row is None:
        return False, "Wrong student ID or password."

    name, salt_hex, stored_hash, eligible = row
    entered_hash = hash_password(password, salt_hex)

    # compare_digest compares in constant time (safer than a normal ==).
    if not hmac.compare_digest(entered_hash, stored_hash):
        return False, "Wrong student ID or password."

    if eligible != 1:
        return False, "This student is not eligible to vote."

    return True, name
