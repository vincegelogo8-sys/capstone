from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pymysql
import json
import logging
from typing import List
from admin_routes import build_admin_router, create_session, current_user_dependency, end_session, session_user_id, token_from
from dashboard_routes import build_dashboard_router
from matching import SKILL_ORDER, read_skills, recommend
from proposals import build_proposal_router
from profile_routes import build_profile_router
from settings_routes import build_settings_router
from requests_routes import build_requests_router
from history_routes import build_history_router, record_login
from security import DUMMY_HASH, LoginLimiter, is_hashed, verify_password

app = FastAPI(title="IT/IS Domain-Specific Skills Recommendation Engine")

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)

def get_db_connection():
    return pymysql.connect(
        host="127.0.0.1", user="root", password="",
        database="capstone_matcher_db", cursorclass=pymysql.cursors.DictCursor
    )

app.include_router(build_admin_router(get_db_connection))
app.include_router(build_dashboard_router(get_db_connection))
app.include_router(build_proposal_router(get_db_connection))
app.include_router(build_profile_router(get_db_connection))
app.include_router(build_settings_router(get_db_connection))
app.include_router(build_requests_router(get_db_connection))
app.include_router(build_history_router(get_db_connection))
current_user = current_user_dependency(get_db_connection)
login_limiter = LoginLimiter()
log = logging.getLogger("skillsync")

def server_error():
    # The full error goes to the server window only. The browser gets a safe message.
    log.exception("Server error")
    return HTTPException(status_code=500, detail="Something went wrong on the server. Please try again.")

def require_student(user: dict = Depends(current_user)):
    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="Student access only.")
    return user

# --- REQUEST/RESPONSE DATA MODELS ---
class LoginRequest(BaseModel):
    username: str
    password: str
    portal: str = "standard"   # "admin" on admin_login.html; students and advisers use the standard login

class ResearchSubmission(BaseModel):
    title: str
    keywords: str

class SaveSkillsRequest(BaseModel):
    skills: List[str]

# ─── LOGIN SYSTEM ROUTES ─────────────────────────────────
# There is no sign-up route: only the admin creates accounts (and create_admin.py creates the admin).
# These use "def" (not "async def") so that password hashing does not freeze other requests.
@app.post("/api/login")
def login(credentials: LoginRequest, request: Request):
    wrong = HTTPException(status_code=401, detail="Invalid username, email or password.")
    try:
        user = None
        typed = credentials.username.strip()  # "username" holds a username OR an email
        if len(typed) <= 255:
            with get_db_connection() as connection, connection.cursor() as cursor:
                columns = "SELECT id, username, email, password, role, associated_id, deactivated_at FROM users"
                if "@" in typed:
                    cursor.execute(columns + " WHERE email = %s", (typed.lower(),))
                    user = cursor.fetchone()
                if not user:  # usernames (including any older one that has an "@")
                    cursor.execute(columns + " WHERE username = %s", (credentials.username,))
                    user = cursor.fetchone()

        # The limit follows the account, so typing the name differently does not reset it.
        account = user["id"] if user else credentials.username.strip().casefold()[:50]
        key = (account, request.client.host if request.client else "")
        wait = login_limiter.start_attempt(key)
        if wait:
            record_login(get_db_connection, "failed", user, typed, request, "Too many failed attempts")
            raise HTTPException(status_code=429, detail=f"Too many failed attempts. Try again in {wait} seconds.")

        stored = user["password"] if user else DUMMY_HASH
        if user and not is_hashed(stored):
            log.warning("A password is still plain text. Stop the server and run: py hash_passwords.py")
            stored = DUMMY_HASH
        correct = len(credentials.password) <= 1024 and verify_password(credentials.password, stored)
        if not (user and correct):
            record_login(get_db_connection, "failed", user, typed, request, "Invalid username, email or password.")
            raise wrong
        # Administrators sign in only on the admin page, everyone else only on the standard page.
        # The answer is the same as a wrong password, so nobody can tell which accounts are admins.
        if (credentials.portal == "admin") != (user["role"] == "admin"):
            record_login(get_db_connection, "failed", user, typed, request,
                         "Not an administrator account." if credentials.portal == "admin"
                         else "Administrator account used the standard login.")
            raise wrong

        login_limiter.clear(key)
        # Said only after the right password, so strangers cannot find out which accounts exist.
        if user["deactivated_at"] is not None:
            record_login(get_db_connection, "failed", user, typed, request, "Account is deactivated.")
            raise HTTPException(status_code=403,
                                detail="This account has been deactivated. Please contact the administrator.")
        record_login(get_db_connection, "login", user, typed, request)
        return {
            "token": create_session(user["id"], user["password"]),
            "status": "success",
            "username": user["username"],
            "role": user["role"],
            "associated_id": user["associated_id"]
        }
    except HTTPException: raise
    except Exception: raise server_error()

@app.post("/api/logout")
def logout(request: Request, authorization: str = Header(default="")):
    # Cancels this login on the server, so the token cannot be used again.
    token = token_from(authorization)
    user_id = session_user_id(token)
    if user_id:
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT id, email, role FROM users WHERE id = %s", (user_id,))
            who = cursor.fetchone()
        if who:
            record_login(get_db_connection, "logout", who, "", request)
    end_session(token)
    return {"status": "success"}

# ─── ADVISER SKILL CHECKBOXES ──────────────────────────────────────
def require_teacher(user: dict = Depends(current_user)):
    if user["role"] != "teacher":
        raise HTTPException(status_code=403, detail="Adviser access only.")
    return user

def find_adviser(cursor, adviser_id):
    cursor.execute("SELECT * FROM advisers WHERE id = %s", (adviser_id,))
    adviser = cursor.fetchone()
    if not adviser:
        raise HTTPException(status_code=404, detail="Adviser record not found.")
    return adviser

@app.get("/api/teacher/skills")
def get_skills(user: dict = Depends(require_teacher)):
    with get_db_connection() as connection, connection.cursor() as cursor:
        adviser = find_adviser(cursor, user["associated_id"])
    return {
        "skills": SKILL_ORDER,
        "selected": read_skills(adviser["calculated_skills_json"]),
        "current_slots": adviser["current_slots"],
        "max_slots": adviser["max_slots"],
    }

@app.put("/api/teacher/skills")
def save_skills(data: SaveSkillsRequest, user: dict = Depends(require_teacher)):
    # An adviser can only change their own skills: the id comes from the login.
    selected = read_skills(json.dumps(data.skills))
    with get_db_connection() as connection, connection.cursor() as cursor:
        find_adviser(cursor, user["associated_id"])
        cursor.execute("UPDATE advisers SET calculated_skills_json = %s WHERE id = %s",
                       (json.dumps(selected), user["associated_id"]))
        connection.commit()
    return {"status": "success", "selected": selected}

# ─── SKILL-BASED RECOMMENDATION ROUTE ──────────────────────────────
@app.post("/api/recommend")
def match_research_adviser(submission: ResearchSubmission, user: dict = Depends(require_student)):
    try:
        with get_db_connection() as connection, connection.cursor() as cursor:
            # Deactivated advisers are not recommended.
            cursor.execute("""
                SELECT a.* FROM advisers a WHERE NOT EXISTS (
                    SELECT 1 FROM users u WHERE u.role = 'teacher' AND u.associated_id = a.id
                    AND u.deactivated_at IS NOT NULL)
            """)
            advisers = cursor.fetchall()
        return recommend(advisers, submission.title, submission.keywords)
    except Exception: raise server_error()

# ─── OLD INSTANT LOCK (REPLACED BY ADVISER REQUESTS) ───────────────
# Students now send a request (requests_routes.py) and the adviser accepts it.
# This stays only so an old open page gets a clear message instead of "Not Found".
@app.post("/api/assignments/lock")
def lock_adviser_selection():
    raise HTTPException(status_code=410,
        detail="Choosing an adviser now works by request. Refresh the page and use Request adviser.")

# ─── ENDPOINT 2: CHECK SELECTION STATUS FOR ACTIVE STUDENT ──────────
@app.get("/api/assignments/check/{username}")
def check_student_assignment(username: str, user: dict = Depends(current_user)):
    # A student can only check their own choice. The admin can check anyone's.
    if user["role"] != "admin":
        if user["role"] != "student" or username != user["username"]:
            raise HTTPException(status_code=403, detail="Not allowed.")
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                query = """
                    SELECT a.project_title, adv.name as adviser_name, a.assigned_at 
                    FROM assignments a 
                    JOIN advisers adv ON a.adviser_id = adv.id 
                    WHERE a.student_username = %s
                """
                cursor.execute(query, (username,))
                assignment = cursor.fetchone()
                if assignment:
                    return {"has_locked": True, "details": assignment}
                return {"has_locked": False}
    except Exception: raise server_error()