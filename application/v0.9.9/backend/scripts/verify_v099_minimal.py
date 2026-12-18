"""Real API checks against a disposable synthetic database, no live database access."""
import os,tempfile
from pathlib import Path
from datetime import date
from unittest.mock import patch
with tempfile.TemporaryDirectory(prefix="epi099-") as tmp:
    os.environ.update(DATABASE_URL="sqlite:///"+str(Path(tmp)/"test.sqlite3"),EPILOAD_RUNTIME_DIR=tmp,EPILOAD_SCHEDULER="0",EPILOAD_ROSTER_SYNC="0",EPILOAD_HOSTED_DEMO="0",EPILOAD_LOGIN_RATE_PER_MINUTE="1000")
    from sqlalchemy import select,text
    from alembic import command
    from epiload.migrate import alembic_config,upgrade
    from epiload.db import transaction,utcnow
    from epiload.tables import Hospital,Department,Room,Bed,Staff,Account,Patient,VitalSign,Ventilator
    from epiload.security import hash_password
    from epiload.main import app
    from fastapi.testclient import TestClient
    import json
    command.upgrade(alembic_config(),"0011")
    now=utcnow(); pw="Synthetic-local-test-only"; hashed=hash_password(pw)
    with transaction() as s:
        s.add(Hospital(id="JED06",name="Synthetic",short_name="SYN",latitude=21.5,longitude=39.2,created_at=now));s.flush()
        for kind in ("general","icu"):
            d=Department(hospital_id="JED06",kind=kind,name=kind,beds_per_nurse=4,verified_at=now);s.add(d);s.flush()
            room=Room(department_id=d.id,label="01");s.add(room);s.flush()
            s.add(Bed(room_id=room.id,label="01",status="available"))
            if kind=="general": dep=d.id
        for name,role,staffrole,position in [("nurse","nurse","nurse","staff_nurse"),("head","nurse","nurse","head_nurse"),("doctor","clinician","physician","resident"),("manager","manager","other",None)]:
            st=Staff(hospital_id="JED06",department_id=dep if role!="manager" else None,code=name,display_name=name,role=staffrole,position=position,job_title="Hospital Manager" if role=="manager" else name,active=True,on_shift=True);s.add(st);s.flush()
            s.add(Account(username=name,display_name=name,role=role,hospital_id="JED06",staff_id=st.id,password_hash=hashed,must_change_password=False,active=True,approval_status="approved",created_at=now))
    upgrade()
    with transaction() as s:
        assert s.scalar(text("select version_num from alembic_version"))=="0012"
        assert s.scalar(text("select count(*) from staff"))==4
        assert not s.execute(text("pragma foreign_key_check")).all()
    print("PASS 0011 -> 0012 migration, staff preserved, foreign keys",flush=True)
    client=TestClient(app); headers={}
    for name in ("nurse","head","doctor","manager"):
        res=client.post("/api/auth/login",json={"username":name,"password":pw});assert res.status_code==200,(name,res.status_code)
        headers[name]={"Authorization":"Bearer "+res.json()["token"]}
    def req(method,path,who,status=200,body=None):
        res=client.request(method,"/api"+path,headers=headers[who],json=body)
        assert res.status_code==status,(method,path,who,res.status_code,res.text)
        return res.json()
    pid=req("POST","/patients","nurse",body={"full_name":"Synthetic only","date_of_birth":"1980-01-01","sex":"Male"})["id"]
    sample=json.loads((Path(__file__).resolve().parents[1]/"frozen/vendor/triage/epiload_final/sample_assessment.json").read_text())
    sample={k:v for k,v in sample.items() if k not in ("patient_id","assessor_id","age","sex")}
    with patch("epiload.selected_adapter.triage_model",side_effect=RuntimeError("Injected inference outage")):
        a=req("POST",f"/patients/{pid}/assess","nurse",body=sample)
    assert a["status"]=="model_unavailable_manual_review" and a["suggested_level"] is None and a["prediction"] is None
    review=dict(assessment_id=a["screen"]["assessment"]["assessment_id"],level=3,rationale="Synthetic independent review",flags_acknowledged=True,escalation_addressed=True)
    req("POST",f"/patients/{pid}/confirm","nurse",403,review)
    assert req("POST",f"/patients/{pid}/confirm","doctor",body=review)["confirmed_level"]==3
    with transaction() as s:
        assert s.get(Patient,pid).allergies==""
        v=s.scalars(select(VitalSign).where(VitalSign.patient_id==pid)).first()
        assert v and v.on_oxygen is None and v.news2 is None
    print("PASS unknown allergy and oxygen; NEWS2 incomplete; inference outage has no score; only clinician confirms",flush=True)
    req("GET","/hospitals/JED06/staff","nurse",403)
    req("GET","/hospitals/JED06/equipment","nurse",403)
    assert all(x["role"]=="nurse" and x["email"] is None for x in req("GET","/hospitals/JED06/staff","head"))
    with transaction() as s:
        bed=s.scalars(select(Bed)).first();bed.status="occupied";bed.patient_id=pid
        s.add(Ventilator(hospital_id="JED06",code="V1",status="operational",patient_id=pid))
    assert all(b["patient_id"] is None for d in req("GET","/hospitals/JED06/layout","manager") for room in d["rooms"] for b in room["beds"])
    assert all(v["patient_id"] is None for v in req("GET","/hospitals/JED06/equipment","manager")["ventilators"])
    print("PASS staff and inventory API access and disclosure",flush=True)
    try:
        command.downgrade(alembic_config(),"0011")
    except RuntimeError as e:
        assert "Unknown oxygen" in str(e)
    else:
        raise AssertionError("Unsafe downgrade allowed")
    print("PASS downgrade fails closed instead of falsifying unknown oxygen",flush=True)
