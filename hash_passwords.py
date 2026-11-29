"""One-time conversion of the old plain-text passwords into hashed ones.

1. Stop the server.
2. BACK UP the database (phpMyAdmin > capstone_matcher_db > Export).
3. Run:  py hash_passwords.py

Nobody gets a new password: everyone signs in with the same one as before
(capital letters now matter). Running it twice is safe.
"""
from main import get_db_connection
from security import MIN_PASSWORD, hash_password, is_hashed


def convert(connection):
    """Hashes every password that is still plain text. Returns (converted, short_usernames)."""
    converted, short = 0, []
    with connection.cursor() as cursor:
        cursor.execute("SELECT id, username, password FROM users FOR UPDATE")
        for user in cursor.fetchall():
            if is_hashed(user["password"]):
                continue
            if len(user["password"]) < MIN_PASSWORD:
                short.append(user["username"])
            cursor.execute("UPDATE users SET password = %s WHERE id = %s",
                           (hash_password(user["password"]), user["id"]))
            converted += 1
    connection.commit()  # all or nothing: an error before this line changes no password
    return converted, short


def check_column(cursor):
    """A short password column would silently cut off the hash and lock everyone out."""
    cursor.execute("""
        SELECT CHARACTER_MAXIMUM_LENGTH AS size FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'password'
    """)
    row = cursor.fetchone()
    if not row or row["size"] < 200:
        raise SystemExit("Stopped: users.password must be VARCHAR(255). Nothing was changed.")


def main():
    print("This replaces plain-text passwords with hashed ones. It cannot be undone.")
    if input("Have you backed up the database? Type YES to continue: ").strip() != "YES":
        raise SystemExit("Stopped. Nothing was changed.")
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            check_column(cursor)
        converted, short = convert(connection)
    print(f"Done. Passwords converted: {converted}")
    if short:
        print(f"These accounts have passwords shorter than {MIN_PASSWORD} characters. Please change them:")
        for username in short:
            print("  -", username)
        print("Students and advisers: Accounts page > Edit. Admin: run  py create_admin.py")


if __name__ == "__main__":
    main()
