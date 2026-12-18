"""Reproduce schema upgrade/downgrade and ED inference in a disposable database.
Run from backend: python scripts/verify_ed_integration.py
Always creates a temporary SQLite database; never uses the application's database.
"""
import os,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
    os.environ['DATABASE_URL']='sqlite:///'+str(Path(tmp)/'ed.sqlite3')
    os.environ['EPILOAD_RUNTIME_DIR']=tmp
    from alembic import command
    from epiload.migrate import alembic_config
    from epiload.db import transaction,engine,utcnow
    from epiload.tables import Hospital
    from epiload import ed_flow
    from sqlalchemy import inspect,select,text
    c=alembic_config();command.upgrade(c,'0007')
    with transaction() as s:
        for hid in ed_flow.CAPACITY:
            s.add(Hospital(id=hid,name=hid,short_name=hid,latitude=0,longitude=0,active=True,created_at=utcnow()))
    assert 'ed_flow_snapshot' not in inspect(engine).get_table_names()
    command.upgrade(c,'head')
    assert 'ed_flow_snapshot' in inspect(engine).get_table_names()
    with transaction() as s:
        assert len(s.scalars(select(Hospital)).all())==7
        assert s.execute(text('select version_num from alembic_version')).scalar_one()=='0008'
        assert ed_flow.ensure_history(s)==147
        assert ed_flow.ensure_history(s)==0
        for hid in ed_flow.CAPACITY:
            v=ed_flow.view(s,hid); f=v['forecast']
            assert f['status']=='research_forecast' and len(f['days'])==7
            print(hid, '7 predictions; peak',round(f['peak_pressure_pct'],2),'%')
        assert s.execute(text('PRAGMA foreign_key_check')).all()==[]
    command.downgrade(c,'0007')
    assert 'ed_flow_snapshot' not in inspect(engine).get_table_names()
    with transaction() as s: assert len(s.scalars(select(Hospital)).all())==7
    engine.dispose()
    print('PASS: migration, idempotence, actual Ridge inference, foreign keys and downgrade')
