"""First-run seeding. Builds a complete, clearly-synthetic regional network from:
  * frozen research dataset (E002 influenza scenario) for JED02-JED05, unchanged counts;
  * seed_data/hospitals.json for newly added real-name hospitals, whose operational values are simulated by
    scaling a research hospital's E002 *rates* (staffed share, occupancy share, equipment-use share).
Every occupied bed becomes an individual 'seed census' patient (synthetic, admitted before go-live, no triage
record), so any patient can be discharged individually - the v0.1 anonymous background census is gone.
Historical capacity is the E002 21-day history shifted so it ends yesterday (labelled synthetic_seed)."""
import csv, json, math, random, secrets, os
from datetime import timedelta
from sqlalchemy import select
from . import config
from .db import transaction, utcnow, today
from .security import hash_password
from .tables import (Setting, Meta, Hospital, Department, Room, Bed, Staff, Ventilator, Ambulance, Capability, Route,
                     Account, Patient, Allocation, Snapshot, ScheduleRequest, EducationBooking, ShiftAssignment, Appointment)
from .inventory import touch, audit
from . import clinical, staffing, assignments, workflow
from .tables import VitalSign

ICU_SPECIALTIES = ["critical_care", "respiratory", "cardiology", "neurology"]
GEN_SPECIALTIES = ["general_medicine", "general_surgery", "respiratory", "cardiology", "neurology", "trauma"]


def _csv(name):
    with open(config.DATASET / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def km(a, b):
    p = math.pi / 180
    d = math.sin((b[0] - a[0]) * p / 2) ** 2 + math.cos(a[0] * p) * math.cos(b[0] * p) * math.sin((b[1] - a[1]) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(d))


def estimated_minutes(a, b):
    return round(4.99 + 2.315 * km(a, b), 1)


def is_seeded() -> bool:
    with transaction() as s:
        return s.get(Meta, "seeded_at") is not None


CLINICS = [("Internal Medicine Clinic", "Follow-up"), ("Diabetes & Endocrine Clinic", "Diabetes review"), ("Cardiology Clinic", "Cardiac review"),
           ("Respiratory Clinic", "Breathing review"), ("Antenatal Clinic", "Antenatal visit"), ("Post-discharge Follow-up", "Post-discharge review")]


def _seed_clinics(s, hid, rng, draw, next_mrn, now):
    """About 18 outpatient appointments today (08:00-15:40, 20-minute slots). Status follows the clock."""
    from datetime import datetime as _dt
    from .db import aware
    docs = s.execute(select(Staff).join(Department, Department.id == Staff.department_id).where(
        Department.hospital_id == hid, Department.kind == "general", Staff.role == "physician").order_by(Staff.code)).scalars().all()
    if not docs:
        return
    local_today = _dt.now(config.TIMEZONE).date()
    for i in range(18):
        clinic, reason = CLINICS[i % len(CLINICS)]
        rec = draw("waiting")
        if clinic == "Antenatal Clinic":
            rec = dict(rec, sex="Female", age=min(max(rec["age"], 20), 42))
        start = _dt(local_today.year, local_today.month, local_today.day, 8, 0, tzinfo=config.TIMEZONE) + timedelta(minutes=20 * (i * 25 // 18))
        pt = Patient(id="P-" + secrets.token_hex(5), mrn=next_mrn(hid), hospital_id=hid, age=rec["age"], sex="Female", status="discharged",
                     created_at=start - timedelta(days=rng.randint(30, 900)), created_by="seed")
        clinical.apply_record(pt, rec, rng)
        if clinic == "Antenatal Clinic":
            pt.pregnancy_status, pt.gestation_weeks = "pregnant", rng.randint(10, 36)
        pt.diagnosis = f"{reason}: {pt.diagnosis}"[:200]  # column limit (PostgreSQL enforces it)
        s.add(pt); s.flush()
        st = "booked"
        if start < now - timedelta(minutes=40):
            st = "no_show" if rng.random() < 0.1 else "completed"
        elif start < now:
            st = "in_consultation" if start > now - timedelta(minutes=20) else "arrived"
        s.add(Appointment(hospital_id=hid, patient_id=pt.id, clinic=clinic, physician_staff_id=docs[i % len(docs)].id, start_at=start,
                          reason=pt.diagnosis[:200], status=st, arrived_at=start - timedelta(minutes=10) if st not in ("booked", "no_show") else None,
                          completed_at=start + timedelta(minutes=15) if st == "completed" else None,
                          outcome="Reviewed; continue current plan" if st == "completed" else ""))


def _sample_schedule(s, d, nurses, rng, now):
    """A few realistic pending/decided requests and education bookings so the screens start populated."""
    t = today()
    h0, h1 = staffing.roster_horizon()
    kinds = [("day_off", None), ("annual_leave", None), ("shift_change", "D"), ("shift_change", "N")]
    notes = {"day_off": ["Family commitment", "Medical appointment", "Child's school event"],
             "annual_leave": ["Travelling home", "Family visit", "Planned vacation"],
             "shift_change": ["Prefer days this week", "Childcare arrangements", "Course in the evening"]}
    for x in rng.sample(nurses[2:], min(4, max(0, len(nurses) - 2))):
        kind, code = rng.choice(kinds)
        a = t + timedelta(days=rng.randint(3, 25))
        b = a + timedelta(days=rng.randint(3, 6) if kind == "annual_leave" else 0)
        s.add(ScheduleRequest(staff_id=x.id, hospital_id=x.hospital_id, kind=kind, start_day=a, end_day=min(b, h1),
                              requested_code=code, note=rng.choice(notes[kind]), status="pending", created_at=now))
    for x in rng.sample(nurses[2:], min(2, max(0, len(nurses) - 2))):
        day = t + timedelta(days=rng.randint(2, 20))
        row = s.get(ShiftAssignment, (x.id, day))
        if row and row.code != "AL":
            s.add(EducationBooking(staff_id=x.id, department_id=d.id, day=day, topic=rng.choice(staffing.EDU_TOPICS), status="booked",
                                   previous_code=row.code, created_at=now))
            row.code, row.updated_by = "EDU", "education"


OPS_ACCOUNTS = {"bed-manager": ("bed_manager", "Bed Manager"), "resource-officer": ("resource_officer", "Resource Officer"),
                "dispatcher": ("dispatcher", "Ambulance Dispatcher"), "transport": ("transport", "Transport Medical Team")}


def ensure_ops_accounts():
    """v0.8: operational transfer-module demo accounts, added to existing databases too (same demo password as the hospital's coordinator)."""
    if not config.SEED_DEMO_USERS:
        return 0
    added = 0
    with transaction() as s:
        for h in s.execute(select(Hospital).order_by(Hospital.id)).scalars():
            ref = s.get(Account, f"{h.id.lower()}-coordinator")
            if not ref:
                continue
            for suffix, (role, title) in OPS_ACCOUNTS.items():
                name = f"{h.id.lower()}-{suffix}"
                if not s.get(Account, name):
                    s.add(Account(username=name, display_name=f"{title} · {h.short_name}", role=role, hospital_id=h.id,
                                  password_hash=ref.password_hash, must_change_password=False, created_at=utcnow()))
                    added += 1
    return added


def link_demo_operations():
    """Create distinct synthetic employee records for known operational demo accounts only.
    Never guess the identity of a custom or unlinked account.
    """
    from .security import OP_JOB
    from .db import lock_hospitals
    if not config.SEED_DEMO_USERS: return 0
    n=0
    with transaction() as s:
        for h in s.scalars(select(Hospital).order_by(Hospital.id)).all():
            lock_hospitals(s,h.id)
            for role,title in OP_JOB.items():
                name=f"{h.id.lower()}-{role.replace('_','-')}"
                a=s.get(Account,name)
                if not a or a.staff_id or a.role!=role or a.hospital_id!=h.id: continue
                code=f"{h.id}-OP-{role.upper().replace('_','-')}"
                st=s.scalars(select(Staff).where(Staff.code==code)).first()
                if not st:
                    st=Staff(hospital_id=h.id,code=code,employee_no=f"{h.id}-OP-{list(OP_JOB).index(role)+1:02d}",display_name=f"{title} · {h.short_name}",
                             role="other",job_title=title,active=True,on_shift=True,certifications=[])
                    s.add(st);s.flush()
                if s.scalars(select(Account).where(Account.staff_id==st.id)).first():
                    raise RuntimeError(f"Operational identity already linked: {code}")
                a.staff_id=st.id; n+=1
                audit(s,"system","demo_staff_linked",name,code,hospital_id=h.id)
    return n


def seed():
    if is_seeded():
        return None
    rng = random.Random(2026)
    reg = json.loads((config.SEED_DATA / "hospitals.json").read_text())
    E = "E002"
    cap = {r["hospital_id"]: r for r in _csv("hospital_capacity")}
    dec = {(r["hospital_id"], r["department"]): r for r in _csv("decision_capacity") if r["episode_id"] == E}
    res = {r["hospital_id"]: r for r in _csv("decision_resources") if r["episode_id"] == E}
    hist = [r for r in _csv("model2_history") if r["episode_id"] == E]
    decision_day = max(r["date"] for r in hist)
    hist = [r for r in hist if r["date"] < decision_day]
    capab = {}
    for r in _csv("hospital_capabilities"):
        capab.setdefault(r["hospital_id"], []).append(r["specialty"])
    ambs = [r for r in _csv("ambulances") if r["episode_id"] == E]
    routes = {(r["origin_id"], r["destination_id"]): float(r["estimated_drive_minutes"]) for r in _csv("scenario_routes") if r["episode_id"] == E}
    now, t = utcnow(), today()
    shift = (t - timedelta(days=1)) - max(__import__("datetime").date.fromisoformat(r["date"]) for r in hist)

    def plan(h):
        """Return per-department counts and equipment for a registry entry."""
        kind, src = h["profile"].split(":")
        r = res[src]
        out = {}
        for k in ("general", "icu"):
            d = dec[(src, k)]
            phys, staffed, occ = int(d["physical_beds"]), int(d["staffed_beds"]), int(d["occupied_beds"])
            bpn = int(r[f"sim_{k}_beds_per_nurse"])
            if kind == "scaled":
                new_phys = h[f"{k}_physical"]
                nurses = math.floor(new_phys * staffed / phys / bpn)
                new_staffed = nurses * bpn
                occ, phys, staffed = min(new_staffed, round(occ / staffed * new_staffed)), new_phys, new_staffed
            nurses_k = int(r[f"{k}_nurses_on_shift"]) if kind == "E002" else staffed // bpn  # research roster count
            out[k] = {"physical": phys, "staffed": staffed, "occupied": occ, "bpn": bpn, "nurses": nurses_k}
        if kind == "E002":
            out["vent"] = (int(r["ventilators_total"]), int(r["ventilators_operational"]), int(r["ventilators_in_use"]))
            out["iso"] = (int(cap[src]["icu_isolation_beds_total"]), int(r["icu_isolation_beds_in_use"]))
            out["specialties"] = capab[src]
        else:
            src_icu_occ = int(dec[(src, "icu")]["occupied_beds"])
            icu_occ = out["icu"]["occupied"]
            vin = min(h["ventilators_operational"], round(int(r["ventilators_in_use"]) / src_icu_occ * icu_occ))
            iin = min(h["isolation_beds"], icu_occ, round(int(r["icu_isolation_beds_in_use"]) / src_icu_occ * icu_occ))
            out["vent"] = (h["ventilators"], h["ventilators_operational"], vin)
            out["iso"] = (h["isolation_beds"], iin)
            out["specialties"] = h["specialties"]
        return src, kind, out

    # Real de-identified NHAMCS 2022 adult ED encounters, split by recorded triage acuity (no record used twice).
    records = clinical.load_records()
    rng.shuffle(records)
    pools = {"icu": [r for r in records if r["acuity"] <= 2], "general": [r for r in records if 2 <= r["acuity"] <= 4],
             "waiting": [r for r in records if r["acuity"] >= 2]}
    used = set()
    mrn_seq = {}

    def next_mrn(hid):
        mrn_seq[hid] = mrn_seq.get(hid, 100000) + 1
        return f"{hid[3:]}{mrn_seq[hid]:07d}"

    def draw(kind):
        pool = pools[kind]
        while pool:
            r = pool.pop()
            if r["source_row"] not in used:
                used.add(r["source_row"]); return r
        raise RuntimeError("NHAMCS seed records exhausted")

    demo_pw = config.DEMO_PASSWORD or ("Demo-" + secrets.token_urlsafe(9))
    admin_pw = config.ADMIN_PASSWORD or demo_pw
    with transaction() as s:
        for k, v in config.DEFAULT_SETTINGS.items():
            s.add(Setting(key=k, value=v))
        plans = {}
        for h in reg["hospitals"]:
            src, kind, p = plan(h)
            plans[h["id"]] = (src, kind, p)
            s.add(Hospital(id=h["id"], name=h["name"], short_name=h["short"], city="Jeddah", latitude=h["lat"],
                           longitude=h["lon"], location_quality=h["location_quality"], identity_type="real_public_reference",
                           data_origin=("Research E002 synthetic profile" if kind == "E002" else
                                        f"Simulated: E002 {src} rates scaled to this hospital"),
                           published_beds=h.get("published_beds"), published_year=h.get("published_year"),
                           source_url=h["source"], active=True, created_at=now))
        s.flush()
        ident = {h["id"]: staffing.IdentityFactory(random.Random(f"staff-{h['id']}"), h["id"], h["short"]) for h in reg["hospitals"]}
        for hid, (src, kind, p) in plans.items():
            for sp in p["specialties"]:
                s.add(Capability(hospital_id=hid, specialty=sp))
            iso_total, iso_used = p["iso"]
            for k in ("general", "icu"):
                q = p[k]
                d = Department(hospital_id=hid, kind=k, name="Adult general ward" if k == "general" else "Adult ICU",
                               beds_per_nurse=q["bpn"], verified_at=now, forecast_dirty=True)
                s.add(d); s.flush()
                per_room = 4 if k == "general" else 1
                beds = []
                for i in range(q["physical"]):
                    if i % per_room == 0:
                        room = Room(department_id=d.id, label=f"{'G' if k == 'general' else 'ICU'}-{i // per_room + 1:03}",
                                    isolation=(k == "icu" and i < iso_total))
                        s.add(room); s.flush()
                    b = Bed(room_id=room.id, label=f"{room.label}-{i % per_room + 1}" if per_room > 1 else room.label, status="available")
                    s.add(b); beds.append((b, room.isolation))
                s.flush()
                nurses = []
                d.nurses_per_shift = max(1, q["nurses"])
                # 24/7 cover with 12-h shifts and 16 shifts per nurse per month needs about 4 nurses per post
                for n in range(max(4, math.ceil(d.nurses_per_shift * 4.1))):
                    x = Staff(hospital_id=hid, department_id=d.id, code=f"{hid}-{k[0].upper()}-RN{n + 1:03}", role="nurse",
                              on_shift=False, **ident[hid].make("nurse", k, n))
                    s.add(x); nurses.append(x)
                for n in range(max(5 if k == "icu" else 6, q["physical"] // 25)):  # enough physicians for a 24/7 rota
                    s.add(Staff(hospital_id=hid, department_id=d.id, code=f"{hid}-{k[0].upper()}-MD{n + 1:03}", role="physician",
                                on_shift=n % 2 == 0, **ident[hid].make("physician", k, n)))
                # Nursing leadership: a head nurse per unit, and one director of nursing per hospital (not on the shift roster)
                s.add(Staff(hospital_id=hid, department_id=d.id, code=f"{hid}-{k[0].upper()}-HN01", role="nurse", on_shift=False,
                            **ident[hid].make("nurse", k, 0, position="head_nurse")))
                if k == "icu":
                    s.add(Staff(hospital_id=hid, department_id=None, code=f"{hid}-DON", role="nurse", on_shift=False,
                                **ident[hid].make("nurse", "general", 0, position="director_of_nursing")))
                s.flush()
                srng = random.Random(f"roster-{hid}-{k}")
                staffing.build_roster(s, d, nurses, srng, *staffing.roster_horizon())
                s.flush()
                staffing.seed_duty_board(s, d, nurses)
                docs_ = staffing.physicians(s, d)
                staffing.build_physician_roster(s, d, docs_, srng, *staffing.roster_horizon())
                s.flush()
                on_ = {x.id for x in staffing.physicians_on_duty(s, d)}
                for x in docs_:
                    x.on_shift = x.id in on_
                staffing.build_oncall(s, d, *staffing.roster_horizon())
                _sample_schedule(s, d, nurses, srng, now)
                # Seed census: one synthetic patient per occupied bed.
                iso_beds = [b for b, iso in beds if iso]
                other = [b for b, iso in beds if not iso]
                need_iso = iso_used if k == "icu" else 0
                chosen = iso_beds[:need_iso] + (other + iso_beds[need_iso:])[: q["occupied"] - need_iso]
                specs = [x for x in (ICU_SPECIALTIES if k == "icu" else GEN_SPECIALTIES) if x in p["specialties"]] or p["specialties"]
                p[f"{k}_census"] = []
                for j, b in enumerate(chosen):
                    pid = "P-" + secrets.token_hex(5)
                    rec = draw("icu" if k == "icu" else "general")
                    admitted = now - timedelta(hours=rng.randint(2, 140))
                    pt = Patient(id=pid, mrn=next_mrn(hid), hospital_id=hid, age=rec["age"],
                                 sex="Female", status="admitted", department_kind=k,
                                 specialty=rng.choice(specs), needs_isolation=(k == "icu" and j < need_iso), seed_census=True,
                                 created_at=admitted, admitted_at=admitted, created_by="seed")
                    clinical.apply_record(pt, rec, rng)
                    pt._rec = rec
                    s.add(pt); s.flush()
                    b.status, b.patient_id = "occupied", pid
                    p[f"{k}_census"].append((pt, b))
            vt, vop, vin = p["vent"]
            vents = []
            for n in range(vt):
                v = Ventilator(hospital_id=hid, code=f"{hid}-VENT-{n + 1:02}", status="operational" if n < vop else "maintenance")
                s.add(v); vents.append(v)
            s.flush()
            icu_census = p["icu_census"]
            for j, (pt, b) in enumerate(icu_census):
                v = None
                if j < vin:
                    v = vents[j]; v.patient_id = pt.id; pt.needs_vent = True
                s.add(Allocation(patient_id=pt.id, hospital_id=hid, bed_id=b.id, ventilator_id=v.id if v else None,
                                 started_at=pt.admitted_at, start_reason="seed_census"))
            for pt, b in p["general_census"]:
                s.add(Allocation(patient_id=pt.id, hospital_id=hid, bed_id=b.id, started_at=pt.admitted_at, start_reason="seed_census"))
            # Nurse assignment (blocks of beds per on-shift nurse) and the generated clinical course for every inpatient.
            buffers = {"vitals": [], "admins": [], "labs": [], "orders": [], "io": []}
            for k in ("general", "icu"):
                d = s.execute(select(Department).where(Department.hospital_id == hid, Department.kind == k)).scalar_one()
                docs = s.execute(select(Staff).where(Staff.department_id == d.id, Staff.role == "physician").order_by(Staff.code)).scalars().all()
                census = sorted(p[f"{k}_census"], key=lambda x: x[1].id)
                block = max(1, -(-len(census) // max(1, len(docs))))
                for j, (pt, b) in enumerate(census):
                    doc = docs[min(len(docs) - 1, j // block)] if docs else None  # attending consultant team by bed block
                    pt.attending_staff_id = doc.id if doc else None
                    # every inpatient arrives with a triage level (Model 1 on the source record): later only reassessments
                    a = clinical.seed_arrival_triage(pt, pt._rec, workflow.model_id(pt.id), doc.display_name if doc else None,
                                                     pt.admitted_at - timedelta(hours=2))
                    if a is not None:
                        s.add(a)
                s.flush()
                assignments.apply(s, assignments.suggest(s, d, keep_continuity=False))  # charge-nurse style assignment
                for j, (pt, b) in enumerate(census):
                    clinical.generate_course(s, pt, pt._rec, rng, k, pt.needs_vent, now, buffers)
            # Outpatient clinics today: appointments with this hospital's physicians.
            _seed_clinics(s, hid, rng, draw, next_mrn, now)
            # Emergency department: patients registered and waiting for triage (arrival vitals from the source record).
            for w in range(rng.randint(4, 7)):
                rec = draw("waiting")
                arrived = now - timedelta(minutes=rng.randint(5, 150))
                pt = Patient(id="P-" + secrets.token_hex(5), mrn=next_mrn(hid), hospital_id=hid, age=rec["age"],
                             sex="Female", status="waiting", created_at=arrived, created_by="seed")
                clinical.apply_record(pt, rec, rng)
                s.add(pt); s.flush()
                v = {"hr": rec["hr"], "sbp": rec["sbp"], "dbp": rec["dbp"], "rr": rec["rr"], "spo2": rec["spo2"], "temp": rec["temp"],
                     "on_oxygen": False, "consciousness": "alert", "pain": rec["pain"]}
                s.add(VitalSign(patient_id=pt.id, taken_at=arrived, **v, news2=clinical.news2(v), recorded_by="triage", source="source_record"))
            clinical.flush(s, buffers)
            # Ambulances
            if kind == "E002":
                for a in [a for a in ambs if a["hospital_id"] == hid]:
                    s.add(Ambulance(id=a["ambulance_id"].replace("E002-", ""), hospital_id=hid, call_sign=a["ambulance_id"][-5:],
                                    advanced=a["advanced_transport"] == "1", vent_capable=a["ventilator_capable"] == "1",
                                    isolation_capable=a["isolation_capable"] == "1",
                                    status="available" if a["available"] == "1" else "out_of_service"))
            else:
                n_amb = next(h for h in reg["hospitals"] if h["id"] == hid)["ambulances"]
                for n in range(n_amb):
                    full = n == 0
                    s.add(Ambulance(id=f"{hid}-AMB{n + 1:02}", hospital_id=hid, call_sign=f"AMB{n + 1:02}", advanced=n < 2,
                                    vent_capable=full, isolation_capable=full, status="available"))
            # Seed history (synthetic, shifted to end yesterday)
            for r in hist:
                if r["hospital_id"] != src:
                    continue
                k = r["department"]
                st, oc = int(r["staffed_beds"]), int(r["occupied_beds"])
                if kind == "scaled":
                    base = dec[(src, k)]
                    st2 = round(p[k]["staffed"] * st / int(base["staffed_beds"]))
                    oc, st = min(round(oc / st * st2) if st else 0, max(st2, 0)), st2
                day = __import__("datetime").date.fromisoformat(r["date"]) + shift
                s.add(Snapshot(hospital_id=hid, kind=k, day=day, staffed=st, occupied=oc, source="synthetic_seed", updated_at=now))
        s.flush()
        ids = list(plans)
        names = {h["id"]: h["short"] for h in reg["hospitals"]}
        coords = {h["id"]: (h["lat"], h["lon"]) for h in reg["hospitals"]}
        for a in ids:
            for b in ids:
                if a != b:
                    m = routes.get((a, b))
                    s.add(Route(origin=a, destination=b, minutes=m if m else estimated_minutes(coords[a], coords[b]),
                                source="research_E002" if m else "estimated_from_coordinates"))
        for hid in ids:
            touch(s, hid)  # today's live snapshot from the real inventory
        # Accounts
        s.add(Account(username="admin", display_name="System administrator", role="admin", hospital_id=None,
                      password_hash=hash_password(admin_pw), must_change_password=False, created_at=now))
        if config.SEED_DEMO_USERS:
            s.add(Account(username="regional", display_name="Regional coordinator", role="regional", hospital_id=None,
                          password_hash=hash_password(demo_pw), must_change_password=False, created_at=now))
            for hid in ids:
                ward_rn = s.execute(select(Staff.id).where(Staff.code == f"{hid}-G-RN001")).scalar_one_or_none()
                icu_rn = s.execute(select(Staff.id).where(Staff.code == f"{hid}-I-RN001")).scalar_one_or_none()
                s.add(Account(username=f"{hid.lower()}-icu-nurse", display_name=f"ICU Nurse · {names[hid]}", role="nurse", hospital_id=hid,
                              staff_id=icu_rn, password_hash=hash_password(demo_pw), must_change_password=False, created_at=now))
                ward_md = s.execute(select(Staff.id).where(Staff.code == f"{hid}-G-MD001")).scalar_one_or_none()
                for role in config.HOSPITAL_ROLES:
                    s.add(Account(staff_id=ward_rn if role == "nurse" else ward_md if role == "clinician" else None, username=f"{hid.lower()}-{role}", display_name=f"{ {'nurse':'Nurse','clinician':'Clinician','manager':'Hospital Manager','coordinator':'Transfer Coordinator'}[role]} · {names[hid]}", role=role,
                                  hospital_id=hid, password_hash=hash_password(demo_pw), must_change_password=False, created_at=now))
                # Leadership and ICU physician accounts, each linked to a real staff record
                charge = s.execute(select(Staff.id).join(Department, Department.id == Staff.department_id).where(
                    Department.hospital_id == hid, Department.kind == "general", Staff.position == "charge_nurse")
                    .order_by(Staff.on_shift.desc(), Staff.code)).scalars().first()
                extra = [("charge-nurse", "nurse", charge), ("head-nurse", "nurse", f"{hid}-G-HN01"), ("icu-head-nurse", "nurse", f"{hid}-I-HN01"),
                         ("cno", "nurse", f"{hid}-DON"), ("icu-clinician", "clinician", f"{hid}-I-MD001")]
                for suffix, role, ref in extra:
                    sid = ref if isinstance(ref, int) else s.execute(select(Staff.id).where(Staff.code == ref)).scalar_one_or_none()
                    s.add(Account(staff_id=sid, username=f"{hid.lower()}-{suffix}", display_name=suffix, role=role, hospital_id=hid,
                                  password_hash=hash_password(demo_pw), must_change_password=False, created_at=now))
        s.flush()
        for a in s.execute(select(Account).where(Account.staff_id.is_not(None))).scalars():
            staffing.sync_account(s, s.get(Staff, a.staff_id))
        s.add(Meta(key="seeded_at", value=now.isoformat()))
        s.add(Meta(key="duty_board_shift", value="%s-%s" % staffing.current_shift()))
        s.add(Meta(key="seed_scenario", value="Capacity: research E002 scenario shifted to current dates. Patients: NHAMCS 2022 de-identified ED visits (identities generated)."))
        s.add(Meta(key="version", value=config.VERSION))
        audit(s, "system", "seeded", "network", f"{len(ids)} hospitals", hospital_id=None)
    creds = None
    if not config.DEMO_PASSWORD or not config.ADMIN_PASSWORD:
        config.RUNTIME.mkdir(parents=True, exist_ok=True)
        creds = config.RUNTIME / "initial_credentials.txt"
        creds.write_text(f"EpiLoad initial credentials (generated {now.isoformat()})\nadmin password: {admin_pw}\n"
                         + (f"demo accounts (regional, jedNN-nurse/clinician/manager/coordinator) password: {demo_pw}\n" if config.SEED_DEMO_USERS else "")
                         + "Change or delete this file after first use.\n")
        os.chmod(creds, 0o600)
    return creds
