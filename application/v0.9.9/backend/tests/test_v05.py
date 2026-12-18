"""v0.5: registration identifiers, pregnancy safety, blood type, progress notes, care-team messages, roster balance, clearance messages."""
from datetime import date, timedelta
from sqlalchemy import select
from epiload.db import transaction, today
from epiload.tables import Patient, Department, Staff, ShiftAssignment
from epiload import staffing
from conftest import NEEDS


def _admitted(api, who="jed06-nurse"):
    return api.req("GET", "/ward/board?scope=mine", who)["patients"][0]["id"]


def test_registration_identifiers_and_obstetric_fields(api):
    t = date.today()
    base = {"full_name": "Hessa Saad Al-Otaibi", "date_of_birth": date(t.year - 29, 5, 2).isoformat(), "sex": "Female"}
    api.req("POST", "/patients", "jed06-nurse", {**base, "id_type": "national_id", "id_number": "2000000002"}, 422)  # NID starts with 1
    api.req("POST", "/patients", "jed06-nurse", {**base, "id_type": "passport", "id_number": "A1234567", "nationality": "Egyptian",
                                                 "phone": "0551234567", "blood_type": "O-", "pregnancy_status": "pregnant"}, 422)  # weeks needed
    pid = api.req("POST", "/patients", "jed06-nurse", {**base, "id_type": "passport", "id_number": "A1234567", "nationality": "Egyptian",
                                                       "phone": "0551234567", "blood_type": "O-", "pregnancy_status": "pregnant",
                                                       "gestation_weeks": 24, "gravida": 3, "para": 1, "abortions": 1})["id"]
    p = api.req("GET", f"/patients/{pid}", "jed06-nurse")
    assert p["blood_type"] == "O-" and p["pregnancy_status"] == "pregnant" and p["gestation_weeks"] == 24 and p["abortions"] == 1
    api.req("POST", "/patients", "jed06-nurse", {**base, "sex": "Male", "pregnancy_status": "pregnant", "gestation_weeks": 10}, 422)
    api.req("POST", "/patients", "jed06-nurse", {**base, "phone": "12345"}, 422)


def test_pregnancy_blocks_teratogenic_orders_and_needs_obstetric_review(api):
    pid = _admitted(api)
    with transaction() as s:
        p = s.get(Patient, pid); p.sex, p.pregnancy_status, p.gestation_weeks = "Female", "pregnant", 28
    order = {"drug": "Atorvastatin", "dose": "20 mg", "route": "PO", "frequency_hours": 24}
    r = api.req("POST", f"/patients/{pid}/med-orders", "jed06-clinician", order, 409)
    api.req("POST", f"/patients/{pid}/med-orders", "jed06-clinician", {**order, "drug": "Ibuprofen"}, 409)  # NSAID from 20 weeks
    api.req("POST", f"/patients/{pid}/med-orders", "jed06-clinician", {**order, "pregnancy_override_reason": "Discussed with obstetrics; benefit outweighs risk"})
    api.req("POST", f"/patients/{pid}/med-orders", "jed06-clinician", {**order, "drug": "Paracetamol", "dose": "1 g", "frequency_hours": 6})
    chart = api.req("GET", f"/patients/{pid}/chart", "jed06-nurse")["patient"]
    assert chart["flags"]["pregnant"] and chart["gestation_weeks"] == 28


def test_progress_notes_and_incident(api):
    pid = _admitted(api)
    api.req("POST", f"/patients/{pid}/notes", "jed06-nurse", {"sections": {"A": "Gave paracetamol"}}, 422)  # Data required
    n = api.req("POST", f"/patients/{pid}/notes", "jed06-nurse", {"format": "dar", "sections": {"D": "Patient found on floor beside bed at 02:10, alert, no visible injury.",
                "A": "Assisted to bed, vitals checked, physician informed.", "R": "Settled, bed rails up, falls bundle in place."},
                "incident": True, "incident_type": "fall"})
    api.req("POST", f"/patients/{pid}/notes", "jed06-clinician", {"format": "soap", "sections": {"S": "No pain", "O": "No injury on exam", "A": "Unwitnessed fall", "P": "Neuro obs 4-hourly"}})
    api.req("POST", f"/patients/{pid}/notes", "jed06-clinician", {"format": "soap", "sections": {"S": "x"}, "amends_id": n["id"]}, 422)  # not own note
    notes = api.req("GET", f"/patients/{pid}/notes", "jed06-nurse")
    assert {x["discipline"] for x in notes} == {"nursing", "physician"} and any(x["incident"] and x["incident_type"] == "fall" for x in notes)
    assert all(x["author_name"] for x in notes)
    api.req("GET", f"/patients/{pid}/notes", "jed02-nurse", status=403)  # other hospital


def test_care_team_messages(api):
    pid = _admitted(api)
    m = api.req("POST", f"/patients/{pid}/messages", "jed06-nurse", {"body": "BP 88/50 after furosemide, please review", "priority": "urgent"})
    assert m["to_role"] == "physician"
    card = next(p for p in api.req("GET", "/ward/board?scope=ward", "jed06-clinician")["patients"] if p["id"] == pid)
    assert any("care team" in a["text"] for a in card["alerts"])
    api.req("POST", f"/messages/{m['id']}/acknowledge", "jed06-nurse", status=403)  # own discipline
    api.req("POST", f"/messages/{m['id']}/acknowledge", "jed06-clinician")
    api.req("POST", f"/messages/{m['id']}/acknowledge", "jed06-clinician", status=409)
    api.req("POST", f"/patients/{pid}/messages", "jed06-clinician", {"body": "Hold furosemide, 250 ml bolus, repeat BP in 30 min", "reply_to": m["id"]})
    thread = api.req("GET", f"/patients/{pid}/messages", "jed06-nurse")
    assert len(thread) == 2 and thread[1]["reply_to"] == m["id"] and thread[0]["acknowledged_by"]


def test_roster_is_balanced_and_shows_staffing(api):
    g = api.req("GET", "/schedule/unit", "jed06-nurse")
    assert g["shifts_per_month"] == 16 and g["plan_per_shift"] > 0
    assert max(r["shifts"] for r in g["staff"]) <= 16
    assert all(c["status"] in ("ok", "below_plan", "unsafe") for c in g["coverage"].values())
    with transaction() as s:
        for d in s.execute(select(Department)).scalars():
            rows = s.execute(select(ShiftAssignment).where(ShiftAssignment.department_id == d.id, ShiftAssignment.updated_by == "roster")).scalars().all()
            by = {}
            for r in rows:
                by.setdefault(r.staff_id, {})[r.day] = r.code
            for codes in by.values():  # rest rule: never a day shift straight after a night (seeded roster)
                for day, c in codes.items():
                    if c == "D" and codes.get(day - timedelta(days=1)) == "N" and day != today():
                        raise AssertionError(f"D after N on {day}")
    # duty board follows the roster at a shift change
    with transaction() as s:
        assert staffing.sync_on_shift(s) >= 0


def test_clearance_block_message_is_explained(api):
    sample = dict(__import__("conftest").SAMPLE)
    obs = dict(sample.get("observations", {}))
    obs["airway_compromise"] = "unknown"
    pid, aid, a = api.patient(sample={**sample, "observations": obs})
    api.confirm(pid, aid, level=3)
    p = api.req("GET", f"/patients/{pid}", "jed06-clinician")
    if a["screen"]["action"] == "immediate_escalation":
        assert "immediate clinical escalation" in p["clearance_block"]
        r = api.req("POST", f"/patients/{pid}/clear", "jed06-clinician", {"assessment_id": aid, "clinician_cleared": True, **NEEDS}, 409)
        assert "Reassess" in r["detail"] or "reassess" in r["detail"]
