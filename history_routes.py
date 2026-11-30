"""Admin History: proposals, students, faculty and login activity (read only).

Also holds record_login(), which main.py calls on sign-in, sign-out and failed attempts.
"""
import logging
import re
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from account_options import COURSES, SECTIONS, YEAR_LEVELS
from admin_routes import current_user_dependency

log = logging.getLogger("skillsync.history")

PER_PAGE = 15
LOGIN_ENTRIES = 10                 # the Login Activity tab shows only the latest few entries
KEEP_DAYS = 90                      # older login activity is deleted automatically
DISPLAY_UTC_OFFSET = timedelta(hours=8)   # Philippines time, used for "today" and the date filters
EVENTS = ("login", "logout", "failed")
TABS = ("proposals", "students", "faculty", "logins")


def record_login(get_db_connection, event, user=None, typed="", request: Request = None, note=None):
    """Saves one login event. A logging problem must never break the login itself."""
    try:
        # The administrator's own sign-ins are not monitored. Failed attempts still are.
        if user and user.get("role") == "admin" and event != "failed":
            return
        agent = request.headers.get("user-agent", "")[:255] if request else None
        ip = (request.client.host if request and request.client else None)
        email = (user or {}).get("email") or typed.strip()[:255] or None
        with get_db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO login_activities (user_id, email, role, event, note, ip_address, user_agent, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, UTC_TIMESTAMP())
            """, ((user or {}).get("id"), email, (user or {}).get("role"), event,
                  (note or None) and note[:255], ip, agent or None))
            cursor.execute("DELETE FROM login_activities WHERE created_at < UTC_TIMESTAMP() - INTERVAL %s DAY",
                           (KEEP_DAYS,))
            connection.commit()
    except Exception:
        log.exception("Could not save login activity")


def _device(agent):
    agent = agent or ""
    if not agent:
        return "—"
    browser = ("Edge" if "Edg/" in agent else "Opera" if "OPR/" in agent or "Opera" in agent
               else "Firefox" if "Firefox/" in agent else "Chrome" if "Chrome/" in agent
               else "Safari" if "Safari/" in agent else "Other browser")
    system = ("Android" if "Android" in agent else "iOS" if "iPhone" in agent or "iPad" in agent
              else "Windows" if "Windows" in agent else "macOS" if "Mac OS" in agent
              else "Linux" if "Linux" in agent else "Unknown OS")
    return f"{browser} on {system}"


def _date(value):
    """'2026-11-29' -> that day in Philippines time, or None when it is not a real date."""
    if not value or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None


def _like(term):
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def build_history_router(get_db_connection):
    current_user = current_user_dependency(get_db_connection)

    def require_admin(user: dict = Depends(current_user)):
        if user["role"] != "admin":
            raise HTTPException(status_code=403, detail="Admin access only.")

    router = APIRouter(prefix="/api/admin/history", dependencies=[Depends(require_admin)])

    def paginate(cursor, count_sql, rows_sql, values, page, cap=None):
        cursor.execute(count_sql, values)
        total = cursor.fetchone()["n"]
        if cap:
            total = min(total, cap)     # only the newest `cap` rows, on one page
        per_page = cap or PER_PAGE
        pages = max(1, -(-total // per_page))
        page = min(max(page, 1), pages)
        cursor.execute(rows_sql + " LIMIT %s OFFSET %s", (*values, per_page, (page - 1) * per_page))
        return cursor.fetchall(), {"page": page, "pages": pages, "total": total}

    def student_filter(course, section, alias):
        where, values = [], []
        if course in COURSES:
            where.append(f"{alias}.course = %s"); values.append(course)
            if section in SECTIONS:
                where.append(f"{alias}.section = %s"); values.append(section)
        return where, values

    def counts(cursor, tab, column, course):
        options = COURSES if column == "course" else SECTIONS
        source = ("proposal_files pf JOIN student_profiles s ON s.user_id = pf.student_id"
                  if tab == "proposals" else "student_profiles s")
        sql = f"SELECT s.{column} AS value, COUNT(*) AS n FROM {source} WHERE s.{column} IN %s"
        values = [tuple(options)]
        if column == "section" and course:
            sql += " AND s.course = %s"; values.append(course)
        cursor.execute(sql + f" GROUP BY s.{column}", values)
        found = {row["value"]: row["n"] for row in cursor.fetchall()}
        return {option: found.get(option, 0) for option in options}

    @router.get("/{tab}")
    def history(tab: str, request: Request, page: int = 1, course: str = "", section: str = "",
                q: str = "", role: str = "", event: str = "", date_from: str = "", date_to: str = ""):
        if tab not in TABS:
            raise HTTPException(status_code=404, detail="Unknown history tab.")
        q = q.strip()[:100]
        if tab in ("faculty", "logins"):
            course = section = ""
        course = course if course in COURSES else ""
        section = section if course and section in SECTIONS else ""
        result = {"tab": tab, "course_codes": {c: _code(c) for c in COURSES}}

        with get_db_connection() as connection, connection.cursor() as cursor:
            if tab == "proposals":
                where, values = student_filter(course, section, "s")
                clause = (" WHERE " + " AND ".join(where)) if where else ""
                base = """FROM proposal_files pf JOIN users u ON u.id = pf.student_id
                          LEFT JOIN student_profiles s ON s.user_id = u.id
                          LEFT JOIN assignments a ON a.student_username = u.username
                          LEFT JOIN advisers adv ON adv.id = a.adviser_id"""
                rows, meta = paginate(
                    cursor, f"SELECT COUNT(*) AS n {base}{clause}",
                    f"""SELECT pf.student_id, pf.original_name AS title, COALESCE(u.full_name, u.username) AS student,
                        s.course, s.section, adv.name AS adviser, a.project_title, pf.uploaded_at AS at
                        {base}{clause} ORDER BY pf.uploaded_at DESC, pf.student_id DESC""", values, page)
            elif tab == "students":
                where, values = student_filter(course, section, "s")
                clause = (" WHERE " + " AND ".join(where)) if where else ""
                base = """FROM student_profiles s JOIN users u ON u.id = s.user_id
                          LEFT JOIN assignments a ON a.student_username = u.username"""
                rows, meta = paginate(
                    cursor, f"SELECT COUNT(*) AS n {base}{clause}",
                    f"""SELECT COALESCE(u.full_name, u.username) AS name, u.email, s.student_number, s.course,
                        s.year_level, s.section, EXISTS(SELECT 1 FROM proposal_files pf WHERE pf.student_id = u.id) AS has_proposal,
                        a.id IS NOT NULL AS has_adviser, u.deactivated_at IS NULL AS active, u.id AS id
                        {base}{clause} ORDER BY u.id DESC""", values, page)
                for row in rows:
                    row["year_level"] = YEAR_LEVELS.get(row["year_level"], row["year_level"])
                    row["has_proposal"] = bool(row["has_proposal"]); row["has_adviser"] = bool(row["has_adviser"])
                    row["active"] = bool(row["active"])
            elif tab == "faculty":
                cols = ", ".join(
                    f"(SELECT COUNT(*) FROM assignments a JOIN users su ON su.username = a.student_username "
                    f"JOIN student_profiles sp ON sp.user_id = su.id WHERE a.adviser_id = adv.id AND sp.course = %s) AS c{i}"
                    for i in range(len(COURSES)))
                base = "FROM advisers adv LEFT JOIN users u ON u.role = 'teacher' AND u.associated_id = adv.id"
                # the course placeholders come before LIMIT, so this one is not built with paginate()
                cursor.execute(f"SELECT COUNT(*) AS n {base}")
                total = cursor.fetchone()["n"]
                pages = max(1, -(-total // PER_PAGE)); page = min(max(page, 1), pages)
                cursor.execute(f"""SELECT adv.name, u.email, adv.department, adv.current_slots, adv.max_slots,
                    (SELECT COUNT(*) FROM assignments a WHERE a.adviser_id = adv.id) AS total,
                    u.deactivated_at IS NULL AS active, {cols}
                    {base} ORDER BY adv.id DESC LIMIT %s OFFSET %s""",
                               (*COURSES, PER_PAGE, (page - 1) * PER_PAGE))
                rows = cursor.fetchall()
                meta = {"page": page, "pages": pages, "total": total}
                for row in rows:
                    row["active"] = bool(row["active"])
                    row["by_course"] = {_code(c): row.pop(f"c{i}") for i, c in enumerate(COURSES)}
            else:
                where, values = [], []
                if role in ("student", "teacher"):
                    where.append("l.role = %s"); values.append(role)
                if event in EVENTS:
                    where.append("l.event = %s"); values.append(event)
                start, end = _date(date_from), _date(date_to)
                if start:
                    where.append("l.created_at >= %s"); values.append(start - DISPLAY_UTC_OFFSET)
                if end:
                    where.append("l.created_at < %s"); values.append(end + timedelta(days=1) - DISPLAY_UTC_OFFSET)
                if q:
                    where.append("(l.email LIKE %s OR u.full_name LIKE %s OR u.username LIKE %s)")
                    values += [_like(q)] * 3
                clause = (" WHERE " + " AND ".join(where)) if where else ""
                base = "FROM login_activities l LEFT JOIN users u ON u.id = l.user_id"
                rows, meta = paginate(
                    cursor, f"SELECT COUNT(*) AS n {base}{clause}",
                    f"""SELECT l.id, l.created_at AS at, COALESCE(u.full_name, u.username) AS name, l.email, l.role,
                        l.event, l.ip_address, l.user_agent, l.note {base}{clause}
                        ORDER BY l.created_at DESC, l.id DESC""", values, page, cap=LOGIN_ENTRIES)
                for row in rows:
                    row["device"] = _device(row.pop("user_agent"))
                today = (datetime.utcnow() + DISPLAY_UTC_OFFSET).replace(hour=0, minute=0, second=0, microsecond=0) - DISPLAY_UTC_OFFSET
                cursor.execute("""SELECT SUM(event = 'login') AS logins, COUNT(DISTINCT CASE WHEN event = 'login' THEN user_id END) AS users,
                                  SUM(event = 'failed') AS failed FROM login_activities WHERE created_at >= %s""", (today,))
                s = cursor.fetchone()
                result["summary"] = {"logins_today": int(s["logins"] or 0), "users_today": int(s["users"] or 0),
                                     "failed_today": int(s["failed"] or 0), "keep_days": KEEP_DAYS}

            if tab in ("proposals", "students"):
                result["course_counts"] = counts(cursor, tab, "course", None)
                result["section_counts"] = counts(cursor, tab, "section", course) if course else {}
                where, values = student_filter("", "", "s")
                cursor.execute("SELECT COUNT(*) AS n FROM " + (
                    "proposal_files pf JOIN student_profiles s ON s.user_id = pf.student_id" if tab == "proposals"
                    else "student_profiles s"))
                result["all_count"] = cursor.fetchone()["n"]

            cursor.execute("""SELECT (SELECT COUNT(*) FROM proposal_files) AS proposals,
                              (SELECT COUNT(*) FROM student_profiles) AS students,
                              (SELECT COUNT(*) FROM advisers) AS faculty,
                              (SELECT COUNT(*) FROM login_activities) AS logins""")
            result["totals"] = cursor.fetchone()
            result["totals"]["logins"] = min(result["totals"]["logins"], LOGIN_ENTRIES)

        for row in rows:
            at = row.get("at")
            if at is not None:
                # Login times are saved in UTC; the page shows them in Philippines time.
                row["at"] = at.isoformat() + "Z" if tab == "logins" else at.strftime("%b %d, %Y %I:%M %p")
        result.update(meta)
        result["rows"] = rows
        result["filters"] = {"course": course, "section": section}
        return result

    return router


def _code(course):
    """'BS Information Technology' -> 'BSIT'."""
    if not course.startswith("BS "):
        return course
    return "BS" + "".join(word[0].upper() for word in course[3:].split())
