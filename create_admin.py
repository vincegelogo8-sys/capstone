"""Create an admin account, or reset its password.  Run:  py create_admin.py"""
from getpass import getpass

from main import get_db_connection
from security import hash_password, password_problem

username = input("Admin username: ").strip()
if not username or len(username) > 50:
    raise SystemExit("Username must be 1 to 50 characters.")
print("(The password stays invisible while you type.)")
password = getpass("Admin password: ")
if password_problem(password):
    raise SystemExit(password_problem(password))
if password != getpass("Repeat password: "):
    raise SystemExit("Passwords do not match.")

with get_db_connection() as connection, connection.cursor() as cursor:
    cursor.execute("SELECT id, role FROM users WHERE username = %s", (username,))
    user = cursor.fetchone()
    if user and user["role"] != "admin":
        raise SystemExit("That username belongs to a student or adviser. Choose another.")
    if user:
        cursor.execute("UPDATE users SET password = %s WHERE id = %s", (hash_password(password), user["id"]))
    else:
        cursor.execute("INSERT INTO users (username, password, role) VALUES (%s, %s, 'admin')", (username, hash_password(password)))
    connection.commit()
print("Admin account saved. Sign in at admin_login.html")
