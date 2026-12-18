"""Runtime configuration. Every value can be overridden with an environment variable."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND = Path(__file__).resolve().parent.parent
FROZEN = BACKEND / "frozen"
SEED_DATA = BACKEND / "seed_data"
DATASET = FROZEN / "vendor/coordination/dataset/epiload_model3_dataset_v1"
RUNTIME = Path(os.environ.get("EPILOAD_RUNTIME_DIR", BACKEND / "runtime"))
FRONTEND_DIST = Path(os.environ.get("EPILOAD_FRONTEND_DIST", BACKEND.parent / "frontend" / "dist"))

DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{RUNTIME / 'epiload.sqlite3'}")
if DATABASE_URL.startswith("postgres://"):  # common hosting-provider spelling
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgresql://"):]

TIMEZONE = ZoneInfo(os.environ.get("EPILOAD_TIMEZONE", "Asia/Riyadh"))
SESSION_HOURS = float(os.environ.get("EPILOAD_SESSION_HOURS", "8"))
SESSION_IDLE_MINUTES = float(os.environ.get("EPILOAD_SESSION_IDLE_MINUTES", "15"))
if not 0 < SESSION_IDLE_MINUTES <= SESSION_HOURS * 60:
    raise RuntimeError("Session inactivity timeout must be positive and no longer than absolute timeout")
SCHEDULER_ENABLED = os.environ.get("EPILOAD_SCHEDULER", "1") == "1"
SCHEDULER_INTERVAL_SECONDS = float(os.environ.get("EPILOAD_SCHEDULER_INTERVAL", "30"))
ROSTER_SYNC = os.environ.get("EPILOAD_ROSTER_SYNC", "1") == "1"  # duty board follows the roster at each shift change
SEED_DEMO_USERS = os.environ.get("EPILOAD_SEED_DEMO_USERS", "1") == "1"
DEMO_PASSWORD = os.environ.get("EPILOAD_DEMO_PASSWORD")  # if unset, a random one is generated and written to runtime/
ADMIN_PASSWORD = os.environ.get("EPILOAD_ADMIN_PASSWORD")
SECURE_COOKIES_HTTPS = os.environ.get("EPILOAD_HTTPS", "0") == "1"
LOGIN_MAX_FAILURES = int(os.environ.get("EPILOAD_LOGIN_MAX_FAILURES", "5"))
LOGIN_LOCK_MINUTES = int(os.environ.get("EPILOAD_LOGIN_LOCK_MINUTES", "15"))
LOGIN_RATE_PER_MINUTE = int(os.environ.get("EPILOAD_LOGIN_RATE_PER_MINUTE", "20"))

# Operational defaults; editable at runtime by the administrator (stored in the setting table).
DEFAULT_SETTINGS = {
    "stale_hours": 24.0,               # capacity older than this must be re-verified
    "reservation_ttl_minutes": 120.0,  # accepted transfer reservation lifetime before departure
    "recheck_valid_minutes": 60.0,     # predeparture clinician recheck validity
    "forecast_refresh_hours": 6.0,     # periodic forecast refresh even without changes
    "forecast_max_age_hours": 26.0,    # older cached forecasts are treated as unavailable
    "ranking_peak_threshold": 80.0,    # Model 3 penalty starts above this predicted peak %
    "education_slots_per_day": 2.0,    # nurses per unit per day who may take an education day
    "roster_request_deadline_day": 20.0,  # next month's preferences are due by this day of the month
    "review_obs_valid_minutes": 60.0,  # transfer review: observations older than this must be re-recorded by the nurse
}
SPECIALTIES = ["general_medicine", "general_surgery", "respiratory", "critical_care", "cardiology", "neurology", "trauma"]
HOSPITAL_ROLES = ["nurse", "clinician", "manager", "coordinator"]            # hospital roles with patient-record access
OPS_ROLES = ["bed_manager", "resource_officer", "dispatcher", "transport"]   # hospital operational roles (v0.8 transfer module)
STAFF_ROLES = HOSPITAL_ROLES + OPS_ROLES                                    # every hospital-scoped role
ROLES = STAFF_ROLES + ["regional", "admin"]
HOSTED_DEMO = os.environ.get("EPILOAD_HOSTED_DEMO", "0") == "1"
VERSION = "0.9.9-consolidated-capstone-candidate"


def validate_hosted_demo():
    """Fail closed on an unsafe hosted configuration. Local development remains unchanged."""
    if not HOSTED_DEMO:
        return
    if not DATABASE_URL.startswith("postgresql+"):
        raise RuntimeError("Hosted demonstration requires PostgreSQL")
    if not SECURE_COOKIES_HTTPS:
        raise RuntimeError("Hosted demonstration requires HTTPS configuration")
    if not ADMIN_PASSWORD or not DEMO_PASSWORD or ADMIN_PASSWORD == DEMO_PASSWORD or min(len(ADMIN_PASSWORD),len(DEMO_PASSWORD)) < 20:
        raise RuntimeError("Set distinct administrator and demo secrets of at least 20 characters")

