"""Staff identities, sign-in options, account activation, profiles, roster, requests, on-call and education days."""
from datetime import date, timedelta
from sqlalchemy import select
from epiload.db import transaction, today
from epiload.tables import Staff, Account, ShiftAssignment, OnCall


def _unlinked_nurse(hid="JED06"):
    with transaction() as s:
        linked = set(s.execute(select(Account.staff_id).where(Account.staff_id.is_not(None))).scalars())
        x = s.execute(select(Staff).where(Staff.hospital_id == hid, Staff.role == "nurse", Staff.position == "staff_nurse",
                                          Staff.id.not_in(linked)).order_by(Staff.id)).scalars().first()
        return x.id, x.employee_no, x.email, x.display_name


def test_staff_have_real_identities_and_accounts_follow_them(api):
    me = api.req("GET", "/me/profile", "jed06-nurse")
    assert me["employee_no"] and me["email"].endswith(".epiload.local") and me["job_title"] and "G-0" not in me["display_name"]
    assert api.req("GET", "/auth/me", "jed06-nurse")["display_name"] == me["display_name"]
    # manager renames the nurse -> stored in the database and shown on the sign-in account
    api.req("PATCH", f"/staff/{me['id']}/profile", "jed06-cno", {"display_name": "Huda Al-Ghamdi", "job_title": "Charge Nurse"})
    assert api.req("GET", "/auth/me", "jed06-nurse")["display_name"] == "Huda Al-Ghamdi"
    assert api.req("GET", "/me/profile", "jed06-nurse")["job_title"] == "Charge Nurse"
    # nurse updates own phone; cannot edit another hospital's staff
    api.req("PATCH", "/me/profile", "jed06-nurse", {"phone": "+966 55 000 0000"})
    assert api.req("GET", f"/staff/{me['id']}/profile", "jed06-cno")["phone"] == "+966 55 000 0000"
    api.req("PATCH", f"/staff/{me['id']}/profile", "jed02-cno", {"display_name": "X Y"}, status=403)
    api.req("PATCH", f"/staff/{me['id']}/profile", "jed06-nurse", {"display_name": "X Y"}, status=403)


def test_sign_in_with_employee_number_or_email(api):
    me = api.req("GET", "/me/profile", "jed06-icu-nurse")
    for ident in (me["employee_no"], me["email"].upper()):
        r = api.c.post("/api/auth/login", json={"username": ident, "password": "Demo-Pass-2026"})
        assert r.status_code == 200 and r.json()["user"]["username"] == "jed06-icu-nurse"
    assert api.c.post("/api/auth/login", json={"username": me["employee_no"], "password": "wrong-password"}).status_code == 401


def test_activation_requires_manager_approval(api):
    sid, emp, email, name = _unlinked_nurse()
    bad = api.c.post("/api/auth/activate", json={"employee_no": emp, "email": "someone@else.test", "password": "Fresh-Pass-2026"})
    assert bad.status_code == 422
    r = api.c.post("/api/auth/activate", json={"employee_no": emp, "email": email, "password": "Fresh-Pass-2026"})
    assert r.status_code == 200 and r.json()["status"] == "pending"
    assert api.c.post("/api/auth/activate", json={"employee_no": emp, "email": email, "password": "Fresh-Pass-2026"}).status_code == 409
    pend = api.c.post("/api/auth/login", json={"username": email, "password": "Fresh-Pass-2026"})
    assert pend.status_code == 403 and "approval" in pend.json()["detail"]
    reqs = api.req("GET", "/accounts/requests", "jed06-cno")
    assert any(a["username"] == emp.lower() for a in reqs)
    assert not any(a["username"] == emp.lower() for a in api.req("GET", "/accounts/requests", "jed02-cno"))
    api.req("POST", f"/accounts/{emp.lower()}/decide", "jed02-cno", {"decision": "approve"}, status=403)
    api.req("POST", f"/accounts/{emp.lower()}/decide", "jed06-cno", {"decision": "approve"})
    me = api.login(emp, "Fresh-Pass-2026")
    assert me["user"]["role"] == "nurse" and me["user"]["display_name"] == name and me["user"]["hospital_id"] == "JED06"


def test_forgot_password_flow(api):
    r = api.c.post("/api/auth/forgot", json={"identifier": "jed06-coordinator"})
    assert r.status_code == 200
    assert api.c.post("/api/auth/forgot", json={"identifier": "nobody-here"}).status_code == 200  # same answer, no enumeration
    assert any(a["username"] == "jed06-coordinator" and a["reset_requested_at"] for a in api.req("GET", "/accounts/requests", "jed06-manager"))
    assert not any(a["username"] == "jed06-coordinator" for a in api.req("GET", "/accounts/requests", "jed06-cno"))
    api.req("POST", "/accounts/jed06-coordinator/reset", "jed06-manager", {"temporary_password": "Temp-Reset-2026"})
    u = api.login("jed06-coordinator", "Temp-Reset-2026")["user"]
    assert u["must_change_password"]
    # restore the shared demo account for later tests (the reset ends the old sessions)
    from epiload.db import transaction
    from epiload.tables import Account
    from epiload.security import hash_password
    with transaction() as s:
        a = s.get(Account, "jed06-coordinator")
        a.password_hash, a.must_change_password = hash_password("Demo-Pass-2026"), False
    api.login("jed06-coordinator")


def test_roster_oncall_and_requests(api):
    sched = api.req("GET", "/schedule/me", "jed06-nurse")
    assert len(sched["days"]) >= 28 and all(d["code"] in ("D", "N", "OFF", "AL", "EDU") for d in sched["days"])
    nxt = date.fromisoformat(sched["preference_month"] + "-01")
    assert api.req("GET", f"/schedule/me?month={sched['preference_month']}", "jed06-nurse")["days"][0]["code"]
    unit = api.req("GET", "/schedule/unit", "jed06-nurse")
    assert unit["department"] == "general" and len(unit["staff"]) > 5
    oc = api.req("GET", "/schedule/oncall", "jed06-nurse")["rows"]
    assert oc and {r["kind"] for r in oc} == {"primary", "backup"}
    # day-off request -> manager approves -> roster shows OFF
    me = api.req("GET", "/me/profile", "jed06-nurse")["id"]
    day = today() + timedelta(days=5)
    r = api.req("POST", "/schedule/requests", "jed06-nurse", {"kind": "day_off", "start_day": day.isoformat(), "note": "Family"})
    api.req("POST", "/schedule/requests", "jed06-nurse", {"kind": "day_off", "start_day": day.isoformat()}, status=409)
    api.req("POST", "/schedule/requests", "jed06-nurse", {"kind": "day_off", "start_day": (today() - timedelta(days=1)).isoformat()}, status=422)
    assert any(x["id"] == r["id"] for x in api.req("GET", "/schedule/requests?status=pending", "jed06-cno"))
    assert not any(x["id"] == r["id"] for x in api.req("GET", "/schedule/requests", "jed02-cno"))
    api.req("POST", f"/schedule/requests/{r['id']}/decide", "jed06-nurse", {"decision": "approve"}, status=403)
    api.req("POST", f"/schedule/requests/{r['id']}/decide", "jed06-cno", {"decision": "approve"})
    with transaction() as s:
        assert s.get(ShiftAssignment, (me, day)).code == "OFF"
    # shift swap with a colleague
    mate = api.req("GET", "/schedule/colleagues", "jed06-nurse")[0]
    d2 = today() + timedelta(days=9)
    with transaction() as s:
        a, b = s.get(ShiftAssignment, (me, d2)).code, s.get(ShiftAssignment, (mate["id"], d2)).code
    sw = api.req("POST", "/schedule/requests", "jed06-nurse", {"kind": "shift_swap", "start_day": d2.isoformat(), "swap_with_staff_id": mate["id"]})
    if "AL" in (a, b) or "EDU" in (a, b):
        api.req("POST", f"/schedule/requests/{sw['id']}/decide", "jed06-cno", {"decision": "approve"}, status=409)
    else:
        api.req("POST", f"/schedule/requests/{sw['id']}/decide", "jed06-cno", {"decision": "approve"})
        with transaction() as s:
            assert (s.get(ShiftAssignment, (me, d2)).code, s.get(ShiftAssignment, (mate["id"], d2)).code) == (b, a)
    # a nurse cannot be on call on a day they work
    with transaction() as s:
        for o in s.execute(select(OnCall).where(OnCall.day == d2)).scalars():
            assert s.get(ShiftAssignment, (o.staff_id, d2)).code == "OFF"
    # cancel own pending
    c = api.req("POST", "/schedule/requests", "jed06-nurse", {"kind": "shift_change", "start_day": (today() + timedelta(days=12)).isoformat(), "requested_code": "D"})
    assert api.req("POST", f"/schedule/requests/{c['id']}/cancel", "jed06-nurse")["status"] == "cancelled"


def test_todays_roster_change_updates_staffed_capacity(api):
    me = api.req("GET", "/me/profile", "jed06-nurse")
    before = api.summary("JED06")["departments"]["general"]["nurses_on_shift"] if "nurses_on_shift" in api.summary("JED06")["departments"]["general"] else None
    api.req("PUT", "/schedule/roster", "jed06-cno", {"staff_id": me["id"], "day": today().isoformat(), "code": "OFF"})
    with transaction() as s:
        assert s.get(Staff, me["id"]).on_shift is False
    api.req("PUT", "/schedule/roster", "jed06-cno", {"staff_id": me["id"], "day": today().isoformat(), "code": "D"})
    with transaction() as s:
        assert s.get(Staff, me["id"]).on_shift is True
    api.req("PUT", "/schedule/roster", "jed06-cno", {"staff_id": me["id"], "day": (today() - timedelta(days=1)).isoformat(), "code": "D"}, status=422)


def test_education_day_booking(api):
    ed = api.req("GET", "/education", "jed06-icu-nurse")
    target = next(d for d in ed["days"] if d["bookable"]) if any(d["bookable"] for d in ed["days"]) else None
    if target is None:
        nm = api.req("GET", "/schedule/me", "jed06-icu-nurse")["preference_month"]
        target = next(d for d in api.req("GET", f"/education?month={nm}", "jed06-icu-nurse")["days"] if d["bookable"])
    day = target["day"]
    b = api.req("POST", "/education", "jed06-icu-nurse", {"day": day, "topic": "Ventilator management workshop"})
    api.req("POST", "/education", "jed06-icu-nurse", {"day": day, "topic": "Again"}, status=409)
    sched = api.req("GET", f"/schedule/me?month={day[:7]}", "jed06-icu-nurse")
    cell = next(d for d in sched["days"] if d["day"] == day)
    assert cell["code"] == "EDU" and cell["education"] == "Ventilator management workshop"
    api.req("POST", "/education", "jed06-icu-nurse", {"day": today().isoformat(), "topic": "Too late"}, status=422)
    api.req("POST", f"/education/{b['id']}/cancel", "jed06-icu-nurse")
    cell = next(d for d in api.req("GET", f"/schedule/me?month={day[:7]}", "jed06-icu-nurse")["days"] if d["day"] == day)
    assert cell["code"] in ("D", "N", "OFF")


def test_patient_registration_without_national_id(api):
    from datetime import date as _d
    t = _d.today()
    pid = api.req("POST", "/patients", "jed06-nurse", {"full_name": "Walk-in Patient", "date_of_birth": _d(t.year - 40, 3, 1).isoformat(), "sex": "Female"})["id"]
    assert api.req("GET", f"/patients/{pid}", "jed06-nurse")
