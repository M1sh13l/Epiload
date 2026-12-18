from unittest.mock import patch
from sqlalchemy import select
from epiload import clinical
from epiload.db import transaction
from epiload.tables import Patient, VitalSign
from conftest import SAMPLE

def test_unknown_oxygen_and_allergy(api):
    payload=api.reg()
    payload.pop("allergies")
    pid=api.req("POST","/patients","jed06-nurse",payload)["id"]
    with transaction() as s:
        assert s.get(Patient,pid).allergies==""
    result=api.req("POST",f"/patients/{pid}/assess","jed06-nurse",SAMPLE)
    with transaction() as s:
        v=s.execute(select(VitalSign).where(VitalSign.patient_id==pid)).scalars().first()
        assert v is not None and v.on_oxygen is None and v.news2 is None
    assert clinical.news2(dict(rr=16,spo2=98,sbp=120,hr=80,temp=37)) is None

def test_model_inference_unavailable(api):
    pid=api.req("POST","/patients","jed06-nurse",api.reg())["id"]
    with patch("epiload.selected_adapter.triage_model",side_effect=RuntimeError("synthetic outage")):
        a=api.req("POST",f"/patients/{pid}/assess","jed06-nurse",SAMPLE)
    assert a["status"]=="model_unavailable_manual_review" and a["suggested_level"] is None and a["prediction"] is None
    aid=a["screen"]["assessment"]["assessment_id"]
    api.req("POST",f"/patients/{pid}/confirm","jed06-nurse",dict(assessment_id=aid,level=3,rationale="Test",flags_acknowledged=True,escalation_addressed=True),403)
    assert api.confirm(pid,aid)["confirmed_level"]==3

def test_operational_disclosure(api):
    for d in api.req("GET","/hospitals/JED06/layout","jed06-manager"):
        assert all(b["patient_id"] is None for room in d["rooms"] for b in room["beds"])
    assert all(v["patient_id"] is None for v in api.req("GET","/hospitals/JED06/equipment","jed06-manager")["ventilators"])
    api.req("GET","/hospitals/JED06/staff","jed06-nurse",status=403)
    api.req("GET","/hospitals/JED06/equipment","jed06-nurse",status=403)
    assert all(x["role"]=="nurse" and x["department"]=="general" and x["email"] is None for x in api.req("GET","/hospitals/JED06/staff","jed06-head-nurse"))
