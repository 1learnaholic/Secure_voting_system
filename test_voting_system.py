"""
test_voting_system.py
Written by: Member 5

Role of this file:
    Automatic tests that demonstrate every requirement of the assignment.
    It uses its own database file, so the real election data is never touched.

Run it with:  python test_voting_system.py
"""

import sqlite3
import sys
import threading
from datetime import datetime, timedelta

import authentication
import config
import database
import encryption
import results
import token_manager
import voting

# Use separate files for the tests.
config.DATABASE_FILE = "test_voting.db"
config.KEY_FILE = "test_admin_key.json"

ADMIN_PASSWORD = "admin-test-123"
failed_checks = 0


def check(description, condition):
    """Print PASS or FAIL for one check and remember failures."""
    global failed_checks
    if condition:
        print("   PASS:", description)
    else:
        print("   FAIL:", description)
        failed_checks += 1


def start_fresh_election(minutes_open=10):
    """Delete old test data and create a new election. Returns the AES key."""
    database.delete_election_files()
    database.create_tables()
    authentication.add_sample_students()
    vote_key = encryption.create_and_save_key(ADMIN_PASSWORD)
    database.save_deadline(datetime.now() + timedelta(minutes=minutes_open))
    return vote_key


def close_voting_now():
    """Move the deadline into the past, as if the time was over."""
    database.save_deadline(datetime.now() - timedelta(seconds=1))


def count_rows(table_name):
    """Count the rows of a table (for checking the database content)."""
    connection = database.get_connection()
    number = connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
    connection.close()
    return number


def get_token_for(student_number):
    """Get a token for the sample student S100<number>."""
    token, _ = token_manager.issue_token(f"S100{student_number}", f"pass100{student_number}")
    return token


# ------------------------------------------------------------------ tests

def test_authentication_and_tokens():
    print("\nTest 1: authentication and token issuing")
    start_fresh_election()

    token = get_token_for(1)
    check("eligible student receives a token", token is not None)

    second_token, _ = token_manager.issue_token("S1001", "pass1001")
    check("the same student cannot receive a second token", second_token is None)

    wrong_token, _ = token_manager.issue_token("S1002", "wrong-password")
    check("wrong password is rejected", wrong_token is None)

    not_eligible_token, _ = token_manager.issue_token("S1007", "pass1007")
    check("student who is not eligible is rejected", not_eligible_token is None)

    unknown_token, _ = token_manager.issue_token("S9999", "whatever")
    check("unknown student id is rejected", unknown_token is None)

    # Only the hash of the token may be stored.
    connection = database.get_connection()
    stored_hash = connection.execute("SELECT token_hash FROM tokens").fetchone()[0]
    connection.close()
    check("database stores the hash, not the token itself",
          stored_hash == token_manager.hash_token(token) and stored_hash != token)


def test_successful_vote():
    print("\nTest 2: successful voting and encrypted storage")
    vote_key = start_fresh_election()
    token = get_token_for(1)

    accepted, message = voting.cast_vote(token, "C2", vote_key)
    check("valid vote is accepted", accepted)
    check("one vote is stored", count_rows("votes") == 1)

    connection = database.get_connection()
    stored_vote = connection.execute("SELECT encrypted_vote FROM votes").fetchone()[0]
    columns = [row[1] for row in connection.execute("PRAGMA table_info(votes)")]
    connection.close()

    check("stored vote is not readable text (no 'C2' inside)",
          "C2" not in stored_vote and bytes.fromhex(stored_vote) != b"C2")
    check("votes table has only the vote id and the encrypted vote",
          columns == ["vote_id", "encrypted_vote"])
    check("the vote decrypts to the right candidate with the key",
          encryption.decrypt_vote(vote_key, stored_vote) == "C2")


def test_invalid_token():
    print("\nTest 3: invalid token")
    vote_key = start_fresh_election()
    accepted, message = voting.cast_vote("not-a-real-token", "C1", vote_key)
    check("invalid token is rejected", not accepted)
    check("no vote is stored", count_rows("votes") == 0)


def test_token_reuse():
    print("\nTest 4: token reuse")
    vote_key = start_fresh_election()
    token = get_token_for(1)

    first, _ = voting.cast_vote(token, "C1", vote_key)
    second, message = voting.cast_vote(token, "C3", vote_key)
    check("first use is accepted", first)
    check("second use of the same token is rejected", not second)
    check("only one vote is stored", count_rows("votes") == 1)


def test_simultaneous_submissions():
    print("\nTest 5: simultaneous submissions with the same token")
    vote_key = start_fresh_election()
    token = get_token_for(1)

    number_of_threads = 20
    start_together = threading.Barrier(number_of_threads)
    outcomes = []

    def submit_vote():
        start_together.wait()                       # all threads start at the same moment
        accepted, _ = voting.cast_vote(token, "C1", vote_key)
        outcomes.append(accepted)

    threads = [threading.Thread(target=submit_vote) for _ in range(number_of_threads)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    check(f"exactly 1 of {number_of_threads} simultaneous submissions is accepted",
          outcomes.count(True) == 1)
    check("the other submissions are rejected", outcomes.count(False) == number_of_threads - 1)
    check("only one vote is stored", count_rows("votes") == 1)


def test_late_vote():
    print("\nTest 6: voting after the deadline")
    vote_key = start_fresh_election()
    token = get_token_for(1)

    close_voting_now()
    accepted, message = voting.cast_vote(token, "C1", vote_key)
    check("late vote is rejected", not accepted)
    check("no vote is stored", count_rows("votes") == 0)

    connection = database.get_connection()
    status = token_manager.check_token(connection, token)
    connection.close()
    check("the token stays unused after a late attempt", status == "valid")


def test_counting_and_winner():
    print("\nTest 7: counting and the winner")
    vote_key = start_fresh_election()

    # Student number -> candidate. Expected: C1 = 3, C2 = 2, C3 = 1.
    choices = {1: "C1", 2: "C1", 3: "C1", 4: "C2", 5: "C2", 6: "C3"}
    for student_number, candidate_id in choices.items():
        token = get_token_for(student_number)
        accepted, _ = voting.cast_vote(token, candidate_id, vote_key)
        check(f"vote of student {student_number} accepted", accepted)

    ok, message, _, _, _ = results.get_final_results(ADMIN_PASSWORD)
    check("counting is refused while voting is still open", not ok)

    close_voting_now()

    ok, message, _, _, _ = results.get_final_results("wrong-admin-password")
    check("counting is refused with a wrong admin password", not ok)

    ok, message, totals, winners, unreadable = results.get_final_results(ADMIN_PASSWORD)
    check("counting works with the right admin password", ok)
    check("totals are correct (C1=3, C2=2, C3=1)",
          totals == {"C1": 3, "C2": 2, "C3": 1})
    check("the winner is C1 (Aya)", winners == ["C1"])
    check("no unreadable votes", unreadable == 0)
    results.print_results(totals, winners, unreadable)


def test_tie_and_no_votes():
    print("\nTest 8: tie and no votes")
    vote_key = start_fresh_election()
    for student_number, candidate_id in {1: "C1", 2: "C1", 3: "C2", 4: "C2"}.items():
        voting.cast_vote(get_token_for(student_number), candidate_id, vote_key)
    close_voting_now()

    ok, _, totals, winners, _ = results.get_final_results(ADMIN_PASSWORD)
    check("a tie is reported (C1 and C2)", ok and winners == ["C1", "C2"])

    vote_key = start_fresh_election()
    close_voting_now()
    ok, _, totals, winners, _ = results.get_final_results(ADMIN_PASSWORD)
    check("no votes means no winner", ok and winners == [])


def test_modified_vote_is_detected():
    print("\nTest 9: a modified encrypted vote is detected")
    vote_key = start_fresh_election()
    voting.cast_vote(get_token_for(1), "C1", vote_key)
    voting.cast_vote(get_token_for(2), "C2", vote_key)

    # Someone changes one stored vote directly in the database.
    connection = database.get_connection()
    vote_id, encrypted_vote = connection.execute(
        "SELECT vote_id, encrypted_vote FROM votes LIMIT 1").fetchone()
    changed_vote = encrypted_vote[:-2] + ("00" if encrypted_vote[-2:] != "00" else "11")
    connection.execute("UPDATE votes SET encrypted_vote = ? WHERE vote_id = ?",
                       (changed_vote, vote_id))
    connection.close()

    close_voting_now()
    ok, _, totals, _, unreadable = results.get_final_results(ADMIN_PASSWORD)
    check("the changed vote is not counted", ok and sum(totals.values()) == 1)
    check("the changed vote is reported as unreadable", unreadable == 1)


if __name__ == "__main__":
    test_authentication_and_tokens()
    test_successful_vote()
    test_invalid_token()
    test_token_reuse()
    test_simultaneous_submissions()
    test_late_vote()
    test_counting_and_winner()
    test_tie_and_no_votes()
    test_modified_vote_is_detected()

    database.delete_election_files()   # clean the test files

    print("\n" + "=" * 40)
    if failed_checks == 0:
        print("ALL TESTS PASSED")
    else:
        print(f"{failed_checks} CHECK(S) FAILED")
        sys.exit(1)
