"""Run the frozen Model 1 once on every NHAMCS seed record and store the outputs, so seeding is fast and every
inpatient starts with a real Model 1 triage result (the arrival assessment). Reproducible:

    python scripts/precompute_triage.py            # writes seed_data/model1_seed_triage.jsonl.gz

The dataset has no bedside observations (airway, bleeding, seizures ...): they are entered as "no", consciousness as
"alert", stability as "stable"; arrival mode follows the EMS field. Nothing about the model is changed."""
import gzip, json, sys, warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OBS = ("airway_compromise", "severe_respiratory_distress", "circulatory_instability", "active_seizure", "severe_bleeding",
       "new_neurological_symptoms", "immediate_intervention_needed", "high_risk_deterioration")


def intake(rec: dict) -> dict:
    ems = rec["ems"] == "Yes"
    pain = rec["pain"]
    return {"synthetic": True, "patient_id": f"DEMO-SEED-{rec['source_row']}", "assessor_id": "DEMO-seed", "age": rec["age"],
            "sex": rec["sex"] if rec["sex"] in ("Male", "Female") else "Female", "ems": "Yes" if ems else "No",
            "arrival_mode": "public_ambulance" if ems else "private_car", "complaint": rec["complaint"],
            "injury": "Yes" if rec["injury"] not in ("No injury", "No", "") else "No",
            "pain_present": "unknown" if pain is None else ("yes" if pain > 0 else "no"), "pain": pain,
            "measurements": {k: rec[k] for k in ("hr", "rr", "sbp", "dbp", "spo2", "temp")}, "temperature_unit": "C",
            "history": {"asthma": "unknown"},
            "observations": {"consciousness": "alert", "stability": "stable", "change": "not_applicable", **{k: "no" for k in OBS}}}


def run(chunk):
    warnings.filterwarnings("ignore")
    from epiload import frozen_models as fm
    out = []
    for rec in chunk:
        try:
            r = fm.run_triage(intake(rec))
            out.append({"source_row": rec["source_row"], "intake": intake(rec), "result": r})
        except Exception as e:  # recorded, never hidden
            out.append({"source_row": rec["source_row"], "error": f"{type(e).__name__}: {e}"})
    return out


if __name__ == "__main__":
    # Resumable: results are appended to a partial file as they finish; run again to continue; the final
    # gzip file is written when every record has a result. Optional args: workers, time budget in seconds.
    import time
    from epiload.clinical import load_records
    recs = load_records()
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    budget = float(sys.argv[2]) if len(sys.argv) > 2 else 1e9
    part_path = ROOT / "seed_data" / ".model1_seed_triage.partial.jsonl"
    done = {}
    if part_path.exists():
        for line in part_path.read_text().splitlines():
            row = json.loads(line); done[row["source_row"]] = row
    todo = [r for r in recs if r["source_row"] not in done]
    t0 = time.time()
    with part_path.open("a") as out, ProcessPoolExecutor(workers) as ex:
        chunks = [todo[i:i + 40] for i in range(0, len(todo), 40)]
        futs = []
        for c in chunks:
            futs.append(ex.submit(run, c))
        for f in futs:
            if time.time() - t0 > budget:
                for g in futs: g.cancel()
                break
            for row in f.result():
                out.write(json.dumps(row, default=str) + "\n"); done[row["source_row"]] = row
            out.flush()
    print(f"{len(done)}/{len(recs)} records done", flush=True)
    if len(done) == len(recs):
        rows = sorted(done.values(), key=lambda r: int(r["source_row"]))
        dst = ROOT / "seed_data" / "model1_seed_triage.jsonl.gz"
        with gzip.open(dst, "wt", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, default=str) + "\n")
        errs = sum(1 for r in rows if "error" in r)
        part_path.unlink()
        print(f"wrote {dst} rows={len(rows)} errors={errs}")
