"""EpiLoad Platform v0.2 integration tests. Each test states the rule it checks."""
import copy, concurrent.futures
from datetime import timedelta
from unittest.mock import patch
from sqlalchemy import select, update, delete
from epiload import scheduler
from epiload.db import transaction, utcnow, today
from epiload.tables import Department, Transfer, Staff, Snapshot, Alert, Patient, Bed, Account
from conftest import SAMPLE, NEEDS, delta

def discharge_and_clean(api, pid, who, hid):
    with transaction() as s:
        bed_id = s.scalar(select(Bed.id).where(Bed.patient_id == pid, Bed.status == "occupied"))
    assert bed_id is not None
    api.req("POST", f"/patients/{pid}/discharge", who)
    with transaction() as s:
        bed = s.get(Bed, bed_id)
        assert (bed.status, bed.unavailable_reason, bed.patient_id) == ("out_of_service", "cleaning", None)
    api.req("POST", f"/beds/{bed_id}/ready", hid.lower()+"-bed-manager")


ICU = {"department": "icu", "specialty": "critical_care", "vent": True, "isolation": True, "advanced": False}


# ---------------------------------------------------------------- platform & seed
def test_seed_network(api):
    net = api.req("GET", "/network", "regional")
    ids = [h["id"] for h in net["hospitals"]]
    assert ids == ["JED02", "JED03", "JED04", "JED05", "JED06", "JED07", "JED08"]  # fictional Hospital A retired
    k = next(h for h in net["hospitals"] if h["id"] == "JED06")
    assert k["departments"]["icu"]["occupied"] == k["departments"]["icu"]["staffed"] == 40  # seed scenario: ICU full
    j4 = next(h for h in net["hospitals"] if h["id"] == "JED04")["departments"]
    assert (j4["general"]["physical"], j4["general"]["staffed"], j4["general"]["occupied"]) == (480, 480, 314)  # research E002 unchanged
    assert api.req("GET", "/health")["triage_artifacts"] == "artifacts_verified"
    assert api.req("GET", "/model-info", "admin")["artifacts"]["ok"]
    for who in ("jed06-nurse", "jed06-clinician", "jed06-manager", "regional"):
        api.req("GET", "/model-info", who, status=403)


def test_hospital_data_isolation(api):
    """Hospital staff see only their own hospital; other hospitals' capacity/forecasts are never disclosed."""
    for who in ("jed06-nurse", "jed06-clinician", "jed06-manager", "jed06-coordinator"):
        assert [h["id"] for h in api.req("GET", "/network", who)["hospitals"]] == ["JED06"]
    api.req("GET", "/forecasts/JED02", "jed06-manager", status=403)
    api.req("GET", "/hospitals/JED02/staff", "jed06-manager", status=403)
    api.req("GET", "/hospitals/JED02/equipment", "jed06-coordinator", status=403)
    assert {a["hospital_id"] for a in api.req("GET", "/alerts", "jed06-manager")} <= {"JED06"}
    pid, aid, _ = api.patient(); api.confirm(pid, aid); api.clear(pid, aid)
    for c in api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator"):
        # v0.6: the Model 3 explanation (score, forecast pressure band) is shown; raw occupancy, staffing and the exact peak are not
        assert set(c) <= {"id", "name", "short_name", "eligible", "reasons", "minutes", "rank", "score", "penalty", "forecast_status", "threshold", "pressure", "explanation"}
        assert not {"available", "occupied", "staffed", "peak"} & set(c)
    assert len(api.req("GET", "/network", "regional")["hospitals"]) >= 7


def _internal_candidates(pid):
    from epiload import workflow
    from epiload.tables import Patient
    with transaction() as s:
        return workflow.candidates(s, s.get(Patient, pid))


def test_forecasts_and_actual_alerts(api):
    f = api.req("GET", "/forecasts/JED06", "jed06-manager")
    assert f["icu"]["forecast"]["status"] == "Critical actual" and len(f["icu"]["forecast"]["daily"]) == 7
    assert all("ensemble" in f[k]["forecast"]["daily_model"] for k in ("general", "icu"))
    assert f["general"]["forecast"]["admissions_forecast"] is None
    assert len(f["icu"]["history"]) == 21 and f["icu"]["history"][-1]["source"] == "live"
    al = {(a["hospital_id"], a["kind"]): a for a in api.req("GET", "/alerts", "regional")}
    assert al[("JED06", "icu")]["level"] == "critical_actual" and al[("JED06", "icu")]["basis"] == "actual"


def test_alert_deduplication(api):
    before = len(api.req("GET", "/alerts", "regional"))
    scheduler.tick(); scheduler.tick()
    with transaction() as s:
        s.execute(update(Department).values(forecast_dirty=True))
    scheduler.tick()
    assert len(api.req("GET", "/alerts", "regional")) == before  # one open alert per hospital/department


# ---------------------------------------------------------------- auth & access
def test_auth_and_access(api):
    api.req("POST", "/auth/login", data={"username": "jed06-nurse", "password": "wrong"}, status=401)
    api.req("GET", "/network", status=401)
    assert api.c.get("/api/network", headers={"Authorization": "Bearer forged"}).status_code == 401
    api.req("GET", "/patients", "regional", status=403)
    api.req("GET", "/patients", "admin", status=403)
    api.req("GET", "/hospitals/JED02/layout", "jed06-nurse", status=403)
    api.req("POST", "/hospitals/JED06/shift", "jed06-nurse", {"kind": "general", "nurses_on_shift": 1}, 403)
    api.req("POST", "/hospitals/JED02/shift", "jed06-manager", {"kind": "general", "nurses_on_shift": 1}, 403)
    pid, aid, _ = api.patient()
    api.req("GET", f"/patients/{pid}", "jed02-nurse", status=403)
    api.req("POST", f"/patients/{pid}/confirm", "jed06-nurse", {"assessment_id": aid, "level": 3, "rationale": "x", "flags_acknowledged": True}, 403)
    d = api.req("GET", f"/patients/{pid}", "jed06-manager")
    assert "result" not in d["assessments"][0]  # managers see no raw clinical intake
    assert "result" in api.req("GET", f"/patients/{pid}", "jed06-nurse")["assessments"][0]


def test_lockout_and_password_change(api):
    with transaction() as s:
        emp=s.scalars(select(Staff).where(Staff.hospital_id=="JED03",Staff.role=="nurse",Staff.employee_no.is_not(None),~Staff.id.in_(select(Account.staff_id).where(Account.staff_id.is_not(None))))).first().employee_no
    api.req("POST", "/admin/users", "admin", {"username": "nurse.new", "display_name": "New Nurse", "role": "nurse",
                                              "hospital_id": "JED03", "temporary_password": "Temp-Pass-123", "employee_no": emp})
    api.req("POST", "/admin/users", "admin", {"username": "bad.one", "display_name": "x y", "role": "regional",
                                              "hospital_id": "JED03", "temporary_password": "Temp-Pass-123"}, 422)
    api.login("nurse.new", "Temp-Pass-123")
    api.req("GET", "/network", "nurse.new", status=403)  # must change password first
    api.req("POST", "/auth/change-password", "nurse.new", {"current_password": "Temp-Pass-123", "new_password": "short"}, 422)
    api.req("POST", "/auth/change-password", "nurse.new", {"current_password": "Temp-Pass-123", "new_password": "Fresh-Pass-456"})
    api.req("GET", "/network", "nurse.new")
    for _ in range(5):
        api.req("POST", "/auth/login", data={"username": "nurse.new", "password": "nope"}, status=401)
    api.req("POST", "/auth/login", data={"username": "nurse.new", "password": "Fresh-Pass-456"}, status=423)
    api.req("PATCH", "/admin/users/nurse.new", "admin", {"unlock": True})
    api.login("nurse.new", "Fresh-Pass-456")
    api.req("PATCH", "/admin/users/nurse.new", "admin", {"active": False})
    api.req("GET", "/network", "nurse.new", status=401)  # deactivation ends sessions


# ---------------------------------------------------------------- clinical workflow
def test_full_lifecycle_admitted_patient(api):
    O0 = api.inv("JED06")
    ed0=api.req("GET","/forecasts/JED06/ed","jed06-manager")["live"]
    pid, aid, a = api.patient()
    ed1=api.req("GET","/forecasts/JED06/ed","jed06-manager")["live"]
    assert ed1["tracked_waiting"] == ed0["tracked_waiting"]+1
    api.req("POST",f"/patients/{pid}/ed-action","jed02-nurse",{"action":"assign"},403)
    if ed1["available"] > 0:
        api.req("POST",f"/patients/{pid}/ed-action","jed06-nurse",{"action":"assign"})
        api.req("POST",f"/patients/{pid}/ed-action","jed06-nurse",{"action":"assign"},409)
        assert api.req("GET","/forecasts/JED06/ed","jed06-manager")["live"]["occupied"] == ed0["occupied"]+1
    else:
        api.req("POST",f"/patients/{pid}/ed-action","jed06-nurse",{"action":"assign"},409)
    assert a["suggested_level"] in (1, 2, 3, 4, 5)
    api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator", status=409)  # no clearance yet
    api.confirm(pid, aid)
    api.req("POST", f"/patients/{pid}/admit", "jed06-clinician", NEEDS)
    assert delta(O0, api.inv("JED06")) == {"g_occ": 1, "g_av": -1}
    assert api.req("GET",f"/patients/{pid}","jed06-nurse")["ed_encounter"] is None
    ed2=api.req("GET","/forecasts/JED06/ed","jed06-manager")["live"]
    assert ed2 == ed0
    scheduler.tick()
    f=api.req("GET","/forecasts/JED06","jed06-manager")
    assert len(f["general"]["forecast"]["daily"])==7
    api.clear(pid, aid)
    cands = _internal_candidates(pid)
    elig = [c for c in cands if c["eligible"]]
    assert elig and all(c["id"] != "JED06" for c in cands)
    assert [c["id"] for c in api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator")] == [c["id"] for c in cands]
    assert [c["score"] for c in elig] == sorted(c["score"] for c in elig)
    for c in elig:
        assert abs(c["score"] - (c["minutes"] + max(0, c["peak"] - c["threshold"]))) < 0.02
    dest = elig[0]["id"]; dco, dcl = dest.lower() + "-coordinator", dest.lower() + "-clinician"
    D0, O1 = api.inv(dest), api.inv("JED06")
    tid = api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": dest})["id"]
    assert delta(D0, api.inv(dest)) == {} and delta(O1, api.inv("JED06")) == {}  # request reserves nothing
    api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": dest}, 409)
    api.act(tid, "accept", "jed06-coordinator", 403)
    api.act(tid, "accept", dco, 409)  # v0.8: clinical acceptance by the receiving physician comes first
    api.act(tid, "clinical_accept", dco, 403)
    api.act(tid, "clinical_accept", dcl)
    t = api.act(tid, "accept", dco)
    assert t["reserved_until"] and t["bed"] and t["state"] == "accepted"
    assert delta(D0, api.inv(dest)) == {"g_res": 1, "g_av": -1}
    assert delta(O1, api.inv("JED06")) == {}  # the ambulance is reserved by the dispatcher, not at acceptance
    r = api.act(tid, "depart", "jed06-coordinator", 409)  # requirements unmet
    assert "Ambulance and crew are not assigned" in r["detail"] and "recheck" in r["detail"]
    api.act(tid, "clinical_recheck", "jed06-coordinator", 403, recheck=True)
    api.prepare(tid, "JED06")
    assert delta(O1, api.inv("JED06")) == {"amb": -1}
    api.act(tid, "depart", "jed06-transport")
    bb = api.req("GET", "/bed-board", "jed06-bed-manager")
    assert bb["cleaning"]  # the vacated bed waits for cleaning before reuse
    for b in bb["cleaning"]:
        api.req("POST", f"/beds/{b['id']}/ready", "jed06-bed-manager")
    assert delta(O1, api.inv("JED06")) == {"g_occ": -1, "g_av": 1, "amb": -1}
    api.act(tid, "depart", "jed06-coordinator", 409)
    api.act(tid, "arrive", dco, 422)  # identity and handover must be confirmed
    api.arrive(tid, dco)
    assert delta(D0, api.inv(dest)) == {"g_occ": 1, "g_av": -1}
    api.arrive(tid, dco, 409)
    api.act(tid, "return", dco, 403)
    api.act(tid, "return", "jed06-dispatcher")
    assert "amb" not in delta(O1, api.inv("JED06"))
    api.act(tid, "return", "jed06-dispatcher", 409)
    assert api.req("GET", f"/patients/{pid}", "jed06-clinician")["transferred_out"]  # v0.7: origin keeps a read-only transfer record
    api.req("GET", f"/patients/{pid}/chart", "jed06-clinician", status=403)  # but not the chart
    detail = api.req("GET", f"/patients/{pid}", dcl)
    assert [x["start_reason"] for x in detail["allocations"]] == ["transfer_in"]
    # Receiving hospital must not see the origin bed allocation; both events remain persisted.
    from epiload.tables import Allocation
    with transaction() as s:
        history=s.scalars(select(Allocation).where(Allocation.patient_id==pid).order_by(Allocation.id)).all()
        assert [x.start_reason for x in history] == ["admission", "transfer_in"]
        assert history[0].end_reason == "transfer_out"
    discharge_and_clean(api, pid, dcl, dest)
    assert delta(D0, api.inv(dest)) == {}
    api.req("POST", f"/patients/{pid}/discharge", dcl, status=409)


def test_icu_ventilator_isolation_transfer(api):
    pid, aid, _ = api.patient()
    api.confirm(pid, aid)
    api.clear(pid, aid, ICU)  # waiting patient needing ICU + ventilator + isolation
    cands = api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator")
    for c in cands:
        h = api.summary(c["id"])
        if h["ventilators"]["available"] < 1:
            assert not c["eligible"] and "No ventilator" in c["reasons"]
        if h["departments"]["icu"]["isolation_free"] < 1:
            assert not c["eligible"]
    elig = [c for c in cands if c["eligible"]]
    assert elig, cands
    dest = elig[0]["id"]; dco = dest.lower() + "-coordinator"
    D0 = api.inv(dest)
    tid = api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": dest})["id"]
    api.receive(tid, dest)
    assert delta(D0, api.inv(dest)) == {"i_res": 1, "i_av": -1, "iso_free": -1, "v_res": 1}
    api.prepare(tid, "JED06")
    api.act(tid, "depart", "jed06-coordinator")
    api.arrive(tid, dco)
    assert delta(D0, api.inv(dest)) == {"i_occ": 1, "i_av": -1, "iso_free": -1, "v_use": 1}
    api.act(tid, "return", "jed06-coordinator")
    discharge_and_clean(api, pid, dest.lower() + "-clinician", dest)
    assert delta(D0, api.inv(dest)) == {}  # exact bed, isolation bed and ventilator released


def test_decline_alternative_hold_and_reassessment(api):
    pid, aid, _ = api.patient(); api.confirm(pid, aid); api.clear(pid, aid)
    el = [c["id"] for c in api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator") if c["eligible"]]
    t1 = api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": el[0]})["id"]
    api.act(t1, "decline", el[0].lower() + "-coordinator", 422, reason="")
    api.act(t1, "decline", el[0].lower() + "-coordinator", reason="No specialist on call (synthetic)")
    alt = el[1]
    D0, O0 = api.inv(alt), api.inv("JED06")
    t2 = api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": alt})["id"]
    api.receive(t2, alt)
    re = copy.deepcopy(SAMPLE); re["observations"]["change"] = "worsening"
    api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", re, 409)  # accepted transfer blocks reassessment
    api.act(t2, "clinical_hold", "jed06-clinician", reason="Deterioration (synthetic)")
    assert delta(D0, api.inv(alt)) == {} and delta(O0, api.inv("JED06")) == {}
    api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator", status=409)  # hold revoked clearance
    api.clear(pid, aid)
    t3 = api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": alt})["id"]
    api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", re)
    states = {t["id"]: t["state"] for t in api.req("GET", "/transfers", "jed06-coordinator")}
    assert states[t3] == "cancelled"
    re["observations"]["change"] = "not_applicable"
    api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", re, 422)


def test_safety_gates_and_validation(api):
    pid = api.req("POST", "/patients", "jed06-nurse", api.reg(70, "Female"))["id"]
    crit = copy.deepcopy(SAMPLE); crit["observations"].update(stability="unstable", airway_compromise="yes")
    a = api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", crit)
    assert a["screen"]["action"] == "immediate_escalation"
    aid = a["screen"]["assessment"]["assessment_id"]; api.confirm(pid, aid, level=2)
    api.clear(pid, aid, status=409)
    for bad in ({**SAMPLE, "observations": None}, {**SAMPLE, "observations": "x"}, {**SAMPLE, "measurements": "x"}):
        api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", bad, 422)
    hr = copy.deepcopy(SAMPLE); hr["measurements"]["hr"] = 900
    api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", hr, 422)
    api.req("POST", "/patients", "jed06-nurse", api.reg(12, "Female"), 422)
    api.req("POST", "/patients", "jed06-nurse", {**api.reg(40, "Female"), "name": "x"}, 422)
    api.req("POST", "/patients", "jed06-nurse", {**api.reg(40, "Female"), "id_type": "national_id", "id_number": "1234567890"}, 422)  # bad check digit (v0.5)
    api.req("POST", "/patients", "jed06-nurse", {**api.reg(40, "Female"), "id_type": "iqama", "id_number": "1000000008"}, 422)  # Iqama starts with 2
    api.req("POST", "/patients", "jed06-nurse", {**api.reg(40, "Female"), "id_type": "unidentified"})  # emergency patient without ID
    p2, a2, _ = api.patient(); api.confirm(p2, a2)
    api.req("POST", f"/patients/{p2}/admit", "jed06-clinician", {**NEEDS, "vent": True}, 422)
    api.req("POST", f"/patients/{p2}/admit", "jed06-clinician", {**NEEDS, "department": "icu", "specialty": "critical_care"}, 409)  # ICU full


def test_seed_census_discharge_releases_ventilator(api):
    pts = api.req("GET", "/patients?include_census=true&status=admitted&limit=1000", "jed06-clinician")["patients"]
    p = next(x for x in pts if x["seed_census"] and x["needs_vent"])
    I0 = api.inv("JED06")
    discharge_and_clean(api, p["id"], "jed06-clinician", "JED06")
    assert delta(I0, api.inv("JED06")) == {"i_occ": -1, "i_av": 1, "v_use": -1} or delta(I0, api.inv("JED06")) == {"i_occ": -1, "i_av": 1, "v_use": -1, "iso_free": 1}


# ---------------------------------------------------------------- operations
def test_reservation_expiry(api):
    pid, aid, _ = api.patient(); api.confirm(pid, aid); api.clear(pid, aid)
    dest = next(c["id"] for c in api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator") if c["eligible"])
    D0, O0 = api.inv(dest), api.inv("JED06")
    tid = api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": dest})["id"]
    api.receive(tid, dest)
    with transaction() as s:
        s.execute(update(Transfer).where(Transfer.id == tid).values(reserved_until=utcnow() - timedelta(minutes=1)))
    assert scheduler.tick()["expired"] == 1
    assert delta(D0, api.inv(dest)) == {} and delta(O0, api.inv("JED06")) == {}
    assert {t["id"]: t["state"] for t in api.req("GET", "/transfers", "jed06-coordinator")}[tid] == "expired"
    api.act(tid, "depart", "jed06-coordinator", 409)


def test_concurrent_last_bed(api):
    """Two cleared patients, a destination with exactly one available staffed general bed: only one acceptance succeeds."""
    p1, a1, _ = api.patient(); p2, a2, _ = api.patient()
    for p, a in ((p1, a1), (p2, a2)):
        api.confirm(p, a); api.clear(p, a)
    dest = "JED05"
    layout = api.req("GET", f"/hospitals/{dest}/layout", "jed05-manager")
    gen = next(d for d in layout if d["kind"] == "general")
    free = [b["id"] for r in gen["rooms"] for b in r["beds"] if b["status"] == "available"]
    for bid in free[1:]:  # leave exactly one physical bed in service and free -> staffed = in-service beds
        api.req("PATCH", f"/beds/{bid}", "jed05-manager", {"status": "out_of_service"})
    assert api.summary(dest)["departments"]["general"]["available"] == 1
    t1 = api.req("POST", f"/patients/{p1}/transfer", "jed06-coordinator", {"destination": dest})["id"]
    t2 = api.req("POST", f"/patients/{p2}/transfer", "jed06-coordinator", {"destination": dest})["id"]
    for t in (t1, t2):
        api.act(t, "clinical_accept", "jed05-clinician")
    h = api.h("jed05-coordinator")
    run = lambda t: api.c.post(f"/api/transfers/{t}/action", headers=h, json={"action": "accept"}).status_code
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        out = sorted(pool.map(run, [t1, t2]))
    assert out == [200, 409]
    assert api.summary(dest)["departments"]["general"]["available"] == 0
    api.req("PATCH", f"/beds/{free[1]}", "jed05-manager", {"status": "available"})  # occupied/reserved beds cannot be changed; free ones can


def test_staffing_and_actual_critical_independent_of_model(api):
    st = api.summary("JED04")["departments"]["icu"]
    api.req("POST", "/hospitals/JED04/shift", "jed04-manager", {"kind": "icu", "nurses_on_shift": 0})
    assert api.summary("JED04")["departments"]["icu"]["available"] == 0
    with patch("epiload.frozen_models.forecast", side_effect=RuntimeError("Injected model outage")):
        scheduler.tick()
    f = api.req("GET", "/forecasts/JED04", "jed04-manager")["icu"]["forecast"]
    assert f["status"] == "Unavailable"
    al = {(a["hospital_id"], a["kind"]): a for a in api.req("GET", "/alerts", "regional")}
    assert al[("JED04", "icu")]["level"] == "critical_actual"  # actual shortage detected without the model
    api.req("POST", "/hospitals/JED04/shift", "jed04-manager", {"kind": "icu", "nurses_on_shift": st["nurses_on_shift"]})
    scheduler.tick()
    assert ("JED04", "icu") not in {(a["hospital_id"], a["kind"]) for a in api.req("GET", "/alerts", "regional")}


def test_stale_capacity_and_verification(api):
    with transaction() as s:
        s.execute(update(Department).values(verified_at=utcnow() - timedelta(hours=30)))
    scheduler.tick()
    assert api.summary("JED03")["departments"]["general"]["stale"]
    levels = {(a["hospital_id"], a["kind"]): a["level"] for a in api.req("GET", "/alerts", "regional")}
    assert levels[("JED03", "general")] == "stale"
    pid, aid, _ = api.patient(); api.confirm(pid, aid)
    api.req("POST", f"/patients/{pid}/admit", "jed06-clinician", NEEDS, 409)
    api.req("POST", "/hospitals/JED06/verify-capacity", "jed06-nurse", status=403)
    api.req("POST", "/hospitals/JED06/verify-capacity", "jed06-manager")
    api.req("POST", f"/patients/{pid}/admit", "jed06-clinician", NEEDS)
    api.clear(pid, aid)
    assert all("Stale capacity (verification required)" in c["reasons"] for c in api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator"))
    api.req("POST", "/admin/verify-all", "admin")
    scheduler.tick()
    assert any(c["eligible"] for c in api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator"))


def test_snapshot_rollover_carries_forward(api):
    with transaction() as s:
        s.execute(delete(Snapshot).where(Snapshot.hospital_id == "JED02", Snapshot.day >= today() - timedelta(days=2)))
    out = scheduler.tick()
    assert out["snapshots"] >= 4
    hist = api.req("GET", "/forecasts/JED02", "jed02-manager")["general"]["history"]
    assert [h["source"] for h in hist[-3:]] == ["carried_forward", "carried_forward", "live"]
    assert api.req("GET", "/forecasts/JED02", "jed02-manager")["general"]["forecast"]["status"] != "Unavailable"


def test_admin_creates_hospital(api):
    body = {"id": "JED09", "name": "Test Hospital (administrator-entered)", "short_name": "Test", "latitude": 21.6, "longitude": 39.2,
            "general_beds": 40, "icu_beds": 8, "isolation_beds": 2, "general_nurses_on_shift": 8, "icu_nurses_on_shift": 4,
            "ventilators": 4, "specialties": ["general_medicine", "critical_care"]}
    api.req("POST", "/admin/hospitals", "jed06-manager", body, 403)
    api.req("POST", "/admin/hospitals", "admin", body)
    api.req("POST", "/admin/hospitals", "admin", body, 409)
    h = api.summary("JED09")
    assert h["departments"]["general"]["staffed"] == 40 and h["departments"]["icu"]["staffed"] == 8 and h["ventilators"]["available"] == 4
    routes = [r for r in api.req("GET", "/admin/routes", "admin") if "JED09" in (r["origin"], r["destination"])]
    assert len(routes) == 2 * 7 and all(r["source"] == "estimated_from_coordinates" for r in routes)
    scheduler.tick()
    assert api.req("GET", "/forecasts/JED09", "admin")["general"]["forecast"]["status"] == "Unavailable"  # < 14 days of history
    pid, aid, _ = api.patient(); api.confirm(pid, aid); api.clear(pid, aid)
    c = next(x for x in _internal_candidates(pid) if x["id"] == "JED09")
    assert c["eligible"] and c["score"] is None  # eligible on live resources, ranked after forecast-available hospitals
    api.req("PATCH", "/admin/hospitals/JED09", "admin", {"active": False})
    assert all(x["id"] != "JED09" for x in api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator"))


def test_settings_and_audit(api):
    api.req("PUT", "/admin/settings", "jed06-manager", {"stale_hours": 12}, 403)
    s = api.req("PUT", "/admin/settings", "admin", {"reservation_ttl_minutes": 90})
    assert s["reservation_ttl_minutes"] == 90
    ev = {a["event"] for a in api.req("GET", "/audit", "admin")}
    assert {"transfer_requested", "transfer_accept", "admitted", "settings_updated", "hospital_created"} <= ev
    assert all(a["event"].startswith("transfer_") and "detail" not in a for a in api.req("GET", "/audit", "regional"))
