from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pandas as pd
import pymysql
import json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from typing import List, Dict
from admin_routes import build_admin_router, create_session
from dashboard_routes import build_dashboard_router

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

# --- REQUEST/RESPONSE DATA MODELS ---
class LoginRequest(BaseModel):
    username: str
    password: str

class SignupRequest(BaseModel):
    username: str
    password: str
    role: str

class ResearchSubmission(BaseModel):
    title: str
    abstract: str
    keywords: str

class UpdateSkillsWizardRequest(BaseModel):
    adviser_id: int
    domain_averages: Dict[str, int]
    raw_scores_json: str # Saves every individual skill choice for UI reload

class AdviserOutput(BaseModel):
    id: int
    name: str
    match_percentage: float
    slots_status: str
    status: str
    score_topic_match: float
    score_edu_background: float
    score_workload: float
    score_proficiency: float
    top_skill_domain: str

# ─── HELPER ALGO FUNCTION: EXTRACT KEYWORDS FROM IT/IS DOMAINS ────
def generate_itis_keyword_profile(row):
    """Dynamically creates a hyper-targeted searchable text footprint based on domain expertise ratings."""
    tokens = []
    
    # Static mappings matching your exact dataset arrays
    mapping = {
        'skill_web_dev': "web development html css javascript php react vue rest apis ui/ux design web system fullstack backend frontend",
        'skill_cybersecurity': "cybersecurity network security ethical hacking cryptography incident response siem tools encryption blockchain hashing",
        'skill_database': "database systems mysql mariadb postgresql mongodb sql queries database design normalization relational schema",
        'skill_networking': "networking tcp/ip cisco routing vpn firewall lan/wan network admin switches protocols cisco configuration",
        'skill_software_eng': "software engineering oop object oriented programming design patterns git version control agile scrum testing qa ci/cd model testing",
        'skill_data_analytics': "data analytics python r language excel sheets data visualization machine learning basics predictive statistics charts pandas",
        'skill_systems_analysis': "systems analysis requirements gathering use case modeling er diagrams dfd feasibility study business requirements documentation flowcharts",
        'skill_cloud_computing': "cloud computing aws basics azure fundamentals docker kubernetes serverless devops cloud architecture deployment containers",
        'skill_mobile_dev': "mobile development android ios swift react native flutter mobile ui application framework portable deployments app layout"
    }
    
    for db_column, keyword_string in mapping.items():
        weight = row.get(db_column, 1)
        if weight >= 4:
            # Duplicate text weights for strong areas to boost TF-IDF relevance
            tokens.append(f"{keyword_string} {keyword_string}")
        elif weight == 3:
            tokens.append(keyword_string)
            
    return " ".join(tokens).lower()

# ─── SIGNUP & LOGIN SYSTEM ROUTES ─────────────────────────────────
@app.post("/api/signup")
async def signup(user_data: SignupRequest):
    if user_data.role not in ['student', 'teacher']: raise HTTPException(status_code=400, detail="Invalid role.")
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT id FROM users WHERE username = %s", (user_data.username,))
                if cursor.fetchone(): raise HTTPException(status_code=400, detail="Username taken.")
                associated_id = None
                if user_data.role == 'teacher':
                    cursor.execute("INSERT INTO advisers (name, expertise, current_slots, max_slots) VALUES (%s, '', 0, 5)", (f"Prof. {user_data.username.title()}",))
                    associated_id = cursor.lastrowid
                cursor.execute("INSERT INTO users (username, password, role, associated_id) VALUES (%s, %s, %s, %s)", (user_data.username, user_data.password, user_data.role, associated_id))
                connection.commit()
                return {"status": "success"}
    except Exception as e: raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/login")
async def login(credentials: LoginRequest):
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, username, role, associated_id FROM users WHERE username = %s AND password = %s",
                    (credentials.username, credentials.password)
                )
                user = cursor.fetchone()
                if not user:
                    raise HTTPException(status_code=401, detail="Invalid credentials")
                
                # Corrected clean return dictionary configuration
                token = create_session(user["id"])
                return {
                    "token": token,
                    "status": "success",
                    "username": user["username"],
                    "role": user["role"],
                    "associated_id": user["associated_id"]
                }
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ─── UPDATE WIZARD EVALUATION DATA ROUTE ───────────────────────────
@app.post("/api/teacher/update-wizard")
async def update_wizard(data: UpdateSkillsWizardRequest):
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                # Scale the 0-100% scores down to 1-5 levels to keep the database table stable
                def scale_down(val): return max(1, min(5, round((val / 100) * 5)))

                query = """
                    UPDATE advisers 
                    SET skill_web_dev = %s, skill_cybersecurity = %s, skill_database = %s, 
                        skill_networking = %s, skill_software_eng = %s, skill_data_analytics = %s, 
                        skill_systems_analysis = %s, skill_cloud_computing = %s, skill_mobile_dev = %s,
                        calculated_skills_json = %s
                    WHERE id = %s
                """
                cursor.execute(query, (
                    scale_down(data.domain_averages.get('Web Development', 20)), scale_down(data.domain_averages.get('Cybersecurity', 20)),
                    scale_down(data.domain_averages.get('Database Systems', 20)), scale_down(data.domain_averages.get('Networking', 20)),
                    scale_down(data.domain_averages.get('Software Engineering', 20)), scale_down(data.domain_averages.get('Data Analytics', 20)),
                    scale_down(data.domain_averages.get('Systems Analysis', 20)), scale_down(data.domain_averages.get('Cloud Computing', 20)),
                    scale_down(data.domain_averages.get('Mobile Development', 20)), data.raw_scores_json, data.adviser_id
                ))
                connection.commit()
                return {"status": "success"}
    except Exception as e: raise HTTPException(status_code=500, detail=str(e))

# ─── HIGH-ACCURACY TF-IDF SIMILARITY ROUTE ─────────────────────────
@app.post("/api/recommend", response_model=List[AdviserOutput])
async def match_research_adviser(submission: ResearchSubmission):
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM advisers")
                raw_faculty_data = cursor.fetchall()
        
        if not raw_faculty_data: raise HTTPException(status_code=404, detail="No advisers registered.")
        df = pd.DataFrame(raw_faculty_data)
        
        # Run macro mapping generator across rows
        df['generated_expertise'] = df.apply(generate_itis_keyword_profile, axis=1)
        
        student_text_profile = f"{submission.title} {submission.abstract} {submission.keywords}".lower().strip()
        vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1, 2))
        
        faculty_expertise_list = df['generated_expertise'].tolist()
        faculty_matrices = vectorizer.fit_transform(faculty_expertise_list)
        student_matrix = vectorizer.transform([student_text_profile])
        similarity_scores = cosine_similarity(student_matrix, faculty_matrices).flatten()
        
        compiled_results = []
        for index, row in df.iterrows():
            # Extract database variables safely with fallback constants if empty
            db_edu_bg = row.get('weight_edu_bg') if row.get('weight_edu_bg') is not None else 3
            db_max_slots = row.get('max_slots') if row.get('max_slots') is not None else 5
            db_current_slots = row.get('current_slots') if row.get('current_slots') is not None else 0

            # --- OFFICIAL THESIS WEIGHT MATRIX CALCULATION (Page 11-12) ---
            # 1. Teaching Expertise Component (50% Weight)
            score_teaching_expertise = similarity_scores[index] * 100
            
            # 2. Educational Background Component (20% Weight)
            score_edu_background = (db_edu_bg / 5) * 100
            
            # 3. Teaching/Advising Load Component (15% Weight)
            score_load_availability = ((db_max_slots - db_current_slots) / db_max_slots) * 100
            
            # 4. Specialized Proficiency Component (15% Weight)
            skill_domain_labels = [
                "Web Development", "Cybersecurity", "Database Systems", "Networking",
                "Software Engineering", "Data Analytics", "Systems Analysis",
                "Cloud Computing", "Mobile Development"
            ]
            skills_list = [
                row.get('skill_web_dev') or 0, row.get('skill_cybersecurity') or 0, 
                row.get('skill_database') or 0, row.get('skill_networking') or 0, 
                row.get('skill_software_eng') or 0, row.get('skill_data_analytics') or 0, 
                row.get('skill_systems_analysis') or 0, row.get('skill_cloud_computing') or 0, 
                row.get('skill_mobile_dev') or 0
            ]
            score_proficiency = max(skills_list) if any(skills_list) else 0
            top_domain_index = skills_list.index(max(skills_list)) if any(skills_list) else -1
            top_skill_domain = skill_domain_labels[top_domain_index] if top_domain_index >= 0 else "Not yet rated"
            
            # Weighted Aggregation Matrix Formula:
            final_composite_score = (
                (score_teaching_expertise * 0.50) + 
                (score_edu_background * 0.20) + 
                (score_load_availability * 0.15) + 
                (score_proficiency * 0.15)
            )
            
            match_percentage = round(final_composite_score, 2)
            is_full = db_current_slots >= db_max_slots
            
            compiled_results.append(AdviserOutput(
                id=int(row['id']), name=str(row['name']), match_percentage=match_percentage,
                slots_status=f"{db_current_slots}/{db_max_slots} slots occupied",
                status="UNAVAILABLE (Full Capacity)" if is_full else "AVAILABLE",
                score_topic_match=round(score_teaching_expertise, 2),
                score_edu_background=round(score_edu_background, 2),
                score_workload=round(score_load_availability, 2),
                score_proficiency=score_proficiency,
                top_skill_domain=top_skill_domain
            ))
        return sorted(compiled_results, key=lambda x: (x.status == "AVAILABLE", x.match_percentage), reverse=True)
    except Exception as e: raise HTTPException(status_code=500, detail=str(e))

# ─── DYNAMIC TEACHER LOADING ROUTE ─────────────────────────────────
@app.get("/api/teacher/dashboard/{adviser_id}")
async def get_teacher_dashboard(adviser_id: int):
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM advisers WHERE id = %s", (adviser_id,))
                adviser = cursor.fetchone()

                def scale_up(val):
                    # If the value is 0, return 0% explicitly
                    if val == 0:
                        return 0
                    return round((val / 5) * 100)

                if adviser:
                    adviser['skill_web_dev'] = scale_up(adviser['skill_web_dev'])
                    adviser['skill_cybersecurity'] = scale_up(adviser['skill_cybersecurity'])
                    adviser['skill_database'] = scale_up(adviser['skill_database'])
                    adviser['skill_networking'] = scale_up(adviser['skill_networking'])
                    adviser['skill_software_eng'] = scale_up(adviser['skill_software_eng'])
                    adviser['skill_data_analytics'] = scale_up(adviser['skill_data_analytics'])
                    adviser['skill_systems_analysis'] = scale_up(adviser['skill_systems_analysis'])
                    adviser['skill_cloud_computing'] = scale_up(adviser['skill_cloud_computing'])
                    adviser['skill_mobile_dev'] = scale_up(adviser['skill_mobile_dev'])

                return {"profile": adviser, "projects": []}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── NEW SCHEMA FOR LOCK SELECTION ──────────────────────────────────
class SelectionLockRequest(BaseModel):
    student_username: str
    adviser_id: int
    project_title: str

# ─── ENDPOINT 1: LOCK ADVISER SELECTION TRANSACTION ─────────────────
@app.post("/api/assignments/lock")
async def lock_adviser_selection(data: SelectionLockRequest):
    try:
        connection = get_db_connection()
        with connection:
            with connection.cursor() as cursor:
                # 1. Double check if the student has already picked an adviser
                cursor.execute("SELECT id FROM assignments WHERE student_username = %s", (data.student_username,))
                if cursor.fetchone():
                    raise HTTPException(status_code=400, detail="Your group has already locked an adviser selection.")

                # 2. Verify adviser has open capacity slots remaining
                cursor.execute("SELECT current_slots, max_slots FROM advisers WHERE id = %s", (data.adviser_id,))
                adviser = cursor.fetchone()
                if not adviser:
                    raise HTTPException(status_code=404, detail="Adviser registry records not found.")
                
                if adviser['current_slots'] >= adviser['max_slots']:
                    raise HTTPException(status_code=400, detail="This adviser has reached maximum load capacity.")

                # 3. Save assignment log transaction record
                cursor.execute(
                    "INSERT INTO assignments (student_username, adviser_id, project_title) VALUES (%s, %s, %s)",
                    (data.student_username, data.adviser_id, data.project_title)
                )

                # 4. Increment adviser's active load current_slots counter inside database table
                cursor.execute(
                    "UPDATE advisers SET current_slots = current_slots + 1 WHERE id = %s",
                    (data.adviser_id,)
                )
                connection.commit()
                return {"status": "success", "message": "Adviser selection successfully locked!"}
    except HTTPException as he: raise he
    except Exception as e: raise HTTPException(status_code=500, detail=str(e))

# ─── ENDPOINT 2: CHECK SELECTION STATUS FOR ACTIVE STUDENT ──────────
@app.get("/api/assignments/check/{username}")
async def check_student_assignment(username: str):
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
    except Exception as e: raise HTTPException(status_code=500, detail=str(e))