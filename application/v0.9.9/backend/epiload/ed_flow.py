"""Dataset 3 ED aggregate simulation and selected Model 2 inference.

Daily snapshots represent 08:00 Asia/Riyadh (configured local timezone). This
includes an anonymous simulation cohort plus tracked patient encounters at each cutoff.
No ED numbers enter inpatient inventory, transfer ranking or alert creation.
"""
from datetime import datetime, timedelta
import hashlib
import json
import logging
from math import isfinite
import numpy as np
from sqlalchemy import select, func
from . import config
from .db import utcnow, lock_hospitals
from .tables import EDFlowSnapshot, Hospital, Patient, EDReconciliation
from . import ed_encounters
from selected_models.load.model import forecast, ORIGIN

log = logging.getLogger(__name__)
SOURCE = 'synthetic_ed_flow_v1'
EPISODE = 'dataset3-ed-v1'
# Treatment spaces: scenario assumptions, NOT published actual capacity.
# First four from archived research scenario; new sites use explicit assumptions.
CAPACITY = {'JED02': 18, 'JED03': 45, 'JED04': 120, 'JED05': 80,
            'JED06': 45, 'JED07': 50, 'JED08': 70}
# Relative to approximately 3.8 arrivals per space/day in the archived scenarios.
LOAD = {'JED02': .92, 'JED03': .95, 'JED04': 1.02, 'JED05': .96,
        'JED06': 1.12, 'JED07': .83, 'JED08': 1.04}


def observation_day(now=None):
    local = (now or utcnow()).astimezone(config.TIMEZONE)
    return local.date() - timedelta(days=int(local.hour < 8))


def step(hid, day, staffed, occupied, waiting, protected=0):
    """One 24-hour aggregate queue simulation from the preceding 08:00 state.

    Integer arrivals, treatment completions and abandonment. Exits INCLUDE
    abandonment, and waiting patients are never counted as occupied spaces.
    Assumed hourly hazards, not empirically calibrated Saudi ED parameters.
    """
    seed = int.from_bytes(hashlib.sha256(f'{EPISODE}:{hid}:{day}'.encode()).digest()[:8], 'big')
    rng = np.random.default_rng(seed)
    before = occupied + waiting
    effective = staffed - protected
    if not 0 <= effective <= staffed: raise ValueError("Invalid tracked capacity")
    # Anonymous census can move to waiting as protected treatment demand changes.
    waiting += max(0, occupied - effective)
    occupied = min(occupied, effective)
    arrivals = exits = left = 0
    weekday = 1.08 if day.weekday() in (4, 5) else 1.0
    pressure = float(rng.uniform(.80, 1.23)) * weekday * LOAD[hid]
    for hour in range(24):
        clock_hour = (8 + hour) % 24
        multiplier = 1.20 if 10 <= clock_hour < 23 else .76
        a = int(rng.poisson(staffed * 3.8 / 24 * pressure * multiplier))
        # Mean dwell about 4.5h, with longer assumed stay on high-load days.
        completed = int(rng.binomial(occupied, .19 if pressure > 1.12 else .23))
        occupied -= completed
        waiting += a
        accepted = min(waiting, effective - occupied)
        occupied += accepted
        waiting -= accepted
        abandoned = int(rng.binomial(waiting, .16))
        waiting -= abandoned
        arrivals += a
        exits += completed + abandoned
        left += abandoned
    assert before + arrivals - exits == occupied + waiting
    return dict(staffed=staffed, occupied=occupied, waiting=waiting, arrivals=arrivals, exits=exits, left_before=left)


def ensure_history(s, as_of=None):
    """Idempotent initialization and simulated daily rollover; never rewrite history.

    Lock in canonical hospital order. Unknown/new hospitals are unavailable until
    they have a deliberately configured simulation profile (no silent fallback).
    """
    end = as_of or observation_day()
    if end > observation_day():
        raise ValueError('Cannot generate future observations')
    ids = s.scalars(select(Hospital.id).where(Hospital.active.is_(True)).order_by(Hospital.id)).all()
    n = 0
    for hid in ids:
        if hid not in CAPACITY:
            continue
        lock_hospitals(s, hid)
        last = s.scalars(select(EDFlowSnapshot).where(EDFlowSnapshot.hospital_id == hid)
                         .order_by(EDFlowSnapshot.day.desc()).limit(1)).first()
        if last:
            day = last.day + timedelta(days=1)
            rec = s.get(EDReconciliation, (hid,last.day))
            to,tw = (rec.tracked_occupied,rec.tracked_waiting) if rec else (0,0)
            occupied, waiting, cap = last.occupied-to, last.waiting-tw, last.staffed
        else:
            day = end - timedelta(days=20)
            cap = CAPACITY[hid]
            occupied, waiting = round(cap * .65), 0
            to,tw = 0,0
        # Avoid an unbounded scheduler transaction after a very long shutdown.
        if (end - day).days >= 366:
            log.error('ED simulation %s is over a year behind; explicit recovery required', hid)
            continue
        while day <= end:
            d = ed_encounters.interval(s,hid,day)
            to += d['do']; tw += d['dw']
            if not (0 <= to <= cap and tw >= 0): raise ValueError('Invalid tracked ED census')
            row = step(hid, day, cap, occupied, waiting, protected=to)
            occupied, waiting = row['occupied'], row['waiting']
            row.update(occupied=occupied+to,waiting=waiting+tw,arrivals=row['arrivals']+d['arrivals'],exits=row['exits']+d['exits'],left_before=row['left_before']+d['left'])
            s.add(EDReconciliation(hospital_id=hid,day=day,tracked_occupied=to,tracked_waiting=tw))
            s.add(EDFlowSnapshot(hospital_id=hid, day=day, episode_id=EPISODE,
                                 source=SOURCE, updated_at=utcnow(), **row))
            day += timedelta(days=1)
            n += 1
        s.flush()
    return n


def model_record(r):
    # ORIGIN is the frozen model's required simulation contract marker, not a
    # claim these rows were produced by the original finite-patience generator.
    # Actual provenance is separately persisted and exposed as `source`.
    return dict(hospital_id=r.hospital_id, episode_id=r.episode_id, department='ed',
                date=r.day.isoformat(), phase='history', data_origin=ORIGIN,
                staffed=r.staffed, occupied=r.occupied, waiting=r.waiting,
                arrivals_since_previous_snapshot=r.arrivals,
                ed_exits_since_previous_snapshot=r.exits,
                left_before_simulated_treatment=r.left_before)


def view(s, hid):
    from .selected_adapter import M2
    rows = s.scalars(select(EDFlowSnapshot).where(EDFlowSnapshot.hospital_id == hid)
                     .order_by(EDFlowSnapshot.day.desc()).limit(21)).all()[::-1]
    history = [{**{k:v for k,v in model_record(r).items() if k != "data_origin"}, 'day': r.day.isoformat(), 'source': r.source,
                'rate': round(100*r.occupied/r.staffed, 2),
                'available': r.staffed-r.occupied,
                'tracked_occupied': rec.tracked_occupied if (rec:=s.get(EDReconciliation,(hid,r.day))) else 0,
                'tracked_waiting': rec.tracked_waiting if rec else 0} for r in rows]
    # Live view overlays tracked activity since the latest immutable observation.
    queue = s.scalar(select(func.count()).select_from(Patient).where(Patient.hospital_id == hid, Patient.status == 'waiting'))
    out = dict(hospital_id=hid, source=SOURCE, simulation_only=True, transfer_eligible=False,
               automatic_notifications=False, observation_time='08:00', timezone=str(config.TIMEZONE),
               current=history[-1] if history else None, history=history,
               workflow_waiting_status_count=queue, workflow_queue_linked=True, live=ed_encounters.live(s,hid),
               forecast={'status':'Unavailable','reason':'14 consecutive current simulated observations required','model_version':M2})
    recent = rows[-14:]
    if len(recent) != 14 or recent[-1].day != observation_day():
        return out
    for a,b in zip(recent,recent[1:]):
        if b.day-a.day != timedelta(days=1) or a.occupied+a.waiting+b.arrivals-b.exits != b.occupied+b.waiting:
            out['forecast']['reason'] = 'ED history failed continuity or flow-balance validation'
            return out
    if any(r.source != SOURCE or r.episode_id != EPISODE for r in recent):
        out['forecast']['reason'] = 'Unrecognized ED simulation provenance'
        return out
    records = [model_record(r) for r in recent]
    digest = hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
    try:
        f = forecast(records, hospital_id=hid, department='ed', as_of=records[-1]['date'], episode_id=EPISODE)
        if len(f['days']) != 7 or not all(isfinite(x['occupancy_or_demand_pct']) and 0 <= x['occupancy_or_demand_pct'] <= 100.000001 for x in f['days']):
            raise ValueError('Invalid ED prediction')
    except Exception:
        log.exception('ED inference failed for %s', hid)
        out['forecast']['reason'] = 'ED inference unavailable; no substitute prediction'
        return out
    out['forecast'] = {**f, 'model_version': M2, 'input_hash': digest,
                       'input_source': SOURCE, 'computed_at': utcnow().isoformat()}
    return out
