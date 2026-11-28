"""Data for the three dashboards, limited to what the signed-in account may see."""
from fastapi import APIRouter, Depends

from admin_routes import current_user_dependency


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
                cursor.execute("SELECT role, COUNT(*) AS total FROM users GROUP BY role")
                totals = {row["role"]: row["total"] for row in cursor.fetchall()}
                data["accounts"] = {"student": totals.get("student", 0), "teacher": totals.get("teacher", 0)}
            cursor.execute(query + where + " ORDER BY a.assigned_at DESC, a.id DESC", values)
            data["assignments"] = cursor.fetchall()
        return data

    return router
