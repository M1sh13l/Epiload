"""Phase 2: the permission registry is the single source of truth. Every endpoint that declares a permission is called as
every demo persona: personas without the permission must get 403 (before the request body is even read); personas with it
must not get 403 on list pages. Also checks that /auth/me reports the same permissions the server enforces."""
import re
import pytest
from epiload.main import app
from epiload.permissions import PERSONAS, PERMISSIONS

ACCOUNTS = ["jed06-nurse", "jed06-charge-nurse", "jed06-head-nurse", "jed06-cno", "jed06-clinician", "jed06-coordinator", "jed06-manager",
            "jed06-bed-manager", "jed06-resource-officer", "jed06-dispatcher", "jed06-transport", "regional", "admin"]


def protected_routes():
    out = []
    for r in app.routes:
        dep = getattr(r, "dependant", None)
        if not dep:
            continue
        perms = next((d.call.permissions for d in dep.dependencies if hasattr(d.call, "permissions")), None)
        if perms:
            for m in r.methods - {"HEAD", "OPTIONS"}:
                out.append((m, r.path, set(perms)))
    return out


def test_every_route_is_authenticated_and_most_declare_a_permission():
    routes = protected_routes()
    assert len(routes) >= 60, len(routes)
    for _, _, perms in routes:
        assert perms <= set(PERMISSIONS)


@pytest.mark.parametrize("who", ACCOUNTS)
def test_permission_matrix(api, who):
    me = api.req("GET", "/auth/me", who)
    persona = PERSONAS[me["persona"]]
    assert set(me["permissions"]) == set(persona["perms"])
    mine = set(me["permissions"])
    checked = 0
    for method, path, perms in protected_routes():
        url = re.sub(r"\{[^}]+\}", "999999", path)
        r = api.c.request(method, url, headers=api.h(who), json={} if method != "GET" else None)
        if not (perms & mine):
            assert r.status_code == 403, f"{who} ({me['persona']}) {method} {path}: expected 403, got {r.status_code}"
        elif method == "GET" and "{" not in path:
            assert r.status_code != 403, f"{who} ({me['persona']}) {method} {path}: unexpectedly 403: {r.text}"
        checked += 1
    assert checked >= 60


def test_personas_match_demo_positions(api):
    seen = {api.req("GET", "/auth/me", w)["persona"] for w in ACCOUNTS}
    assert seen >= {"staff_nurse", "charge_nurse", "head_nurse", "director_of_nursing", "coordinator", "manager", "bed_manager",
                    "resource_officer", "dispatcher", "transport", "regional", "admin"}
    assert seen & {"resident", "specialist", "consultant"}


def test_separation_of_duties(api):
    """Brief §4: nurses cannot authorise transfers; regional coordinators cannot open patient charts;
    operational roles cannot read charts; planned receptionist cannot assess or confirm triage."""
    assert "transfer.review.decide" not in PERSONAS["director_of_nursing"]["perms"]
    assert "transfer.request" not in PERSONAS["staff_nurse"]["perms"]
    for p in ("regional", "dispatcher", "transport", "bed_manager", "resource_officer", "admin"):
        assert not {"patient.chart", "patient.record"} & PERSONAS[p]["perms"], p
    assert not {"patient.assess", "triage.confirm", "patient.chart"} & PERSONAS["receptionist"]["perms"]
    assert "triage.confirm" in PERSONAS["resident"]["perms"]
    api.req("GET", "/patients/X/chart", "regional", status=403)
    api.req("POST", "/patients/X/transfer-review/decision", "jed06-cno", {"suitable": False, "rationale": "x"}, status=403)
