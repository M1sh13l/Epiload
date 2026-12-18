"""Background jobs (no extra dependency). One loop per process; a PostgreSQL advisory lock ensures only one
process in a multi-worker deployment does the work each tick (SQLite deployments are single-process).
Each tick: (1) expire stale transfer reservations, (2) daily snapshot roll-over, (3) refresh dirty/old forecasts
and re-evaluate alerts."""
import asyncio, logging, threading
from sqlalchemy import text
from .db import transaction, IS_SQLITE, utcnow
from . import config, workflow, forecasting, staffing, ed_flow
from .tables import Meta
from .inventory import fill_snapshot_gaps

log = logging.getLogger("epiload.scheduler")
STATUS = {"last_tick": None, "last_error": None, "ticks": 0, "expired": 0, "forecasts": 0, "snapshots": 0, "enabled": config.SCHEDULER_ENABLED}
_lock = threading.Lock()
LOCK_KEY = 772_026


def tick() -> dict:
    """Run one scheduler pass synchronously (also used by tests and the admin 'run now' action)."""
    with _lock:
        out = {"expired": 0, "snapshots": 0, "forecasts": 0, "skipped": False}
        with transaction() as s:
            if not IS_SQLITE and not s.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK_KEY}).scalar():
                out["skipped"] = True
                return out
            out["expired"] = workflow.expire_due(s)
            out["snapshots"] = fill_snapshot_gaps(s)
            out["ed_snapshots"] = ed_flow.ensure_history(s)
            if config.ROSTER_SYNC:
                key = "%s-%s" % staffing.current_shift()
                if s.get(Meta, "duty_board_shift") is None or s.get(Meta, "duty_board_shift").value != key:
                    staffing.sync_on_shift(s)
                    m = s.get(Meta, "duty_board_shift")
                    if m: m.value = key
                    else: s.add(Meta(key="duty_board_shift", value=key))
        with transaction() as s:
            if not IS_SQLITE and not s.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK_KEY}).scalar():
                return out
            out["forecasts"] = forecasting.refresh_due(s)
        STATUS.update(last_tick=utcnow().isoformat(), ticks=STATUS["ticks"] + 1, last_error=None,
                      expired=STATUS["expired"] + out["expired"], forecasts=STATUS["forecasts"] + out["forecasts"],
                      snapshots=STATUS["snapshots"] + out["snapshots"])
        return out


async def run_forever():
    while True:
        try:
            await asyncio.to_thread(tick)
        except Exception as e:  # keep the loop alive; surface the error on the admin page
            log.exception("Scheduler tick failed")
            STATUS["last_error"] = f"{type(e).__name__}: {e}"
        await asyncio.sleep(config.SCHEDULER_INTERVAL_SECONDS)
