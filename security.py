"""Password hashing, password rules, and the failed-login limit.

Uses only Python's built-in tools, so there is nothing new to install.
"""
import hashlib
import hmac
import re
import secrets
import threading
import time

MIN_PASSWORD = 8
MAX_PASSWORD = 128

# scrypt settings. They are saved inside each hash, so they can be raised later
# without breaking the passwords that already exist.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 5
_HASH_FORMAT = re.compile(r"scrypt\$(\d+)\$(\d+)\$(\d+)\$([0-9a-f]{32})\$([0-9a-f]{64})")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)


def hash_password(password: str) -> str:
    """Returns the text to store in users.password. The password itself cannot be read from it."""
    salt = secrets.token_bytes(16)  # a different salt for every password
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def is_hashed(stored: str) -> bool:
    return bool(_HASH_FORMAT.fullmatch(stored or ""))


def verify_password(password: str, stored: str) -> bool:
    """True only for the exact password (capital letters matter). Plain-text values never match."""
    match = _HASH_FORMAT.fullmatch(stored or "")
    if not match:
        return False
    n, r, p, salt, expected = match.groups()
    try:
        digest = _scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
    except (ValueError, MemoryError, OverflowError):
        return False
    return hmac.compare_digest(digest.hex(), expected)


# Checked when the username does not exist, so both cases take about the same time.
DUMMY_HASH = hash_password(secrets.token_hex(16))


def password_problem(password: str):
    """Returns why a NEW password is not allowed, or None if it is fine."""
    if len(password) < MIN_PASSWORD:
        return f"Password must be at least {MIN_PASSWORD} characters."
    if len(password) > MAX_PASSWORD:
        return f"Password must be {MAX_PASSWORD} characters or fewer."
    if not password.strip():
        return "Password cannot be only spaces."
    return None


class LoginLimiter:
    """After 5 failed tries for one account from one IP address, wait up to 60 seconds.

    The counts are kept in memory, so they reset when the server restarts.
    """

    def __init__(self, max_attempts=5, window_seconds=60, clock=time.monotonic):
        self.max_attempts = max_attempts
        self.window = window_seconds
        self.clock = clock
        self._tries = {}  # key -> [count, time when the count resets]
        self._lock = threading.Lock()

    def start_attempt(self, key) -> int:
        """Counts one try. Returns 0 if it may go ahead, or the seconds left to wait."""
        with self._lock:
            now = self.clock()
            for old in [k for k, (_, resets) in self._tries.items() if resets <= now]:
                del self._tries[old]
            entry = self._tries.setdefault(key, [0, now + self.window])
            if entry[0] >= self.max_attempts:
                return max(1, int(entry[1] - now + 0.999))
            entry[0] += 1  # counted before checking, so many requests at once cannot slip past
            return 0

    def clear(self, key):
        with self._lock:
            self._tries.pop(key, None)
