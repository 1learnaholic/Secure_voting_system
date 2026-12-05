"""
results.py
Written by: Member 4

Role of this file:
    Lets the authorized administrator decrypt and count the votes after the
    voting is closed, and finds the winner (or reports a tie).
"""

import config
import database
import encryption


def count_votes(vote_key):
    """Decrypt every stored vote and count them.

    Returns (totals, unreadable_votes):
        totals           -> {candidate id: number of votes}
        unreadable_votes -> number of votes that failed to decrypt
                            (modified data or wrong key)
    """
    totals = {candidate_id: 0 for candidate_id in config.CANDIDATES}
    unreadable_votes = 0

    connection = database.get_connection()
    rows = connection.execute("SELECT encrypted_vote FROM votes").fetchall()
    connection.close()

    for (encrypted_vote,) in rows:
        try:
            candidate_id = encryption.decrypt_vote(vote_key, encrypted_vote)
        except Exception:
            unreadable_votes += 1
            continue

        if candidate_id in totals:
            totals[candidate_id] += 1
        else:
            unreadable_votes += 1

    return totals, unreadable_votes


def find_winners(totals):
    """Return the list of candidates with the highest number of votes.

    One item in the list = a winner, more than one = a tie.
    An empty list means nobody voted.
    """
    highest = max(totals.values())
    if highest == 0:
        return []
    return [candidate_id for candidate_id, votes in totals.items() if votes == highest]


def get_final_results(admin_password):
    """Full counting process, only for the administrator.

    Returns (ok, message, totals, winners, unreadable_votes).
    """
    # 1) Counting is not allowed while people can still vote.
    if not database.deadline_has_passed():
        return False, "Voting is still open. Counting is not allowed yet.", {}, [], 0

    # 2) Only the admin password can unlock the AES key.
    vote_key = encryption.load_key(admin_password)
    if vote_key is None:
        return False, "Wrong administrator password.", {}, [], 0

    # 3) Decrypt, count, and look for the winner.
    totals, unreadable_votes = count_votes(vote_key)
    winners = find_winners(totals)
    return True, "Counting finished.", totals, winners, unreadable_votes


def build_results_text(totals, winners, unreadable_votes=0):
    """Return the totals and the winner (or the tie) as a text to display."""
    lines = ["===== FINAL RESULTS =====", ""]
    for candidate_id, votes in totals.items():
        lines.append(f"  {config.CANDIDATES[candidate_id]:<10} : {votes} vote(s)")
    lines.append("")
    lines.append(f"  Total votes counted: {sum(totals.values())}")

    if unreadable_votes > 0:
        lines.append(f"  Warning: {unreadable_votes} vote(s) could not be decrypted.")

    lines.append("")
    if len(winners) == 0:
        lines.append("No votes were cast, so there is no winner.")
    elif len(winners) == 1:
        lines.append(f"The winner is: {config.CANDIDATES[winners[0]]}")
    else:
        names = " and ".join(config.CANDIDATES[c] for c in winners)
        lines.append(f"It is a TIE between: {names}")
    return "\n".join(lines)


def print_results(totals, winners, unreadable_votes=0):
    """Print the results in the terminal (used by the tests)."""
    print()
    print(build_results_text(totals, winners, unreadable_votes))
