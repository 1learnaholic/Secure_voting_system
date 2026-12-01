"""
main.py
Written by: Member 5

Role of this file:
    The user interface (command line). It shows the menu and the candidates,
    lets a student get a token and vote (with a confirmation step), and lets the
    administrator see the results. All the real work is done by the other files.

Run it with:  python main.py
"""

import getpass
from datetime import datetime, timedelta

import authentication
import config
import database
import encryption
import results
import token_manager
import voting


def ask_admin_password_for_setup():
    """Ask the administrator to choose a password (typed twice)."""
    while True:
        password = getpass.getpass("Choose an administrator password: ")
        if len(password) < config.MIN_ADMIN_PASSWORD_LENGTH:
            print(f"The password must have at least {config.MIN_ADMIN_PASSWORD_LENGTH} characters.")
            continue
        if password != getpass.getpass("Type it again: "):
            print("The two passwords are different. Try again.")
            continue
        return password


def ask_voting_minutes():
    """Ask how many minutes the voting stays open."""
    text = input(f"Voting time in minutes [{config.DEFAULT_VOTING_MINUTES}]: ").strip()
    if text.isdigit() and int(text) > 0:
        return int(text)
    return config.DEFAULT_VOTING_MINUTES


def setup_new_election():
    """First run: create the database, the students, the AES key and the deadline.

    Returns the AES key (kept in memory while the program runs).
    """
    print("\n--- Setting up a new election ---")
    database.create_tables()
    authentication.add_sample_students()

    admin_password = ask_admin_password_for_setup()
    vote_key = encryption.create_and_save_key(admin_password)

    minutes = ask_voting_minutes()
    deadline = datetime.now() + timedelta(minutes=minutes)
    database.save_deadline(deadline)

    print(f"Election created. Voting closes at {deadline.strftime('%H:%M:%S')}.")
    return vote_key


def resume_election():
    """The election already exists: the admin unlocks the AES key to continue.

    Returns the AES key, or None after 3 wrong passwords.
    """
    print("\n--- An election already exists ---")
    for _ in range(3):
        password = getpass.getpass("Administrator password: ")
        vote_key = encryption.load_key(password)
        if vote_key is not None:
            return vote_key
        print("Wrong password.")
    return None


def show_time_left():
    """Print the closing time and whether voting is still open."""
    deadline = database.load_deadline()
    if database.deadline_has_passed():
        print("Voting is CLOSED.")
    else:
        seconds_left = int((deadline - datetime.now()).total_seconds())
        print(f"Voting is OPEN. Time left: {seconds_left // 60} min {seconds_left % 60} sec.")


def get_token_screen():
    """Menu option 1: a student logs in and receives her voting token."""
    print("\n--- Get your voting token ---")
    student_id = input("Student ID: ").strip()
    password = getpass.getpass("Password: ")

    token, message = token_manager.issue_token(student_id, password)
    if token is None:
        print("Rejected:", message)
    else:
        print(message)
        print("YOUR VOTING TOKEN:", token)
        print("Write it down now. It will not be shown again.")


def show_candidates():
    """Print the numbered list of candidates and return it as a list of ids."""
    candidate_ids = list(config.CANDIDATES.keys())
    print("\nCandidates:")
    for number, candidate_id in enumerate(candidate_ids, start=1):
        print(f"  {number}. {config.CANDIDATES[candidate_id]}")
    return candidate_ids


def vote_screen(vote_key):
    """Menu option 2: the student enters her token, picks a candidate and confirms."""
    print("\n--- Vote ---")
    show_time_left()
    if database.deadline_has_passed():
        return

    token = input("Enter your voting token: ").strip()
    candidate_ids = show_candidates()

    choice = input("Choose a candidate number: ").strip()
    if not choice.isdigit() or not (1 <= int(choice) <= len(candidate_ids)):
        print("Invalid choice. Nothing was saved.")
        return
    candidate_id = candidate_ids[int(choice) - 1]

    # Confirmation step: the vote is only sent after the student says yes.
    answer = input(f"Confirm your vote for {config.CANDIDATES[candidate_id]}? (y/n): ").strip().lower()
    if answer != "y":
        print("Vote cancelled. Nothing was saved.")
        return

    accepted, message = voting.cast_vote(token, candidate_id, vote_key)
    print(message)


def results_screen():
    """Menu option 3: the administrator decrypts and counts the votes."""
    print("\n--- Results (administrator only) ---")
    password = getpass.getpass("Administrator password: ")

    ok, message, totals, winners, unreadable = results.get_final_results(password)
    if not ok:
        print("Rejected:", message)
        return
    results.print_results(totals, winners, unreadable)


def main():
    print("=== Secure Classroom Voting System ===")

    if database.database_exists():
        vote_key = resume_election()
        if vote_key is None:
            print("Could not unlock the election. Closing the program.")
            return
    else:
        vote_key = setup_new_election()

    while True:
        print("\n1) Get my voting token")
        print("2) Vote")
        print("3) Show results (administrator)")
        print("4) Show voting time")
        print("0) Exit")
        option = input("Choose: ").strip()

        if option == "1":
            get_token_screen()
        elif option == "2":
            vote_screen(vote_key)
        elif option == "3":
            results_screen()
        elif option == "4":
            show_time_left()
        elif option == "0":
            print("Goodbye!")
            break
        else:
            print("Please choose a number from the menu.")


if __name__ == "__main__":
    main()
