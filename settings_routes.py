"""Account Settings: every signed-in person manages only their OWN photo, name, email and password.

Like the reference project (skillsync2), this is one page for every role. The person is always
taken from the login, never from the request.
Photos are saved OUTSIDE the project folder (next to the concept proposal PDFs) and are sent
back only to a signed-in browser.
"""
import logging
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from account_options import EMAIL_ENDING
from admin_routes import create_session, current_user_dependency
from proposals import UPLOAD_DIR
from security import LoginLimiter, hash_password, password_problem, verify_password

log = logging.getLogger("skillsync")

PHOTO_DIR = UPLOAD_DIR / "profile_photos"
MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MB
PHOTO_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def photo_type(data: bytes):
    """The real type, judged from the file's first bytes (the file name and the browser can lie)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def bad(message, status=400):
    raise HTTPException(status_code=status, detail=message)


def remove_photo_file(stored_name):
    if stored_name:
        try:
            (PHOTO_DIR / Path(stored_name).name).unlink(missing_ok=True)
        except OSError as error:
            print(f"Could not delete the old profile photo {stored_name}: {error}")


def build_settings_router(get_db_connection):
    router = APIRouter(prefix="/api/account")
    current_user = current_user_dependency(get_db_connection)
    password_limiter = LoginLimiter()

    def server_error():
        log.exception("Server error")
        return HTTPException(status_code=500, detail="Something went wrong on the server. Please try again.")

    @router.get("")
    def my_account(user: dict = Depends(current_user)):
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                cursor.execute("SELECT username, full_name, email, profile_photo FROM users WHERE id = %s",
                               (user["id"],))
                row = cursor.fetchone()
                name = row["full_name"] or row["username"]
                if user["role"] == "teacher":
                    cursor.execute("SELECT name FROM advisers WHERE id = %s", (user["associated_id"],))
                    adviser = cursor.fetchone()
                    name = (adviser["name"] if adviser else None) or name
            return {"name": name, "email": row["email"] or "", "username": row["username"],
                    "role": user["role"], "has_photo": bool(row["profile_photo"]),
                    "email_ending": EMAIL_ENDING if user["role"] != "admin" else "",
                    # Students and advisers are renamed by the admin on the Accounts page.
                    "can_edit_username": user["role"] == "admin"}
        except HTTPException: raise
        except Exception: raise server_error()

    @router.put("")
    def save_account(data: dict, user: dict = Depends(current_user)):
        name = " ".join(str(data.get("name", "")).split())
        email = str(data.get("email", "")).strip().lower()
        if not name or len(name) > 255:
            bad("Full name must be 1 to 255 characters.")
        if len(email) > 255 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            bad("Enter a valid email address.")
        if user["role"] != "admin" and EMAIL_ENDING and not email.endswith(EMAIL_ENDING):
            bad(f"Email must end with {EMAIL_ENDING}")
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                cursor.execute("SELECT id FROM users WHERE email = %s AND id <> %s", (email, user["id"]))
                if cursor.fetchone():
                    bad("Email is already used.")
                cursor.execute("SELECT username FROM users WHERE id = %s FOR UPDATE", (user["id"],))
                username = cursor.fetchone()["username"]
                typed = str(data.get("username", username)).strip()
                if user["role"] == "admin" and typed != username:  # only the admin may rename themselves
                    if not typed or len(typed) > 50:
                        bad("Username must be 1 to 50 characters.")
                    if "@" in typed:  # so it can never be mistaken for an email at login
                        bad('Username cannot contain "@".')
                    cursor.execute("SELECT id FROM users WHERE username = %s AND id <> %s", (typed, user["id"]))
                    if cursor.fetchone():
                        bad("Username taken.")
                    username = typed
                cursor.execute("UPDATE users SET username = %s, full_name = %s, email = %s WHERE id = %s",
                               (username, name, email, user["id"]))
                if user["role"] == "teacher":  # the adviser's name is also what students see
                    cursor.execute("UPDATE advisers SET name = %s WHERE id = %s", (name, user["associated_id"]))
                connection.commit()
            return {"status": "success", "name": name, "email": email, "username": username}
        except HTTPException: raise
        except Exception: raise server_error()

    @router.put("/password")
    def change_password(data: dict, request: Request, user: dict = Depends(current_user)):
        current = str(data.get("current_password", ""))
        new = str(data.get("new_password", ""))
        if new != str(data.get("new_password_repeat", "")):
            bad("The two new passwords do not match.")
        problem = password_problem(new)
        if problem:
            bad(problem)
        key = ("password", user["id"])
        wait = password_limiter.start_attempt(key)
        if wait:
            bad(f"Too many failed attempts. Try again in {wait} seconds.", 429)
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                cursor.execute("SELECT password FROM users WHERE id = %s FOR UPDATE", (user["id"],))
                stored = cursor.fetchone()["password"]
                if len(current) > 1024 or not verify_password(current, stored):
                    bad("The current password is not correct.")
                if verify_password(new, stored):
                    bad("Choose a new password that is different from the current one.")
                new_hash = hash_password(new)
                cursor.execute("UPDATE users SET password = %s WHERE id = %s", (new_hash, user["id"]))
                connection.commit()
            password_limiter.clear(key)
            # Every older login stops working, including this one. A fresh token keeps this browser signed in.
            return {"status": "success", "token": create_session(user["id"], new_hash)}
        except HTTPException: raise
        except Exception: raise server_error()

    @router.get("/photo")
    def get_photo(request: Request, user: dict = Depends(current_user)):
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT profile_photo FROM users WHERE id = %s", (user["id"],))
            stored = cursor.fetchone()["profile_photo"]
        path = PHOTO_DIR / Path(stored).name if stored else None
        if not path or not path.is_file():
            return Response(status_code=204)  # no photo: the page shows initials instead
        etag = f'"{path.stem}"'
        headers = {"ETag": etag, "Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        content = path.read_bytes()
        return Response(content=content, media_type=photo_type(content) or "application/octet-stream", headers=headers)

    @router.put("/photo")
    async def upload_photo(request: Request, user: dict = Depends(current_user)):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_PHOTO_BYTES:
                bad("The photo must be 2 MB or smaller.", 413)
        kind = photo_type(bytes(data))
        if not kind:
            bad("Please choose a JPG, PNG or WebP image.")
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        stored = secrets.token_hex(24) + PHOTO_TYPES[kind]  # never use the uploaded name on disk
        (PHOTO_DIR / stored).write_bytes(bytes(data))
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                cursor.execute("SELECT profile_photo FROM users WHERE id = %s FOR UPDATE", (user["id"],))
                old = cursor.fetchone()["profile_photo"]
                cursor.execute("UPDATE users SET profile_photo = %s WHERE id = %s", (stored, user["id"]))
                connection.commit()
        except Exception:
            remove_photo_file(stored)
            raise
        remove_photo_file(old)  # only after the new one is safely saved
        return {"status": "success"}

    @router.delete("/photo")
    def remove_photo(user: dict = Depends(current_user)):
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT profile_photo FROM users WHERE id = %s FOR UPDATE", (user["id"],))
            old = cursor.fetchone()["profile_photo"]
            cursor.execute("UPDATE users SET profile_photo = NULL WHERE id = %s", (user["id"],))
            connection.commit()
        remove_photo_file(old)
        return {"status": "success"}

    return router
