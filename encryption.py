"""
encryption.py
Written by: Member 4

Role of this file:
    AES encryption of the votes and the management of the encryption key.

How the key is GENERATED:
    A random 256-bit AES key is created once, when the election is set up.

How the key is PROTECTED:
    The key is never saved as plain text. It is encrypted (with AES-GCM) using
    a second key that is derived from the administrator password with
    PBKDF2 and a random salt. Only the encrypted key is written to KEY_FILE.

How the key is ACCESSED for counting:
    The administrator enters the password, the second key is derived again,
    and it decrypts the file to get the vote key back. A wrong password makes
    the decryption fail, so only the administrator can count the votes.

Mode used: AES-256-GCM. It encrypts AND detects any change of the data,
so a modified vote is noticed during counting.
"""

import hashlib
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import config

# Votes are padded to this length so all encrypted votes have the same size
# (the size of a ciphertext would otherwise reveal the length of the candidate id).
VOTE_LENGTH = 16

# Extra data that is authenticated together with every vote (not secret).
VOTE_LABEL = b"classroom-vote"


def derive_password_key(admin_password, salt):
    """Turn the admin password into a 256-bit key using PBKDF2-SHA256."""
    return hashlib.pbkdf2_hmac(
        "sha256", admin_password.encode("utf-8"), salt, 200000, dklen=32
    )


def create_and_save_key(admin_password):
    """Generate the AES vote key, protect it with the admin password, save it.

    Returns the plain key (it stays in memory while the election is running).
    """
    vote_key = AESGCM.generate_key(bit_length=256)

    salt = os.urandom(16)
    nonce = os.urandom(12)
    password_key = derive_password_key(admin_password, salt)
    protected_key = AESGCM(password_key).encrypt(nonce, vote_key, None)

    key_data = {
        "salt": salt.hex(),
        "nonce": nonce.hex(),
        "protected_key": protected_key.hex(),
    }
    with open(config.KEY_FILE, "w") as key_file:
        json.dump(key_data, key_file)

    return vote_key


def load_key(admin_password):
    """Unlock the vote key with the admin password.

    Returns the key, or None if the password is wrong or the file is missing.
    """
    if not os.path.exists(config.KEY_FILE):
        return None

    with open(config.KEY_FILE, "r") as key_file:
        key_data = json.load(key_file)

    salt = bytes.fromhex(key_data["salt"])
    nonce = bytes.fromhex(key_data["nonce"])
    protected_key = bytes.fromhex(key_data["protected_key"])

    password_key = derive_password_key(admin_password, salt)
    try:
        return AESGCM(password_key).decrypt(nonce, protected_key, None)
    except InvalidTag:
        return None   # wrong password


def encrypt_vote(vote_key, candidate_id):
    """Encrypt one vote (a candidate id). Returns hex text: nonce + ciphertext.

    A new random nonce is used for every vote, so two votes for the same
    candidate look completely different after encryption.
    """
    padded_vote = candidate_id.ljust(VOTE_LENGTH).encode("utf-8")
    nonce = os.urandom(12)
    ciphertext = AESGCM(vote_key).encrypt(nonce, padded_vote, VOTE_LABEL)
    return (nonce + ciphertext).hex()


def decrypt_vote(vote_key, encrypted_vote):
    """Decrypt one stored vote and return the candidate id.

    Raises InvalidTag if the data was changed or the key is wrong.
    """
    raw_data = bytes.fromhex(encrypted_vote)
    nonce = raw_data[:12]
    ciphertext = raw_data[12:]
    padded_vote = AESGCM(vote_key).decrypt(nonce, ciphertext, VOTE_LABEL)
    return padded_vote.decode("utf-8").strip()
