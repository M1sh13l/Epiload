"""v0.6: nursing hierarchy and promotions, charge-nurse assignments, attending physicians, care plans, outpatient clinics,
physician worklist, transfer handover packet."""
from sqlalchemy import select
from epiload.db import transaction
from epiload.tables import Patient, Staff, Account
from conftest import NEEDS


def _sid(username):
    with transaction() as s:
        return s.get(Account, username).staff_id


def test_leadership_accounts_and_positions(api):
    for u, pos in (("jed06-nurse", "staff_nurse"), ("jed06-charge-nurse", "charge_nurse"), ("jed06-head-nurse", "head_nurse"),
                   ("jed06-cno", "director_of_nursing"), ("jed06-clinician", "consultant")):
        me = api.req("GET", "/auth/me", u)
        assert me["position"] == pos, (u, me)
    assert not api.req("GET", "/auth/me", "jed06-clinician")["display_name"].startswith("Clinician")  # real physician name


def test_assignments_by_charge_nurse(api):
    b = api.req("GET", "/assignments", "jed06-charge-nurse")
    assert b["can_edit"] and b["nurses"] and b["patients"]
    assert not api.req("GET", "/assignments", "jed06-nurse")["can_edit"]
    api.req("POST", "/assignments/suggest", "jed06-nurse", status=403)
    plan = api.req("POST", "/assignments/suggest", "jed06-charge-nurse")["plan"]
    assert set(plan) == {p["id"] for p in b["patients"]}
    # Prior roster tests may change today's shift; assign only to an actually on-duty nurse.
    demo = _sid("jed06-nurse")
    on={n["id"] for n in b["nurses"]}
    me=demo if demo in on else b["nurses"][0]["id"]
    pid=next(p["id"] for p in b["patients"] if p["assigned_staff_id"]!=me)
    r=api.req("POST","/assignments","jed06-charge-nurse",{"plan":{pid:me}})
    assert r["changed"]==1
    assert next(p for p in api.req("GET","/assignments","jed06-charge-nurse")["patients"] if p["id"]==pid)["assigned_staff_id"]==me
    if me==demo:
        assert any(p["id"]==pid for p in api.req("GET","/ward/board?scope=mine","jed06-nurse")["patients"])
    off = _sid("jed06-head-nurse")  # not on the shift roster
    api.req("POST", "/assignments", "jed06-charge-nurse", {"plan": {pid: off}}, status=422)


def test_promotions_follow_hierarchy(api):
    with transaction() as s:
        x = s.execute(select(Staff).where(Staff.code == "JED06-G-RN003")).scalar_one()
        sid, pos = x.id, x.position
    api.req("POST", f"/staff/{sid}/position", "jed06-nurse", {"position": "charge_nurse"}, status=403)
    api.req("POST", f"/staff/{sid}/position", "jed06-head-nurse", {"position": "head_nurse"}, status=403)  # not above own level
    r = api.req("POST", f"/staff/{sid}/position", "jed06-head-nurse", {"position": "charge_nurse"})
    assert r["position"] == "charge_nurse" and r["job_title"] == "Charge Nurse"
    api.req("POST", f"/staff/{sid}/position", "jed02-head-nurse", {"position": "staff_nurse"}, status=403)  # other hospital
    api.req("POST", f"/staff/{sid}/position", "jed06-cno", {"position": "staff_nurse"})
    api.req("POST", f"/staff/{sid}/position", "jed06-manager", {"position": "charge_nurse"}, status=403)  # manager does not run nursing
    doc = _sid("jed06-icu-clinician")
    api.req("POST", f"/staff/{doc}/position", "jed06-manager", {"position": "specialist"})
    api.req("POST", f"/staff/{doc}/position", "jed06-manager", {"position": "consultant"})


def test_physician_my_patients_and_care_plan(api):
    mine = api.req("GET", "/ward/board?scope=mine", "jed06-clinician")
    # own attending patients, plus (v0.7 cross-cover) patients of off-duty colleagues, which are marked "covering"
    assert mine["patients"] and all(p["attending_staff_id"] == _sid("jed06-clinician") or p["covering"] for p in mine["patients"])
    assert any(p["attending_staff_id"] == _sid("jed06-clinician") for p in mine["patients"])
    pid = next(p["id"] for p in mine["patients"] if p["attending_staff_id"] == _sid("jed06-clinician"))
    # Set an explicit synthetic care assignment for this clinical-task test.
    # Actual roster assignment authorization has its own tests.
    with transaction() as s:
        sid=s.get(Account,"jed06-nurse").staff_id
        s.get(Patient,pid).assigned_staff_id=sid
    plan = api.req("POST", f"/patients/{pid}/care-plans", "jed06-clinician", {"problem": "Community-acquired pneumonia", "goal": "SpO2 ≥ 94% on room air",
        "instructions": [{"text": "Encourage deep breathing and incentive spirometry", "every_hours": 4}, {"text": "Strict fluid balance chart"}]})
    api.req("POST", f"/patients/{pid}/care-plans", "jed06-nurse", {"problem": "x x x", "instructions": [{"text": "abc"}]}, status=403)
    task = plan["instructions"][0]["task"]
    assert task and task["status"] == "new"
    api.req("POST", f"/orders/{task['id']}/complete", "jed06-nurse")
    again = api.req("GET", f"/patients/{pid}/care-plans", "jed06-nurse")[0]["instructions"][0]
    assert again["done_count"] == 1 and again["task"]["status"] == "acknowledged"  # next 4-hourly occurrence scheduled
    api.req("POST", f"/care-plans/{plan['id']}/resolve", "jed06-clinician")
    wl = api.req("GET", "/physician/worklist", "jed06-clinician")
    assert wl["my_inpatients"] >= 1 and "to_confirm" in wl


def test_outpatient_clinic_flow(api):
    o = api.req("GET", "/outpatients", "jed06-nurse")
    assert len(o["appointments"]) == 18
    # Create an independent future booking; evening demos have no booked visits left today.
    from datetime import timedelta
    from epiload.db import today
    day=(today()+timedelta(days=1)).isoformat()
    pid=api.req("POST","/patients","jed06-nurse",{**api.reg(),"encounter":"clinic"})["id"]
    c=api.req("GET",f"/clinics?day={day}","jed06-nurse")
    a=api.req("POST","/appointments","jed06-nurse",{"patient_id":pid,"clinic":c["clinics"][0],"physician_staff_id":c["physicians"][0]["id"],"day":day,"time":"08:00","reason":"Synthetic test"})
    api.req("POST", f"/appointments/{a['id']}", "jed06-nurse", {"action": "start"}, status=409)
    api.req("POST", f"/appointments/{a['id']}", "jed06-nurse", {"action": "arrive"})
    api.req("POST", f"/patients/{a['patient_id']}/vitals", "jed06-nurse", {"hr": 76, "sbp": 122, "dbp": 78, "rr": 15, "spo2": 98, "temp": 36.8})
    api.req("POST", f"/appointments/{a['id']}", "jed06-nurse", {"action": "start"}, status=403)
    api.req("POST", f"/appointments/{a['id']}", "jed06-clinician", {"action": "start"})
    r = api.req("POST", f"/appointments/{a['id']}", "jed06-clinician", {"action": "refer_ed", "outcome": "Chest pain at rest"})
    assert r["status"] == "completed" and r["patient_status"] == "waiting"
    assert api.req("GET",f"/patients/{pid}","jed06-nurse")["ed_encounter"]["state"]=="waiting"
    api.req("GET", "/outpatients", "jed02-nurse")  # own hospital only
    assert all(x["patient_id"] != a["patient_id"] for x in api.req("GET", "/outpatients", "jed02-nurse")["appointments"])


def test_transfer_handover_and_pressure_band(api):
    pid, aid, _ = api.patient("jed07-nurse")
    api.confirm(pid, aid, who="jed07-clinician")
    api.clear(pid, aid, who="jed07-clinician")
    cands = api.req("GET", f"/patients/{pid}/candidates", "jed07-coordinator")
    assert all(c["pressure"] in ("low", "moderate", "high", "very_high", "unknown") for c in cands)
    dest = next(c for c in cands if c["eligible"])
    api.req("POST", f"/patients/{pid}/transfer", "jed07-coordinator", {"destination": dest["id"]})
    recv = f"{dest['id'].lower()}-coordinator"
    t = next(x for x in api.req("GET", "/transfers?direction=incoming", recv) if x["patient_id"] == pid)
    h = t["handover"]
    assert h["name"] and h["confirmed_level"] and "allergies" not in h and "blood_type" not in h
    assert set(h) == {"name", "mrn", "confirmed_level"}
    assert all(x["handover"] is None for x in api.req("GET", "/transfers", "regional"))  # no patient data at network level
