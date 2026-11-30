"""Concept proposal PDFs: a student uploads one; only allowed accounts can view it.

Who can view:  the student who owns it, the adviser assigned to that student, an adviser the
student has a pending request with (so they can decide), and the admin.
Files are saved OUTSIDE the project folder, so the web server that shows your pages
cannot open them directly. Default: a "skillsync_uploads" folder in your home folder.
"""
import os
import secrets
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response

MAX_BYTES = 10 * 1024 * 1024  # 10 MB

PROJECT_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = Path(os.environ.get("SKILLSYNC_UPLOADS", Path.home() / "skillsync_uploads")).resolve()
if UPLOAD_DIR == PROJECT_DIR or PROJECT_DIR in UPLOAD_DIR.parents:
    raise RuntimeError("The upload folder must be outside the project folder.")


# ─── FILE HELPERS (also used when an admin deletes a student) ──────
def stored_name_of(cursor, student_id):
    cursor.execute("SELECT stored_name FROM proposal_files WHERE student_id = %s", (student_id,))
    row = cursor.fetchone()
    return row["stored_name"] if row else None


def remove_file(stored_name):
    if stored_name:
        try:
            (UPLOAD_DIR / Path(stored_name).name).unlink(missing_ok=True)
        except OSError as error:
            print(f"Could not delete the old proposal file {stored_name}: {error}")


def clean_filename(name):
    """Keeps only the file's own name, for display and downloads."""
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    if not name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please choose a PDF file.")
    return name if len(name) <= 200 else name[:196] + ".pdf"


# ─── ROUTES ───────────────────────────────────────────────────────
def build_proposal_router(get_db_connection):
    from admin_routes import current_user_dependency  # imported here to avoid a circular import

    router = APIRouter(prefix="/api/proposals")
    current_user = current_user_dependency(get_db_connection)

    def require_student(user: dict = Depends(current_user)):
        if user["role"] != "student":
            raise HTTPException(status_code=403, detail="Only students can upload a proposal.")
        return user

    def can_view(cursor, user, student_id):
        if user["role"] == "admin":
            return True
        if user["role"] == "student":
            return user["id"] == student_id
        if user["role"] == "teacher":
            cursor.execute("""
                SELECT a.id FROM assignments a JOIN users u ON u.username = a.student_username
                WHERE u.id = %s AND u.role = 'student' AND a.adviser_id = %s
                UNION ALL
                SELECT r.id FROM adviser_requests r
                WHERE r.student_id = %s AND r.adviser_id = %s AND r.status = 'pending'
            """, (student_id, user["associated_id"], student_id, user["associated_id"]))
            return cursor.fetchone() is not None
        return False

    def has_adviser(cursor, user):
        """Once an adviser has accepted the student, the proposal can no longer be changed."""
        cursor.execute("SELECT id FROM assignments WHERE student_username = %s", (user["username"],))
        return cursor.fetchone() is not None

    @router.get("/mine")
    def my_proposal(user: dict = Depends(require_student)):
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT original_name, uploaded_at FROM proposal_files WHERE student_id = %s",
                           (user["id"],))
            return {"student_id": user["id"], "file": cursor.fetchone(), "locked": has_adviser(cursor, user)}

    @router.put("/mine")
    async def upload_proposal(filename: str, request: Request, user: dict = Depends(require_student)):
        with get_db_connection() as connection, connection.cursor() as cursor:
            if has_adviser(cursor, user):
                raise HTTPException(status_code=409,
                                    detail="Your adviser has accepted you, so the proposal can no longer be changed.")
        # The browser sends the PDF itself as the request body.
        original_name = clean_filename(filename)
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise HTTPException(status_code=413, detail="The PDF must be 10 MB or smaller.")
        if not data.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="This file does not look like a PDF.")

        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        stored_name = secrets.token_hex(24) + ".pdf"  # never use the uploaded name on disk
        (UPLOAD_DIR / stored_name).write_bytes(bytes(data))
        try:
            with get_db_connection() as connection, connection.cursor() as cursor:
                old_name = stored_name_of(cursor, user["id"])
                cursor.execute("""
                    REPLACE INTO proposal_files (student_id, original_name, stored_name, uploaded_at)
                    VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
                """, (user["id"], original_name, stored_name))
                connection.commit()
        except Exception:
            remove_file(stored_name)
            raise
        remove_file(old_name)  # only after the new one is safely saved
        return {"status": "success"}

    @router.get("")
    def list_proposals(user: dict = Depends(current_user)):
        """Only the proposals this account is allowed to view."""
        query = """
            SELECT p.student_id, u.username AS student_username, p.original_name, p.uploaded_at,
                   a.project_title, adv.name AS adviser_name
            FROM proposal_files p
            JOIN users u ON u.id = p.student_id
            LEFT JOIN assignments a ON a.student_username = u.username
            LEFT JOIN advisers adv ON adv.id = a.adviser_id
        """
        where, values = "", ()
        if user["role"] == "student":
            where, values = " WHERE p.student_id = %s", (user["id"],)
        elif user["role"] == "teacher":
            where, values = " WHERE a.adviser_id = %s", (user["associated_id"],)
        elif user["role"] != "admin":
            raise HTTPException(status_code=403, detail="Not allowed.")
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute(query + where + " ORDER BY p.uploaded_at DESC", values)
            return cursor.fetchall()

    @router.get("/{student_id}/file")
    def view_proposal(student_id: int, user: dict = Depends(current_user)):
        # "Not found" and "not allowed" look the same, so nobody can probe for files.
        missing = HTTPException(status_code=404, detail="Proposal not found.")
        with get_db_connection() as connection, connection.cursor() as cursor:
            if not can_view(cursor, user, student_id):
                raise missing
            cursor.execute("SELECT original_name, stored_name FROM proposal_files WHERE student_id = %s",
                           (student_id,))
            row = cursor.fetchone()
        if not row:
            raise missing
        path = UPLOAD_DIR / Path(row["stored_name"]).name
        if not path.is_file():
            raise missing
        return Response(content=path.read_bytes(), media_type="application/pdf", headers={
            "Content-Disposition": f"inline; filename=\"proposal.pdf\"; filename*=UTF-8''{quote(row['original_name'])}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        })

    return router
