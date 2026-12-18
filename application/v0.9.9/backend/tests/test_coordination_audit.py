"""Additional audit regression tests; all records are simulated."""
from sqlalchemy import select
from epiload.db import transaction, today
from epiload.tables import Snapshot, Hospital
from epiload import forecasting, scheduler
from test_v08_transfers import _ready, _dest, _request


def test_rank_drops_forecast_after_history_changes(api):
    scheduler.tick()
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    with transaction() as s:
        orig = forecasting.for_ranking(s, dest, 'general')
        assert orig.get('peak') is not None
        row = s.execute(select(Snapshot).where(Snapshot.hospital_id == dest, Snapshot.kind == 'general', Snapshot.day == today())).scalar_one()
        previous = row.occupied
        row.occupied = previous + 1
        result = forecasting.for_ranking(s, dest, 'general')
        assert result['status'] == 'Unavailable' and result.get('peak') is None
        row.occupied = previous
    with transaction() as s:
        assert forecasting.for_ranking(s, dest, 'general').get('peak') is not None


def test_replay_requires_same_authorised_actor_and_action(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    tid = _request(api, pid, dest)
    receiver = dest.lower() + '-clinician'
    api.act(tid, 'clinical_accept', receiver, idempotency_key='audit-replay')
    api.act(tid, 'clinical_accept', receiver, idempotency_key='audit-replay')
    api.act(tid, 'clinical_accept', 'jed06-clinician', 403, idempotency_key='audit-replay')
    api.act(tid, 'decline', receiver, 409, reason='Different action', idempotency_key='audit-replay')
    api.act(tid, 'cancel', 'jed06-coordinator', reason='Audit cleanup')


def test_inactive_destination_blocks_departure(api):
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    tid = _request(api, pid, dest)
    api.receive(tid, dest)
    api.prepare(tid, 'JED06')
    with transaction() as s:
        s.get(Hospital, dest).active = False
    try:
        r = api.act(tid, 'depart', 'jed06-dispatcher', 409)
        assert 'Receiving hospital is inactive' in r['detail']
    finally:
        with transaction() as s:
            s.get(Hospital, dest).active = True
        api.act(tid, 'cancel', 'jed06-coordinator', reason='Audit cleanup')


def test_ranking_uses_conservative_weekly_pressure(api):
    scheduler.tick()
    pid, _ = _ready(api)
    dest = _dest(api, pid)
    with transaction() as s:
        run = forecasting.latest(s, dest, 'general')
        saved = run.result
        run.result = {**saved, 'peak': 80.0, 'max_daily': 96.0}
        assert forecasting.for_ranking(s, dest, 'general')['peak'] == 96.0
        assert forecasting.usable(s, dest, 'general')['peak'] == 80.0
        run.result = saved
