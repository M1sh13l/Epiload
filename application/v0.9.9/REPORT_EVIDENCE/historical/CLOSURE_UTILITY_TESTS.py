import sys, tempfile, sqlite3, json, unittest, subprocess, zipfile, os, time
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'UI_VERIFY'))
import targeted as t
from audit_support import export_report
class TestClosure(unittest.TestCase):
 def test_atomic_checkpoint_retries(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'part.json'; p.write_text('{"old":true}')
   original=Path.replace; calls=[]
   def locked(self,target):
    calls.append(1)
    if len(calls)<3:raise PermissionError(13,'synthetic lock')
    return original(self,target)
   with patch.object(Path,'replace',locked),patch.object(t.time,'sleep'):
    t.save(p,{'new':True})
   self.assertEqual(json.loads(p.read_text()),{'new':True});self.assertEqual(len(calls),3)
 def test_locked_clone_still_exports(self):
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);out=r/'results';out.mkdir();clone=r/'private';clone.mkdir();(clone/'epiload.sqlite3').write_bytes(b'PRIVATE')
   report={'started':'test','version':'fixture','checks':[],'screenshots':[]}
   def entry(status,check,detail):report['checks'].append(dict(status=status,check=check,detail=detail))
   with patch.object(t.shutil,'rmtree',side_effect=PermissionError(13,'synthetic lock')),patch.object(t.time,'sleep'):
    t.remove_private(clone,entry)
   self.assertEqual(report['checks'][-1]['status'],'BLOCKED');self.assertTrue(clone.exists())
   (out/'private.sqlite').write_bytes(b'PRIVATE')
   (out/'screenshots').mkdir();(out/'screenshots'/'unindexed.jpg').write_bytes(b'NOT EXPORTED')
   a=export_report(out,report)
   with zipfile.ZipFile(a) as z:
    self.assertEqual(set(z.namelist()),{'audit.json','REPORT.html'});self.assertIn(b'BLOCKED',z.read('audit.json'))
 def test_fallback_excludes_private_files(self):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'results';out.mkdir();(out/'secret.txt').write_text('private');(out/'screenshots').mkdir()
   report={'checks':[{'status':'BLOCKED','check':'gallery','detail':'test'}],'screenshots':[]}
   a=t.package_fallback(out,report)
   with zipfile.ZipFile(a) as z:self.assertEqual(z.namelist(),['audit.json'])
 def test_only_owned_process_stopped(self):
  proc=subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)']);other=subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)']);records=[]
  try:
   t.stop_owned(proc,lambda *args:records.append(args),'owned')
   self.assertIsNotNone(proc.poll());self.assertIsNone(other.poll());self.assertEqual(records[-1][0],'PASS')
  finally:
   other.terminate();other.wait(timeout=5)
 def test_fixture_connection_closed(self):
  with tempfile.TemporaryDirectory() as d:
   db=Path(d)/'copy.sqlite';c=sqlite3.connect(db)
   c.executescript('CREATE TABLE staff(id INTEGER,display_name TEXT,email TEXT,hospital_id TEXT,role TEXT,position TEXT,active INTEGER); CREATE TABLE account(username TEXT,display_name TEXT,role TEXT,hospital_id TEXT,password_hash TEXT,must_change_password INTEGER,active INTEGER,failed_attempts INTEGER,created_at TEXT,staff_id INTEGER,email TEXT,approval_status TEXT);');c.close()
   real=sqlite3.connect;opened=[]
   def track(*args,**kwargs):
    x=real(*args,**kwargs);opened.append(x);return x
   with patch.object(t.sqlite3,'connect',track):t.fixture_accounts(db)
   with self.assertRaises(sqlite3.ProgrammingError):opened[0].execute('SELECT 1')
if __name__=='__main__':unittest.main(verbosity=2)
