"""Import bridge to the frozen research adapters (frozen/models.py and frozen/vendor/, byte-for-byte unchanged,
verified against frozen/artifact_manifest.json at start-up). Nothing here fits or modifies a model."""
import sys, json, hashlib
from .config import FROZEN

sys.path.insert(0, str(FROZEN))
import models as _m  # noqa: E402  (frozen/models.py)

from . import selected_adapter as selected
run_triage = selected.run_triage
review_triage = _m.review_triage
forecast = selected.forecast
def triage_health():
    return {"status": "artifacts_verified" if selected.verify_selected()["ok"] else "artifact_check_failed", "research_only": True, "clinical_use": False}


def verify_artifacts() -> dict:
    m = json.loads((FROZEN / "artifact_manifest.json").read_text())
    bad = [e["file"] for e in m if hashlib.sha256((FROZEN / e["file"]).read_bytes()).hexdigest() != e["sha256"]]
    v=selected.verify_selected()
    return {"checked": len(m)+v["checked"], "mismatched": bad+v["mismatched"], "ok": not bad and v["ok"]}


MODEL_INFO = {
    "model1": {"name":"Model 1 — selected CatBoost + NLP (NHAMCS 2018–2020 training; 2022 benchmark)", "primary":"70% CatBoost + 30% complaint text classifier; L1–L5",
               "screen":"Existing deterministic safety and clinician review rules; no legacy learned emergency screen used for new assessments",
               "limits":["Clinician confirmation mandatory", "Exact L1 recall 19.42%; not a safe clinical classifier", "Free-text intake not independently validated; previous visit unknown when not collected", "Legacy seed cases are synthetic historical records, not selected model results"]},
    "model2": {"name":"Model 2 — selected seven-day forecasting", "general":"Ridge + LightGBM ensemble (acute-care proxy)", "icu":"Extra Trees + LightGBM ensemble", "ed":"Enhanced flow-aware Ridge; hospital-specific synthetic ED histories",
               "limits":["New York retrospective evaluation; no Saudi validation", "ED automatic warnings disabled; 08:00 synthetic history, not live inpatient inventory", "General acute-care is a proxy, not verified non-ICU ward", "Fourteen consecutive daily snapshots required"]},
    "model3": {"name":"Component 3 — constrained forecast-aware destination ranking (not a trained AI model)",
               "cost":"estimated travel minutes + max(0, conservative predicted weekly peak % - threshold)",
               "limits":["Experimental cost; clinical acceptance required", "Travel estimates not live", "Sequential requests; diversion disabled pending independent destination approval workflow"]},
}
