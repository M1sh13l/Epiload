"""Focused read-only API probe, disposable pytest DB; not browser evidence."""
import time
import pytest

@pytest.mark.parametrize('who,scope', [('jed06-head-nurse','ward'),('jed06-cno','ward'),('jed06-charge-nurse','mine')])
def test_ward_probe(api,who,scope):
    start=time.monotonic()
    b=api.req('GET',f'/ward/board?scope={scope}',who)
    elapsed=time.monotonic()-start
    assert b['scope']==scope and b['kind']=='general'
    assert b['totals']['patients']==len(b['patients'])
    if scope=='ward':assert len(b['patients'])==b['ward']['occupied']
    print(f'{who}: {len(b["patients"])} rows, API {elapsed:.3f}s (isolated Linux SQLite)')
    if b['patients'] and b['patients'][0].get('chart_access'):
        start=time.monotonic();api.req('GET',f'/patients/{b["patients"][0]["id"]}/chart',who)
        print(f'{who}: first authorized chart {time.monotonic()-start:.3f}s')
