"""Audited regressions: no changes to trained models or allocation policy."""
import pytest

@pytest.mark.parametrize('who', ['admin','regional','jed06-manager','jed06-coordinator','jed06-bed-manager','jed06-resource-officer','jed06-dispatcher','jed06-transport'])
def test_personal_roster_denies_nonclinical_roles(api, who):
    api.req('GET','/schedule/me',who,status=403)

@pytest.mark.parametrize('who', ['jed06-nurse','jed06-icu-nurse','jed06-charge-nurse','jed06-head-nurse','jed06-cno','jed06-clinician','jed06-icu-clinician'])
def test_personal_roster_clinical(api, who):
    assert api.req('GET','/schedule/me',who)['staff']['id']

@pytest.mark.parametrize('who', ['jed06-bed-manager','jed06-resource-officer','jed06-coordinator','jed06-manager'])
def test_capacity_board_consistent(api, who):
    board=api.req('GET','/bed-board',who)['summary']
    h=api.req('GET','/network',who)['hospitals'][0]
    for kind,d in h['departments'].items():
        b=board[kind]
        assert b['free_physical']==b['available']==d['free_physical']
        assert b['staffed_headroom']==d['available']==min(d['free_physical'], max(0,d['staffed']-d['occupied']-d['reserved']))
        assert b['admission_ready']==(0 if d['stale'] else d['available'])
        assert b['staffed']==d['staffed']
    for t in api.req('GET','/bed-board',who)['incoming']:
        assert t['patient_name']==t['transfer_id']
