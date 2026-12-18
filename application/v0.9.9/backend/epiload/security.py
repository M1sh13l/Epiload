"""Authentication, sessions and authorization. The server is the only authority for access control."""
import hashlib, hmac, secrets, time, threading
from dataclasses import dataclass
from datetime import timedelta
from fastapi import Header, HTTPException, Request
from sqlalchemy import select, delete, func, update, case
from . import config
from .db import transaction, utcnow, aware
from .tables import Account, AuthSession

ITERATIONS = 600_000  # PBKDF2-SHA256 (OWASP 2023 guidance)


def hash_password(pw: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${h}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it)).hex(), h)
    except Exception:
        return False


def password_problem(pw: str) -> str | None:
    if len(pw) < 10:
        return "Password must be at least 10 characters"
    if pw.lower() == pw or pw.upper() == pw or not any(c.isdigit() for c in pw):
        return "Password needs upper- and lower-case letters and a digit"
    return None


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def fail(status: int, msg: str):
    raise HTTPException(status, msg)


@dataclass
class User:
    username: str
    display_name: str
    role: str
    hospital_id: str | None
    must_change_password: bool
    staff_id: int | None = None
    position: str | None = None          # staff position (e.g. charge_nurse, head_nurse, consultant)
    department_id: int | None = None     # staff member's unit


class LoginRateLimiter:
    """Small in-process sliding window per client IP. Behind several workers use a shared store."""
    def __init__(self, per_minute: int):
        self.per_minute, self.hits, self.lock = per_minute, {}, threading.Lock()

    def check(self, key: str):
        now = time.monotonic()
        with self.lock:
            q = [t for t in self.hits.get(key, []) if now - t < 60]
            if len(q) >= self.per_minute:
                fail(429, "Too many sign-in attempts. Wait a minute and try again.")
            q.append(now)
            self.hits[key] = q


limiter = LoginRateLimiter(config.LOGIN_RATE_PER_MINUTE)


OP_JOB = {"manager":"Hospital Manager", "coordinator":"Transfer Coordinator", "bed_manager":"Bed Manager",
          "resource_officer":"Resource Officer", "dispatcher":"Ambulance Dispatcher", "transport":"Transport Medical Team"}


def staff_matches(st, role, hid):
    if not st or not st.active or st.hospital_id != hid:
        return False
    if role in ("nurse","clinician"):
        return st.role == ("nurse" if role=="nurse" else "physician")
    return role in OP_JOB and st.role == "other" and (st.job_title or "").casefold() == OP_JOB[role].casefold()


def account_staff_valid(s,a):
    from .tables import Staff
    if a.role not in config.STAFF_ROLES:
        return a.staff_id is None and a.hospital_id is None
    return staff_matches(s.get(Staff,a.staff_id) if a.staff_id else None,a.role,a.hospital_id)


def login(username: str, password: str, ip: str) -> dict:
    limiter.check(ip)
    with transaction() as s:
        now = utcnow()
        s.execute(delete(AuthSession).where((AuthSession.expires_at <= now) |
                  (AuthSession.last_activity_at.is_(None)) |
                  (AuthSession.last_activity_at <= now - timedelta(minutes=config.SESSION_IDLE_MINUTES))))
        a = find_account(s, username)
        if a and a.approval_status != "approved" and verify_password(password, a.password_hash):
            fail(403, "Your account is awaiting approval by your hospital manager" if a.approval_status == "pending"
                 else "Your account request was not approved. Contact your hospital manager")
        if not a or not a.active or a.approval_status != "approved" or not account_staff_valid(s,a):
            verify_password(password, hash_password("timing-equalizer"))  # do not reveal which usernames exist
            fail(401, "Invalid staff ID / e-mail or password")
        if a.locked_until and aware(a.locked_until) > utcnow():
            fail(423, "Account temporarily locked after repeated failed sign-ins")
        if not verify_password(password, a.password_hash):
            a.failed_attempts += 1
            if a.failed_attempts >= config.LOGIN_MAX_FAILURES:
                a.locked_until, a.failed_attempts = utcnow() + timedelta(minutes=config.LOGIN_LOCK_MINUTES), 0
            s.commit()
            fail(401, "Invalid staff ID / e-mail or password")
        a.failed_attempts, a.locked_until, a.last_login_at = 0, None, utcnow()
        token = secrets.token_urlsafe(32)
        now = utcnow()
        s.add(AuthSession(token_hash=digest(token), username=a.username, created_at=now,
                          last_activity_at=now, expires_at=now + timedelta(hours=config.SESSION_HOURS)))
        return {"token": token, "user": user_dict(a)}


def find_account(s, identifier: str):
    """Sign-in identifier may be the username, the work e-mail, or the employee (staff) number."""
    from .tables import Staff
    key = (identifier or "").strip().lower()
    if not key:
        return None
    a = s.get(Account, key)
    if a is None and "@" in key:
        a = s.execute(select(Account).where(Account.email == key)).scalars().first()
    if a is None:
        a = s.execute(select(Account).join(Staff, Staff.id == Account.staff_id).where(func.lower(Staff.employee_no) == key)).scalars().first()
    return a


def user_dict(a: Account) -> dict:
    pos = None
    if a.staff_id:
        from .tables import Staff
        from sqlalchemy.orm import object_session
        sess = object_session(a)
        st = sess.get(Staff, a.staff_id) if sess else None
        pos = st.position if st else None
    return {"username": a.username, "display_name": a.display_name, "role": a.role, "hospital_id": a.hospital_id,
            "must_change_password": a.must_change_password, "staff_id": a.staff_id, "position": pos}


def _resolve(authorization: str | None, *, touch: bool = False) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        fail(401, "Sign in first")
    with transaction() as s:
        row = s.execute(select(Account, AuthSession).join(AuthSession, AuthSession.username == Account.username)
                        .where(AuthSession.token_hash == digest(authorization[7:]))).first()
        if not row or aware(row[1].expires_at) <= utcnow() or not row[0].active or row[0].approval_status != "approved" or not account_staff_valid(s,row[0]):
            fail(401, "Session expired or invalid")
        a, session = row
        now = utcnow()
        cutoff = now - timedelta(minutes=config.SESSION_IDLE_MINUTES)
        # A conditional database write prevents reviving an expired/revoked session and
        # never moves the recorded activity backwards if requests overlap.
        if session.last_activity_at is None or aware(session.last_activity_at) <= cutoff:
            fail(401, "Session expired due to inactivity; sign in again")
        if touch:
            touched = s.execute(update(AuthSession).where(
                AuthSession.token_hash == session.token_hash, AuthSession.expires_at > now,
                AuthSession.last_activity_at > cutoff).values(last_activity_at=case(
                    (AuthSession.last_activity_at < now, now), else_=AuthSession.last_activity_at
                )).execution_options(synchronize_session=False))
            if touched.rowcount != 1:
                fail(401, "Session expired or invalid")
        pos = dep = None
        if a.staff_id:
            from .tables import Staff
            st = s.get(Staff, a.staff_id)
            if st:
                pos, dep = st.position, st.department_id
        return User(a.username, a.display_name, a.role, a.hospital_id, a.must_change_password, a.staff_id, pos, dep)


def current_user(authorization: str | None = Header(default=None)) -> User:
    u = _resolve(authorization)
    if u.must_change_password:
        fail(403, "Password change required")
    return u


def current_user_any(authorization: str | None = Header(default=None)) -> User:
    """Allows users who must change their password to reach /auth endpoints."""
    return _resolve(authorization)


def require(u: User, *roles: str):
    if u.role not in roles:
        fail(403, "This action requires role: " + ", ".join(roles))


def clinical_scope(u: User, hospital_id: str):
    """Patient-level data: staff of that hospital holding patient.record (never regional/admin)."""
    from .permissions import can
    if not can(u, "patient.record") or u.hospital_id != hospital_id:
        fail(403, "This record belongs to another hospital")


def restricted_unit(s,u: User):
    """Bedside nurses/charge/head nurses and non-consultant physicians have unit scope.
    Director of nursing and consultants may cover their own hospital; waiting ED is shared.
    """
    from .tables import Department
    restricted=(u.role=="nurse" and u.position!="director_of_nursing") or (u.role=="clinician" and u.position!="consultant")
    if not restricted: return None
    d=s.get(Department,u.department_id) if u.department_id else None
    if not d or d.hospital_id!=u.hospital_id: fail(403,"No authorised clinical unit assigned")
    return d.kind


def patient_scope(s,u,p):
    clinical_scope(u,p.hospital_id)
    kind=restricted_unit(s,u)
    if kind and p.status=="admitted" and p.department_kind!=kind:
        fail(403,"Patient is outside your assigned clinical unit")


def resource_scope(u: User, hospital_id: str, perm: str = "resources.manage"):
    """Inventory changes: the permission, within the user's own hospital (the administrator: any hospital)."""
    from .permissions import can
    if not can(u, perm) or (u.role != "admin" and u.hospital_id != hospital_id):
        fail(403, "Only this hospital's authorised staff or the administrator can change its resources")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


NURSE_RANK = {"staff_nurse": 0, "charge_nurse": 1, "head_nurse": 2, "director_of_nursing": 3}
NURSE_TITLES = {"staff_nurse": "Staff Nurse", "charge_nurse": "Charge Nurse", "head_nurse": "Head Nurse", "director_of_nursing": "Director of Nursing"}
PHYSICIAN_RANK = {"resident": 0, "specialist": 1, "consultant": 2}
PHYSICIAN_TITLES = {"resident": "Resident", "specialist": "Specialist", "consultant": "Consultant"}


def nurse_rank(u: User) -> int:
    """-1 for anyone who is not a nurse; otherwise 0 staff nurse … 3 director of nursing."""
    return NURSE_RANK.get(u.position or "staff_nurse", 0) if u.role == "nurse" else -1


def require_nurse_rank(u: User, minimum: str):
    if u.role == "admin":
        return
    if nurse_rank(u) < NURSE_RANK[minimum]:
        fail(403, f"This needs a {NURSE_TITLES[minimum]} or higher")
