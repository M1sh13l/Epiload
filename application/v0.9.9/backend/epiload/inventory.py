"""Live inventory: the database is the single source of truth. Model 2 never writes here."""
from datetime import timedelta
from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session
from .db import utcnow, aware, today
from .tables import (Department, Room, Bed, Staff, Ventilator, Ambulance, Transfer, Snapshot, Setting, Audit, Hospital,
                     Capability, Route)
from . import config


def setting(s: Session, key: str) -> float:
    row = s.get(Setting, key)
    return row.value if row else config.DEFAULT_SETTINGS[key]


def audit(s: Session, user, event: str, entity: str, detail="", hospital_id=None):
    s.add(Audit(at=utcnow(), actor=getattr(user, "username", user) or "system",
                hospital_id=hospital_id if hospital_id is not None else getattr(user, "hospital_id", None),
                event=event, entity=str(entity)[:80], detail=str(detail)[:1000]))


def department(s: Session, hospital_id: str, kind: str) -> Department:
    d = s.execute(select(Department).where(Department.hospital_id == hospital_id, Department.kind == kind)).scalar_one_or_none()
    if d is None:
        from .security import fail
        fail(404, f"{hospital_id} has no {kind} department")
    return d


def dept_state(s: Session, d: Department) -> dict:
    counts = dict(s.execute(select(Bed.status, func.count()).join(Room, Room.id == Bed.room_id)
                            .where(Room.department_id == d.id).group_by(Bed.status)).all())
    iso_free = s.execute(select(func.count()).select_from(Bed).join(Room, Room.id == Bed.room_id)
                         .where(Room.department_id == d.id, Room.isolation.is_(True), Bed.status == "available")).scalar()
    iso_total = s.execute(select(func.count()).select_from(Bed).join(Room, Room.id == Bed.room_id)
                          .where(Room.department_id == d.id, Room.isolation.is_(True), Bed.status != "out_of_service")).scalar()
    nurses = s.execute(select(func.count()).select_from(Staff).where(
        Staff.department_id == d.id, Staff.role == "nurse", Staff.on_shift.is_(True), Staff.active.is_(True))).scalar()
    physical = sum(counts.values())
    in_service = physical - counts.get("out_of_service", 0)
    staffed = min(in_service, nurses * d.beds_per_nurse)
    occupied, reserved = counts.get("occupied", 0), counts.get("reserved", 0)
    stale_after = setting(s, "stale_hours")
    age_h = (utcnow() - aware(d.verified_at)).total_seconds() / 3600
    return {"id": d.id, "kind": d.kind, "name": d.name, "physical": physical, "in_service": in_service,
            "out_of_service": counts.get("out_of_service", 0), "nurses_on_shift": nurses,
            "beds_per_nurse": d.beds_per_nurse, "staffed": staffed, "occupied": occupied, "reserved": reserved,
            "available": min(counts.get("available", 0), max(0, staffed - occupied - reserved)), "free_physical": counts.get("available", 0),
            "isolation_total": iso_total, "isolation_free": iso_free,
            "rate": round(100 * occupied / staffed, 2) if staffed else None,
            "verified_at": aware(d.verified_at).isoformat(), "stale": age_h > stale_after,
            "actual_status": actual_status(staffed, occupied)}


def actual_status(staffed: int, occupied: int) -> str:
    """Actual capacity status, independent of any model."""
    if staffed == 0 or occupied >= staffed:
        return "critical_actual"
    if 100 * occupied / staffed >= 90:
        return "high_actual"
    return "normal"


def vent_state(s: Session, hospital_id: str) -> dict:
    rows = s.execute(select(Ventilator.status, Ventilator.patient_id, Ventilator.reserved_transfer_id)
                     .where(Ventilator.hospital_id == hospital_id)).all()
    op = [r for r in rows if r.status == "operational"]
    in_use = sum(1 for r in rows if r.patient_id)
    reserved = sum(1 for r in rows if r.reserved_transfer_id)
    free = sum(1 for r in op if not r.patient_id and not r.reserved_transfer_id)
    return {"total": len(rows), "operational": len(op), "maintenance": len(rows) - len(op), "in_use": in_use,
            "reserved": reserved, "available": free}


def ambulance_state(s: Session, hospital_id: str) -> dict:
    rows = dict(s.execute(select(Ambulance.status, func.count()).where(Ambulance.hospital_id == hospital_id)
                          .group_by(Ambulance.status)).all())
    return {"total": sum(rows.values()), "available": rows.get("available", 0), "by_status": rows}


def hospital_summary(s: Session, h: Hospital) -> dict:
    deps = {d.kind: dept_state(s, d) for d in s.execute(select(Department).where(Department.hospital_id == h.id)).scalars()}
    return {"id": h.id, "name": h.name, "short_name": h.short_name, "latitude": h.latitude, "longitude": h.longitude,
            "identity_type": h.identity_type, "data_origin": h.data_origin, "active": h.active,
            "location_quality": h.location_quality, "published_beds": h.published_beds, "published_year": h.published_year,
            "source_url": h.source_url, "departments": deps, "ventilators": vent_state(s, h.id),
            "ambulances": ambulance_state(s, h.id),
            "specialties": sorted(s.execute(select(Capability.specialty).where(Capability.hospital_id == h.id)).scalars())}


def touch(s: Session, hospital_id: str, kind: str | None = None):
    """After any inventory transaction: data is current (verified), today's snapshot is updated, forecast is dirty."""
    q = select(Department).where(Department.hospital_id == hospital_id)
    if kind:
        q = q.where(Department.kind == kind)
    for d in s.execute(q).scalars():
        d.verified_at, d.forecast_dirty = utcnow(), True
        st = dept_state(s, d)
        upsert_snapshot(s, hospital_id, d.kind, today(), st["staffed"], st["occupied"], "live")
        # Overload detection is immediate: actual-capacity alerts are re-evaluated in the same transaction.
        from .forecasting import evaluate_alert, latest
        run = latest(s, hospital_id, d.kind)
        evaluate_alert(s, d, st, run.result if run else {})


def upsert_snapshot(s: Session, hospital_id, kind, day, staffed, occupied, source):
    row = s.get(Snapshot, (hospital_id, kind, day))
    if row:
        row.staffed, row.occupied, row.source, row.updated_at = staffed, occupied, source, utcnow()
    else:
        s.add(Snapshot(hospital_id=hospital_id, kind=kind, day=day, staffed=staffed, occupied=occupied, source=source,
                       updated_at=utcnow()))


def fill_snapshot_gaps(s: Session) -> int:
    """Daily roll-over: ensure every department has a row for every day up to today. Missing past days (server
    was off) are carried forward from the last known observation and labelled so; today uses live inventory."""
    added, t = 0, today()
    for d in s.execute(select(Department)).scalars().all():
        last = s.execute(select(Snapshot).where(Snapshot.hospital_id == d.hospital_id, Snapshot.kind == d.kind)
                         .order_by(Snapshot.day.desc()).limit(1)).scalar_one_or_none()
        if last and last.day >= t:
            continue
        day = (last.day + timedelta(days=1)) if last else t
        while day < t:
            upsert_snapshot(s, d.hospital_id, d.kind, day, last.staffed, last.occupied, "carried_forward")
            day, added = day + timedelta(days=1), added + 1
        st = dept_state(s, d)
        upsert_snapshot(s, d.hospital_id, d.kind, t, st["staffed"], st["occupied"], "live")
        d.forecast_dirty, added = True, added + 1
    return added


def free_bed(s: Session, d: Department, isolation: bool) -> Bed | None:
    q = (select(Bed).join(Room, Room.id == Bed.room_id).where(Room.department_id == d.id, Bed.status == "available"))
    q = q.where(Room.isolation.is_(True)) if isolation else q.order_by(Room.isolation.asc())  # keep isolation rooms free
    return s.execute(q.order_by(Bed.id).limit(1)).scalar_one_or_none()


def free_ventilator(s: Session, hospital_id: str) -> Ventilator | None:
    return s.execute(select(Ventilator).where(Ventilator.hospital_id == hospital_id, Ventilator.status == "operational",
                                              Ventilator.patient_id.is_(None), Ventilator.reserved_transfer_id.is_(None))
                     .order_by(Ventilator.id).limit(1)).scalar_one_or_none()


def compatible_ambulances(s: Session, hospital_id, advanced, vent, iso):
    q = select(Ambulance).where(Ambulance.hospital_id == hospital_id, Ambulance.status == "available")
    if advanced:
        q = q.where(Ambulance.advanced.is_(True))
    if vent:
        q = q.where(Ambulance.vent_capable.is_(True))
    if iso:
        q = q.where(Ambulance.isolation_capable.is_(True))
    return s.execute(q.order_by(Ambulance.id)).scalars().all()


def fit_reasons(s: Session, hospital_id: str, kind: str, specialty: str, vent: bool, iso: bool) -> list[str]:
    """Hard constraints for allocating one tracked patient to this hospital/department right now."""
    h = s.get(Hospital, hospital_id)
    if not h or not h.active:
        return ["Hospital inactive"]
    d = department(s, hospital_id, kind)
    st, reasons = dept_state(s, d), []
    if st["stale"]:
        reasons.append("Stale capacity (verification required)")
    if st["available"] < 1:
        reasons.append("No staffed bed")
    if iso and st["isolation_free"] < 1:
        reasons.append("No isolation bed")
    if not s.get(Capability, (hospital_id, specialty)):
        reasons.append("Specialty unavailable")
    if vent and vent_state(s, hospital_id)["available"] < 1:
        reasons.append("No ventilator")
    return reasons


def route_minutes(s: Session, origin, destination):
    r = s.get(Route, (origin, destination))
    return r.minutes if r else None
