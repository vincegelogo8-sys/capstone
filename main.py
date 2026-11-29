from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pymysql
import json
import logging
from typing import List
from admin_routes import build_admin_router, create_session, current_user_dependency, end_session, token_from
from dashboard_routes import build_dashboard_router
from matching import SKILL_ORDER, read_skills, recommend
from proposals import build_proposal_router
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
                columns = "SELECT id, username, password, role, associated_id, deactivated_at FROM users"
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
            raise HTTPException(status_code=429, detail=f"Too many failed attempts. Try again in {wait} seconds.")

        stored = user["password"] if user else DUMMY_HASH
        if user and not is_hashed(stored):
            log.warning("A password is still plain text. Stop the server and run: py hash_passwords.py")
            stored = DUMMY_HASH
        correct = len(credentials.password) <= 1024 and verify_password(credentials.password, stored)
        if not (user and correct):
            raise wrong

        login_limiter.clear(key)
        # Said only after the right password, so strangers cannot find out which accounts exist.
        if user["deactivated_at"] is not None:
            raise HTTPException(status_code=403,
                                detail="This account has been deactivated. Please contact the administrator.")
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
def logout(authorization: str = Header(default="")):
    # Cancels this login on the server, so the token cannot be used again.
    end_session(token_from(authorization))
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

# ─── NEW SCHEMA FOR LOCK SELECTION ──────────────────────────────────
class SelectionLockRequest(BaseModel):
    adviser_id: int
    project_title: str

# ─── ENDPOINT 1: LOCK ADVISER SELECTION TRANSACTION ─────────────────
@app.post("/api/assignments/lock")
async def lock_adviser_selection(data: SelectionLockRequest, user: dict = Depends(current_user)):
    # The student is taken from the login, so nobody can choose an adviser for someone else.
    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="Only students can select an adviser.")
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                # 1. Double check if the student has already picked an adviser
                cursor.execute("SELECT id FROM assignments WHERE student_username = %s", (user["username"],))
                if cursor.fetchone():
                    raise HTTPException(status_code=400, detail="Your group has already locked an adviser selection.")

                # 2. Verify adviser has open capacity slots remaining
                cursor.execute("SELECT current_slots, max_slots FROM advisers WHERE id = %s FOR UPDATE",
                               (data.adviser_id,))
                adviser = cursor.fetchone()
                if not adviser:
                    raise HTTPException(status_code=404, detail="Adviser registry records not found.")
                cursor.execute("""SELECT id FROM users WHERE role = 'teacher' AND associated_id = %s
                    AND deactivated_at IS NOT NULL FOR UPDATE""", (data.adviser_id,))
                if cursor.fetchone():
                    raise HTTPException(status_code=400,
                        detail="This adviser is currently inactive. Please choose another adviser.")
                
                if adviser['current_slots'] >= adviser['max_slots']:
                    raise HTTPException(status_code=400, detail="This adviser has reached maximum load capacity.")

                # 3. Save assignment log transaction record
                cursor.execute(
                    "INSERT INTO assignments (student_username, adviser_id, project_title) VALUES (%s, %s, %s)",
                    (user["username"], data.adviser_id, data.project_title)
                )

                # 4. Increment adviser's active load current_slots counter inside database table
                cursor.execute(
                    "UPDATE advisers SET current_slots = current_slots + 1 WHERE id = %s",
                    (data.adviser_id,)
                )
                connection.commit()
                return {"status": "success", "message": "Adviser selection successfully locked!"}
    except HTTPException: raise
    except Exception: raise server_error()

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