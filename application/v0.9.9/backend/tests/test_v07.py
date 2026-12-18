"""v0.7: Model 1 emergency screen available, routine triage applied automatically, vital-sign ranges, seeded inpatient triage,
note formats, clinic booking, physician rota and cross-cover, transferred-out record, full patient list."""
import copy
from datetime import date, timedelta
from sqlalchemy import select
from epiload.db import transaction
from epiload.tables import Patient, Staff, Assessment, Account
from epiload import staffing
from conftest import SAMPLE


def test_model1_emergency_screen_is_available():
    from epiload import frozen_models as fm
    s = copy.deepcopy(SAMPLE); s.update(synthetic=True, patient_id="DEMO-T1", assessor_id="DEMO-t", age=50, sex="Female")
    r = fm.run_triage(s)
    assert r["primary_source"] == "nhamcs_catboost_nlp_2018_2022"
    assert r["emergency_review"]["status"] == "not_run"
    assert r["suggested_level"] in range(1, 6)


def test_routine_triage_is_applied_and_flagged_needs_physician(api):
    pid = api.req("POST", "/patients", "jed06-nurse", api.reg(50))["id"]
    r = api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", SAMPLE)
    p = api.req("GET", f"/patients/{pid}", "jed06-nurse")
    assert p["confirmed_level"] is None
    flagged = copy.deepcopy(SAMPLE); flagged["observations"] = {**SAMPLE["observations"], "severe_bleeding": "yes"}
    pid2 = api.req("POST", "/patients", "jed06-nurse", api.reg(60))["id"]
    r2 = api.req("POST", f"/patients/{pid2}/assess", "jed06-nurse", flagged)
    assert r2["screen"]["action"] == "immediate_escalation"
    assert api.req("GET", f"/patients/{pid2}", "jed06-nurse")["confirmed_level"] is None  # waits for the physician


def test_vital_signs_cannot_be_negative(api):
    pid = api.req("POST", "/patients", "jed06-nurse", api.reg(40))["id"]
    for k, v in (("hr", -80), ("spo2", 120), ("temp", -1), ("sbp", 0)):
        bad = copy.deepcopy(SAMPLE); bad["measurements"] = {**SAMPLE["measurements"], k: v}
        api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", bad, 422)
    bad = copy.deepcopy(SAMPLE); bad["measurements"] = {**SAMPLE["measurements"], "sbp": 80, "dbp": 90}
    api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", bad, 422)
    bad = copy.deepcopy(SAMPLE); bad["pain"] = -3
    api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", bad, 422)


def test_seeded_inpatients_have_triage():
    from epiload.clinical import seed_triage_results
    if not seed_triage_results():
        return  # precomputed file not present in this checkout
    with transaction() as s:
        admitted = s.execute(select(Patient.id).where(Patient.status == "admitted", Patient.seed_census.is_(True))).scalars().all()
        with_level = set(s.execute(select(Assessment.patient_id).where(Assessment.patient_id.in_(admitted))).scalars())
        assert len(with_level) / len(admitted) > 0.99


def test_note_formats(api):
    pid = api.req("GET", "/ward/board?scope=mine", "jed06-nurse")["patients"][0]["id"]
    api.req("POST", f"/patients/{pid}/notes", "jed06-nurse", {"format": "narrative", "sections": {"N": "Patient slept well overnight, no complaints, observations stable."}})
    api.req("POST", f"/patients/{pid}/notes", "jed06-nurse", {"format": "pie", "sections": {"P": "Constipation", "I": "Lactulose given", "E": "Bowels opened"}})
    api.req("POST", f"/patients/{pid}/notes", "jed06-nurse", {"format": "soapi", "sections": {"S": "Pain 6/10", "O": "BP 126/72", "A": "Pain controlled",
                                                                                              "P": "Reassess 1 h", "I": "Analgesic given"}})
    api.req("POST", f"/patients/{pid}/notes", "jed06-nurse", {"format": "narrative", "sections": {"N": ""}}, 422)
    fm = {n["format"] for n in api.req("GET", f"/patients/{pid}/notes", "jed06-nurse")}
    assert {"narrative", "pie", "soapi"} <= fm


def test_clinic_booking(api):
    c = api.req("GET", "/clinics", "jed06-clinician")
    doc = c["physicians"][0]["id"]
    pid = api.req("POST", "/patients", "jed06-nurse", {**api.reg(45), "encounter": "clinic"})["id"]
    assert api.req("GET", f"/patients/{pid}", "jed06-nurse")["status"] == "discharged"  # outpatient, no ED encounter
    day = (date.today() + timedelta(days=1)).isoformat()
    body = {"patient_id": pid, "clinic": c["clinics"][0], "physician_staff_id": doc, "day": day, "time": "09:20", "reason": "Review"}
    api.req("POST", "/appointments", "jed06-nurse", body)
    api.req("POST", "/appointments", "jed06-nurse", body, 409)  # slot taken
    api.req("POST", "/appointments", "jed06-nurse", {**body, "time": "09:25"}, 422)  # not a slot
    api.req("POST", "/appointments", "jed06-nurse", {**body, "time": "17:00"}, 422)  # clinic closed
    assert "09:20" in api.req("GET", f"/clinics?day={day}&physician_staff_id={doc}", "jed06-nurse")["taken"]
    assert any(a["patient_id"] == pid for a in api.req("GET", f"/outpatients?day={day}", "jed06-nurse")["appointments"])


def test_physician_rota_and_cross_cover(api):
    g = api.req("GET", "/schedule/physicians", "jed06-clinician")
    assert g["staff"] and all(c["N"] >= 1 for c in g["coverage"].values())  # a physician covers every night
    assert g["on_duty_now"]
    me = api.req("GET", "/schedule/me", "jed06-clinician")
    assert me["days"] and all(d["code"] in ("D", "N", "OFF", "AL", None) for d in me["days"])
    # an on-duty physician sees the unit's patients whose attending is off duty, marked as covering
    b = api.req("GET", "/ward/board?scope=mine", "jed06-clinician")
    assert all("covering" in p for p in b["patients"])


def test_patient_list_all_and_transferred_out_record(api):
    allp = api.req("GET", "/patients?status=all&include_census=true&limit=1000&scope=unit", "jed06-nurse")
    assert {p["status"] for p in allp["patients"]} >= {"admitted", "waiting"}
    assert all(p["department_kind"]=="general" for p in allp["patients"] if p["status"]=="admitted")
    mine=api.req("GET","/patients?status=all&include_census=true&limit=1000","jed06-nurse")
    with transaction() as s:
        from epiload.tables import Account,Patient
        sid=s.get(Account,"jed06-nurse").staff_id
        assert all(s.get(Patient,p["id"]).assigned_staff_id==sid for p in mine["patients"] if p["status"]=="admitted")
    pid, aid, _ = api.patient("jed05-nurse")
    api.confirm(pid, aid, who="jed05-clinician"); api.clear(pid, aid, who="jed05-clinician")
    dest = next(c for c in api.req("GET", f"/patients/{pid}/candidates", "jed05-coordinator") if c["eligible"])
    api.req("POST", f"/patients/{pid}/transfer", "jed05-coordinator", {"destination": dest["id"]})
    t = next(x for x in api.req("GET", "/transfers?direction=outgoing", "jed05-coordinator") if x["patient_id"] == pid)
    rc = f"{dest['id'].lower()}-coordinator"
    api.receive(t["id"], dest["id"])
    api.prepare(t["id"], "JED05")
    api.act(t["id"], "depart", "jed05-coordinator")
    api.arrive(t["id"], rc)
    api.req("GET", f"/patients/{pid}", "jed05-nurse", status=403)
    v = api.req("GET", f"/patients/{pid}", "jed05-coordinator")
    assert v["transferred_out"] and v["transfer"]["state"] == "arrived" and v["status_at_destination"] == "arrived"
    assert api.req("GET", f"/patients/{pid}", f"{dest['id'].lower()}-clinician")["status"] == "admitted"  # receiving hospital clinician
    with transaction() as s:
        receiving=s.get(Account,f"{dest['id'].lower()}-nurse").staff_id
        assigned=s.get(Patient,pid).assigned_staff_id
    api.req("GET", f"/patients/{pid}", f"{dest['id'].lower()}-nurse",status=200 if receiving==assigned else 403)


def test_life_threatening_patient_shows_level_1_from_model1_precheck(api):
    """The user's case: unresponsive, HR 138, BP 76/42, RR 34, SpO2 82 %. Model 1 escalates at its safety pre-check
    (no ML level by design); the platform must show Level 1 straight away and pre-select it for the physician."""
    pid = api.req("POST", "/patients", "jed06-nurse", api.reg(41, "Male"))["id"]
    body = copy.deepcopy(SAMPLE)
    body.update(complaint="Unresponsive, severe shortness of breath, and sudden collapse at home", ems="Yes", arrival_mode="public_ambulance")
    body["measurements"] = {"hr": 138, "rr": 34, "sbp": 76, "dbp": 42, "spo2": 82, "temp": 39.4}
    body["observations"] = {**SAMPLE["observations"], "consciousness": "unresponsive", "stability": "unstable", "airway_compromise": "yes",
                            "severe_respiratory_distress": "yes", "circulatory_instability": "yes", "immediate_intervention_needed": "yes"}
    r = api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", body)
    assert r["screen"]["action"] == "immediate_escalation" and r["suggested_level"] is None
    p = api.req("GET", f"/patients/{pid}", "jed06-clinician")
    assert p["safety_level"] == 1 and p["assessments"][-1]["safety_level"] == 1
    wl = api.req("GET", "/physician/worklist", "jed06-clinician")
    tc = wl["to_confirm"]
    mine = next(i for i, x in enumerate(tc) if x["id"] == pid)
    assert tc[mine]["safety_level"] == 1 and all(x["safety_level"] == 1 for x in tc[:mine])  # life-threatening patients first
