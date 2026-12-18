"""Sequential acceptance runner. Raw logs stay local; browser exporter sanitizes its own ZIP."""
import os, sys, time, subprocess, socket, json, urllib.request, re, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
E=ROOT/"evidence"; E.mkdir(exist_ok=True)
STATUS=E/"LOCAL_FINAL_STATUS.txt"
env={k:v for k,v in os.environ.items() if not k.upper().startswith("EPILOAD_") and k.upper()!="DATABASE_URL"}
env.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",EPILOAD_HOSTED_DEMO="0")
def record(msg):
    print(msg,flush=True)
    with STATUS.open("a",encoding="utf8") as f:f.write(msg+"\\n".replace("\\n","\n"))
def bounded(args, name, seconds):
    with (E/name).open("wb") as f:
        p=subprocess.Popen(args,cwd=ROOT/"backend",env=env,stdout=f,stderr=subprocess.STDOUT)
        try:return p.wait(timeout=seconds)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):
            if os.name=="nt":subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],capture_output=True,timeout=15)
            if p.poll() is None:p.kill()
            p.wait(timeout=15)
            return 124
def main():
    STATUS.write_text("v0.9.9 local acceptance; build succeeded before runner. No clinical data.\\n".replace("\\n","\n"))
    rc=bounded([sys.executable,"-m","pytest","-q","--color=no"],"LOCAL_FINAL_REGRESSION.txt",900)
    record(f"Backend regression exit={rc}; 0 means passed; 124 interrupted/time limit.")
    if rc:return 1
    try:
        with socket.create_connection(("127.0.0.1",8000),timeout=2):
            record("BLOCKED: port 8000 already in use. Stop the old server and rerun.");return 2
    except OSError:pass
    with (E/"LOCAL_FINAL_SERVER_PRIVATE.txt").open("wb") as log:
        p=subprocess.Popen([sys.executable,"-m","uvicorn","epiload.main:app","--host","127.0.0.1","--port","8000"],cwd=ROOT/"backend",env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+150
            while time.monotonic()<deadline and p.poll() is None:
                try:
                    with urllib.request.urlopen("http://127.0.0.1:8000/api/health",timeout=3) as response: h=json.load(response)
                    if str(h.get("version","")).startswith("0.9.9") and h.get("synthetic_operations") is True:break
                except (OSError,ValueError):pass
                time.sleep(2)
            else:record("BLOCKED: candidate startup/health timed out.");return 2
            record("PASS: local synthetic server startup and health.")
            # UI utility uses an isolated snapshot and its own bounded per-persona workers.
            results=ROOT/"UI_VERIFY"/"RESULTS"
            prior={f.resolve():f.stat().st_mtime_ns for f in results.glob("*.zip")}
            rc=subprocess.call(["cmd","/d","/c","RUN_TARGETED_UI.cmd"],cwd=ROOT,env=env)
            record(f"Targeted UI exit={rc}; review actual per-persona results and remaining manual gates.")
            fresh=[f for f in results.glob("*.zip") if prior.get(f.resolve())!=f.stat().st_mtime_ns]
            if fresh:
                archive=max(fresh,key=lambda f:f.stat().st_mtime_ns)
                regression=(E/"LOCAL_FINAL_REGRESSION.txt").read_text(errors="replace")
                summary=re.findall(r"\\d+ passed(?:, \\d+ warnings?)? in [0-9.]+s",regression)
                info={"candidate":"0.9.9","frontend_build_exit":0,"backend_exit":0,
                      "backend_summary":summary[-1] if summary else "Exit 0; numeric summary not parsed",
                      "startup_health":"passed","targeted_ui_exit":rc,
                      "limitations":"No PostgreSQL or complete browser mutation workflow acceptance."}
                with zipfile.ZipFile(archive,"a",zipfile.ZIP_DEFLATED) as z:z.writestr("LOCAL_ACCEPTANCE_SUMMARY.json",json.dumps(info,indent=2))
                record("Review and upload this ZIP: "+str(archive))
            else:record("No fresh browser ZIP; browser verification blocked.")
            return rc
        finally:
            p.terminate()
            try:p.wait(timeout=15)
            except subprocess.TimeoutExpired:p.kill();p.wait()
if __name__=="__main__":sys.exit(main())
