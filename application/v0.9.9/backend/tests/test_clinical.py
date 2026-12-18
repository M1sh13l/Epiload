"""Nursing charting: real-source patients, shift board, NEWS2, MAR, orders, labs, I/O, assignment, immediate overload."""
from datetime import datetime
from sqlalchemy import select, func
from epiload.db import transaction
from epiload.tables import Patient, MedOrder, Alert
from epiload import clinical
from conftest import SAMPLE, NEEDS


def test_news2_reference_values():
    assert clinical.news2({"rr": 16, "spo2": 98, "sbp": 125, "hr": 75, "temp": 37.0, "on_oxygen": False}) == 0
    # RR 26 (3) + SpO2 90 (3) + O2 (2) + SBP 88 (3) + HR 135 (3) + confusion (3) + temp 39.5 (2) = 19
    assert clinical.news2({"rr": 26, "spo2": 90, "on_oxygen": True, "sbp": 88, "hr": 135, "consciousness": "confusion", "temp": 39.5}) == 19
    assert clinical.news2_risk(3, {"rr": 3}) == "low-medium" and clinical.news2_risk(5) == "medium" and clinical.news2_risk(7) == "high"
    assert clinical.valid_national_id("1000000008") and not clinical.valid_national_id("1000000001")


def test_seeded_patients_come_from_real_records(api):
    with transaction() as s:
        n = s.execute(select(func.count()).select_from(Patient).where(Patient.seed_census.is_(True))).scalar()
        sourced = s.execute(select(func.count()).select_from(Patient).where(Patient.source.like("NHAMCS 2022%"))).scalar()
        assert n > 1500 and sourced >= n  # every seeded inpatient (and ED waiting patient) has a source record
        rows = s.execute(select(Patient.source).where(Patient.source.like("NHAMCS 2022%"))).scalars().all()
        assert len(rows) == len(set(rows))  # no source record used twice


def test_shift_board_mine_and_ward(api):
    b = api.req("GET", "/ward/board?scope=mine", "jed06-nurse")
    assert b["kind"] == "general" and len(b["patients"]) == 5
    p = b["patients"][0]
    assert p["full_name"] and p["bed"] and p["vitals"]["news2"] is not None and "fall_risk" in p["flags"]
    w = api.req("GET", "/ward/board?scope=ward", "jed06-nurse")
    assert len(w["patients"]) == w["ward"]["occupied"]
    assert api.req("GET", "/ward/board?scope=mine", "jed06-icu-nurse")["kind"] == "icu"
    # A nurse cannot end up with a board whose unit differs from their own patients (regression: ICU header over ward patients)
    mixed = api.req("GET", "/ward/board?scope=mine&kind=icu", "jed06-nurse")
    assert mixed["kind"] == "general" and all(x["department_kind"] == "general" for x in mixed["patients"])
    api.req("GET", "/ward/board?scope=ward&kind=icu", "jed06-nurse", status=403)  # bedside unit restriction
    icu = api.req("GET", "/ward/board?scope=mine", "jed06-icu-nurse")
    assert len(icu["patients"]) == 2 and all(x["department_kind"] == "icu" and x["bed"].startswith("ICU") for x in icu["patients"])
    api.req("GET",f"/patients/{icu['patients'][0]['id']}/chart","jed06-nurse",status=403)
    api.req("GET",f"/patients/{icu['patients'][0]['id']}","jed06-nurse",status=403)
    assert api.req("GET", "/ward/board?scope=ward&kind=icu", "jed06-clinician")["kind"] == "icu"
    api.req("GET", "/ward/board", "jed06-manager", status=403)
    api.req("GET", f"/patients/{p['id']}/chart", "jed02-nurse", status=403)  # other hospital


def test_vitals_news2_and_alert(api):
    pid = api.req("GET", "/ward/board?scope=mine", "jed06-nurse")["patients"][0]["id"]
    r = api.req("POST", f"/patients/{pid}/vitals", "jed06-nurse", {"hr": 135, "sbp": 88, "dbp": 55, "rr": 26, "spo2": 90, "temp": 39.5,
                                                                   "on_oxygen": True, "consciousness": "confusion"})
    assert r["news2"] == 19 and r["risk"] == "high"
    row = next(x for x in api.req("GET", "/ward/board?scope=mine", "jed06-nurse")["patients"] if x["id"] == pid)
    assert row["severity"] == "critical" and row["alerts"][0]["text"].startswith("NEWS2 19")
    api.req("POST", f"/patients/{pid}/vitals", "jed06-nurse", {"sbp": 80, "dbp": 90}, 422)
    api.req("POST", f"/patients/{pid}/vitals", "jed06-nurse", {}, 422)
    api.req("POST", f"/patients/{pid}/vitals", "jed06-nurse", {"hr": 78, "sbp": 124, "dbp": 76, "rr": 16, "spo2": 97, "temp": 36.9})


def test_medication_administration(api):
    board = api.req("GET", "/ward/board?scope=mine", "jed06-nurse")["patients"]
    pid = next((p["id"] for p in board if p["meds"]["due"] + p["meds"]["overdue"] > 0), None)
    if pid is None:  # some hours of the day have no scheduled dose window; add an hourly order so one is due now
        from epiload.tables import MedOrder
        from epiload.db import utcnow
        from datetime import timedelta
        pid = board[0]["id"]
        with transaction() as s:
            s.add(MedOrder(patient_id=pid, drug="Test infusion check", dose="1 unit", route="IV", frequency_hours=1, indication="test",
                           start_at=utcnow() - timedelta(hours=3), status="active", ordered_by="test", source="ordered"))
    chart = api.req("GET", f"/patients/{pid}/chart", "jed06-nurse")
    o, d = next((o, d) for o in chart["mar"] for d in o["doses"] if d["status"] in ("due", "overdue"))
    api.req("POST", f"/med-orders/{o['id']}/doses", "jed06-clinician", {"scheduled_at": d["scheduled_at"], "action": "given"}, 403)
    api.req("POST", f"/med-orders/{o['id']}/doses", "jed06-nurse", {"scheduled_at": d["scheduled_at"], "action": "held"}, 422)
    api.req("POST", f"/med-orders/{o['id']}/doses", "jed06-nurse", {"scheduled_at": d["scheduled_at"], "action": "given"})
    api.req("POST", f"/med-orders/{o['id']}/doses", "jed06-nurse", {"scheduled_at": d["scheduled_at"], "action": "given"}, 409)
    after = api.req("GET", f"/patients/{pid}/chart", "jed06-nurse")
    assert next(x for x in next(m for m in after["mar"] if m["id"] == o["id"])["doses"] if x["scheduled_at"] == d["scheduled_at"])["status"] == "given"


def test_orders_labs_io_and_allergy_check(api):
    pid = api.req("GET", "/ward/board?scope=mine", "jed06-nurse")["patients"][1]["id"]
    api.req("POST", f"/patients/{pid}/orders", "jed06-nurse", {"category": "lab", "description": "Lactate"}, 403)
    api.req("POST", f"/patients/{pid}/orders", "jed06-clinician", {"category": "lab", "description": "Serum lactate", "due_in_minutes": 30})
    ch = api.req("GET", f"/patients/{pid}/chart", "jed06-nurse")
    o = next(x for x in ch["orders"] if x["description"] == "Serum lactate")
    assert o["status"] == "new"
    api.req("POST", f"/orders/{o['id']}/acknowledge", "jed06-nurse")
    api.req("POST", f"/orders/{o['id']}/acknowledge", "jed06-nurse", status=409)
    api.req("POST", f"/orders/{o['id']}/complete", "jed06-nurse", status=403)
    lab = next(l for l in ch["labs"] if not l["acknowledged_by"]) if any(not l["acknowledged_by"] for l in ch["labs"]) else None
    if lab:
        api.req("POST", f"/labs/{lab['id']}/acknowledge", "jed06-nurse")
        api.req("POST", f"/labs/{lab['id']}/acknowledge", "jed06-nurse", status=409)
    before = ch["io"]["in_24h"]
    api.req("POST", f"/patients/{pid}/io", "jed06-nurse", {"direction": "in", "kind": "Oral", "amount_ml": 250})
    assert api.req("GET", f"/patients/{pid}/chart", "jed06-nurse")["io"]["in_24h"] == before + 250
    with transaction() as s:
        p = s.get(Patient, pid); p.allergies = "Penicillin"
    api.req("POST", f"/patients/{pid}/med-orders", "jed06-clinician", {"drug": "Penicillin V", "dose": "500 mg", "route": "PO", "frequency_hours": 6}, 409)
    api.req("POST", f"/patients/{pid}/med-orders", "jed06-clinician", {"drug": "Ondansetron", "dose": "4 mg", "route": "IV", "frequency_hours": None})


def test_admission_assigns_nurse_and_overload_is_immediate(api):
    """Admitting patients until the ward is full raises the actual-capacity alert in the same request (no scheduler tick)."""
    hid = "JED05"
    with transaction() as s:
        s.execute(Alert.__table__.delete().where(Alert.hospital_id == hid))
    me = api.req("GET", "/ward/board?scope=mine", "jed05-nurse")["me"]["staff_id"]
    first = None
    while api.summary(hid)["departments"]["icu"]["available"] > 0:
        pid, aid, _ = api.patient("jed05-nurse")
        api.confirm(pid, aid, who="jed05-clinician")
        api.req("POST", f"/patients/{pid}/admit", "jed05-clinician", {**NEEDS, "department": "icu", "specialty": "critical_care"})
        first = first or pid
    with transaction() as s:
        assert s.get(Patient, first).assigned_staff_id is not None
        a = s.execute(select(Alert).where(Alert.hospital_id == hid, Alert.kind == "icu", Alert.closed_at.is_(None))).scalar_one()
        assert a.level == "critical_actual"
    # discharge stops medications and releases assignment
    api.req("POST", f"/patients/{first}/med-orders", "jed05-clinician", {"drug": "Paracetamol", "dose": "1 g", "route": "IV", "frequency_hours": 6})
    api.req("POST", f"/patients/{first}/discharge", "jed05-clinician")
    with transaction() as s:
        assert s.get(Patient, first).assigned_staff_id is None
        assert not s.execute(select(MedOrder).where(MedOrder.patient_id == first, MedOrder.status == "active")).first()
    # registration validation: duplicate active national ID
    reg = api.reg(50, national_id="1000000008")  # optional ID; when given it still blocks a duplicate active encounter
    api.req("POST", "/patients", "jed05-nurse", reg)
    api.req("POST", "/patients", "jed05-nurse", reg, 409)
