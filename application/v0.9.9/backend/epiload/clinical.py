"""Nursing / charting domain: NEWS2, medication schedule (MAR), tasks, labs, intake-output, nurse assignment,
and seeding of patient clinical profiles from real de-identified NHAMCS 2022 encounters.

Provenance (stored per row): arrival vitals, age, sex, complaint, chronic conditions, EMS arrival and triage acuity are
taken from the NHAMCS record (source='source_record'). Names, national IDs, allergies, later vitals, medication orders,
lab results and intake/output are generated (source='generated') because de-identified data does not contain them."""
import csv, gzip, json, math, random, uuid
from datetime import datetime, timedelta, date
from sqlalchemy import select, func, update, insert
from sqlalchemy.orm import Session
from . import config
from .db import utcnow, aware
from .tables import (Patient, Staff, Department, VitalSign, MedOrder, MedAdmin, ClinicalOrder, LabResult, IntakeOutput, Bed,
                     Room, Allocation)

# ---------------------------------------------------------------- NEWS2 (RCP 2017, SpO2 scale 1)
def _band(v, bands):
    for hi, score in bands:
        if v <= hi:
            return score
    return bands[-1][1]


def news2_parts(v: dict) -> dict:
    p = {}
    if v.get("rr") is not None: p["rr"] = _band(v["rr"], [(8, 3), (11, 1), (20, 0), (24, 2), (999, 3)])
    if v.get("spo2") is not None: p["spo2"] = _band(v["spo2"], [(91, 3), (93, 2), (95, 1), (100, 0)])
    if v.get("on_oxygen") is not None: p["oxygen"] = 2 if v["on_oxygen"] else 0
    if v.get("sbp") is not None: p["sbp"] = _band(v["sbp"], [(90, 3), (100, 2), (110, 1), (219, 0), (999, 3)])
    if v.get("hr") is not None: p["hr"] = _band(v["hr"], [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2), (999, 3)])
    p["consciousness"] = 0 if (v.get("consciousness") or "alert") == "alert" else 3
    if v.get("temp") is not None: p["temp"] = _band(v["temp"], [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1), (99, 2)])
    return p


def news2(v: dict) -> int | None:
    p = news2_parts(v)
    return sum(p.values()) if {"rr", "spo2", "sbp", "hr", "temp", "oxygen"} <= set(p) else None


def news2_risk(score: int | None, parts: dict | None = None) -> str:
    if score is None:
        return "incomplete"
    if score >= 7: return "high"
    if score >= 5: return "medium"
    if parts and any(x == 3 for x in parts.values()): return "low-medium"
    return "low"


def vitals_interval_hours(kind: str, score: int | None) -> float:
    """Observation frequency (RCP NEWS2 guidance, ICU hourly)."""
    if kind == "icu" or (score is not None and score >= 7): return 1
    if score is not None and score >= 5: return 1
    if score is not None and score >= 1: return 4
    return 12 if score == 0 else 4


# ---------------------------------------------------------------- medication schedule
ANCHORS = {24: [9], 12: [9, 21], 8: [6, 14, 22], 6: [0, 6, 12, 18], 4: [2, 6, 10, 14, 18, 22]}


def slots(order: MedOrder, start: datetime, end: datetime) -> list[datetime]:
    if not order.frequency_hours or order.status != "active":
        return []
    tz = config.TIMEZONE
    begin = max(aware(order.start_at), start)
    hours = ANCHORS.get(order.frequency_hours) or list(range(0, 24, order.frequency_hours))
    out, d = [], begin.astimezone(tz).date()
    while True:
        for h in hours:
            t = datetime(d.year, d.month, d.day, h, tzinfo=tz)
            if begin <= t < end:
                out.append(t)
        if datetime(d.year, d.month, d.day, tzinfo=tz) > end:
            break
        d += timedelta(days=1)
    return out


def mar(s: Session, pid: str, now: datetime | None = None, back_h=24, ahead_h=12) -> list[dict]:
    now = now or utcnow()
    orders = s.execute(select(MedOrder).where(MedOrder.patient_id == pid).order_by(MedOrder.id)).scalars().all()
    admins = {}
    if orders:
        for a in s.execute(select(MedAdmin).where(MedAdmin.order_id.in_([o.id for o in orders]))).scalars():
            admins[(a.order_id, aware(a.scheduled_at))] = a
    out = []
    for o in orders:
        doses = []
        for t in slots(o, now - timedelta(hours=back_h), now + timedelta(hours=ahead_h)):
            a = admins.get((o.id, t))
            status = a.action if a else "overdue" if t < now - timedelta(minutes=60) else "due" if t <= now + timedelta(minutes=60) else "upcoming"
            doses.append({"scheduled_at": t.isoformat(), "status": status, "recorded_by": a.recorded_by if a else None,
                          "recorded_at": aware(a.recorded_at).isoformat() if a else None, "reason": a.reason if a else ""})
        prn = [{"scheduled_at": aware(a.scheduled_at).isoformat(), "status": a.action, "recorded_by": a.recorded_by, "reason": a.reason}
               for (oid, _), a in admins.items() if oid == o.id] if not o.frequency_hours else []
        out.append({"id": o.id, "drug": o.drug, "dose": o.dose, "route": o.route, "frequency_hours": o.frequency_hours,
                    "indication": o.indication, "status": o.status, "ordered_by": o.ordered_by, "start_at": aware(o.start_at).isoformat(),
                    "doses": doses, "prn_given": sorted(prn, key=lambda x: x["scheduled_at"])[-5:], "source": o.source})
    return out


# ---------------------------------------------------------------- nurse assignment
def least_loaded_nurse(s: Session, hospital_id: str, kind: str, prefer_staff_id: int | None = None) -> int | None:
    d = s.execute(select(Department).where(Department.hospital_id == hospital_id, Department.kind == kind)).scalar_one()
    nurses = s.execute(select(Staff.id).where(Staff.department_id == d.id, Staff.role == "nurse", Staff.on_shift.is_(True),
                                              Staff.active.is_(True), (Staff.position.is_(None)) | (Staff.position != "charge_nurse"))
                       .order_by(Staff.code)).scalars().all() or s.execute(select(Staff.id).where(
        Staff.department_id == d.id, Staff.role == "nurse", Staff.on_shift.is_(True), Staff.active.is_(True)).order_by(Staff.code)).scalars().all()
    if not nurses:
        return None
    if prefer_staff_id in nurses:
        return prefer_staff_id
    load = dict(s.execute(select(Patient.assigned_staff_id, func.count()).where(Patient.assigned_staff_id.in_(nurses),
                          Patient.status == "admitted").group_by(Patient.assigned_staff_id)).all())
    return min(nurses, key=lambda n: (load.get(n, 0), n))


def on_admitted(s: Session, p: Patient, actor: str, prefer_staff_id: int | None = None):
    """Called when a patient occupies a bed (local admission or transfer arrival)."""
    from . import assignments
    st = s.get(Staff, prefer_staff_id) if prefer_staff_id else None
    p.assigned_staff_id = least_loaded_nurse(s, p.hospital_id, p.department_kind, prefer_staff_id if st and st.role == "nurse" else None)
    doc = p.attending_staff_id if p.attending_staff_id and (a := s.get(Staff, p.attending_staff_id)) and a.hospital_id == p.hospital_id else None
    p.attending_staff_id = doc or assignments.least_loaded_physician(s, p.hospital_id, p.department_kind,
                                                                     prefer_staff_id if st and st.role == "physician" else None)
    now = utcnow()
    s.add(ClinicalOrder(patient_id=p.id, category="nursing", description="Admission nursing assessment & care plan",
                        due_at=now + timedelta(hours=1), status="acknowledged", ordered_by="protocol", ordered_at=now))


def on_left(s: Session, p: Patient, actor: str, reason: str):
    """Discharge or transfer departure: stop medications and open orders; release nurse assignment."""
    now = utcnow()
    s.execute(update(MedOrder).where(MedOrder.patient_id == p.id, MedOrder.status == "active").values(status="stopped"))
    s.execute(update(ClinicalOrder).where(ClinicalOrder.patient_id == p.id, ClinicalOrder.status.in_(("new", "acknowledged")))
              .values(status="cancelled", completed_by=actor, completed_at=now))
    p.assigned_staff_id = None


# ---------------------------------------------------------------- generated identities
MALE = ["Mohammed", "Abdullah", "Ahmed", "Khalid", "Faisal", "Omar", "Saud", "Fahad", "Sultan", "Turki", "Nasser", "Ibrahim", "Yousef", "Hassan",
        "Ali", "Majed", "Bandar", "Saleh", "Hamad", "Abdulrahman", "Abdulaziz", "Mansour", "Waleed", "Ziyad", "Rakan", "Nawaf", "Talal", "Hussain"]
FEMALE = ["Fatimah", "Noura", "Sara", "Aisha", "Maha", "Reem", "Haya", "Lama", "Hessa", "Amal", "Mona", "Dalal", "Abeer", "Nouf", "Asma",
          "Latifa", "Shahad", "Ruba", "Joud", "Layla", "Hind", "Mashael", "Wafa", "Ghadah", "Arwa", "Bayan", "Areej", "Lujain"]
FAMILY = ["Al-Harbi", "Al-Ghamdi", "Al-Zahrani", "Al-Otaibi", "Al-Qahtani", "Al-Shehri", "Al-Malki", "Al-Mutairi", "Al-Dosari", "Al-Shammari",
          "Al-Juhani", "Al-Subaie", "Al-Amri", "Al-Asmari", "Al-Sulami", "Al-Anazi", "Al-Faifi", "Bakr", "Hakami", "Al-Hazmi", "Al-Thaqafi",
          "Al-Johani", "Al-Maliki", "Al-Rashidi", "Al-Saadi", "Al-Baqami", "Al-Shareef", "Al-Hamdan", "Al-Zahrani", "Bawazir"]
BLOOD_TYPES = ["O+", "A+", "B+", "AB+", "O-", "A-", "B-", "AB-"]
BLOOD_WEIGHTS = [48, 24, 17, 4, 4, 2, 0.8, 0.2]  # approximate Saudi ABO/Rh distribution
ALLERGIES = ["Penicillin", "Sulfonamides", "NSAIDs", "Latex", "Iodinated contrast", "Codeine", "Ceftriaxone", "Peanuts"]


def luhn_ok_id(rng: random.Random) -> str:
    """10-digit ID in Saudi format (1 = citizen, 2 = resident) with a valid Luhn check digit. Generated, not real."""
    body = [rng.choice([1, 1, 1, 2])] + [rng.randrange(10) for _ in range(8)]
    total = 0
    for i, dgt in enumerate(body):
        x = dgt * 2 if i % 2 == 0 else dgt
        total += x // 10 + x % 10
    return "".join(map(str, body)) + str((10 - total % 10) % 10)


def valid_national_id(x: str) -> bool:
    if len(x) != 10 or not x.isdigit() or x[0] not in "12":
        return False
    total = 0
    for i, ch in enumerate(x[:9]):
        v = int(ch) * 2 if i % 2 == 0 else int(ch)
        total += v // 10 + v % 10
    return (10 - total % 10) % 10 == int(x[9])


def identity(rng: random.Random, sex: str, age: int) -> dict:
    first = rng.choice(MALE if sex == "Male" else FEMALE)
    father = rng.choice([m for m in MALE if m != first])
    today = date.today()
    dob = date(today.year - age, 1, 1) + timedelta(days=rng.randrange(0, 365))
    if dob > today.replace(year=today.year - age):
        dob = dob.replace(year=dob.year - 1) if not (dob.month == 2 and dob.day == 29) else dob - timedelta(days=366)
    r = rng.random()
    allergies = "NKDA" if r < 0.78 else ", ".join(rng.sample(ALLERGIES, 1 if r < 0.95 else 2))
    out = {"full_name": f"{first} {father} {rng.choice(FAMILY)}", "national_id": luhn_ok_id(rng), "date_of_birth": dob, "allergies": allergies,
           "blood_type": rng.choices(BLOOD_TYPES, BLOOD_WEIGHTS)[0], "phone": f"05{rng.randint(0, 9)}{rng.randint(1000000, 9999999)}",
           "nationality": "Saudi", "pregnancy_status": "not_applicable"}
    if sex == "Female" and age <= 49:
        g = rng.choices([0, 1, 2, 3, 4, 5], [25, 15, 22, 18, 12, 8])[0]
        ab = sum(1 for _ in range(g) if rng.random() < 0.15)
        preg = rng.random() < 0.08
        out.update(pregnancy_status="pregnant" if preg else "not_pregnant", gravida=g + (1 if preg else 0), para=max(0, g - ab), abortions=ab,
                   gestation_weeks=rng.randint(8, 36) if preg else None, breastfeeding=(not preg and g > ab and rng.random() < 0.15))
    return out


def age_from_dob(dob: date) -> int:
    t = date.today()
    return t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))


# ---------------------------------------------------------------- NHAMCS source records
COND_LABEL = {"hypertension": "Hypertension", "diabetes_t1": "Type 1 diabetes", "diabetes_t2": "Type 2 diabetes", "diabetes_unspec": "Diabetes",
              "copd": "COPD", "asthma": "Asthma", "chf": "Heart failure", "cad": "Coronary artery disease", "ckd": "Chronic kidney disease",
              "esrd": "End-stage renal disease", "cancer": "Cancer", "stroke": "Prior stroke", "alzheimers": "Dementia", "depression": "Depression",
              "high_cholesterol": "Hyperlipidaemia", "obesity": "Obesity", "sleep_apnea": "Sleep apnoea", "osteoporosis": "Osteoporosis",
              "pe": "Prior PE", "hiv": "HIV", "substance_abuse": "Substance use disorder"}


def load_records() -> list[dict]:
    with gzip.open(config.SEED_DATA / "nhamcs_2022_adult_test.csv.gz", "rt", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("age", "hr", "sbp", "dbp", "rr", "spo2", "acuity"):
            r[k] = int(float(r[k]))
        r["temp"] = float(r["temp"])
        r["pain"] = int(float(r["pain"])) if r["pain"] not in ("", "nan") else None
        r["conditions"] = [c for c in r["conditions"].split("|") if c]
    return rows


def fall_risk(age: int, conditions: list, complaint: str) -> bool:
    c = complaint.lower()
    return age >= 65 or bool({"stroke", "alzheimers", "osteoporosis"} & set(conditions)) or any(
        w in c for w in ("dizz", "vertigo", "syncope", "faint", "fall", "weakness", "unsteady"))


def apply_record(p: Patient, rec: dict, rng: random.Random):
    ident = identity(rng, rec["sex"] if rec["sex"] in ("Male", "Female") else rng.choice(["Male", "Female"]), rec["age"])
    p.full_name, p.national_id, p.date_of_birth, p.allergies = ident["full_name"], ident["national_id"], ident["date_of_birth"], ident["allergies"]
    p.id_type, p.id_number = "national_id", ident["national_id"]
    for k in ("blood_type", "phone", "nationality", "pregnancy_status", "gravida", "para", "abortions", "gestation_weeks", "breastfeeding"):
        if k in ident:
            setattr(p, k, ident[k])
    rec["pregnant"] = p.pregnancy_status == "pregnant"
    p.age, p.sex = rec["age"], rec["sex"] if rec["sex"] in ("Male", "Female") else "Unknown"
    complaint = rec["complaint"].strip()
    p.diagnosis = complaint[:1].upper() + complaint[1:]
    p.conditions = [COND_LABEL.get(c, c) for c in rec["conditions"]]
    p.fall_risk = fall_risk(rec["age"], rec["conditions"], complaint)
    p.source = f"NHAMCS 2022 ED visit (source row {rec['source_row']}); identity generated"


# ---------------------------------------------------------------- generated clinical course
def _meds_for(rec: dict, kind: str, vent: bool) -> list[tuple]:
    c, comp = set(rec["conditions"]), rec["complaint"].lower()
    m = []
    renal = bool({"ckd", "esrd"} & c)
    m.append(("Heparin", "5,000 units", "SC", 12, "VTE prophylaxis") if renal else ("Enoxaparin", "40 mg", "SC", 24, "VTE prophylaxis"))
    if "hypertension" in c: m.append(("Labetalol", "100 mg", "PO", 12, "Hypertension in pregnancy") if rec.get("pregnant") else ("Amlodipine", "5 mg", "PO", 24, "Hypertension"))
    if "diabetes_t1" in c or ({"diabetes_t2", "diabetes_unspec"} & c and renal): m.append(("Insulin glargine", "12 units", "SC", 24, "Diabetes"))
    elif {"diabetes_t2", "diabetes_unspec"} & c: m.append(("Metformin", "500 mg", "PO", 12, "Type 2 diabetes"))
    if {"copd", "asthma"} & c or "breath" in comp or "wheez" in comp: m.append(("Salbutamol", "2.5 mg", "NEB", 6, "Bronchospasm"))
    if "chf" in c: m.append(("Furosemide", "40 mg", "IV" if kind == "icu" else "PO", 24, "Heart failure"))
    if "cad" in c: m.append(("Aspirin", "81 mg", "PO", 24, "Coronary artery disease"))
    if ("high_cholesterol" in c or "cad" in c) and not rec.get("pregnant"): m.append(("Atorvastatin", "40 mg", "PO", 24, "Hyperlipidaemia"))
    if any(w in comp for w in ("fever", "cough", "urin", "chills", "infect", "sputum")) or rec["temp"] >= 38.0:
        m.append(("Ceftriaxone", "1 g", "IV", 24, "Suspected infection"))
    if (rec["pain"] or 0) >= 4 or "pain" in comp:
        m.append(("Paracetamol", "1 g", "PO" if not vent else "IV", 6, "Pain / fever"))
        m.append(("Morphine", "2 mg", "IV", None, "Severe pain (PRN)"))
    if kind == "icu": m.append(("Pantoprazole", "40 mg", "IV", 24, "Stress ulcer prophylaxis"))
    if "depression" in c: m.append(("Sertraline", "50 mg", "PO", 24, "Depression"))
    return m


def _walk(rng, start, target, n, sd, lo, hi, drift=0.0, integer=True, pull=0.45):
    """Readings after arrival move towards a normal value as treatment takes effect (faster for stable patients)."""
    v, out = float(start), []
    for i in range(n):
        v += pull * (target - v) + rng.gauss(0, sd) + drift
        v = min(hi, max(lo, v))
        out.append(round(v) if integer else round(v, 1))
    return out


LABS = [("WBC", "×10⁹/L", 4.0, 11.0, 7.0, 1.8, 1), ("Haemoglobin", "g/L", 120, 160, 135, 12, 0), ("Platelets", "×10⁹/L", 150, 400, 250, 50, 0),
        ("Sodium", "mmol/L", 135, 145, 139, 2.5, 0), ("Potassium", "mmol/L", 3.5, 5.1, 4.2, 0.35, 1), ("Creatinine", "µmol/L", 53, 106, 80, 14, 0),
        ("Glucose", "mmol/L", 3.9, 7.8, 6.0, 1.0, 1)]


def _flag(v, lo, hi):
    if v < lo: return "LL" if v < lo * 0.8 else "L"
    if v > hi: return "HH" if v > hi * 1.5 else "H"
    return ""


def generate_course(s: Session, p: Patient, rec: dict, rng: random.Random, kind: str, vent: bool, now: datetime, buffers: dict):
    """Arrival vitals from the source record, then a generated course up to now (≤ 48 h shown), MAR for the last 24 h,
    labs, orders and intake/output. Rows are appended to `buffers` for one bulk insert."""
    admitted = aware(p.admitted_at)
    step_h = 2 if kind == "icu" else 4
    start = max(admitted, now - timedelta(hours=48))
    deteriorating = rng.random() < (0.12 if kind == "icu" else 0.07)
    lag = timedelta(minutes=rng.randrange(0, int(step_h * 60 * (1.6 if rng.random() < 0.15 else 0.9))))  # some overdue
    times, t = [], start
    while t <= now - lag:
        times.append(t); t += timedelta(hours=step_h)
    if not times:
        times = [admitted]
    n = len(times)
    d = 1.0 if deteriorating else 0.0
    pull = 0.2 if deteriorating else (0.35 if kind == "icu" else 0.5)
    hr = _walk(rng, rec["hr"], rng.uniform(68, 86), n, 2.5, 35, 180, drift=1.2 * d, pull=pull)
    sbp = _walk(rng, rec["sbp"], rng.uniform(112, 132), n, 4, 70, 220, drift=-1.5 * d, pull=pull)
    dbp = [max(45, min(s_ - 30, round(s_ * 0.62 + rng.gauss(0, 3)))) for s_ in sbp]
    rr = _walk(rng, rec["rr"], rng.uniform(14, 18) if kind == "general" else rng.uniform(15, 19), n, 0.8, 8, 40, drift=0.45 * d, pull=pull)
    spo2 = _walk(rng, max(rec["spo2"], 88), rng.uniform(96, 99), n, 0.6, 80, 100, drift=-0.5 * d, pull=pull)
    temp = _walk(rng, rec["temp"], rng.uniform(36.5, 37.1), n, 0.12, 34.5, 40.5, drift=0.06 * d, integer=False, pull=pull)
    pain0 = rec["pain"] if rec["pain"] is not None else rng.choice([0, 2, 3, 5])
    diabetic = bool({"diabetes_t1", "diabetes_t2", "diabetes_unspec"} & set(rec["conditions"]))
    oxygen = vent or rec["spo2"] < 90 or (("copd" in rec["conditions"]) and rng.random() < 0.3)
    for i, ti in enumerate(times):
        v = {"hr": rec["hr"] if i == 0 and ti == admitted else hr[i], "sbp": rec["sbp"] if i == 0 and ti == admitted else sbp[i],
             "dbp": rec["dbp"] if i == 0 and ti == admitted else dbp[i], "rr": rec["rr"] if i == 0 and ti == admitted else rr[i],
             "spo2": rec["spo2"] if i == 0 and ti == admitted else spo2[i], "temp": rec["temp"] if i == 0 and ti == admitted else temp[i],
             "on_oxygen": oxygen or (deteriorating and i >= n - 2 and spo2[i] < 93),
             "consciousness": "voice" if vent else ("confusion" if deteriorating and i == n - 1 and rng.random() < 0.3 else "alert")}
        v["pain"] = max(0, min(10, round(pain0 - i * 0.6 + rng.gauss(0, 0.8)))) if not vent else None
        v["glucose"] = round(rng.gauss(9.5 if diabetic else 6.2, 2.0 if diabetic else 0.8), 1) if diabetic or i == 0 else None
        buffers["vitals"].append({**v, "patient_id": p.id, "taken_at": ti, "news2": news2(v), "recorded_by": "seed",
                                  "source": "source_record" if i == 0 and ti == admitted else "generated"})
    # Medications (generated from conditions and presenting complaint)
    for drug, dose, route, freq, ind in _meds_for(rec, kind, vent):
        o = MedOrder(patient_id=p.id, drug=drug, dose=dose, route=route, frequency_hours=freq, indication=ind, start_at=admitted,
                     status="active", ordered_by="admitting team", source="generated")
        s.add(o); s.flush()
        late = rng.random() < 0.18
        for sl in slots(o, now - timedelta(hours=24), now):
            if sl > now - timedelta(minutes=150) and late:
                continue  # leave recent doses outstanding → due / overdue on the board
            held = rng.random() < 0.03
            buffers["admins"].append({"order_id": o.id, "scheduled_at": sl, "action": "held" if held else "given",
                                      "reason": "Patient nil by mouth" if held else "", "recorded_at": sl + timedelta(minutes=rng.randrange(0, 40)),
                                      "recorded_by": "seed"})
    # Labs: admission and daily
    c = set(rec["conditions"])
    infect = any(w in rec["complaint"].lower() for w in ("fever", "cough", "urin", "chills", "infect")) or rec["temp"] >= 38
    draws = [admitted] + [datetime.combine((admitted + timedelta(days=k)).astimezone(config.TIMEZONE).date(), datetime.min.time(), config.TIMEZONE)
                          + timedelta(hours=6) for k in range(1, 3)]
    draws = [x for x in draws if x < now]
    for di, when in enumerate(draws):
        for test, unit, lo, hi, mean, sd, dec in LABS:
            m = mean
            if test == "WBC" and infect: m = 14
            if test == "Creatinine" and {"ckd", "esrd"} & c: m = 260 if "esrd" in c else 170
            if test == "Glucose" and {"diabetes_t1", "diabetes_t2", "diabetes_unspec"} & c: m = 11
            if test == "Haemoglobin" and p.sex == "Female": lo, hi, m = 115, 155, 128
            val = round(rng.gauss(m, sd), dec)
            recent = when > now - timedelta(hours=8)
            buffers["labs"].append({"patient_id": p.id, "test": test, "value": val, "unit": unit, "ref_low": lo, "ref_high": hi,
                                    "flag": _flag(val, lo, hi), "resulted_at": when + timedelta(hours=1), "source": "generated",
                                    "acknowledged_by": None if recent and rng.random() < 0.5 else "seed",
                                    "acknowledged_at": None if recent else when + timedelta(hours=2)})
        if infect and di == 0:
            buffers["labs"].append({"patient_id": p.id, "test": "CRP", "value": round(rng.gauss(85, 30)), "unit": "mg/L", "ref_low": 0, "ref_high": 5,
                                    "flag": "H", "resulted_at": when + timedelta(hours=1), "source": "generated", "acknowledged_by": "seed",
                                    "acknowledged_at": when + timedelta(hours=2)})
    # Orders / nursing tasks
    tomorrow6 = datetime.combine((now + timedelta(hours=12)).astimezone(config.TIMEZONE).date(), datetime.min.time(), config.TIMEZONE) + timedelta(hours=6)
    orders = [("lab", "Morning bloods: CBC, U&E, glucose", tomorrow6, "acknowledged")]
    if p.fall_risk: orders.append(("nursing", "Fall-risk precautions check (bed rails, call bell, footwear)", now + timedelta(hours=rng.randrange(-2, 4)), "acknowledged"))
    if "pain" in rec["complaint"].lower(): orders.append(("nursing", "Pain reassessment 1 h after analgesia", now + timedelta(minutes=rng.randrange(-90, 120)), "acknowledged"))
    if rec["injury"] in ("Injury",) and kind == "general": orders.append(("nursing", "Wound dressing change", now + timedelta(hours=rng.randrange(-1, 6)), "acknowledged"))
    if infect: orders.append(("lab", "Blood cultures ×2 before next antibiotic dose", now + timedelta(minutes=rng.randrange(-60, 90)), "new" if rng.random() < 0.5 else "acknowledged"))
    if "breath" in rec["complaint"].lower() or "chest" in rec["complaint"].lower(): orders.append(("imaging", "Chest X-ray (portable)", now + timedelta(hours=1), "new" if rng.random() < 0.4 else "acknowledged"))
    if deteriorating: orders.append(("nursing", "Increase observations to hourly; inform doctor if NEWS2 ≥ 5", now - timedelta(minutes=30), "new"))
    for cat, desc, due, st in orders:
        buffers["orders"].append({"patient_id": p.id, "category": cat, "description": desc, "due_at": due, "status": st,
                                  "ordered_by": "admitting team", "ordered_at": min(now, due) - timedelta(hours=rng.randrange(1, 6)),
                                  "acknowledged_by": "seed" if st == "acknowledged" else None})
    # Intake / output, last 24 h
    t0 = max(admitted, now - timedelta(hours=24))
    for h in range(0, int((now - t0).total_seconds() // 3600), 4):
        at = t0 + timedelta(hours=h)
        if not vent: buffers["io"].append({"patient_id": p.id, "at": at, "direction": "in", "kind": "Oral", "amount_ml": rng.choice([150, 200, 250, 300]), "recorded_by": "seed"})
        if kind == "icu" or "IV" in [m[2] for m in _meds_for(rec, kind, vent)]:
            buffers["io"].append({"patient_id": p.id, "at": at, "direction": "in", "kind": "IV fluid", "amount_ml": rng.choice([250, 300, 350]), "recorded_by": "seed"})
        buffers["io"].append({"patient_id": p.id, "at": at + timedelta(minutes=30), "direction": "out", "kind": "Urine", "amount_ml": rng.choice([200, 250, 300, 350, 400]), "recorded_by": "seed"})


def flush(s: Session, buffers: dict):
    for key, table in (("vitals", VitalSign), ("admins", MedAdmin), ("labs", LabResult), ("orders", ClinicalOrder), ("io", IntakeOutput)):
        rows = buffers[key]
        for i in range(0, len(rows), 5000):
            s.execute(insert(table), rows[i:i + 5000])
        buffers[key] = []


# ---------------------------------------------------------------- pregnancy safety
# Medicines to avoid in pregnancy (teratogenic or fetotoxic). Not exhaustive: a prescribing aid, not a formulary.
PREGNANCY_AVOID = {
    "statin": ("atorvastatin", "simvastatin", "rosuvastatin", "pravastatin"), "warfarin": ("warfarin",),
    "ACE inhibitor": ("lisinopril", "enalapril", "ramipril", "captopril", "perindopril"),
    "angiotensin receptor blocker": ("losartan", "valsartan", "irbesartan", "candesartan", "telmisartan"),
    "retinoid": ("isotretinoin", "acitretin"), "methotrexate": ("methotrexate",), "misoprostol": ("misoprostol",),
    "valproate": ("valproate", "valproic"), "tetracycline": ("doxycycline", "tetracycline", "minocycline"),
    "mycophenolate": ("mycophenolate",), "ribavirin": ("ribavirin",), "leflunomide": ("leflunomide",), "thalidomide": ("thalidomide",),
    "fluoroquinolone": ("ciprofloxacin", "levofloxacin", "moxifloxacin"), "amiodarone": ("amiodarone",),
}
NSAIDS = ("ibuprofen", "naproxen", "diclofenac", "ketorolac", "indomethacin", "celecoxib", "mefenamic")


def pregnancy_conflict(drug: str, p) -> str | None:
    if p.pregnancy_status != "pregnant":
        return None
    d = drug.lower()
    for group, names in PREGNANCY_AVOID.items():
        if any(n in d for n in names):
            return f"{drug} ({group}) should be avoided in pregnancy"
    if any(n in d for n in NSAIDS) and (p.gestation_weeks or 0) >= 20:
        return f"{drug} (NSAID) should be avoided from 20 weeks of pregnancy"
    return None


# ---------------------------------------------------------------- arrival triage for seeded inpatients
_TRIAGE_CACHE: dict | None = None


def seed_triage_results() -> dict:
    """Model 1 outputs precomputed on the seed records by scripts/precompute_triage.py (frozen model, unchanged)."""
    global _TRIAGE_CACHE
    if _TRIAGE_CACHE is None:
        path = config.SEED_DATA / "model1_seed_triage.jsonl.gz"
        _TRIAGE_CACHE = {}
        if path.exists():
            with gzip.open(path, "rt", encoding="utf-8") as f:
                for line in f:
                    row = json.loads(line)
                    if "result" in row:
                        _TRIAGE_CACHE[row["source_row"]] = row["result"]
    return _TRIAGE_CACHE


def seed_arrival_triage(p: Patient, rec: dict, model_pid: str, physician: str | None, at: datetime):
    """The emergency-department triage that preceded this admission: Model 1's result on the source record.
    Legacy synthetic records are kept as historical demo data, with source-record acuity
    and simulated physician confirmation. They are not new selected-model predictions."""
    import copy
    from . import frozen_models as fm
    from .tables import Assessment
    src = seed_triage_results().get(rec["source_row"])
    if src is None:
        return None
    r = copy.deepcopy(src)
    r["screen"]["assessment"]["encounter_id"] = model_pid
    r["screen"]["assessment"]["assessed_at"] = at.isoformat()
    if r.get("intake"):
        r["intake"]["patient_id"] = model_pid
    aid = str(uuid.uuid4())
    r["screen"]["assessment"]["assessment_id"] = aid
    if r["screen"].get("model"):
        r["screen"]["model"]["assessment_id"] = aid
    a = Assessment(id=aid, patient_id=p.id, seq=1, result=r, created_by="seed (ED triage)", created_at=at)
    # Retain pre-existing fictional encounter history, explicitly distinguish it from new inference.
    r["primary_source"] = "legacy_synthetic_seed_not_selected_model"
    r["seed_provenance"] = "Precomputed legacy synthetic intake; confirmed level is a simulated historical chart entry."
    level = max(1, min(5, int(rec["acuity"])))
    a.review = fm.review_triage(r, "DEMO-" + (physician or "physician"), level,
                                "Simulated historical physician-confirmed chart entry (not selected model evaluation).",
                                True, r["screen"]["action"] in ("immediate_escalation", "priority_review"))
    a.reviewed_by = physician or "physician (synthetic seed)"
    a.reviewed_at = at + timedelta(minutes=20)
    return a
