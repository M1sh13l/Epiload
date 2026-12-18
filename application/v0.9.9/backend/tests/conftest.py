"""Test harness: a fresh database per test session (PostgreSQL by default via EPILOAD_TEST_DATABASE_URL,
falls back to a temporary SQLite file). The scheduler loop is disabled; tests call scheduler.tick() directly."""
import os, tempfile, json
from pathlib import Path
from sqlalchemy.engine import make_url
import pytest

TMP = tempfile.mkdtemp()
url = os.environ.get("EPILOAD_TEST_DATABASE_URL", f"sqlite:///{TMP}/test.sqlite3")
os.environ.update(DATABASE_URL=url, EPILOAD_SCHEDULER="0", EPILOAD_ROSTER_SYNC="0", EPILOAD_DEMO_PASSWORD="Demo-Pass-2026",
                  EPILOAD_ADMIN_PASSWORD="Admin-Pass-2026", EPILOAD_RUNTIME_DIR=TMP, EPILOAD_LOGIN_RATE_PER_MINUTE="100000")
if url.startswith("postgres"):
    # The suite resets a schema. Refuse non-disposable or remote targets even when
    # an environment variable has been set accidentally. A name alone is not proof
    # of disposability; the explicit opt-in is also required.
    target = make_url(url)
    if (os.environ.get("EPILOAD_ALLOW_TEST_SCHEMA_RESET") != "YES" or
            target.host not in ("localhost", "127.0.0.1", "::1") or
            target.database != "epiload_test"):
        raise RuntimeError("Refusing PostgreSQL schema reset: require a disposable local epiload_test DB and EPILOAD_ALLOW_TEST_SCHEMA_RESET=YES")
    import sqlalchemy as sa
    eng = sa.create_engine(url.replace("postgresql://", "postgresql+psycopg://"))
    with eng.begin() as c:
        c.execute(sa.text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    eng.dispose()

from fastapi.testclient import TestClient  # noqa: E402
from epiload.main import app  # noqa: E402
from epiload import scheduler  # noqa: E402

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "frozen/vendor/triage/epiload_final/sample_assessment.json").read_text())
SAMPLE = {k: v for k, v in SAMPLE.items() if k not in ("patient_id", "assessor_id", "age", "sex")}
NEEDS = {"department": "general", "specialty": "general_medicine", "vent": False, "isolation": False, "advanced": False}


class Api:
    def __init__(self, client):
        self.c, self.tokens = client, {}

    def login(self, user, pw=None):
        pw = pw or ("Admin-Pass-2026" if user == "admin" else "Demo-Pass-2026")
        r = self.c.post("/api/auth/login", json={"username": user, "password": pw})
        assert r.status_code == 200, r.text
        self.tokens[user] = r.json()["token"]
        return r.json()

    def h(self, who):
        if who and who not in self.tokens:
            self.login(who)
        return {"Authorization": "Bearer " + self.tokens[who]} if who else {}

    def req(self, method, path, who=None, data=None, status=200):
        r = self.c.request(method, "/api" + path, headers=self.h(who), json=data)
        assert r.status_code == status, f"{method} {path} as {who}: expected {status}, got {r.status_code}: {r.text}"
        return r.json()

    # ---- workflow helpers
    def reg(self, age=46, sex="Male", **kw):
        from datetime import date
        t = date.today()
        return {"full_name": "Test Patient", "date_of_birth": date(t.year - age - 1, 1, 15).isoformat(),
                "sex": sex, "allergies": "NKDA", **kw}

    def patient(self, who="jed06-nurse", sample=SAMPLE, **kw):
        pid = self.req("POST", "/patients", who, self.reg(**kw))["id"]
        a = self.req("POST", f"/patients/{pid}/assess", who, sample)
        return pid, a["screen"]["assessment"]["assessment_id"], a

    def confirm(self, pid, aid, who="jed06-clinician", level=3):
        return self.req("POST", f"/patients/{pid}/confirm", who, {"assessment_id": aid, "level": level, "rationale": "Synthetic review",
                                                                  "flags_acknowledged": True, "escalation_addressed": True})

    def review(self, pid, hid, initiation="medical_necessity"):
        """v0.8 structured review up to the physician decision: start (coordinator) -> nurse reassessment step."""
        r = self.req("GET", f"/patients/{pid}/transfer-review", f"{hid}-coordinator")["review"]
        if not r or r["status"] not in ("awaiting_nurse", "awaiting_physician"):
            r = self.req("POST", f"/patients/{pid}/transfer-review", f"{hid}-coordinator", {"initiation": initiation, "reason": "Synthetic test"})
        if r["status"] == "awaiting_nurse":
            r = self.req("POST", f"/patients/{pid}/transfer-review/nurse", f"{hid}-nurse", {"summary": "Observations updated, stable for transfer"})
        return r

    def clear(self, pid, aid, needs=NEEDS, who="jed06-clinician", status=200):
        self.review(pid, who.split("-")[0])
        return self.req("POST", f"/patients/{pid}/clear", who, {"assessment_id": aid, "clinician_cleared": True, **needs}, status)

    def act(self, tid, action, who, status=200, **kw):
        return self.req("POST", f"/transfers/{tid}/action", who, {"action": action, **kw}, status)

    def receive(self, tid, dest, status=200):
        """Receiving hospital: physician clinical acceptance, then coordinator confirms the bed (reservation)."""
        d = dest.lower()
        self.act(tid, "clinical_accept", f"{d}-clinician")
        return self.act(tid, "accept", f"{d}-coordinator", status)

    SUFFIX = {"nurse": "nurse", "resource_officer": "resource-officer", "bed_manager": "bed-manager", "clinician": "clinician"}

    def prepare(self, tid, origin, recheck=True):
        """Dispatcher assigns transport, every role completes its preparation task, physician rechecks."""
        o = origin.lower()
        self.act(tid, "assign_transport", f"{o}-dispatcher", crew="Synthetic crew A")
        t = self.act_view(tid, f"{o}-coordinator")
        for k in t["tasks"]:
            if k["status"] == "open":
                if k["role"] == "nurse":
                    # Explicit synthetic care assignment for admitted patients; not a runtime bypass.
                    from epiload.db import transaction
                    from epiload.tables import Patient, Account, Transfer
                    with transaction() as s:
                        patient = s.get(Patient, s.get(Transfer, tid).patient_id)
                        admitted = patient.status == "admitted"
                        if admitted:
                            suffix = "icu-nurse" if patient.department_kind == "icu" else "nurse"
                            account = s.get(Account, f"{o}-{suffix}")
                            patient.assigned_staff_id = account.staff_id
                    self.req("POST", f"/transfer-tasks/{k['id']}/done", f"{o}-{suffix if admitted else 'nurse'}", {"note": ""})
                    continue
                self.req("POST", f"/transfer-tasks/{k['id']}/done", f"{k['hospital_id'].lower()}-{self.SUFFIX[k['role']]}", {"note": ""})
        if recheck:
            self.act(tid, "clinical_recheck", f"{o}-clinician", recheck=True)

    def act_view(self, tid, who):
        return next(x for x in self.req("GET", "/transfer-center", who)["transfers"] if x["id"] == tid)

    def arrive(self, tid, who, status=200):
        return self.act(tid, "arrive", who, status, identity_confirmed=True, handover_notes="Handover received, identity checked (synthetic)")

    def summary(self, hid):
        net = self.req("GET", "/network", "admin")
        return next(h for h in net["hospitals"] if h["id"] == hid)

    def inv(self, hid):
        h = self.summary(hid)
        g, i = h["departments"]["general"], h["departments"]["icu"]
        return {"g_occ": g["occupied"], "g_res": g["reserved"], "g_av": g["available"], "i_occ": i["occupied"], "i_res": i["reserved"],
                "i_av": i["available"], "iso_free": i["isolation_free"], "v_use": h["ventilators"]["in_use"],
                "v_res": h["ventilators"]["reserved"], "amb": h["ambulances"]["available"]}


def delta(a, b):
    return {k: b[k] - a[k] for k in a if b[k] != a[k]}


@pytest.fixture(scope="session")
def api():
    with TestClient(app) as c:
        scheduler.tick()
        yield Api(c)
