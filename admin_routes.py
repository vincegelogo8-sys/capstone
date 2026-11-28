"""Admin-only routes for managing student and adviser accounts."""
import secrets
import time
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

SESSION_SECONDS = 8 * 60 * 60
_sessions = {}  # token -> (user_id, expiry). Cleared when the server restarts.


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = (user_id, time.time() + SESSION_SECONDS)
    return token


class AccountData(BaseModel):
    username: str
    password: Optional[str] = None   # blank on edit = keep the current password
    name: Optional[str] = None       # advisers only
    max_slots: int = 5               # advisers only


def current_user_dependency(get_db_connection):
    """Returns the signed-in user, or rejects the request with 401."""
    def current_user(authorization: str = Header(default="")):
        token = authorization.removeprefix("Bearer ").strip()
        session = _sessions.get(token)
        if not session or session[1] < time.time():
            _sessions.pop(token, None)
            raise HTTPException(status_code=401, detail="Please sign in again.")
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT id, username, role, associated_id FROM users WHERE id = %s", (session[0],))
            user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=401, detail="This account no longer exists.")
        return user
    return current_user


def build_admin_router(get_db_connection):
    current_user = current_user_dependency(get_db_connection)

    def require_admin(user: dict = Depends(current_user)):
        if user["role"] != "admin":
            raise HTTPException(status_code=403, detail="Admin access only.")

    router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])

    def check_role(role: str):
        if role not in ("student", "teacher"):
            raise HTTPException(status_code=404, detail="Unknown account type.")

    def clean(data: AccountData, role: str, creating: bool):
        data.username = data.username.strip()
        data.name = (data.name or "").strip()
        if not data.username or len(data.username) > 50:
            raise HTTPException(status_code=400, detail="Username must be 1 to 50 characters.")
        if creating and not data.password:
            raise HTTPException(status_code=400, detail="Password is required.")
        if data.password and len(data.password) > 255:
            raise HTTPException(status_code=400, detail="Password is too long.")
        if role == "teacher":
            if not data.name or len(data.name) > 255:
                raise HTTPException(status_code=400, detail="Adviser name must be 1 to 255 characters.")
            if not 1 <= data.max_slots <= 100:
                raise HTTPException(status_code=400, detail="Maximum slots must be from 1 to 100.")

    def check_username_free(cursor, username, own_id=0):
        cursor.execute("SELECT id FROM users WHERE username = %s AND id <> %s", (username, own_id))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Username taken.")

    def find_user(cursor, role, user_id):
        cursor.execute("SELECT * FROM users WHERE id = %s AND role = %s FOR UPDATE", (user_id, role))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Account not found.")
        return user

    @router.get("/accounts")
    def list_accounts():
        # Passwords are never sent to the browser.
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("""
                SELECT u.id, u.username, a.id AS assignment_id, a.project_title, adv.name AS adviser_name
                FROM users u
                LEFT JOIN assignments a ON a.student_username = u.username
                LEFT JOIN advisers adv ON adv.id = a.adviser_id
                WHERE u.role = 'student' ORDER BY u.username
            """)
            students = cursor.fetchall()
            cursor.execute("""
                SELECT u.id, u.username, adv.name, adv.current_slots, adv.max_slots
                FROM users u JOIN advisers adv ON adv.id = u.associated_id
                WHERE u.role = 'teacher' ORDER BY adv.name
            """)
            advisers = cursor.fetchall()
        return {"students": students, "advisers": advisers}

    @router.post("/accounts/{role}")
    def add_account(role: str, data: AccountData):
        check_role(role)
        clean(data, role, creating=True)
        with get_db_connection() as connection, connection.cursor() as cursor:
            check_username_free(cursor, data.username)
            adviser_id = None
            if role == "teacher":
                cursor.execute(
                    "INSERT INTO advisers (name, expertise, current_slots, max_slots) VALUES (%s, '', 0, %s)",
                    (data.name, data.max_slots))
                adviser_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO users (username, password, role, associated_id) VALUES (%s, %s, %s, %s)",
                (data.username, data.password, role, adviser_id))
            connection.commit()
        return {"status": "success"}

    @router.put("/accounts/{role}/{user_id}")
    def edit_account(role: str, user_id: int, data: AccountData):
        check_role(role)
        clean(data, role, creating=False)
        with get_db_connection() as connection, connection.cursor() as cursor:
            user = find_user(cursor, role, user_id)
            check_username_free(cursor, data.username, user_id)
            if role == "teacher":
                cursor.execute("SELECT current_slots FROM advisers WHERE id = %s FOR UPDATE", (user["associated_id"],))
                adviser = cursor.fetchone()
                if adviser and data.max_slots < adviser["current_slots"]:
                    raise HTTPException(status_code=400,
                        detail=f"This adviser already has {adviser['current_slots']} assigned. Maximum slots can't be lower.")
                cursor.execute("UPDATE advisers SET name = %s, max_slots = %s WHERE id = %s",
                               (data.name, data.max_slots, user["associated_id"]))
            else:
                # Assignments are linked by username, so rename them too.
                cursor.execute("UPDATE assignments SET student_username = %s WHERE student_username = %s",
                               (data.username, user["username"]))
            cursor.execute("UPDATE users SET username = %s, password = %s WHERE id = %s",
                           (data.username, data.password or user["password"], user_id))
            connection.commit()
        return {"status": "success"}

    def release_assignment(cursor, username):
        cursor.execute("SELECT id, adviser_id FROM assignments WHERE student_username = %s FOR UPDATE", (username,))
        for row in cursor.fetchall():
            cursor.execute("UPDATE advisers SET current_slots = GREATEST(current_slots - 1, 0) WHERE id = %s",
                           (row["adviser_id"],))
            cursor.execute("DELETE FROM assignments WHERE id = %s", (row["id"],))

    @router.delete("/accounts/student/{user_id}/assignment")
    def unlock_student(user_id: int):
        with get_db_connection() as connection, connection.cursor() as cursor:
            release_assignment(cursor, find_user(cursor, "student", user_id)["username"])
            connection.commit()
        return {"status": "success"}

    @router.delete("/accounts/{role}/{user_id}")
    def delete_account(role: str, user_id: int):
        check_role(role)
        with get_db_connection() as connection, connection.cursor() as cursor:
            user = find_user(cursor, role, user_id)
            if role == "student":
                release_assignment(cursor, user["username"])
            else:
                # Students assigned to this adviser become free to choose again.
                cursor.execute("DELETE FROM assignments WHERE adviser_id = %s", (user["associated_id"],))
                cursor.execute("DELETE FROM advisers WHERE id = %s", (user["associated_id"],))
            cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
            connection.commit()
        return {"status": "success"}

    return router
