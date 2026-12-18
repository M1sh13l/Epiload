"""Staff self-service and management: account activation, password-reset requests, staff profiles,
nurse roster, on-call rota, schedule requests and education days."""
from datetime import date, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func
from . import config, staffing
from .db import transaction, utcnow, aware, today, lock_hospitals
from .security import (User, current_user, require, fail, client_ip, hash_password, password_problem, limiter, find_account, nurse_rank,
                       NURSE_RANK, NURSE_TITLES, PHYSICIAN_RANK, PHYSICIAN_TITLES)
from .permissions import allow, can, need
from .tables import Staff, Department, Account, AuthSession, ScheduleRequest, EducationBooking, ShiftAssignment, OnCall, Hospital
from .inventory import audit, department, setting, touch

api = APIRouter(prefix="/api")
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------ public: activation & reset
class ActivateIn(Strict):
    employee_no: str = Field(min_length=3, max_length=20)
    email: str = Field(pattern=EMAIL, max_length=120)
    password: str = Field(max_length=200)


@api.post("/auth/activate")
def activate(b: ActivateIn, request: Request):
    """A rostered staff member creates their sign-in. It stays pending until their hospital manager approves it."""
    limiter.check(client_ip(request))
    if p := password_problem(b.password):
        fail(422, p)
    with transaction() as s:
        x = s.execute(select(Staff).where(func.lower(Staff.employee_no) == b.employee_no.strip().lower(),
                                          func.lower(Staff.email) == b.email.strip().lower(), Staff.active.is_(True))).scalar_one_or_none()
        if x is None or x.role not in ("nurse", "physician"):
            fail(422, "We could not match that staff ID and work e-mail. Check both, or contact your nurse manager")
        lock_hospitals(s,x.hospital_id); s.refresh(x)
        if not x.active: fail(422,"Employee is inactive")
        if s.execute(select(Account).where(Account.staff_id == x.id)).first():
            fail(409, "An account already exists for this staff ID. Sign in, or use Forgot password")
        username = x.employee_no.lower()
        if s.get(Account, username):
            fail(409, "An account already exists for this staff ID")
        s.add(Account(username=username, display_name=x.display_name, email=x.email.lower(), role="nurse" if x.role == "nurse" else "clinician",
                      hospital_id=x.hospital_id, staff_id=x.id, password_hash=hash_password(b.password), must_change_password=False,
                      approval_status="pending", created_at=utcnow()))
        audit(s, username, "account_requested", username, x.display_name, hospital_id=x.hospital_id)
    return {"ok": True, "status": "pending",
            "message": "Request received. Your hospital manager will approve your account; you can then sign in with your staff ID or e-mail."}


class ForgotIn(Strict):
    identifier: str = Field(min_length=2, max_length=120)


@api.post("/auth/forgot")
def forgot(b: ForgotIn, request: Request):
    limiter.check(client_ip(request))
    with transaction() as s:
        a = find_account(s, b.identifier)
        if a and a.active and a.role not in ("admin",):
            a.reset_requested_at = utcnow()
            audit(s, a.username, "password_reset_requested", a.username, hospital_id=a.hospital_id)
    return {"ok": True, "message": "If the account exists, your manager has been notified and will issue a temporary password."}


# ------------------------------------------------------------------ helpers
def _me(s, u: User) -> Staff:
    x = s.get(Staff, u.staff_id) if u.staff_id else None
    if x is None:
        fail(404, "Your sign-in is not linked to a staff record")
    return x


def can_manage(u: User, x: Staff) -> bool:
    """Who may edit a staff record, roster, requests or sign-in: nursing leadership for nurses (head nurse: own unit;
    director of nursing: whole hospital); the hospital manager for physicians and other staff; the administrator for all."""
    if u.role == "admin":
        return True
    if u.hospital_id != x.hospital_id:
        return False
    if x.role == "nurse":
        r = nurse_rank(u)
        return r >= NURSE_RANK["director_of_nursing"] or (r >= NURSE_RANK["head_nurse"] and u.department_id == x.department_id)
    return u.role == "manager"


def _staff_scoped(s, u: User, sid: int) -> Staff:
    x = s.get(Staff, sid) or fail(404, "Staff member not found")
    if not can_manage(u, x):
        fail(403, "Only the head nurse of this unit, the director of nursing (nurses) or the hospital manager (other staff) can do this")
    return x


def _leader(u: User) -> bool:
    return u.role == "admin" or nurse_rank(u) >= NURSE_RANK["head_nurse"]


def _dept_for(s, u: User, kind: str | None) -> Department:
    """The unit a request refers to: a nurse's own unit, unless a director/admin/manager picks one."""
    if u.role == "nurse" and (nurse_rank(u) < NURSE_RANK["director_of_nursing"] or not kind):
        me = _me(s, u)
        if me.department_id:
            return s.get(Department, me.department_id)
        if not kind:
            kind = "general"
    if not u.hospital_id:
        fail(422, "Choose a hospital")
    return department(s, u.hospital_id, kind or "general")


# ------------------------------------------------------------------ profile
@api.get("/me/profile")
def my_profile(u: User = Depends(current_user)):
    with transaction() as s:
        x = _me(s, u)
        return {**staffing.staff_profile(s, x), "hospital": s.get(Hospital, x.hospital_id).name}


class MyProfileIn(Strict):
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, pattern=EMAIL, max_length=120)


@api.patch("/me/profile")
def my_profile_patch(b: MyProfileIn, u: User = Depends(current_user)):
    with transaction() as s:
        x = _me(s, u)
        if b.email is not None:
            _email_free(s, b.email, x.id)
            x.email = b.email.lower()
        if b.phone is not None:
            x.phone = b.phone.strip()
        staffing.sync_account(s, x)
        audit(s, u, "profile_updated", x.code, b.model_dump(exclude_none=True), hospital_id=x.hospital_id)
        return staffing.staff_profile(s, x)


def _email_free(s, email: str, sid: int):
    if s.execute(select(Staff).where(func.lower(Staff.email) == email.lower(), Staff.id != sid)).first() or \
            s.execute(select(Account).where(Account.email == email.lower(), (Account.staff_id != sid) | Account.staff_id.is_(None))).first():
        fail(409, "That e-mail is already used by another staff member")


@api.get("/staff/{sid}/profile")
def staff_profile(sid: int, u: User = Depends(current_user)):
    with transaction() as s:
        return staffing.staff_profile(s, _staff_scoped(s, u, sid))


class ProfileIn(Strict):
    display_name: str | None = Field(default=None, min_length=2, max_length=100)
    employee_no: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{3,20}$")
    email: str | None = Field(default=None, pattern=EMAIL, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    gender: Literal["Female", "Male"] | None = None
    nationality: str | None = Field(default=None, max_length=40)
    job_title: str | None = Field(default=None, max_length=60)
    license_no: str | None = Field(default=None, max_length=30)
    license_expiry: date | None = None
    hire_date: date | None = None
    certifications: list[str] | None = Field(default=None, max_length=20)


@api.patch("/staff/{sid}/profile")
def staff_profile_patch(sid: int, b: ProfileIn, u: User = Depends(current_user)):
    with transaction() as s:
        x = _staff_scoped(s, u, sid)
        data = b.model_dump(exclude_none=True)
        if "employee_no" in data and s.execute(select(Staff).where(func.lower(Staff.employee_no) == data["employee_no"].lower(), Staff.id != x.id)).first():
            fail(409, "That employee number is already in use")
        if "email" in data:
            _email_free(s, data["email"], x.id)
            data["email"] = data["email"].lower()
        if "display_name" in data:
            data["display_name"] = data["display_name"].strip()
        if "certifications" in data:
            data["certifications"] = [c.strip()[:30] for c in data["certifications"] if c.strip()]
        for k, v in data.items():
            setattr(x, k, v)
        staffing.sync_account(s, x)
        audit(s, u, "staff_profile_updated", x.code, {k: str(v) for k, v in data.items()}, hospital_id=x.hospital_id)
        return staffing.staff_profile(s, x)


# ------------------------------------------------------------------ roster & on-call
@api.get("/schedule/me")
def my_schedule(month: str | None = None, u: User = Depends(current_user)):
    if u.role not in ("nurse", "clinician") or not u.staff_id:
        fail(403, "Personal clinical roster requires a linked clinical employee")
    with transaction() as s:
        x = _me(s, u)
        start, end = staffing.month_bounds(month)
        d = s.get(Department, x.department_id) if x.department_id else None
        if d:
            staffing.ensure_physician_roster(s, d) if x.role == "physician" else staffing.ensure_roster(s, d)
        codes = {r.day: r.code for r in s.execute(select(ShiftAssignment).where(ShiftAssignment.staff_id == x.id,
                                                                                  ShiftAssignment.day.between(start, end))).scalars()}
        oncall = {o.day: o.kind for o in s.execute(select(OnCall).where(OnCall.staff_id == x.id, OnCall.day.between(start, end))).scalars()}
        edu = {e.day: e.topic for e in s.execute(select(EducationBooking).where(EducationBooking.staff_id == x.id, EducationBooking.status == "booked",
                                                                              EducationBooking.day.between(start, end))).scalars()}
        days = []
        day = start
        while day <= end:
            days.append({"day": day.isoformat(), "code": codes.get(day), "on_call": oncall.get(day), "education": edu.get(day)})
            day += timedelta(days=1)
        worked = [x_ for x_ in days if x_["code"] in ("D", "N")]
        h0, h1 = staffing.roster_horizon()
        nxt = staffing.next_month_start(today())
        return {"staff": staffing.staff_brief(x), "department": d.kind if d else None, "month": start.strftime("%Y-%m"), "days": days,
                "totals": {"shifts": len(worked), "hours": len(worked) * 12, "nights": sum(1 for y in days if y["code"] == "N"),
                           "on_call": len(oncall), "leave": sum(1 for y in days if y["code"] == "AL"), "education": len(edu)},
                "published_until": h1.isoformat(), "preference_month": nxt.strftime("%Y-%m"),
                "preference_deadline": today().replace(day=int(setting(s, "roster_request_deadline_day"))).isoformat()}


@api.get("/schedule/unit")
def unit_roster(month: str | None = None, kind: Literal["general", "icu"] | None = None, u: User = Depends(allow("schedule.unit"))):
    with transaction() as s:
        d = _dept_for(s, u, kind)
        staffing.ensure_roster(s, d)
        start, end = staffing.month_bounds(month)
        return staffing.roster_grid(s, d, start, end)


@api.get("/schedule/oncall")
def oncall(month: str | None = None, kind: Literal["general", "icu"] | None = None, u: User = Depends(allow("schedule.oncall"))):
    with transaction() as s:
        d = _dept_for(s, u, kind)
        staffing.ensure_roster(s, d)
        start, end = staffing.month_bounds(month)
        return {"department": d.kind, "month": start.strftime("%Y-%m"), "rows": staffing.oncall_list(s, d, start, end)}


@api.get("/schedule/colleagues")
def colleagues(u: User = Depends(allow("schedule.colleagues"))):
    with transaction() as s:
        me = _me(s, u)
        return [staffing.staff_brief(x) for x in s.execute(select(Staff).where(Staff.department_id == me.department_id, Staff.role == "nurse",
                                                                                Staff.active.is_(True), Staff.id != me.id).order_by(Staff.display_name)).scalars()]


class CellIn(Strict):
    staff_id: int
    day: date
    code: Literal["D", "N", "OFF", "AL"]


@api.put("/schedule/roster")
def roster_cell(b: CellIn, u: User = Depends(current_user)):
    with transaction() as s:
        x = _staff_scoped(s, u, b.staff_id)
        if b.day < today():
            fail(422, "Past roster days cannot be changed")
        lock_hospitals(s, x.hospital_id)
        staffing._set_code(s, x, b.day, b.code, u.username)
        audit(s, u, "roster_changed", x.code, f"{b.day} → {b.code}", hospital_id=x.hospital_id)
        return {"ok": True}


# ------------------------------------------------------------------ requests
class RequestIn(Strict):
    kind: Literal["day_off", "annual_leave", "shift_change", "shift_swap", "oncall_swap", "monthly_preference"]
    start_day: date
    end_day: date | None = None
    requested_code: Literal["D", "N", "OFF"] | None = None
    swap_with_staff_id: int | None = None
    note: str = Field(default="", max_length=500)


@api.post("/schedule/requests")
def create_request(b: RequestIn, u: User = Depends(allow("schedule.request"))):
    with transaction() as s:
        x = _me(s, u)
        start = b.start_day
        end = b.end_day or b.start_day
        if b.kind == "monthly_preference":
            end = staffing.month_bounds(start.strftime("%Y-%m"))[1]
        other = s.get(Staff, b.swap_with_staff_id) if b.swap_with_staff_id else None
        staffing.validate_request(s, x, b.kind, start, end, b.requested_code, other)
        r = ScheduleRequest(staff_id=x.id, hospital_id=x.hospital_id, kind=b.kind, start_day=start, end_day=end, requested_code=b.requested_code,
                            swap_with_staff_id=other.id if other else None, note=b.note.strip(), status="pending", created_at=utcnow())
        s.add(r); s.flush()
        audit(s, u, "schedule_request", f"R{r.id}", b.kind, hospital_id=x.hospital_id)
        return staffing.request_dict(s, r)


@api.get("/schedule/requests")
def list_requests(status: Literal["pending", "approved", "rejected", "cancelled", "all"] = "all", mine: bool = False,
                  u: User = Depends(allow("schedule.requests"))):
    with transaction() as s:
        q = select(ScheduleRequest)
        if mine or (u.role == "nurse" and not _leader(u)):
            q = q.where(ScheduleRequest.staff_id == _me(s, u).id)
        elif u.role == "nurse":
            q = q.where(ScheduleRequest.hospital_id == u.hospital_id)
            if nurse_rank(u) < NURSE_RANK["director_of_nursing"]:
                q = q.join(Staff, Staff.id == ScheduleRequest.staff_id).where(Staff.department_id == u.department_id)
        if status != "all":
            q = q.where(ScheduleRequest.status == status)
        rows = s.execute(q.order_by(ScheduleRequest.status != "pending", ScheduleRequest.created_at.desc()).limit(300)).scalars().all()
        return [staffing.request_dict(s, r) for r in rows]


class DecideIn(Strict):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=300)


@api.post("/schedule/requests/{rid}/decide")
def decide(rid: int, b: DecideIn, u: User = Depends(current_user)):
    with transaction() as s:
        r = s.get(ScheduleRequest, rid) or fail(404, "Request not found")
        _staff_scoped(s, u, r.staff_id)
        lock_hospitals(s, r.hospital_id)
        if r.status != "pending":
            fail(409, f"This request is already {r.status}")
        if b.decision == "approve":
            if r.kind != "monthly_preference" and r.end_day < today():
                fail(409, "The requested dates have passed")
            staffing.apply_request(s, r, u.username)
        r.status = "approved" if b.decision == "approve" else "rejected"
        r.decided_by, r.decided_at, r.decision_note = u.username, utcnow(), b.note.strip()
        audit(s, u, f"schedule_request_{r.status}", f"R{r.id}", r.kind, hospital_id=r.hospital_id)
        return staffing.request_dict(s, r)


@api.post("/schedule/requests/{rid}/cancel")
def cancel_request(rid: int, u: User = Depends(allow("schedule.request"))):
    with transaction() as s:
        r = s.get(ScheduleRequest, rid) or fail(404, "Request not found")
        if r.staff_id != _me(s, u).id:
            fail(403, "Not permitted")
        if r.status != "pending":
            fail(409, f"This request is already {r.status}")
        r.status = "cancelled"
        audit(s, u, "schedule_request_cancelled", f"R{r.id}", r.kind, hospital_id=r.hospital_id)
        return staffing.request_dict(s, r)


# ------------------------------------------------------------------ education days
@api.get("/education")
def education(month: str | None = None, u: User = Depends(allow("education.read"))):
    with transaction() as s:
        d = _dept_for(s, u, None)
        staffing.ensure_roster(s, d)
        start, end = staffing.month_bounds(month)
        cap = int(setting(s, "education_slots_per_day"))
        taken = dict(s.execute(select(EducationBooking.day, func.count()).where(EducationBooking.department_id == d.id, EducationBooking.status == "booked",
                                                                                EducationBooking.day.between(start, end)).group_by(EducationBooking.day)).all())
        mine = []
        if u.role == "nurse":
            me = _me(s, u)
            mine = [{"id": e.id, "day": e.day.isoformat(), "topic": e.topic, "status": e.status, "previous_code": e.previous_code}
                    for e in s.execute(select(EducationBooking).where(EducationBooking.staff_id == me.id).order_by(EducationBooking.day.desc())).scalars()]
        _, h1 = staffing.roster_horizon()
        days, day = [], start
        while day <= end:
            days.append({"day": day.isoformat(), "taken": taken.get(day, 0), "capacity": cap,
                         "bookable": today() < day <= h1 and taken.get(day, 0) < cap})
            day += timedelta(days=1)
        return {"department": d.kind, "capacity": cap, "topics": staffing.EDU_TOPICS, "days": days, "mine": mine}


class EduIn(Strict):
    day: date
    topic: str = Field(min_length=3, max_length=120)


@api.post("/education")
def book(b: EduIn, u: User = Depends(allow("education.book"))):
    with transaction() as s:
        x = _me(s, u)
        lock_hospitals(s, x.hospital_id)
        e = staffing.book_education(s, x, b.day, b.topic.strip(), u)
        s.flush()
        audit(s, u, "education_booked", x.code, f"{b.day} {b.topic}", hospital_id=x.hospital_id)
        return {"ok": True, "id": e.id}


@api.post("/education/{eid}/cancel")
def cancel_book(eid: int, u: User = Depends(allow("education.cancel"))):
    with transaction() as s:
        e = s.get(EducationBooking, eid) or fail(404, "Booking not found")
        x = s.get(Staff, e.staff_id)
        if not (x.id == (u.staff_id or -1) or can_manage(u, x)):
            fail(403, "Not permitted")
        staffing.cancel_education(s, e, u)
        audit(s, u, "education_cancelled", x.code, str(e.day), hospital_id=x.hospital_id)
        return {"ok": True}


# ------------------------------------------------------------------ sign-in requests (manager / admin)
def _acct_scope(s, u: User, a: Account):
    if u.role == "admin":
        return
    x = s.get(Staff, a.staff_id) if a.staff_id else None
    if x is not None:
        if not can_manage(u, x):
            fail(403, "Not permitted")
        return
    if u.role != "manager" or a.hospital_id != u.hospital_id or a.role not in ("clinician", "coordinator", "nurse"):
        fail(403, "Not permitted")


@api.get("/accounts/requests")
def account_requests(u: User = Depends(current_user)):
    if not (u.role in ("manager", "admin") or _leader(u)):
        fail(403, "Not permitted")
    with transaction() as s:
        q = select(Account).where((Account.approval_status == "pending") | Account.reset_requested_at.is_not(None))
        if u.role != "admin":
            q = q.where(Account.hospital_id == u.hospital_id)
        out = []
        for a in s.execute(q.order_by(Account.created_at)).scalars():
            x = s.get(Staff, a.staff_id) if a.staff_id else None
            if u.role != "admin":
                if x is not None and not can_manage(u, x):
                    continue
                if x is None and u.role != "manager":
                    continue
            out.append({"username": a.username, "display_name": a.display_name, "role": a.role, "hospital_id": a.hospital_id,
                        "approval_status": a.approval_status, "created_at": aware(a.created_at).isoformat(),
                        "reset_requested_at": aware(a.reset_requested_at).isoformat() if a.reset_requested_at else None,
                        "staff": staffing.staff_profile(s, x) if x else None})
        return out


class AcctDecisionIn(Strict):
    decision: Literal["approve", "reject"]


@api.post("/accounts/{username}/decide")
def account_decide(username: str, b: AcctDecisionIn, u: User = Depends(current_user)):
    with transaction() as s:
        a = s.get(Account, username) or fail(404, "Account not found")
        _acct_scope(s, u, a)
        if a.approval_status != "pending":
            fail(409, f"This account is already {a.approval_status}")
        a.approval_status = "approved" if b.decision == "approve" else "rejected"
        if a.approval_status == "rejected":
            a.active = False
        audit(s, u, f"account_{a.approval_status}", username, hospital_id=a.hospital_id)
        return {"ok": True, "status": a.approval_status}


class TempPwIn(Strict):
    temporary_password: str = Field(max_length=200)


@api.post("/accounts/{username}/reset")
def account_reset(username: str, b: TempPwIn, u: User = Depends(current_user)):
    if p := password_problem(b.temporary_password):
        fail(422, p)
    with transaction() as s:
        a = s.get(Account, username) or fail(404, "Account not found")
        _acct_scope(s, u, a)
        a.password_hash, a.must_change_password, a.reset_requested_at = hash_password(b.temporary_password), True, None
        a.locked_until, a.failed_attempts = None, 0
        for row in s.execute(select(AuthSession).where(AuthSession.username == username)).scalars():
            s.delete(row)
        audit(s, u, "password_reset", username, hospital_id=a.hospital_id)
        return {"ok": True}


# ------------------------------------------------------------------ positions (promotion / change of role)
class PositionIn(Strict):
    position: Literal["staff_nurse", "charge_nurse", "head_nurse", "director_of_nursing", "resident", "specialist", "consultant"]
    department: Literal["general", "icu"] | None = None
    note: str = Field(default="", max_length=300)


@api.post("/staff/{sid}/position")
def set_position(sid: int, b: PositionIn, u: User = Depends(current_user)):
    """Promote / change a staff member's position. Access follows the position immediately.
    Head nurse: staff nurse ↔ charge nurse on own unit. Director of nursing: up to head nurse, any unit.
    Administrator: any nursing position incl. director. Hospital manager: physician grades."""
    with transaction() as s:
        x = _staff_scoped(s, u, sid)
        nurse_pos = b.position in NURSE_RANK
        if nurse_pos != (x.role == "nurse"):
            fail(422, "Nursing positions are for nurses and physician grades for physicians")
        if nurse_pos and u.role != "admin":
            mine = nurse_rank(u)
            if NURSE_RANK[b.position] >= mine:
                fail(403, f"You can assign positions below your own ({NURSE_TITLES[b.position]} needs a more senior approver)")
            if x.position and NURSE_RANK.get(x.position, 0) >= mine:
                fail(403, "You cannot change the position of a colleague at or above your own level")
        if b.position == "director_of_nursing":
            for other in s.execute(select(Staff).where(Staff.hospital_id == x.hospital_id, Staff.position == "director_of_nursing", Staff.id != x.id)).scalars():
                fail(409, f"{other.display_name} is already Director of Nursing; change that position first")
        before = x.position or ("staff_nurse" if x.role == "nurse" else None)
        if b.department and b.position != "director_of_nursing":
            new_d = department(s, x.hospital_id, b.department)
            if new_d.id != x.department_id:
                x.department_id = new_d.id
                staffing.move_unit(s, x)
        if b.position == "head_nurse":
            others = s.execute(select(Staff).where(Staff.department_id == x.department_id, Staff.position == "head_nurse", Staff.id != x.id)).scalars().all()
            if others:
                fail(409, f"{others[0].display_name} is already head nurse of this unit")
        x.position = b.position
        unit = "ICU" if x.department_id and s.get(Department, x.department_id).kind == "icu" else "Medical Ward"
        x.job_title = {"staff_nurse": x.job_title if (x.job_title or "").startswith(("Staff Nurse", "Senior Staff", "Critical Care")) else "Staff Nurse II",
                       "charge_nurse": "Charge Nurse", "head_nurse": f"Head Nurse, {unit}", "director_of_nursing": "Director of Nursing",
                       "resident": "Resident", "specialist": "Specialist", "consultant": "Consultant"}[b.position]
        if b.position in ("head_nurse", "director_of_nursing"):
            staffing.leave_shift_roster(s, x)
        if b.position == "director_of_nursing":
            x.department_id = None
        staffing.sync_account(s, x)
        audit(s, u, "position_changed", x.code, f"{before} → {b.position}" + (f" ({b.note})" if b.note else ""), hospital_id=x.hospital_id)
        return staffing.staff_profile(s, x)


@api.get("/schedule/physicians")
def physician_roster(month: str | None = None, kind: Literal["general", "icu"] | None = None, u: User = Depends(allow("schedule.physicians"))):
    """Physician rota of a unit: day cover, the night physician (cross-cover for every patient of the unit) and leave."""
    with transaction() as s:
        if not kind and u.staff_id:
            me = s.get(Staff, u.staff_id)
            kind = s.get(Department, me.department_id).kind if me and me.department_id else "general"
        if not u.hospital_id:
            fail(422, "Choose a hospital")
        d = department(s, u.hospital_id, kind or "general")
        staffing.ensure_physician_roster(s, d)
        start, end = staffing.month_bounds(month)
        g = staffing.physician_grid(s, d, start, end)
        g["on_duty_now"] = [{"id": x.id, "name": x.display_name, "title": x.job_title} for x in staffing.physicians_on_duty(s, d)]
        g["shift_now"] = staffing.current_shift()[1]
        return g
