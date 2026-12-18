"""Model 2 service: cached forecasts + alert state machine.

The frozen adapter (frozen/models.py -> forecast) is called unchanged with the last 14 daily snapshots.
Results are stored in forecast_run; API reads the cache (fast, consistent). Forecasts are recomputed when a
department is marked dirty by an inventory transaction, when the cache is older than forecast_refresh_hours,
or on manual request. Alerts: at most one open alert per hospital/department (deduplication); level changes
escalate/de-escalate it; normal closes it. Actual capacity alerts never depend on the model."""
import hashlib, json, logging
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from .db import utcnow, aware, today
from .tables import Department, Snapshot, ForecastRun, Alert, Hospital
from .inventory import dept_state, setting
from . import frozen_models as fm

log = logging.getLogger("epiload.forecast")
LEVEL_RANK = {"normal": 0, "watch": 1, "warning": 2, "stale": 2, "high_actual": 3, "critical_actual": 4}


def compute(s: Session, d: Department, trigger: str) -> ForecastRun:
    st = dept_state(s, d)
    recs = s.execute(select(Snapshot).where(Snapshot.hospital_id == d.hospital_id, Snapshot.kind == d.kind)
                     .order_by(Snapshot.day.desc()).limit(14)).scalars().all()[::-1]
    records = [{"day": r.day.isoformat(), "staffed": r.staffed, "occupied": r.occupied} for r in recs]
    h = hashlib.sha256(json.dumps(records).encode()).hexdigest()
    if st["stale"]:
        result = {"status": "Unavailable", "reason": "Capacity not verified recently; confirm current data"}
    elif not recs or recs[-1].day != today():
        result = {"status": "Unavailable", "reason": "No observation for today"}
    else:
        try:
            result = fm.forecast(d.kind, records, hospital_id=d.hospital_id)
        except Exception:
            log.exception("Forecast failed for %s/%s", d.hospital_id, d.kind)
            result = {"status": "Unavailable", "reason": "Forecast inference failed; use verified current capacity", "retry_inference": True}
    result["model_version"] = fm.selected.M2
    result["input_sources"] = sorted({r.source for r in recs})
    run = ForecastRun(hospital_id=d.hospital_id, kind=d.kind, computed_at=utcnow(), trigger=trigger, status=result["status"],
                      input_last_day=recs[-1].day if recs else None, input_hash=h, result=result)
    s.add(run)
    d.forecast_dirty = bool(result.get("retry_inference"))  # retry a transient inference failure on the next scheduler tick
    s.flush()
    evaluate_alert(s, d, st, result)
    return run


def latest(s: Session, hospital_id: str, kind: str) -> ForecastRun | None:
    return s.execute(select(ForecastRun).where(ForecastRun.hospital_id == hospital_id, ForecastRun.kind == kind)
                     .order_by(ForecastRun.computed_at.desc(), ForecastRun.id.desc()).limit(1)).scalar_one_or_none()


def usable(s: Session, hospital_id: str, kind: str) -> dict:
    """Forecast for decisions: unavailable if missing or older than forecast_max_age_hours."""
    r = latest(s, hospital_id, kind)
    if not r:
        return {"status": "Unavailable", "reason": "No forecast computed yet"}
    age = (utcnow() - aware(r.computed_at)).total_seconds() / 3600
    out = {**r.result, "computed_at": aware(r.computed_at).isoformat(), "age_hours": round(age, 2), "run_id": r.id,
           "trigger": r.trigger}
    if r.result.get("model_version") != fm.selected.M2:
        return {"status":"Unavailable","reason":"Legacy forecast or unavailable model; recompute selected version"}
    if age > setting(s, "forecast_max_age_hours"):
        return {"status": "Unavailable", "reason": "Cached forecast too old", "computed_at": out["computed_at"]}
    if r.status != "Unavailable":
        d = s.execute(select(Department).where(Department.hospital_id == hospital_id, Department.kind == kind)).scalar_one_or_none()
        if not d or dept_state(s, d)["stale"]:
            return {"status": "Unavailable", "reason": "Capacity requires verification", "computed_at": out["computed_at"]}
        recs = s.execute(select(Snapshot).where(Snapshot.hospital_id == hospital_id, Snapshot.kind == kind)
                         .order_by(Snapshot.day.desc()).limit(14)).scalars().all()[::-1]
        records = [{"day": x.day.isoformat(), "staffed": x.staffed, "occupied": x.occupied} for x in recs]
        if len(recs) != 14 or recs[-1].day != today() or hashlib.sha256(json.dumps(records).encode()).hexdigest() != r.input_hash:
            return {"status": "Unavailable", "reason": "Forecast inputs changed or are incomplete; refresh required", "computed_at": out["computed_at"]}
    return out


def for_ranking(s: Session, hospital_id: str, kind: str) -> dict:
    """Use a cached forecast only if its 14-day input is still the current history.

    An inventory edit can change today's snapshot before the scheduler refreshes
    the cached forecast. Do not assign a pressure score using the old input.
    Reservation-only edits do not invalidate an unchanged occupancy history.
    """
    result = usable(s, hospital_id, kind)
    if result.get("status") == "Unavailable":
        return result
    run = latest(s, hospital_id, kind)
    recs = s.execute(select(Snapshot).where(Snapshot.hospital_id == hospital_id, Snapshot.kind == kind)
                     .order_by(Snapshot.day.desc()).limit(14)).scalars().all()[::-1]
    records = [{"day": r.day.isoformat(), "staffed": r.staffed, "occupied": r.occupied} for r in recs]
    fingerprint = hashlib.sha256(json.dumps(records).encode()).hexdigest()
    if not run or len(recs) != 14 or recs[-1].day != today() or fingerprint != run.input_hash:
        return {"status": "Unavailable", "reason": "Forecast inputs changed or are incomplete; refresh required",
                "computed_at": result.get("computed_at")}
    # Match the research ranking policy: the independently fitted peak and the
    # maximum daily forecast may differ. Preserve raw model outputs in the DB.
    from math import isfinite
    peak, daily_max = result.get("peak"), result.get("max_daily")
    if not all(isinstance(v, (int, float)) and isfinite(v) for v in (peak, daily_max)):
        return {"status": "Unavailable", "reason": "Incomplete or nonfinite pressure estimate",
                "computed_at": result.get("computed_at")}
    return {**result, "peak": max(peak, daily_max)}


def evaluate_alert(s: Session, d: Department, st: dict, result: dict):
    actual = st["actual_status"]
    if st["stale"]:
        level, basis, msg = "stale", "data_quality", "Capacity data not verified within the configured window. Verify before relying on availability."
    elif actual in ("critical_actual", "high_actual"):
        level, basis = actual, "actual"
        msg = f"Actual occupancy {st['occupied']}/{st['staffed']} staffed beds ({st['rate'] if st['rate'] is not None else '—'}%)."
    elif result.get("status") in ("Warning", "Watch"):
        level, basis = result["status"].lower(), "forecast"
        msg = f"Model 2 {result['status']}: predicted weekly peak {result.get('peak')}% (advisory, not a confirmed shortage)."
    else:
        level, basis, msg = "normal", "", ""
    open_ = s.execute(select(Alert).where(Alert.hospital_id == d.hospital_id, Alert.kind == d.kind, Alert.closed_at.is_(None))).scalar_one_or_none()
    now = utcnow()
    if level == "normal":
        if open_:
            open_.closed_at = now
        return
    if open_ is None:
        s.add(Alert(hospital_id=d.hospital_id, kind=d.kind, level=level, basis=basis, message=msg, opened_at=now,
                    escalated_at=now, last_seen_at=now, notifications=1))
        return
    open_.last_seen_at = now
    if level != open_.level:
        if LEVEL_RANK[level] > LEVEL_RANK[open_.level]:  # escalation re-notifies; de-escalation does not
            open_.notifications += 1
            open_.acknowledged_by = open_.acknowledged_at = None
            open_.escalated_at = now
        open_.level, open_.basis = level, basis
    open_.message = msg


def refresh_due(s: Session, trigger="scheduler", force=False, hospital_id=None) -> int:
    n, every = 0, setting(s, "forecast_refresh_hours")
    q = select(Department).join(Hospital, Hospital.id == Department.hospital_id).where(Hospital.active.is_(True))
    if hospital_id:
        q = q.where(Department.hospital_id == hospital_id)
    for d in s.execute(q).scalars().all():
        r = latest(s, d.hospital_id, d.kind)
        old = r is None or r.result.get("model_version") != fm.selected.M2 or (utcnow() - aware(r.computed_at)) > timedelta(hours=every)
        if force or d.forecast_dirty or old:
            compute(s, d, trigger if not d.forecast_dirty else "inventory_change" if trigger == "scheduler" else trigger)
            n += 1
        else:  # still re-check alerts (staleness is time-based)
            st = dept_state(s, d)
            evaluate_alert(s, d, st, r.result)
    return n


def comparison(s: Session, hospital_id: str, kind: str, days: int = 14) -> list[dict]:
    """Historical forecast vs actual: for each past day, the day-1 prediction made the previous day."""
    snaps = {r.day: r for r in s.execute(select(Snapshot).where(Snapshot.hospital_id == hospital_id, Snapshot.kind == kind)
                                         .order_by(Snapshot.day.desc()).limit(days)).scalars()}
    out = []
    runs = s.execute(select(ForecastRun).where(ForecastRun.hospital_id == hospital_id, ForecastRun.kind == kind,
                                               ForecastRun.status != "Unavailable").order_by(ForecastRun.computed_at)).scalars().all()
    last_per_day = {}
    for r in runs:
        if r.input_last_day:
            last_per_day[r.input_last_day] = r
    for day, snap in sorted(snaps.items()):
        prev = last_per_day.get(day - timedelta(days=1))
        if prev and prev.result.get("daily"):
            pred = prev.result["daily"][0]["rate"]
            actual = round(100 * snap.occupied / snap.staffed, 2) if snap.staffed else None
            out.append({"day": day.isoformat(), "predicted_rate": pred, "actual_rate": actual,
                        "error_pp": round(actual - pred, 2) if actual is not None else None, "actual_source": snap.source})
    return out
