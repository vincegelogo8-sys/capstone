"""Profile pages: a student or an adviser sees their own details (read only).

The admin keeps these details up to date on the Accounts page, the same way as in the
reference project (skillsync2). The person is always taken from the login, never from the
request, so nobody can open someone else's profile.
"""
from fastapi import APIRouter, Depends, HTTPException

from account_options import YEAR_LEVELS
from admin_routes import current_user_dependency
from matching import read_skills


def build_profile_router(get_db_connection):
    router = APIRouter(prefix="/api")
    current_user = current_user_dependency(get_db_connection)

    @router.get("/profile")
    def my_profile(user: dict = Depends(current_user)):
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT username, full_name, email FROM users WHERE id = %s", (user["id"],))
            account = cursor.fetchone()
            base = {"role": user["role"], "username": account["username"], "email": account["email"] or ""}

            if user["role"] == "student":
                cursor.execute("""SELECT student_number, course, year_level, section
                    FROM student_profiles WHERE user_id = %s""", (user["id"],))
                profile = cursor.fetchone() or {}
                year = profile.get("year_level")
                return {**base,
                        "name": account["full_name"] or account["username"],
                        "student_number": profile.get("student_number") or "",
                        "course": profile.get("course") or "",
                        "year_level": YEAR_LEVELS.get(year, str(year)) if year is not None else "",
                        "section": profile.get("section") or ""}

            if user["role"] == "teacher":
                cursor.execute("""SELECT name, department, calculated_skills_json
                    FROM advisers WHERE id = %s""", (user["associated_id"],))
                adviser = cursor.fetchone()
                if not adviser:
                    raise HTTPException(status_code=404, detail="Adviser record not found.")
                return {**base,
                        "name": adviser["name"] or account["full_name"] or account["username"],
                        "department": adviser["department"] or "",
                        "skills": read_skills(adviser["calculated_skills_json"])}

        raise HTTPException(status_code=403, detail="Only students and advisers have a profile.")

    return router
