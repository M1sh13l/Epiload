"""v0.8 inter-hospital transfer module: structured review, two-step receiving acceptance, preparation, transport,
contingencies, idempotency and failure scenarios. Every scenario checks that inventory is conserved."""
import copy, concurrent.futures
from datetime import timedelta
from unittest.mock import patch
from sqlalchemy import update
from epiload import scheduler
from epiload.db import transaction, utcnow
from epiload.tables import Transfer, Assessment, Ambulance, TransferEvent
from conftest import SAMPLE, NEEDS, delta


RE = copy.deepcopy(SAMPLE); RE["observations"]["change"] = "unchanged"


def _ready(api, hid="JED06", who="jed06-nurse"):
    """A waiting, confirmed patient with a 'suitable' physician decision (current clearance)."""
    pid, aid, _ = api.patient(who)
    api.confirm(pid, aid, who=f"{hid.lower()}-clinician")
    api.clear(pid, aid, who=f"{hid.lower()}-clinician")
    return pid, aid


def _dest(api, pid, hid="JED06", skip=()):
    return next(c["id"] for c in api.req("GET", f"/patients/{pid}/candidates", f"{hid.lower()}-coordinator") if c["eligible"] and c["id"] not in skip)


def _request(api, pid, dest, hid="JED06"):
    return api.req("POST", f"/patients/{pid}/transfer", f"{hid.lower()}-coordinator", {"destination": dest})["id"]


def _clean(api, hid):
    for b in api.req("GET", "/bed-board", f"{hid.lower()}-bed-manager")["cleaning"]:
        api.req("POST", f"/beds/{b['id']}/ready", f"{hid.lower()}-bed-manager")


# ---------------------------------------------------------------- structured clinical review
def test_review_requires_nurse_reassessment_and_physician_decision(api):
    pid, aid, _ = api.patient()
    api.confirm(pid, aid)
    api.req("POST", f"/patients/{pid}/transfer-review", "jed06-nurse", {"initiation": "medical_necessity"}, 403)
    api.req("POST", f"/patients/{pid}/transfer-review", "jed06-coordinator", {"initiation": "automatic"}, 422)
    r = api.req("POST", f"/patients/{pid}/transfer-review", "jed06-manager", {"initiation": "predicted_overload", "reason": "Forecast warning (synthetic)"})
    assert r["status"] == "awaiting_nurse"
    api.req("POST", f"/patients/{pid}/transfer-review", "jed06-coordinator", {"initiation": "medical_necessity"}, 409)  # one open review
    # the nurse receives a task in the normal nursing worklist
    orders = api.req("GET", f"/patients/{pid}/chart", "jed06-nurse")
    assert "Transfer review" in str(orders)
    dec = {"suitable": True, "assessment_id": aid, **NEEDS, "rationale": "Stable, needs ward bed", "receiving_care": "General ward",
           "transport_level": "bls"}
    api.req("POST", f"/patients/{pid}/transfer-review/decision", "jed06-clinician", dec, 409)  # nurse step first
    api.req("POST", f"/patients/{pid}/transfer-review/nurse", "jed06-clinician", {"summary": "x" * 10}, 403)
    api.req("POST", f"/patients/{pid}/transfer-review/nurse", "jed06-nurse", {"summary": "Stable on room air, mobile with help"})
    api.req("POST", f"/patients/{pid}/transfer-review/decision", "jed06-coordinator", dec, 403)  # physician only
    api.req("POST", f"/patients/{pid}/transfer-review/decision", "jed06-clinician", {**dec, "rationale": ""}, 422)
    api.req("POST", f"/patients/{pid}/transfer-review/decision", "jed06-clinician", {**dec, "transport_level": None}, 422)
    r = api.req("POST", f"/patients/{pid}/transfer-review/decision", "jed06-clinician", dec)
    assert r["status"] == "suitable" and r["receiving_care"] == "General ward"
    v = api.req("GET", f"/patients/{pid}/transfer-review", "jed06-coordinator")
    assert v["cleared"] and v["current_review"]["id"] == r["id"]
    center = api.req("GET", "/transfer-center", "jed06-coordinator")
    assert any(x["patient_id"] == pid and x["ready_to_request"] for x in center["reviews"])


def test_clinical_refusal_and_triage_level_is_not_eligibility(api):
    """Level 4 (low acuity) does not make a patient transferable: the physician can decide 'not suitable'."""
    pid, aid, _ = api.patient()
    api.confirm(pid, aid, level=4)
    api.review(pid, "jed06")
    r = api.req("POST", f"/patients/{pid}/transfer-review/decision", "jed06-clinician",
                {"suitable": False, "rationale": "Imminent discharge expected; transfer adds risk without benefit"})
    assert r["status"] == "not_suitable"
    api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator", status=409)
    api.req("POST", f"/patients/{pid}/transfer", "jed06-coordinator", {"destination": "JED02"}, 409)


def test_stale_observations_need_new_assessment(api):
    pid, aid, _ = api.patient()
    api.confirm(pid, aid)
    with transaction() as s:
        s.execute(update(Assessment).where(Assessment.id == aid).values(created_at=utcnow() - timedelta(hours=3)))
    api.req("POST", f"/patients/{pid}/transfer-review", "jed06-coordinator", {"initiation": "current_overload"})
    r = api.req("POST", f"/patients/{pid}/transfer-review/nurse", "jed06-nurse", {"summary": "Stable"}, 409)
    assert "Record updated observations" in r["detail"]
    a2 = api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", RE)["screen"]["assessment"]["assessment_id"]
    api.req("POST", f"/patients/{pid}/transfer-review/nurse", "jed06-nurse", {"summary": "Reassessed, stable"})
    api.confirm(pid, a2)
    api.req("POST", f"/patients/{pid}/clear", "jed06-clinician", {"assessment_id": a2, "clinician_cleared": True, **NEEDS})


def test_operational_review_never_moves_patients(api):
    before = api.inv("JED06")
    v = api.req("GET", "/transfer-center/operational-review", "jed06-manager")
    assert "review only" in v["note"] and isinstance(v["patients"], list)
    api.req("GET", "/transfer-center/operational-review", "jed06-nurse", status=403)
    assert api.inv("JED06") == before


# ---------------------------------------------------------------- receiving review
def test_information_request_and_receiving_refusal(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    d = dest.lower()
    D0 = api.inv(dest)
    tid = _request(api, pid, dest)
    api.act(tid, "request_info", f"{d}-coordinator", 403)
    api.act(tid, "request_info", f"{d}-clinician", 422, reason="")
    t = api.act(tid, "request_info", f"{d}-clinician", reason="Latest lactate and oxygen requirement?")
    assert t["review_status"] == "info_requested"
    api.act(tid, "clinical_accept", f"{d}-clinician", 409)  # waiting for the answer
    api.act(tid, "provide_info", f"{d}-clinician", 403)  # the sending side answers
    t = api.act(tid, "provide_info", "jed06-clinician", reason="Lactate 1.1, room air (synthetic)")
    assert t["review_status"] == "pending_review" and t["info_response"]
    api.act(tid, "decline", f"{d}-clinician", reason="Specialist not available tonight (synthetic)")
    assert delta(D0, api.inv(dest)) == {}
    v = api.act_view(tid, "jed06-coordinator")
    assert v["state"] == "declined" and [e["kind"] for e in v["events"]] == ["requested", "request_info", "provide_info", "decline"]


def test_operational_confirmation_needs_clinical_acceptance(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid); d = dest.lower()
    tid = _request(api, pid, dest)
    api.act(tid, "accept", f"{d}-bed-manager", 409)
    api.act(tid, "clinical_accept", f"{d}-clinician")
    t = api.act(tid, "accept", f"{d}-bed-manager")
    roles = {(k["hospital_id"], k["role"]) for k in t["tasks"]}
    assert {("JED06", "nurse"), ("JED06", "resource_officer"), (dest, "bed_manager")} <= roles
    api.act(tid, "cancel", "jed06-coordinator", reason="Test cleanup")


# ---------------------------------------------------------------- full journey with every role
def test_complete_transfer_with_all_roles_and_inventory(api):
    pid, aid = _ready(api)
    dest = _dest(api, pid); d = dest.lower()
    O0, D0 = api.inv("JED06"), api.inv(dest)
    tid = _request(api, pid, dest)
    q = api.req("GET", "/transfer-center", f"{d}-clinician")
    row = next(x for x in q["transfers"] if x["id"] == tid)
    assert row["direction"] == "incoming" and row["my_turn"] and [a["action"] for a in row["next_actions"]] == ["clinical_accept", "request_info", "decline"]
    assert row["handover"]["name"] and row["decision"]["receiving_care"]
    api.receive(tid, dest)
    # dispatcher sees the job; transport team cannot assign
    api.act(tid, "assign_transport", "jed06-transport", 403)
    api.prepare(tid, "JED06")
    v = api.act_view(tid, "jed06-transport")
    assert v["blockers"] == [] and v["transport"]["status"] == "assigned" and v["handover"]  # transport team gets the handover
    assert api.act_view(tid, "jed06-dispatcher")["handover"] is None  # dispatcher: transport details, not the clinical packet
    api.act(tid, "depart", "jed06-transport", idempotency_key="dep-1")
    api.act(tid, "transit_update", "jed06-transport", kind="delay", text="Traffic on the corniche (simulated)", delay_minutes=7)
    v = api.act_view(tid, f"{d}-coordinator")
    assert v["transport"]["delay_minutes"] == 7 and v["transport"]["updates"][0]["kind"] == "delay"
    api.arrive(tid, f"{d}-bed-manager")
    api.act(tid, "return", "jed06-dispatcher")
    _clean(api, "JED06")
    assert delta(O0, api.inv("JED06")) == {}
    assert delta(D0, api.inv(dest)) == {"g_occ": 1, "g_av": -1}
    p = api.req("GET", f"/patients/{pid}", f"{d}-clinician")
    assert p["status"] == "admitted" and p["id"] == pid  # same identity, new encounter at the receiving hospital
    from test_platform import discharge_and_clean
    discharge_and_clean(api, pid, f"{d}-clinician", dest)
    assert delta(D0, api.inv(dest)) == {}


# ---------------------------------------------------------------- failure scenarios
def test_expired_clearance_blocks_departure(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    tid = _request(api, pid, dest)
    api.receive(tid, dest)
    api.prepare(tid, "JED06")
    with transaction() as s:  # recheck older than the validity window
        s.execute(update(Transfer).where(Transfer.id == tid).values(recheck_at=utcnow() - timedelta(hours=3)))
    r = api.act(tid, "depart", "jed06-transport", 409)
    assert "recheck" in r["detail"]
    api.act(tid, "clinical_hold", "jed06-clinician", reason="Clearance withdrawn (synthetic)")
    api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator", status=409)


def test_expired_reservation_releases_everything(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    O0, D0 = api.inv("JED06"), api.inv(dest)
    tid = _request(api, pid, dest)
    api.receive(tid, dest)
    api.act(tid, "assign_transport", "jed06-dispatcher")
    with transaction() as s:
        s.execute(update(Transfer).where(Transfer.id == tid).values(reserved_until=utcnow() - timedelta(minutes=1)))
    assert scheduler.tick()["expired"] == 1
    assert delta(O0, api.inv("JED06")) == {} and delta(D0, api.inv(dest)) == {}
    v = api.act_view(tid, "jed06-coordinator")
    assert v["state"] == "expired" and all(k["status"] == "cancelled" for k in v["tasks"]) and v["transport"]["status"] == "aborted"


def test_ambulance_unavailable(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    tid = _request(api, pid, dest)
    api.receive(tid, dest)
    with transaction() as s:
        idle = [a.id for a in s.query(Ambulance).filter(Ambulance.hospital_id == "JED06", Ambulance.status == "available")]
        s.execute(update(Ambulance).where(Ambulance.id.in_(idle)).values(status="out_of_service"))
    r = api.act(tid, "assign_transport", "jed06-dispatcher", 409)
    assert "No compatible ambulance" in r["detail"]
    assert "Ambulance and crew are not assigned" in " ".join(api.act_view(tid, "jed06-coordinator")["blockers"])
    with transaction() as s:
        s.execute(update(Ambulance).where(Ambulance.id.in_(idle)).values(status="available"))
    api.act(tid, "cancel", "jed06-coordinator", reason="Test cleanup")


def test_duplicate_and_concurrent_actions(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    O0 = api.inv("JED06")
    tid = _request(api, pid, dest)
    api.act(tid, "clinical_accept", f"{dest.lower()}-clinician", idempotency_key="ca-1")
    api.act(tid, "clinical_accept", f"{dest.lower()}-clinician", idempotency_key="ca-1")  # replay: same result, applied once
    api.act(tid, "clinical_accept", f"{dest.lower()}-clinician", 409)  # a new duplicate is rejected
    api.act(tid, "accept", f"{dest.lower()}-coordinator")
    with transaction() as s:
        assert s.query(TransferEvent).filter(TransferEvent.transfer_id == tid, TransferEvent.kind == "clinical_accept").count() == 1
    h = api.h("jed06-dispatcher")
    run = lambda _: api.c.post(f"/api/transfers/{tid}/action", headers=h, json={"action": "assign_transport"}).status_code
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(run, [0, 1])) == [200, 409]
    assert delta(O0, api.inv("JED06")) == {"amb": -1}  # exactly one ambulance reserved
    api.act(tid, "cancel", "jed06-coordinator", reason="Test cleanup")
    assert delta(O0, api.inv("JED06")) == {}


def test_unauthorized_access(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    other = next(h for h in ("JED02", "JED03", "JED04", "JED05", "JED07", "JED08") if h != dest)
    tid = _request(api, pid, dest)
    api.act(tid, "clinical_accept", f"{other.lower()}-clinician", 403)   # a third hospital
    api.act(tid, "clinical_accept", "jed06-clinician", 403)              # the sending side
    api.act(tid, "clinical_accept", "regional", 403)
    api.act(tid, "cancel", "jed06-dispatcher", 403)
    api.req("GET", f"/patients/{pid}", "jed06-dispatcher", status=403)    # operational roles have no chart access
    api.req("GET", f"/patients/{pid}", f"{dest.lower()}-clinician", status=403)
    assert all(x["id"] != tid for x in api.req("GET", "/transfer-center", f"{other.lower()}-coordinator")["transfers"])
    net = next(x for x in api.req("GET", "/transfer-center", "regional")["transfers"] if x["id"] == tid)
    assert net["patient_id"] is None and net["handover"] is None and net["patient_name"] is None
    api.act(tid, "cancel", "jed06-coordinator", reason="Test cleanup")


def test_model_failures(api):
    pid, aid = _ready(api)
    with patch("epiload.frozen_models.run_triage", side_effect=RuntimeError("Injected Model 1 outage")):
        r = api.req("POST", f"/patients/{pid}/assess", "jed06-nurse", RE, 503)
    assert "Nothing was recorded" in r["detail"]
    assert api.req("GET", f"/patients/{pid}/transfer-review", "jed06-coordinator")["cleared"]  # clearance unchanged
    with patch("epiload.frozen_models.forecast", side_effect=RuntimeError("Injected Model 2 outage")):
        with transaction() as s:
            from epiload.tables import Department
            s.execute(update(Department).values(forecast_dirty=True))
        scheduler.tick()
    cands = api.req("GET", f"/patients/{pid}/candidates", "jed06-coordinator")
    assert all("explanation" in c for c in cands)
    for c in cands:
        if c["eligible"] and c["pressure"] == "unknown":
            assert "never read as low pressure" in c["explanation"]
    scheduler.tick()
    assert api.req("GET", "/forecasts/JED06", "jed06-manager")["general"]["forecast"]["status"] != "Unavailable"


def test_in_transit_deterioration_and_diversion(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    alt = _dest(api, pid, skip=(dest,))
    O0, D0, A0 = api.inv("JED06"), api.inv(dest), api.inv(alt)
    tid = _request(api, pid, dest)
    api.receive(tid, dest); api.prepare(tid, "JED06")
    api.act(tid, "depart", "jed06-dispatcher")
    api.act(tid, "transit_update", "jed06-transport", kind="deterioration", text="SpO2 falling to 88% (simulated)")
    api.act(tid, "divert", "jed06-coordinator", 422, destination="JED06", reason="Back home")
    api.act(tid, "divert", "jed06-coordinator", 409, destination=alt, reason="Nearer hospital with capacity (synthetic)")
    # Rejected diversion must preserve both original and alternate inventory.
    assert delta(D0, api.inv(dest)) == {"g_res": 1, "g_av": -1}
    assert delta(A0, api.inv(alt)) == {}
    api.arrive(tid, f"{alt.lower()}-coordinator", 403)
    api.arrive(tid, f"{dest.lower()}-coordinator")
    api.act(tid, "return", "jed06-dispatcher")
    _clean(api, "JED06")
    assert delta(O0, api.inv("JED06")) == {} and delta(D0, api.inv(dest)) == {"g_occ": 1, "g_av": -1}


def test_in_transit_return_to_origin_and_ambulance_swap(api):
    pid, _ = _ready(api)
    api.req("POST", f"/patients/{pid}/admit", "jed06-clinician", NEEDS)
    api.clear(pid, api.req("GET", f"/patients/{pid}/transfer-review", "jed06-coordinator")["latest_assessment"]["id"])
    dest = _dest(api, pid)
    O0, D0 = api.inv("JED06"), api.inv(dest)
    tid = _request(api, pid, dest)
    api.receive(tid, dest); api.prepare(tid, "JED06")
    api.act(tid, "depart", "jed06-transport")
    t = api.act(tid, "swap_ambulance", "jed06-dispatcher", reason="Vehicle fault (simulated)")
    assert "text" not in t["transport"]["updates"][-1]  # dispatcher sees structured status, not free-text
    api.act(tid, "return_to_origin", "jed06-clinician", reason="Cardiac arrest risk, nearest is home ED (synthetic)")
    assert delta(D0, api.inv(dest)) == {}
    api.arrive(tid, f"{dest.lower()}-coordinator", 403)  # the sending hospital receives the patient back
    _clean(api, "JED06")
    t = api.arrive(tid, "jed06-coordinator")
    assert t["state"] == "cancelled" and t["outcome"] == "returned_to_origin"
    p = api.req("GET", f"/patients/{pid}", "jed06-clinician")
    assert p["status"] == "admitted"
    # the faulty ambulance stays out of service until a manager or dispatcher returns it
    with transaction() as s:
        faulty = [a.id for a in s.query(Ambulance).filter(Ambulance.hospital_id == "JED06", Ambulance.status == "out_of_service")]
    for a in faulty:
        api.req("PATCH", f"/ambulances/{a}", "jed06-dispatcher", {"status": "available"})
    assert delta(O0, api.inv("JED06")) == {}
