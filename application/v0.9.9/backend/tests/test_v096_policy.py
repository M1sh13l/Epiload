"""Security increment: actual API relationships and disclosure; synthetic fixtures only."""
from sqlalchemy import select
from epiload.db import transaction, utcnow
from epiload.tables import Account, Patient, ClinicalOrder, Audit

def test_unassigned_inpatient_access_and_operational_minimization(api):
    sid=api.req("GET","/auth/me","jed06-nurse")["staff_id"]
    with transaction() as s:
        p=s.scalars(select(Patient).where(Patient.hospital_id=="JED06",Patient.status=="admitted",Patient.department_kind=="general",Patient.assigned_staff_id!=sid)).first()
        assert p is not None
        pid=p.id
        o=ClinicalOrder(patient_id=pid,category="lab",description="Synthetic diagnostic verification",status="new",ordered_by="test",ordered_at=utcnow());s.add(o);s.flush();oid=o.id
        s.add(Audit(at=utcnow(),actor="test",hospital_id="JED06",event="synthetic_test",entity=pid,detail="synthetic private clinical detail"))
    api.req("GET",f"/patients/{pid}/chart","jed06-nurse",status=403)
    api.req("GET",f"/patients/{pid}","jed06-nurse",status=403)
    api.req("POST",f"/patients/{pid}/assign-me","jed06-nurse",status=409)
    api.req("POST",f"/orders/{oid}/acknowledge","jed06-nurse",status=403)
    api.req("GET",f"/patients/{pid}/chart","jed06-head-nurse")
    api.req("POST",f"/orders/{oid}/acknowledge","jed06-head-nurse")
    api.req("POST",f"/orders/{oid}/complete","jed06-head-nurse",status=403)
    for who in ("jed06-manager","jed06-coordinator"):
        row=api.req("GET",f"/patients/{pid}",who)
        assert row["full_name"]==pid and "national_id" not in row and not row["diagnosis"]
        api.req("GET",f"/patients/{pid}/chart",who,status=403)
    assert all("detail" not in x and x["entity"] is None for x in api.req("GET","/audit","jed06-manager"))
