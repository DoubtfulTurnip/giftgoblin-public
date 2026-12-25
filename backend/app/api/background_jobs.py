from contextlib import contextmanager
import json
import time
from uuid import uuid4

import redis
from fastapi import APIRouter, Depends, HTTPException, Request
from kombu.exceptions import OperationalError
from sqlalchemy.orm import Session

from app.api.items import _celery_app, _is_safe_url
from app.core.database import get_db
from app.core.job_status import ACTIVE, MANUAL_PRICE, PREFIX, connection, details, record
from app.core.limiter import limiter
from app.core.security import get_current_active_admin
from app.models.wishlist import Item

router = APIRouter(dependencies=[Depends(get_current_active_admin)])


def liveness(seen, now):
    if seen is None:
        return "unknown"
    return "online" if now - float(seen) <= 60 else "stale"


@router.get("/jobs")
def job_status():
    client = connection()
    now = time.time()
    try:
        beat, worker, catalog = client.mget(PREFIX + "beat", PREFIX + "worker", PREFIX + "catalog")
        entries = json.loads(catalog or "[]")
        entries.append({"name": MANUAL_PRICE})
        rows = details(client, entries, now)
        return {"scheduler_seen": beat, "worker_seen": worker, "observed_at": now,
                "scheduler_status": liveness(beat, now), "worker_status": liveness(worker, now),
                "jobs": rows[:-1], "manual_price": rows[-1]}
    except (redis.RedisError, ValueError) as exc:
        raise HTTPException(503, "Background job status unavailable") from exc


@router.post("/jobs/price-recheck/{item_id}", status_code=202)
@limiter.limit("20/minute")
def price_recheck(request: Request, item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, "Item not found")
    if item.item_type == "money_goal" or not item.url or not _is_safe_url(item.url):
        raise HTTPException(422, "This item needs a public product URL to check its price.")
    client = connection()
    key = PREFIX + f"manual-price-request:{item_id}"
    run_id = str(uuid4())
    try:
        # Keep the reservation on ambiguous broker errors: retrying could publish twice.
        if not client.set(key, run_id, nx=True, ex=3600):
            raise HTTPException(409, "A recheck for this item was requested within the past hour.")
        _celery_app.send_task("tasks.scrape_item_price", args=[item.id, item.url, False],
                              headers={"gg_manual_price": True}, task_id=run_id, expires=300,
                              retry=False)
        record(client, MANUAL_PRICE, run_id, "queued")
    except (redis.RedisError, OperationalError) as exc:
        raise HTTPException(503, "Could not confirm the price recheck. Refresh job status.") from exc
    return {"job_id": run_id}


def _revoke(run_id, terminate):
    return _celery_app.control.revoke(run_id, terminate=terminate, signal="SIGTERM", reply=True, timeout=2)


def _known_task(client, task):
    try:
        catalog = json.loads(client.get(PREFIX + "catalog") or "[]")
    except ValueError:
        catalog = []
    if task not in {entry.get("name") for entry in catalog}:
        raise HTTPException(404, "Unknown background job")


def _latest(client, task):
    latest = client.hget(PREFIX + task, "latest")
    status = client.hget(PREFIX + "run:" + latest, "status") if latest else None
    return latest, status


def _stop_active(client, task):
    run_id, status = _latest(client, task)
    if status not in ACTIVE:
        return None
    if not _revoke(run_id, status == "running"):
        raise HTTPException(503, "No worker confirmed the stop, so the job was left as it was. Check the worker is running.")
    record(client, task, run_id, "stopped")
    return run_id


@contextmanager
def _starting(client, task):
    key = PREFIX + "starting:" + task
    if not client.set(key, "1", nx=True, ex=30):
        raise HTTPException(409, "Another start or restart of this job is in progress.")
    try:
        yield
    finally:
        client.delete(key)


def _start(client, task):
    run_id = str(uuid4())
    _celery_app.send_task(task, task_id=run_id, retry=False)
    record(client, task, run_id, "queued")
    return run_id


@router.post("/jobs/{task}/start", status_code=202)
@limiter.limit("20/minute")
def start_job(request: Request, task: str):
    client = connection()
    try:
        _known_task(client, task)
        with _starting(client, task):
            if task == MANUAL_PRICE or _latest(client, task)[1] in ACTIVE:
                raise HTTPException(409, "This job is already waiting or running.")
            return {"job_id": _start(client, task)}
    except (redis.RedisError, OperationalError) as exc:
        raise HTTPException(503, "Could not start the job. Refresh job status.") from exc


@router.post("/jobs/{task}/stop")
@limiter.limit("20/minute")
def stop_job(request: Request, task: str):
    client = connection()
    try:
        _known_task(client, task)
        run_id = _stop_active(client, task)
        if run_id is None:
            raise HTTPException(409, "This job is not waiting or running.")
        return {"stopped": run_id}
    except (redis.RedisError, OperationalError) as exc:
        raise HTTPException(503, "Could not stop the job. Refresh job status.") from exc


@router.post("/jobs/{task}/restart", status_code=202)
@limiter.limit("20/minute")
def restart_job(request: Request, task: str):
    client = connection()
    try:
        _known_task(client, task)
        with _starting(client, task):
            _stop_active(client, task)
            return {"job_id": _start(client, task)}
    except (redis.RedisError, OperationalError) as exc:
        raise HTTPException(503, "Could not restart the job. Refresh job status.") from exc
