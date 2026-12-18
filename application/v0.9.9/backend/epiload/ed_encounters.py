"""Transactional ED lifecycle, alongside (not replacing) the inpatient allocation service.
The anonymous background cohort is never linked to a named patient. On cutover,
existing waiting patients enter the tracked ledger at the actual migration time.
"""
from datetime import datetime, time, timedelta
from sqlalchemy import select, func
from . import config
from .db import lock_hospitals, utcnow
from .security import fail
from .tables import EDEncounter, EDEncounterEvent, EDReconciliation, EDFlowSnapshot, Patient
from .inventory import audit


def active(s, pid):
    return s.scalars(select(EDEncounter).where(EDEncounter.patient_id == pid, EDEncounter.state != 'closed')).first()


def event(s, e, action, actor, dw, do, at=None):
    s.add(EDEncounterEvent(encounter_id=e.id,hospital_id=e.hospital_id,at=at or utcnow(),action=action,
                           actor=actor,waiting_delta=dw,occupied_delta=do))
    audit(s, actor, 'ed_'+action, e.patient_id, f'encounter={e.id}', hospital_id=e.hospital_id)


def open_encounter(s, p, actor, at=None):
    from .ed_flow import CAPACITY
    if p.hospital_id not in CAPACITY:
        return None  # explicitly no ED scenario configured for this facility
    lock_hospitals(s,p.hospital_id)
    if active(s,p.id):
        fail(409,'Patient already has an active ED encounter')
    if p.status != 'waiting':
        fail(409,'Only a waiting patient can enter ED')
    e=EDEncounter(patient_id=p.id,hospital_id=p.hospital_id,state='waiting',opened_at=at or utcnow())
    s.add(e); s.flush()
    event(s,e,'arrive',actor,1,0,at)
    return e


def backfill(s):
    n=0
    from .ed_flow import CAPACITY
    for hid in sorted(CAPACITY):
        lock_hospitals(s,hid)
        for p in s.scalars(select(Patient).where(Patient.hospital_id==hid,Patient.status=='waiting')).all():
            if not active(s,p.id):
                open_encounter(s,p,'system-cutover'); n+=1
    return n


def cutoff(day):
    return datetime.combine(day,time(8),config.TIMEZONE)


def interval(s,hid,day):
    """Events in (prior cutoff, current cutoff]. Historical observations never rewritten."""
    rows=s.scalars(select(EDEncounterEvent).where(EDEncounterEvent.hospital_id==hid,
          EDEncounterEvent.at>cutoff(day-timedelta(days=1)),EDEncounterEvent.at<=cutoff(day))).all()
    return dict(dw=sum(e.waiting_delta for e in rows),do=sum(e.occupied_delta for e in rows),
                arrivals=sum(e.action=='arrive' for e in rows),exits=sum(e.action in ('admit','transfer','discharge','left_before') for e in rows),
                left=sum(e.action=='left_before' for e in rows))


def live(s,hid):
    row=s.scalars(select(EDFlowSnapshot).where(EDFlowSnapshot.hospital_id==hid).order_by(EDFlowSnapshot.day.desc()).limit(1)).first()
    if not row: return None
    tracked=s.get(EDReconciliation,(hid,row.day))
    bo=row.occupied-(tracked.tracked_occupied if tracked else 0)
    bw=row.waiting-(tracked.tracked_waiting if tracked else 0)
    counts=dict(s.execute(select(EDEncounter.state,func.count()).where(EDEncounter.hospital_id==hid,EDEncounter.state!='closed').group_by(EDEncounter.state)).all())
    to,tw=counts.get('treatment',0),counts.get('waiting',0)
    return dict(staffed=row.staffed,occupied=bo+to,waiting=bw+tw,available=row.staffed-bo-to,
                background_occupied=bo,background_waiting=bw,tracked_occupied=to,tracked_waiting=tw,background_as_of=row.day.isoformat())


def assign(s,p,actor):
    from .ed_flow import observation_day
    lock_hospitals(s,p.hospital_id); s.refresh(p)
    e=active(s,p.id)
    if not e or e.state!='waiting' or p.status!='waiting': fail(409,'Active waiting ED encounter required')
    l=live(s,p.hospital_id)
    if not l or l['background_as_of']!=observation_day().isoformat(): fail(409,'Current ED snapshot unavailable; refresh simulation first')
    if l['available']<=0: fail(409,'No ED treatment space available')
    used=set(s.scalars(select(EDEncounter.slot).where(EDEncounter.hospital_id==p.hospital_id,EDEncounter.slot.is_not(None))))
    e.slot=next(i for i in range(1,l['staffed']+1) if i not in used); e.state='treatment'
    event(s,e,'assign',actor,-1,1); s.flush(); return e


def release(s,p,actor):
    lock_hospitals(s,p.hospital_id); s.refresh(p)
    e=active(s,p.id)
    if not e or e.state!='treatment': fail(409,'No occupied ED space for this patient')
    e.slot=None; e.state='waiting'; event(s,e,'release',actor,1,-1); s.flush(); return e


def close(s,p,actor,action):
    lock_hospitals(s,p.hospital_id)
    e=active(s,p.id)
    if not e: return None
    if action not in ('admit','transfer','discharge','left_before'): raise ValueError(action)
    if action=='left_before' and (e.state!='waiting' or has_treatment(s,e)):
        fail(409,'Patient has received treatment-space assignment; record clinical discharge instead')
    event(s,e,action,actor,-int(e.state=='waiting'),-int(e.state=='treatment'))
    e.state='closed';e.slot=None;e.closed_at=utcnow();e.disposition=action;s.flush();return e


def has_treatment(s,e):
    return bool(s.scalar(select(func.count()).select_from(EDEncounterEvent).where(EDEncounterEvent.encounter_id==e.id,EDEncounterEvent.action=='assign')))


def describe(s,e):
    return None if not e else dict(id=e.id,state=e.state,slot=e.slot,opened_at=e.opened_at.isoformat(),simulation_only=True,
                                   can_leave_before=e.state=='waiting' and not has_treatment(s,e))
