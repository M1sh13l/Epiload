"""Release acceptance: actual same-hospital object authorization and legacy recovery."""
from sqlalchemy import select
from epiload.db import transaction, utcnow
from epiload.tables import Account, Staff, AmbulanceTrip, TransportAssignment
from test_v08_transfers import _ready, _dest, _request


def test_transport_assignment_and_reassignment(api):
    username = 'qa-transport-secondary'
    with transaction() as s:
        base = s.get(Account, 'jed06-transport')
        original_id = base.staff_id
        st = Staff(hospital_id='JED06', code='QA-JED06-TRANSPORT', display_name='Synthetic alternate reporting employee',
                   role='other', on_shift=True, active=True, employee_no='QA-TR-02', job_title='Transport Medical Team', certifications=[])
        s.add(st); s.flush(); alternate_id = st.id
        s.add(Account(username=username, display_name=st.display_name, role='transport', hospital_id='JED06',
                      password_hash=base.password_hash, must_change_password=False, active=True, created_at=utcnow(),
                      staff_id=st.id, approval_status='approved'))
        foreign_id = s.get(Account,'jed02-transport').staff_id
        clinical_id = s.get(Account,'jed06-clinician').staff_id
    pid, _ = _ready(api)
    dest = _dest(api,pid)
    tid = _request(api,pid,dest)
    api.receive(tid,dest)
    def visible(who):
        return [x for x in api.req('GET','/transfer-center',who)['transfers'] if x['id']==tid]
    def listing(who):
        return [x for x in api.req('GET','/transfers',who) if x['id']==tid]
    try:
        assert not visible('jed06-transport') and not visible(username)
        options=api.req('GET','/transfer-center','jed06-dispatcher')['crew_options']
        assert {x['staff_id'] for x in options} >= {original_id,alternate_id}
        assert api.req('GET','/transfer-center','jed06-transport')['crew_options']==[]
        api.act(tid,'assign_transport','jed06-dispatcher',422)  # ambiguous selection
        api.act(tid,'assign_transport','jed06-dispatcher',422,crew_staff_id=foreign_id)
        api.act(tid,'assign_transport','jed06-dispatcher',422,crew_staff_id=clinical_id)
        api.act(tid,'assign_transport','jed06-dispatcher',crew_staff_id=original_id,crew='Free text is not authorization')
        assert visible('jed06-transport')[0]['handover'] and listing('jed06-transport')
        assert not visible(username) and not listing(username) and not visible('jed02-transport')
        assert all(a['transfer_id'] != tid for a in api.req('GET','/transfer-center',username)['ambulances'])
        api.act(tid,'depart',username,403)
        api.act(tid,'assign_crew',username,403,crew_staff_id=alternate_id,reason='Unauthorised')
        # Legacy assignment with free text only fails closed, but dispatcher can recover it.
        with transaction() as s:
            trip=s.scalars(select(AmbulanceTrip).where(AmbulanceTrip.transfer_id==tid)).one()
            s.delete(s.get(TransportAssignment,trip.id))
        assert not visible('jed06-transport')
        assert 'Authorised transport employee is not assigned' in api.act_view(tid,'jed06-dispatcher')['blockers']
        api.act(tid,'assign_crew','jed06-dispatcher',crew_staff_id=alternate_id,reason='Synthetic shift handover')
        assert visible(username)[0]['handover'] and not visible('jed06-transport')
        api.act(tid,'depart','jed06-transport',403)
        # Deactivating the linked employee removes eligibility and blocks even dispatcher departure.
        with transaction() as s:
            s.get(Account,username).active=False
        api.req('GET','/transfer-center',username,status=401)
        assert 'Authorised transport employee is not assigned' in api.act_view(tid,'jed06-dispatcher')['blockers']
        api.act(tid,'depart','jed06-dispatcher',409)
        api.act(tid,'assign_crew','jed06-dispatcher',crew_staff_id=original_id,reason='Replace deactivated employee')
        assert visible('jed06-transport')
    finally:
        api.act(tid,'cancel','jed06-coordinator',reason='Synthetic test cleanup')
