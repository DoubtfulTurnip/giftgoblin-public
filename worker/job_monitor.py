"""Observe the actual Beat schedule and task lifecycle independently of task delivery."""
import json
import logging
import time

from celery import current_app, signals
from celery.beat import PersistentScheduler

from app.core.job_status import MANUAL_PRICE, PREFIX, RETENTION, connection, record

log = logging.getLogger(__name__)
store = connection()


def observe(action):
    try:
        action()
    except Exception:
        # A monitoring fault must never pause Beat or change a task's outcome.
        log.warning("Could not record background job telemetry", exc_info=True)


class MonitoredScheduler(PersistentScheduler):
    last_seen = 0.0

    def tick(self, *args, **kwargs):
        delay = super().tick(*args, **kwargs)
        now = time.time()
        if now - self.last_seen >= 15:
            self.last_seen = now
            def report():
                catalog = []
                for key in self.app.conf.beat_schedule:
                    entry = self.schedule.get(key)
                    if entry:
                        due = entry.schedule.is_due(entry.last_run_at)
                        catalog.append(dict(name=entry.task, schedule=str(entry.schedule),
                                            timezone=str(self.app.timezone),
                                            next_due=now if due.is_due else now + due.next))
                with store.pipeline() as pipe:
                    pipe.set(PREFIX + "beat", now, ex=RETENTION)
                    pipe.set(PREFIX + "catalog", json.dumps(catalog), ex=RETENTION)
                    pipe.execute()
            observe(report)
        return min(delay, 15)


@signals.heartbeat_sent.connect
def worker_alive(**kwargs):
    observe(lambda: store.set(PREFIX + "worker", time.time(), ex=RETENTION))


def monitored_name(name, app, headers):
    if name == "tasks.scrape_item_price" and (headers or {}).get("gg_manual_price"):
        return MANUAL_PRICE
    if name in {job["task"] for job in app.conf.beat_schedule.values()}:
        return name


@signals.after_task_publish.connect
def published(sender=None, headers=None, **kwargs):
    name = monitored_name(sender, current_app, headers)
    if name and headers and headers.get("id"):
        observe(lambda: record(store, name, headers["id"], "queued"))


@signals.task_prerun.connect
def started(sender=None, task_id=None, **kwargs):
    name = monitored_name(sender.name, sender.app, sender.request.headers)
    if name:
        observe(lambda: record(store, name, task_id, "running"))


@signals.task_postrun.connect
def completed(sender=None, task_id=None, retval=None, state=None, **kwargs):
    name = monitored_name(sender.name, sender.app, sender.request.headers)
    if not name:
        return
    data = retval if isinstance(retval, dict) else {}
    if state == "REVOKED":
        outcome = "stopped"
    elif state == "RETRY":
        outcome = "retrying"
    elif state != "SUCCESS" or "error" in data or data.get("success") is False:
        outcome = "failed"
    elif data.get("skipped"):
        outcome = "skipped"
    else:
        outcome = "completed"
    observe(lambda: record(store, name, task_id, outcome))
