"""Adviser Requests: a student asks an adviser, and the adviser accepts or declines.

A student can have one pending request at a time, and none once they have an adviser.
Accepting a request creates the assignment and fills one of the adviser's slots,
the same way the old "lock adviser" button did.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from admin_routes import current_user_dependency

log = logging.getLogger("skillsync")

TITLE_LIMIT = 255

REQUEST_COLUMNS = """
    SELECT r.id, r.status, r.project_title, r.created_at, r.responded_at,
           r.adviser_id, adv.name AS adviser_name,
           u.id AS student_id, u.username AS student_username,
           COALESCE(NULLIF(u.full_name, ''), u.username) AS student_name,
           (p.student_id IS NOT NULL) AS has_proposal
    FROM adviser_requests r
    JOIN advisers adv ON adv.id = r.adviser_id
    JOIN users u ON u.id = r.student_id
    LEFT JOIN proposal_files p ON p.student_id = r.student_id
"""


class NewRequest(BaseModel):
    adviser_id: int
    project_title: str


def bad(message, status=400):
    raise HTTPException(status_code=status, detail=message)


def list_requests(cursor, user):
    """The requests this account may see: a student's own, an adviser's incoming, or all for the admin."""
    where, values = "", ()
    if user["role"] == "student":
        where, values = " WHERE r.student_id = %s", (user["id"],)
    elif user["role"] == "teacher":
        where, values = " WHERE r.adviser_id = %s", (user["associated_id"],)
    elif user["role"] != "admin":
        return []
    cursor.execute(REQUEST_COLUMNS + where + " ORDER BY r.created_at DESC, r.id DESC", values)
    return cursor.fetchall()


def adviser_is_inactive(cursor, adviser_id):
    cursor.execute("""SELECT id FROM users WHERE role = 'teacher' AND associated_id = %s
        AND deactivated_at IS NOT NULL""", (adviser_id,))
    return cursor.fetchone() is not None


def build_requests_router(get_db_connection):
    router = APIRouter(prefix="/api/requests")
    current_user = current_user_dependency(get_db_connection)

    def require_student(user: dict = Depends(current_user)):
        if user["role"] != "student":
            bad("Only students can do this.", 403)
        return user

    def require_teacher(user: dict = Depends(current_user)):
        if user["role"] != "teacher":
            bad("Only advisers can do this.", 403)
        return user

    def server_error():
        log.exception("Server error")
        return HTTPException(status_code=500, detail="Something went wrong on the server. Please try again.")

    def pending_request(cursor, request_id, column, owner_id):
        """Locks one pending request that belongs to this student or adviser."""
        cursor.execute(f"SELECT * FROM adviser_requests WHERE id = %s AND {column} = %s FOR UPDATE",
                       (request_id, owner_id))
        row = cursor.fetchone()
        if not row:
            bad("Request not found.", 404)
        if row["status"] != "pending":
            bad(f"This request was already {row['status']}.")
        return row

    @router.get("")
    def my_requests(user: dict = Depends(current_user)):
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                return list_requests(cursor, user)
        except HTTPException: raise
        except Exception: raise server_error()

    @router.post("")
    def send_request(data: NewRequest, user: dict = Depends(require_student)):
        title = " ".join(data.project_title.split())
        if not title:
            bad("Enter your research title first.")
        if len(title) > TITLE_LIMIT:
            bad(f"The research title must be {TITLE_LIMIT} characters or fewer.")
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                # Locking the student's own row stops two requests sent at the same moment.
                cursor.execute("SELECT username FROM users WHERE id = %s FOR UPDATE", (user["id"],))
                cursor.execute("SELECT id FROM assignments WHERE student_username = %s", (user["username"],))
                if cursor.fetchone():
                    bad("You already have an adviser.")
                cursor.execute("""SELECT adv.name FROM adviser_requests r JOIN advisers adv ON adv.id = r.adviser_id
                    WHERE r.student_id = %s AND r.status = 'pending'""", (user["id"],))
                waiting = cursor.fetchone()
                if waiting:
                    bad(f"You already have a pending request with {waiting['name']}. "
                        "Wait for them to accept or decline, or cancel it on the Adviser Requests page first.")
                cursor.execute("SELECT current_slots, max_slots FROM advisers WHERE id = %s", (data.adviser_id,))
                adviser = cursor.fetchone()
                if not adviser:
                    bad("Adviser not found.", 404)
                if adviser_is_inactive(cursor, data.adviser_id):
                    bad("This adviser is currently inactive. Please choose another adviser.")
                if adviser["current_slots"] >= adviser["max_slots"]:
                    bad("This adviser has no open slots. Please choose another adviser.")
                cursor.execute("""INSERT INTO adviser_requests (student_id, adviser_id, project_title)
                    VALUES (%s, %s, %s)""", (user["id"], data.adviser_id, title))
                connection.commit()
                return {"status": "success", "id": cursor.lastrowid}
        except HTTPException: raise
        except Exception: raise server_error()

    @router.post("/{request_id}/cancel")
    def cancel_request(request_id: int, user: dict = Depends(require_student)):
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                pending_request(cursor, request_id, "student_id", user["id"])
                cursor.execute("""UPDATE adviser_requests SET status = 'cancelled', responded_at = NOW()
                    WHERE id = %s""", (request_id,))
                connection.commit()
                return {"status": "success"}
        except HTTPException: raise
        except Exception: raise server_error()

    @router.post("/{request_id}/decline")
    def decline_request(request_id: int, user: dict = Depends(require_teacher)):
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                pending_request(cursor, request_id, "adviser_id", user["associated_id"])
                cursor.execute("""UPDATE adviser_requests SET status = 'declined', responded_at = NOW()
                    WHERE id = %s""", (request_id,))
                connection.commit()
                return {"status": "success"}
        except HTTPException: raise
        except Exception: raise server_error()

    @router.post("/{request_id}/accept")
    def accept_request(request_id: int, user: dict = Depends(require_teacher)):
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                request = pending_request(cursor, request_id, "adviser_id", user["associated_id"])
                cursor.execute("SELECT current_slots, max_slots FROM advisers WHERE id = %s FOR UPDATE",
                               (request["adviser_id"],))
                adviser = cursor.fetchone()
                if adviser["current_slots"] >= adviser["max_slots"]:
                    bad("All your slots are filled. Ask the admin to raise your limit, or decline this request.")
                cursor.execute("SELECT username, deactivated_at FROM users WHERE id = %s FOR UPDATE",
                               (request["student_id"],))
                student = cursor.fetchone()
                if not student or student["deactivated_at"] is not None:
                    bad("This student's account is deactivated.")
                cursor.execute("SELECT id FROM assignments WHERE student_username = %s", (student["username"],))
                if cursor.fetchone():
                    bad("This student already has an adviser.")

                cursor.execute("INSERT INTO assignments (student_username, adviser_id, project_title) VALUES (%s, %s, %s)",
                               (student["username"], request["adviser_id"], request["project_title"]))
                cursor.execute("UPDATE advisers SET current_slots = current_slots + 1 WHERE id = %s",
                               (request["adviser_id"],))
                cursor.execute("""UPDATE adviser_requests SET status = 'accepted', responded_at = NOW()
                    WHERE id = %s""", (request_id,))
                connection.commit()
                return {"status": "success"}
        except HTTPException: raise
        except Exception: raise server_error()

    return router
