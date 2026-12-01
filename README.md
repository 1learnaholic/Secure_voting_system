# Secure Classroom Voting System

A command-line prototype that lets eligible students vote for a class representative.
Votes are encrypted with **AES-256-GCM**, voting tokens are stored only as **SHA-256 hashes**,
each token works **once**, and votes are stored **separately from student identities**.

Written in Python for the course assignment on AES encryption and hash functions.

---

## Features

| Requirement | Where it is implemented |
|---|---|
| User interface (show candidates, select, confirm) | `main.py` |
| User authentication (simulated accounts, one token per eligible student) | `authentication.py`, `token_manager.py` |
| Token validation using hash functions | `token_manager.py` |
| Duplicate voting prevention (one atomic operation) | `voting.py` |
| AES encryption of votes + key management | `encryption.py` |
| Separation of identity and vote | `database.py` (table design), `voting.py` |
| Voting deadline | `database.py`, `voting.py` |
| Decryption, counting, winner / tie | `results.py` |
| Testing | `test_voting_system.py` |

## Project structure and team

| File | Role | Team member |
|---|---|---|
| `config.py` | Settings: candidates, file names, default voting time | Member 1 |
| `database.py` | Creates the SQLite tables, connection helper, deadline storage | Member 1 |
| `authentication.py` | Simulated student accounts, salted password hashing, login and eligibility check | Member 2 |
| `token_manager.py` | Generates tokens, hashes them, issues one token per student, validates by hash | Member 3 |
| `voting.py` | Accepts a vote: deadline check, token check, mark token used and save vote in one transaction | Member 3 |
| `encryption.py` | AES-GCM encryption/decryption of votes, creation and protection of the key | Member 4 |
| `results.py` | Admin-only decryption, counting, winner or tie | Member 4 |
| `main.py` | Command-line user interface | Member 5 |
| `test_voting_system.py` | Automatic tests for all requirements | Member 5 |

> Replace "Member 1..5" (here and in the header comment of each file) with your real names.

## Requirements

- Python 3.9 or newer
- The `cryptography` library

```bash
pip install -r requirements.txt
```

## How to run

```bash
python main.py
```

**First run:** the program creates a new election. The administrator chooses a password
(at least 8 characters) and the number of minutes the voting stays open.

**Next runs:** the administrator enters the password to unlock the election.

**Menu:**

1. Get my voting token (student login)
2. Vote (enter token, choose a candidate, confirm)
3. Show results (administrator password, only after the deadline)
4. Show voting time

To start a completely new election, delete `voting.db` and `admin_key.json`.

### Demo student accounts

| Student ID | Password | Eligible |
|---|---|---|
| S1001 | pass1001 | Yes |
| S1002 | pass1002 | Yes |
| S1003 | pass1003 | Yes |
| S1004 | pass1004 | Yes |
| S1005 | pass1005 | Yes |
| S1006 | pass1006 | Yes |
| S1007 | pass1007 | **No** |

Candidates: Aya, Rana, Shahad (change them in `config.py`).

## How to run the tests

```bash
python test_voting_system.py
```

The tests use their own temporary files (`test_voting.db`), so the real election is not touched.
They demonstrate:

1. Token issuing: eligible student accepted, second token refused, wrong password / ineligible / unknown student refused, only the hash is stored.
2. Successful voting and encrypted storage.
3. Rejection of an invalid token.
4. Prevention of token reuse.
5. **20 simultaneous submissions with the same token: exactly one is accepted.**
6. Rejection of late votes (token stays unused).
7. Accurate counting (known test votes, correct totals and winner), counting refused while voting is open or with a wrong admin password.
8. Tie and "no votes" cases.
9. A vote modified in the database is detected and not counted.

---

## How the system works

### 1. Authentication and tokens
A student logs in with her ID and password (passwords are stored as salted PBKDF2-SHA256 hashes).
If she is eligible and has not received a token yet, the system creates a random token with the
`secrets` module (10 random bytes). The token is shown **once**. The database stores only
`SHA-256(token)`.

The student's row only has a `token_issued` flag. The `tokens` table has **no student id**,
so a token hash cannot be traced back to a student.

### 2. Token validation with hashes
When a student votes, the submitted token is hashed again and the hash is looked up in the
`tokens` table. The result is `valid`, `invalid` or `used`.

### 3. Duplicate voting prevention
In `voting.py` everything happens inside one SQLite transaction started with `BEGIN IMMEDIATE`:

1. check the deadline
2. check the token hash
3. `UPDATE tokens SET used = 1 WHERE token_hash = ? AND used = 0`
4. insert the encrypted vote
5. `COMMIT`

`BEGIN IMMEDIATE` takes the write lock, so simultaneous submissions wait for each other.
The second one finds the token already used. Marking the token and saving the vote are
committed together: either both happen or neither (`ROLLBACK` on any problem).

### 4. AES encryption and the key
- **Algorithm:** AES-256 in GCM mode. GCM also authenticates the data, so a modified vote is detected.
- **Each vote** gets a new random 12-byte nonce, so equal votes give different ciphertexts.
  Votes are padded to a fixed length, so the ciphertext size does not reveal which candidate it is.
- **Key generation:** one random 256-bit key is generated when the election is created.
- **Key protection:** the key is never saved in plain text. It is encrypted with AES-GCM using a key
  derived from the administrator password (PBKDF2-SHA256, 200,000 iterations, random salt).
  Only this protected version is saved in `admin_key.json`.
- **Key access for counting:** the administrator enters the password, the password key is derived
  again and the vote key is unlocked. A wrong password fails, so only the administrator can count.
  During the election the unlocked key stays only in the memory of the running program.

### 5. Separation of identity and vote
- The `votes` table has only `vote_id` (random) and `encrypted_vote`.
- It stores **no** student name, ID, token or token hash, and **no** timestamp.
- Tables are `WITHOUT ROWID`, so the row order does not reveal who voted first.

### 6. Deadline
The closing time is saved in the database. `cast_vote` checks it **inside** the transaction, so a
late vote cannot slip in. Counting is refused until the deadline has passed.

### 7. Results
After the deadline the administrator enters the password. All votes are decrypted and counted,
the totals are printed, and the winner (or a tie) is reported. Votes that fail to decrypt are
reported as unreadable instead of being counted.

---

## Privacy limitations (for the report)

This is a prototype. Its limits:

- **One database file.** Identity data (`students`) and votes are in separate tables with no link
  between them, but they are still in the same file. Whoever controls the server can see both.
  A single file was chosen because saving a vote and marking its token as used must be one atomic transaction.
- **The server sees the vote at the moment of voting.** The running program receives the token and the
  chosen candidate before encrypting. The system relies on the voting server being honest.
- **The key is in memory while the election runs.** Someone with access to the running server could read it.
  The saved key is only as strong as the administrator password.
- **Timing and logging.** We store no timestamps, but if a real server logged the time of token issuing
  and of voting, the two could be correlated. Low-level storage details of the database file might also leak the order.
- **Small groups.** In a small class, a unanimous result shows how everyone voted, and with few voters
  it is easier to guess who voted for whom.
- **Token handling.** The token is the only proof of the right to vote. A student who loses it cannot vote
  again, and a student who gives it away lets someone else vote for her. A student can also prove how she
  voted by showing her token and choice (no coercion resistance).
- **Simulated accounts.** Real accounts would come from a university system, with HTTPS and a login rate limit.
- **Administrator.** The administrator can decrypt votes, but cannot link them to students.

## Challenges we faced (ideas for the report)

- Making "mark token as used" and "save vote" one operation without storing a link between the token and the vote.
  Solved with one SQLite transaction and separate tables.
- Preventing double voting with simultaneous submissions. Solved with `BEGIN IMMEDIATE` and tested with 20 threads.
- Protecting the AES key so it can be used for counting only by the administrator.
  Solved by encrypting it with a key derived from the administrator password.
- Hiding information that is not obvious: the length of the encrypted vote, the order of rows, timestamps.
  Solved with padding, random ids and no timestamps.
- Usability: a simple numbered menu, a confirmation step before the vote is sent, a visible time-left message,
  and clear error messages (without telling an attacker whether the ID or the password was wrong).
