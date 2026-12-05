"""
main.py
Written by: Member 5

Role of this file:
    The user interface: a simple window made with tkinter (it comes with Python,
    nothing to install). It has three tabs:
        1) Get Token - a student logs in and receives her voting token
        2) Vote      - the student enters the token, selects ONE candidate
                       and confirms her choice
        3) Results   - the administrator decrypts and counts the votes
    This file only shows the window; the real work is done by the other files.

Run it with:  python main.py
"""

import os
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox, simpledialog, ttk

import authentication
import config
import database
import encryption
import results
import token_manager
import voting


# ---------------------------------------------------------------- start-up

def election_exists():
    """An election exists only if BOTH the database and the key file exist."""
    return database.database_exists() and os.path.exists(config.KEY_FILE)


def set_up_new_election(window):
    """First run: ask the admin for a password and a voting time, then create
    the database, the sample students, the AES key and the deadline.

    The files are created only AFTER everything was entered, so cancelling in
    the middle does not leave half-created files behind.
    Returns the AES key, or None if the admin cancelled.
    """
    while True:
        password = simpledialog.askstring(
            "New election", "Choose an administrator password:", show="*", parent=window)
        if password is None:
            return None
        if len(password) < config.MIN_ADMIN_PASSWORD_LENGTH:
            messagebox.showerror(
                "Password too short",
                f"The password must have at least {config.MIN_ADMIN_PASSWORD_LENGTH} characters.")
            continue
        again = simpledialog.askstring(
            "New election", "Type the password again:", show="*", parent=window)
        if again is None:
            return None
        if again != password:
            messagebox.showerror("Different passwords", "The two passwords are not the same.")
            continue
        break

    minutes = simpledialog.askinteger(
        "Voting time", "How many minutes should the voting stay open?",
        initialvalue=config.DEFAULT_VOTING_MINUTES, minvalue=1, maxvalue=600, parent=window)
    if minutes is None:
        return None

    # A database without a key file is a leftover of an unfinished setup.
    database.delete_election_files()
    database.create_tables()
    authentication.add_sample_students()
    vote_key = encryption.create_and_save_key(password)
    database.save_deadline(datetime.now() + timedelta(minutes=minutes))
    return vote_key


def unlock_existing_election(window):
    """The election already exists: the admin enters the password to unlock the key.

    Returns the AES key, or None after 3 wrong passwords (or if cancelled).
    """
    for _ in range(3):
        password = simpledialog.askstring(
            "Existing election", "Administrator password:", show="*", parent=window)
        if password is None:
            return None
        vote_key = encryption.load_key(password)
        if vote_key is not None:
            return vote_key
        messagebox.showerror("Wrong password", "The administrator password is wrong.")
    return None


# -------------------------------------------------------------- main window

class VotingApp:
    """The main window of the voting system."""

    def __init__(self, window, vote_key):
        self.window = window
        self.vote_key = vote_key          # AES key, kept in memory while the app runs

        window.title("Classroom Voting System")

        ttk.Label(window, text="Class Representative Election",
                  font=("Arial", 15, "bold")).pack(pady=(12, 2))

        # Shows if the voting is open and how much time is left.
        self.time_label = ttk.Label(window, text="")
        self.time_label.pack(pady=(0, 8))

        tabs = ttk.Notebook(window)
        tabs.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.token_tab = ttk.Frame(tabs, padding=15)
        self.vote_tab = ttk.Frame(tabs, padding=15)
        self.results_tab = ttk.Frame(tabs, padding=15)
        tabs.add(self.token_tab, text="1. Get Token")
        tabs.add(self.vote_tab, text="2. Vote")
        tabs.add(self.results_tab, text="3. Results (Admin)")

        self.build_token_tab()
        self.build_vote_tab()
        self.build_results_tab()

        self.update_time_label()

    def update_time_label(self):
        """Refresh the 'time left' text. Calls itself again every second."""
        deadline = database.load_deadline()
        if deadline is None or datetime.now() > deadline:
            self.time_label.config(text="Voting is CLOSED", foreground="red")
        else:
            seconds_left = int((deadline - datetime.now()).total_seconds())
            minutes, seconds = divmod(seconds_left, 60)
            self.time_label.config(
                text=f"Voting is OPEN - time left: {minutes:02d}:{seconds:02d}",
                foreground="green")
        self.window.after(1000, self.update_time_label)

    # ------------------------------------------------------ tab 1: token

    def build_token_tab(self):
        """Create the widgets of the 'Get Token' tab."""
        frame = self.token_tab

        ttk.Label(frame, text="Student ID:").pack(anchor="w")
        self.student_id_entry = ttk.Entry(frame, width=32)
        self.student_id_entry.pack(anchor="w", pady=(0, 8))

        ttk.Label(frame, text="Password:").pack(anchor="w")
        self.student_password_entry = ttk.Entry(frame, width=32, show="*")
        self.student_password_entry.pack(anchor="w", pady=(0, 10))

        ttk.Button(frame, text="Get my token", command=self.get_token_clicked).pack(anchor="w")

        ttk.Label(frame, text="Your voting token (shown only once, keep it secret):"
                  ).pack(anchor="w", pady=(18, 2))
        self.token_display = ttk.Entry(frame, width=32, state="readonly")
        self.token_display.pack(anchor="w")

    def show_token_text(self, text):
        """Put a text inside the read-only token box."""
        self.token_display.config(state="normal")
        self.token_display.delete(0, tk.END)
        self.token_display.insert(0, text)
        self.token_display.config(state="readonly")

    def get_token_clicked(self):
        """Button 'Get my token': check the student and show her token."""
        student_id = self.student_id_entry.get().strip()
        password = self.student_password_entry.get()

        if student_id == "" or password == "":
            messagebox.showwarning("Missing data", "Please enter your student ID and password.")
            return

        token, message = token_manager.issue_token(student_id, password)
        self.student_password_entry.delete(0, tk.END)

        if token is None:
            self.show_token_text("")
            messagebox.showerror("Rejected", message)
        else:
            self.show_token_text(token)
            messagebox.showinfo("Token issued", message)

    # ------------------------------------------------------- tab 2: vote

    def build_vote_tab(self):
        """Create the widgets of the 'Vote' tab."""
        frame = self.vote_tab

        ttk.Label(frame, text="Your voting token:").pack(anchor="w")
        self.token_entry = ttk.Entry(frame, width=32)
        self.token_entry.pack(anchor="w", pady=(0, 14))

        ttk.Label(frame, text="Select ONE candidate:").pack(anchor="w", pady=(0, 4))

        # Radio buttons allow only one choice at a time.
        self.chosen_candidate = tk.StringVar(value="")
        for candidate_id, candidate_name in config.CANDIDATES.items():
            ttk.Radiobutton(frame, text=candidate_name, value=candidate_id,
                            variable=self.chosen_candidate).pack(anchor="w", pady=2)

        ttk.Button(frame, text="Submit vote", command=self.vote_clicked).pack(anchor="w", pady=16)

    def vote_clicked(self):
        """Button 'Submit vote': ask for confirmation, then send the vote."""
        token = self.token_entry.get().strip()
        candidate_id = self.chosen_candidate.get()

        if token == "":
            messagebox.showwarning("Missing token", "Please enter your voting token.")
            return
        if candidate_id == "":
            messagebox.showwarning("No candidate", "Please select a candidate.")
            return

        # Confirmation step: nothing is sent unless the student says yes.
        candidate_name = config.CANDIDATES[candidate_id]
        confirmed = messagebox.askyesno(
            "Confirm your vote",
            f"Do you want to vote for {candidate_name}?\nYou cannot change it later.")
        if not confirmed:
            return

        accepted, message = voting.cast_vote(token, candidate_id, self.vote_key)
        if accepted:
            messagebox.showinfo("Vote accepted", message)
            self.token_entry.delete(0, tk.END)
            self.chosen_candidate.set("")
        else:
            messagebox.showerror("Vote rejected", message)

    # ----------------------------------------------------- tab 3: results

    def build_results_tab(self):
        """Create the widgets of the 'Results' tab (administrator only)."""
        frame = self.results_tab

        ttk.Label(frame, text="Administrator password:").pack(anchor="w")
        self.admin_password_entry = ttk.Entry(frame, width=32, show="*")
        self.admin_password_entry.pack(anchor="w", pady=(0, 8))

        ttk.Button(frame, text="Decrypt and count votes",
                   command=self.show_results_clicked).pack(anchor="w")

        self.results_box = tk.Text(frame, height=11, width=44, state="disabled")
        self.results_box.pack(anchor="w", pady=12)

    def show_results_text(self, text):
        """Put a text inside the results box."""
        self.results_box.config(state="normal")
        self.results_box.delete("1.0", tk.END)
        self.results_box.insert("1.0", text)
        self.results_box.config(state="disabled")

    def show_results_clicked(self):
        """Button 'Decrypt and count votes': count and show the results."""
        password = self.admin_password_entry.get()
        self.admin_password_entry.delete(0, tk.END)

        ok, message, totals, winners, unreadable = results.get_final_results(password)
        if not ok:
            self.show_results_text("")
            messagebox.showerror("Rejected", message)
            return
        self.show_results_text(results.build_results_text(totals, winners, unreadable))


# --------------------------------------------------------------------- run

def main():
    window = tk.Tk()
    window.withdraw()          # hide the main window while the start-up dialogs are shown

    if election_exists():
        vote_key = unlock_existing_election(window)
    else:
        vote_key = set_up_new_election(window)

    if vote_key is None:
        window.destroy()       # the admin cancelled or failed to unlock
        return

    window.deiconify()         # show the main window
    VotingApp(window, vote_key)
    window.mainloop()


if __name__ == "__main__":
    main()
