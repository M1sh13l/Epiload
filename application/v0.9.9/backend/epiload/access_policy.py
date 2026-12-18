"""Purpose-specific authorization and disclosure for the synthetic prototype.
Policy decisions are based on verified account attributes, never display employee codes.
"""
from .security import fail, patient_scope


def chart_scope(s, u, p):
    patient_scope(s, u, p)
    if u.role not in ('nurse', 'clinician'):
        fail(403, 'Clinical chart access requires a clinical role')
    # Shared ED queue and nursing leadership retain their current scope. Inpatient
    # bedside access requires an actual assignment, not just a matching unit.
    if u.role == 'nurse' and u.position in (None, 'staff_nurse') and p.status == 'admitted':
        if not u.staff_id or p.assigned_staff_id != u.staff_id:
            fail(403, 'Patient is not assigned to your care; contact the charge nurse')


def patient_summary(row, u, p, *, restricted=False):
    """Retain the existing UI shape, but never return direct IDs to operational roles."""
    if not restricted and u.role not in ('manager', 'coordinator'):
        return row
    # Referral coordination retains internal case ID/MRN, clinical requirements and
    # confirmed urgency; neither role receives identity documents or clinical profile.
    allowed = {'id','mrn','status','department_kind','specialty','needs_vent',
               'needs_isolation','needs_advanced','seed_census','created_at','admitted_at',
               'bed','confirmed_level','awaiting_confirmation','assessment_id','cleared','transfer','clearance_block','chart_access'}
    out = {k: v for k,v in row.items() if k in allowed}
    out.update(full_name=p.id, age=None, sex='—', diagnosis='', conditions=[], allergies='',
               suggested_level=None, safety_level=None, assessment_seq=0, ed_encounter=None)
    return out


def audit_summary(a):
    # Audit detail/entity may contain arbitrary patient identifiers and clinical text.
    # Retain original records for controlled offline investigation, not these viewers.
    from .db import aware
    return {'at': aware(a.at).isoformat(), 'actor': a.actor,
            'hospital_id': a.hospital_id, 'event': a.event, 'entity': None}


def transfer_summary(row, u):
    """Reduce free-text exposure for resource, bed, dispatch and network workspaces.
    Coordinators retain the two identifiers needed for simulated handover and
    the information-request exchange, not the full clinical packet.
    Transport and clinical access require further task/relationship qualification.
    """
    if u.role in ('nurse', 'clinician', 'transport'):
        return row
    if u.role == 'coordinator':
        row['reason'] = None
        row['handover_notes'] = None
        if row['handover']:
            row['handover'] = {k: row['handover'][k] for k in ('name','mrn','confirmed_level')}
    else:
        for k in ('patient_id','patient_name','reason','info_request','info_response','handover_notes','handover','confirmed_level'):
            row[k] = None
        for k in ('requested_by','clinical_accepted_by','operational_confirmed_by','identity_confirmed_by','recheck_by'):
            row[k] = None
    if row.get('decision'):
        row['decision'] = {k:v for k,v in row['decision'].items() if k == 'transport_level'}
    for event in row.get('events', []):
        event['detail'] = {}
    for task in row.get('tasks', []):
        task['note'] = ''
    if row.get('transport'):
        # Keep timings/status for coordination; free-text updates can include medical details.
        row['transport']['updates'] = [{k:v for k,v in item.items() if k in ('kind','at','delay_minutes')} for item in row['transport']['updates']]
    return row


def review_summary(row, u):
    if row is None or u.role not in ('manager','coordinator'):
        return row
    return {k:v for k,v in row.items() if k not in ('nurse_summary','rationale','receiving_care','risks','escort')}
