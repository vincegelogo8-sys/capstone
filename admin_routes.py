"""Login sessions, and the admin-only routes for managing student and adviser accounts."""
import hashlib
import hmac
import re
import secrets
import time
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from account_options import ACCOUNTS_PER_PAGE, COURSES, EMAIL_ENDING, SECTIONS, YEAR_LEVELS
from matching import SKILL_ORDER, read_skills
from security import hash_password, password_problem

SESSION_SECONDS = 8 * 60 * 60
MAX_BULK_IDS = 500
# token -> (user_id, expiry, password mark). Cleared when the server restarts.
_sessions = {}


def _password_mark(stored_password: str) -> str:
    # Changes whenever the password changes, which cancels that account's older logins.
    return hashlib.sha256(stored_password.encode("utf-8")).hexdigest()


def create_session(user_id: int, stored_password: str) -> str:
    now = time.time()
    for old in [t for t, session in list(_sessions.items()) if session[1] < now]:
        _sessions.pop(old, None)
    token = secrets.token_urlsafe(32)
    _sessions[token] = (user_id, now + SESSION_SECONDS, _password_mark(stored_password))
    return token


def token_from(authorization: str) -> str:
    return authorization.removeprefix("Bearer ").strip()


def session_user_id(token: str):
    """Who this login token belongs to, or None when it is unknown or expired."""
    session = _sessions.get(token)
    return session[0] if session and session[1] >= time.time() else None


def end_session(token: str):
    _sessions.pop(token, None)


def end_user_sessions(user_ids):
    """Signs these accounts out everywhere. Old logins do not come back after reactivation."""
    user_ids = set(user_ids)
    for token in [t for t, session in list(_sessions.items()) if session[0] in user_ids]:
        _sessions.pop(token, None)


class AccountData(BaseModel):
    username: str
    password: Optional[str] = None        # blank on edit = keep the current password
    email: str = ""
    name: str = ""                        # full name
    # students only
    student_number: str = ""
    course: str = ""
    year_level: Optional[int] = None
    section: str = ""
    # advisers only
    department: str = ""


DEFAULT_MAX_SLOTS = 5      # every new adviser starts here; change it on the Advisory Limits page
MAX_SLOTS_LIMIT = 100


class LimitData(BaseModel):
    max_slots: int


class StatusData(BaseModel):
    action: str                           # "activate" or "deactivate"
    role: str
    ids: Optional[List[int]] = None       # the ticked accounts, or...
    all_matching: bool = False            # ...every student that matches the filters below
    status: str = "all"
    course: str = ""
    section: str = ""
    q: str = ""
    expected_count: Optional[int] = None  # how many the admin saw before confirming


def current_user_dependency(get_db_connection):
    """Returns the signed-in user, or rejects the request with 401."""
    def current_user(authorization: str = Header(default="")):
        token = token_from(authorization)
        session = _sessions.get(token)
        if not session or session[1] < time.time():
            _sessions.pop(token, None)
            raise HTTPException(status_code=401, detail="Please sign in again.")
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, username, password, role, associated_id, deactivated_at
                FROM users WHERE id = %s
            """, (session[0],))
            user = cursor.fetchone()
        if not user:
            end_session(token)
            raise HTTPException(status_code=401, detail="This account no longer exists.")
        if user.pop("deactivated_at") is not None:
            end_session(token)
            raise HTTPException(status_code=401, detail="This account has been deactivated.")
        if not hmac.compare_digest(_password_mark(user.pop("password")), session[2]):
            end_session(token)
            raise HTTPException(status_code=401, detail="Your password was changed. Please sign in again.")
        return user
    return current_user


# ─── LISTING AND FILTERS ───────────────────────────────────────────
STUDENT_FROM = "FROM users u LEFT JOIN student_profiles p ON p.user_id = u.id"
TEACHER_FROM = "FROM users u JOIN advisers adv ON adv.id = u.associated_id"


def like_text(text):
    # Makes % and _ typed in the search box mean themselves.
    return "%" + text.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"


def build_filter(role, status, course, section, q):
    """Returns the WHERE text and its values. The values are never pasted into the SQL."""
    where, values = ["u.role = %s"], [role]
    if status == "active":
        where.append("u.deactivated_at IS NULL")
    elif status == "deactivated":
        where.append("u.deactivated_at IS NOT NULL")
    if role == "student":
        if course:
            where.append("p.course = %s")
            values.append(course)
            if section:
                where.append("p.section = %s")
                values.append(section)
    if q:
        columns = ["u.username", "u.email"]
        columns += ["u.full_name", "p.student_number"] if role == "student" else ["adv.name"]
        where.append("(" + " OR ".join(f"{c} LIKE %s ESCAPE '!'" for c in columns) + ")")
        values += [like_text(q)] * len(columns)
    return " WHERE " + " AND ".join(where), values


def clean_filter(role, status, course, section, q):
    """For the list: a filter that is not valid is simply ignored."""
    status = status if status in ("active", "deactivated") else "all"
    course = course if role == "student" and course in COURSES else ""
    section = section if course and section in SECTIONS else ""
    return status, course, section, q.strip()[:100]


def build_admin_router(get_db_connection):
    current_user = current_user_dependency(get_db_connection)

    def require_admin(user: dict = Depends(current_user)):
        if user["role"] != "admin":
            raise HTTPException(status_code=403, detail="Admin access only.")

    router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])

    def check_role(role: str):
        if role not in ("student", "teacher"):
            raise HTTPException(status_code=404, detail="Unknown account type.")

    def fail(message):
        raise HTTPException(status_code=400, detail=message)

    def clean(data: AccountData, role: str, creating: bool):
        data.username = data.username.strip()
        data.email = data.email.strip().lower()
        data.name = " ".join(data.name.split())
        data.student_number = data.student_number.strip()
        data.department = data.department.strip()
        if not data.username or len(data.username) > 50:
            fail("Username must be 1 to 50 characters.")
        if not data.name or len(data.name) > 255:
            fail("Full name must be 1 to 255 characters.")
        if len(data.email) > 255 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", data.email):
            fail("Enter a valid email address.")
        if EMAIL_ENDING and not data.email.endswith(EMAIL_ENDING):
            fail(f"Email must end with {EMAIL_ENDING}")
        if creating and not data.password:
            fail("Password is required.")
        if data.password:  # checked only when a new password is being set
            problem = password_problem(data.password)
            if problem:
                fail(problem)
        if role == "student":
            if not data.student_number or len(data.student_number) > 50:
                fail("Student number must be 1 to 50 characters.")
            if data.course not in COURSES:
                fail("Choose a course.")
            if data.year_level not in YEAR_LEVELS:
                fail("Choose a year level.")
            if data.section not in SECTIONS:
                fail("Choose a section.")
        else:
            if not data.department or len(data.department) > 150:
                fail("Department must be 1 to 150 characters.")

    def check_unique(cursor, data, role, own_id=0, old_username=None):
        # A new username may not contain "@", so it can never be mistaken for an email at login.
        if "@" in data.username and data.username != old_username:
            fail('Username cannot contain "@".')
        cursor.execute("SELECT id FROM users WHERE username = %s AND id <> %s", (data.username, own_id))
        if cursor.fetchone():
            fail("Username taken.")
        cursor.execute("SELECT deactivated_at FROM users WHERE email = %s AND id <> %s", (data.email, own_id))
        other = cursor.fetchone()
        if other:
            fail("This email belongs to a deactivated account. Activate it instead."
                 if other["deactivated_at"] is not None else "Email is already used.")
        if role == "student":
            cursor.execute("""
                SELECT u.deactivated_at FROM student_profiles p JOIN users u ON u.id = p.user_id
                WHERE p.student_number = %s AND p.user_id <> %s
            """, (data.student_number, own_id))
            other = cursor.fetchone()
            if other:
                fail("This student number belongs to a deactivated account. Activate it instead."
                     if other["deactivated_at"] is not None else "Student number is already used.")

    def find_user(cursor, role, user_id):
        cursor.execute("SELECT * FROM users WHERE id = %s AND role = %s FOR UPDATE", (user_id, role))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Account not found.")
        return user

    def save_student_profile(cursor, user_id, data):
        values = (data.student_number, data.course, data.year_level, data.section)
        cursor.execute("SELECT user_id FROM student_profiles WHERE user_id = %s", (user_id,))
        if cursor.fetchone():
            cursor.execute("""UPDATE student_profiles
                SET student_number = %s, course = %s, year_level = %s, section = %s WHERE user_id = %s""",
                           values + (user_id,))
        else:
            cursor.execute("""INSERT INTO student_profiles
                (student_number, course, year_level, section, user_id) VALUES (%s, %s, %s, %s, %s)""",
                           values + (user_id,))

    @router.get("/accounts")
    def list_accounts(role: str = "student", status: str = "all", course: str = "",
                      section: str = "", q: str = "", page: int = 1):
        # Passwords are never sent to the browser.
        check_role(role)
        status, course, section, q = clean_filter(role, status, course, section, q)
        where, values = build_filter(role, status, course, section, q)
        source = STUDENT_FROM if role == "student" else TEACHER_FROM
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute(f"SELECT COUNT(*) AS total {source}{where}", values)
            total = cursor.fetchone()["total"]
            pages = max(1, (total + ACCOUNTS_PER_PAGE - 1) // ACCOUNTS_PER_PAGE)
            page = min(max(1, page), pages)
            limit = [ACCOUNTS_PER_PAGE, (page - 1) * ACCOUNTS_PER_PAGE]
            if role == "student":
                columns = """u.id, u.username, u.email, u.full_name AS name, u.deactivated_at,
                    p.student_number, p.course, p.year_level, p.section"""
            else:
                columns = """u.id, u.username, u.email, adv.name, u.deactivated_at, adv.department"""
            cursor.execute(f"SELECT {columns} {source}{where} ORDER BY u.id DESC LIMIT %s OFFSET %s",
                           values + limit)
            accounts = cursor.fetchall()
            counts = {}
            for kind in ("student", "teacher"):
                cursor.execute("SELECT COUNT(*) AS total FROM users WHERE role = %s", (kind,))
                counts[kind] = cursor.fetchone()["total"]
            cursor.execute("""SELECT COUNT(*) AS total FROM users
                WHERE role IN ('student', 'teacher') AND (email IS NULL OR email = '')""")
            missing_email = cursor.fetchone()["total"]
        for account in accounts:
            account["active"] = account.pop("deactivated_at") is None
        return {
            "accounts": accounts, "total": total, "page": page, "pages": pages,
            "counts": counts, "missing_email": missing_email,
            "options": {"courses": COURSES, "sections": SECTIONS, "email_ending": EMAIL_ENDING,
                        "year_levels": [{"value": k, "label": v} for k, v in YEAR_LEVELS.items()]},
        }

    @router.post("/accounts/{role}")
    def add_account(role: str, data: AccountData):
        check_role(role)
        clean(data, role, creating=True)
        with get_db_connection() as connection, connection.cursor() as cursor:
            check_unique(cursor, data, role)
            adviser_id = None
            if role == "teacher":
                cursor.execute("""INSERT INTO advisers (name, expertise, department, current_slots, max_slots)
                    VALUES (%s, '', %s, 0, %s)""", (data.name, data.department, DEFAULT_MAX_SLOTS))
                adviser_id = cursor.lastrowid
            cursor.execute("""INSERT INTO users (username, password, role, associated_id, full_name, email)
                VALUES (%s, %s, %s, %s, %s, %s)""",
                           (data.username, hash_password(data.password), role, adviser_id, data.name, data.email))
            if role == "student":
                save_student_profile(cursor, cursor.lastrowid, data)
            connection.commit()  # everything is saved together, or nothing is
        return {"status": "success"}

    @router.put("/accounts/{role}/{user_id}")
    def edit_account(role: str, user_id: int, data: AccountData):
        check_role(role)
        clean(data, role, creating=False)
        with get_db_connection() as connection, connection.cursor() as cursor:
            user = find_user(cursor, role, user_id)
            check_unique(cursor, data, role, user_id, user["username"])
            if role == "teacher":
                cursor.execute("UPDATE advisers SET name = %s, department = %s WHERE id = %s",
                               (data.name, data.department, user["associated_id"]))
            else:
                # Assignments are linked by username, so rename them too.
                cursor.execute("UPDATE assignments SET student_username = %s WHERE student_username = %s",
                               (data.username, user["username"]))
                save_student_profile(cursor, user_id, data)
            cursor.execute("UPDATE users SET username = %s, password = %s, full_name = %s, email = %s WHERE id = %s",
                           (data.username, hash_password(data.password) if data.password else user["password"],
                            data.name, data.email, user_id))
            connection.commit()
        return {"status": "success"}

    @router.post("/account-status")
    def change_status(data: StatusData):
        """Activate or deactivate. Nothing is ever deleted. Admin accounts cannot be changed here."""
        check_role(data.role)
        if data.action not in ("activate", "deactivate"):
            fail("Unknown action.")
        if data.all_matching == bool(data.ids):
            fail("Choose some accounts, or all matching students.")
        with get_db_connection() as connection, connection.cursor() as cursor:
            if data.all_matching:
                if data.role != "student":
                    fail("Only students can be changed all at once.")
                # Unlike the list, a bad filter is refused here. Ignoring it would change MORE accounts.
                q = data.q.strip()
                if (data.status not in ("all", "active", "deactivated")
                        or (data.course and data.course not in COURSES)
                        or (data.section and (not data.course or data.section not in SECTIONS))
                        or len(q) > 100):
                    fail("The filters are not valid. Refresh the page and try again.")
                where, values = build_filter("student", data.status, data.course, data.section, q)
                cursor.execute(f"SELECT u.id {STUDENT_FROM}{where} FOR UPDATE", values)
                ids = [row["id"] for row in cursor.fetchall()]
                if data.expected_count != len(ids):
                    fail("The list changed. Refresh the page and select the students again.")
            else:
                ids = sorted(set(data.ids))
                if len(ids) > MAX_BULK_IDS:
                    fail(f"Select {MAX_BULK_IDS} accounts or fewer.")
                if data.role == "teacher" and len(ids) > 1:
                    fail("Advisers are changed one at a time.")

            changed, deactivated = 0, []
            for user_id in ids:
                cursor.execute("SELECT id, deactivated_at FROM users WHERE id = %s AND role = %s FOR UPDATE",
                               (user_id, data.role))
                user = cursor.fetchone()
                deactivate = data.action == "deactivate"
                if not user or (user["deactivated_at"] is not None) == deactivate:
                    continue  # not found, another role, or already in that state
                if deactivate:
                    cursor.execute("UPDATE users SET deactivated_at = CURRENT_TIMESTAMP WHERE id = %s", (user_id,))
                    deactivated.append(user_id)
                else:
                    cursor.execute("UPDATE users SET deactivated_at = NULL WHERE id = %s", (user_id,))
                changed += 1
            connection.commit()
        end_user_sessions(deactivated)
        return {"status": "success", "changed": changed, "skipped": len(ids) - changed}

    # ---------- Advisory limits (kept apart from the accounts) ----------
    @router.get("/limits")
    def list_limits():
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("""SELECT adv.id, adv.name, adv.department, adv.current_slots, adv.max_slots,
                    u.deactivated_at IS NULL AS active
                FROM users u JOIN advisers adv ON adv.id = u.associated_id
                WHERE u.role = 'teacher' ORDER BY adv.name""")
            advisers = cursor.fetchall()
        for adviser in advisers:
            adviser["active"] = bool(adviser["active"])
        return {"advisers": advisers, "min": 1, "max": MAX_SLOTS_LIMIT}

    # ---------- Adviser skills (read only for the admin) ----------
    @router.get("/adviser-skills")
    def adviser_skills():
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("""SELECT adv.id, adv.name, adv.department, adv.calculated_skills_json,
                    u.deactivated_at IS NULL AS active
                FROM users u JOIN advisers adv ON adv.id = u.associated_id
                WHERE u.role = 'teacher' ORDER BY adv.name""")
            advisers = cursor.fetchall()
        for adviser in advisers:
            adviser["skills"] = read_skills(adviser.pop("calculated_skills_json"))
            adviser["active"] = bool(adviser["active"])
        return {"advisers": advisers, "all_skills": SKILL_ORDER}

    @router.put("/limits/{adviser_id}")
    def save_limit(adviser_id: int, data: LimitData):
        if not 1 <= data.max_slots <= MAX_SLOTS_LIMIT:
            fail(f"Maximum slots must be from 1 to {MAX_SLOTS_LIMIT}.")
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT current_slots FROM advisers WHERE id = %s FOR UPDATE", (adviser_id,))
            adviser = cursor.fetchone()
            if not adviser:
                raise HTTPException(status_code=404, detail="Adviser not found.")
            if data.max_slots < adviser["current_slots"]:
                fail(f"This adviser already has {adviser['current_slots']} assigned student(s). "
                     "The limit can't be lower than that.")
            cursor.execute("UPDATE advisers SET max_slots = %s WHERE id = %s", (data.max_slots, adviser_id))
            connection.commit()
        return {"status": "success", "max_slots": data.max_slots}

    @router.delete("/accounts/student/{user_id}/assignment")
    def unlock_student(user_id: int):
        with get_db_connection() as connection, connection.cursor() as cursor:
            username = find_user(cursor, "student", user_id)["username"]
            cursor.execute("SELECT id, adviser_id FROM assignments WHERE student_username = %s FOR UPDATE",
                           (username,))
            for row in cursor.fetchall():
                cursor.execute("UPDATE advisers SET current_slots = GREATEST(current_slots - 1, 0) WHERE id = %s",
                               (row["adviser_id"],))
                cursor.execute("DELETE FROM assignments WHERE id = %s", (row["id"],))
            connection.commit()
        return {"status": "success"}

    return router
