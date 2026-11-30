"""Data for the three dashboards, limited to what the signed-in account may see."""
from fastapi import APIRouter, Depends

from admin_routes import current_user_dependency
from requests_routes import list_requests


def build_dashboard_router(get_db_connection):
    router = APIRouter(prefix="/api")
    current_user = current_user_dependency(get_db_connection)

    @router.get("/dashboard")
    def dashboard(user: dict = Depends(current_user)):
        query = """
            SELECT a.student_username, a.project_title, a.assigned_at, adv.name AS adviser_name
            FROM assignments a JOIN advisers adv ON a.adviser_id = adv.id
        """
        data = {"name": user["username"]}
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT full_name FROM users WHERE id = %s", (user["id"],))
            data["name"] = (cursor.fetchone() or {}).get("full_name") or user["username"]
            where, values = "", ()
            if user["role"] == "student":
                where, values = " WHERE a.student_username = %s", (user["username"],)
            elif user["role"] == "teacher":
                where, values = " WHERE a.adviser_id = %s", (user["associated_id"],)
                cursor.execute("SELECT name, current_slots, max_slots FROM advisers WHERE id = %s",
                               (user["associated_id"],))
                adviser = cursor.fetchone() or {"name": user["username"], "current_slots": 0, "max_slots": 0}
                data["name"] = adviser.pop("name")
                data["load"] = adviser
            else:
                cursor.execute("""SELECT role, COUNT(*) AS total, COUNT(deactivated_at) AS inactive
                    FROM users GROUP BY role""")
                rows = {row["role"]: row for row in cursor.fetchall()}
                count = lambda role, key: rows[role][key] if role in rows else 0
                data["accounts"] = {role: count(role, "total") - count(role, "inactive")
                                    for role in ("student", "teacher")}
                data["deactivated"] = {role: count(role, "inactive") for role in ("student", "teacher")}
            cursor.execute(query + where + " ORDER BY a.assigned_at DESC, a.id DESC", values)
            data["assignments"] = cursor.fetchall()
            data["requests"] = list_requests(cursor, user)
        return data

    return router
