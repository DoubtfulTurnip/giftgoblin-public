import json
import os
import sys
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))
import job_monitor  # noqa: E402

from app.api import background_jobs  # noqa: E402
from tests.conftest import auth_headers, create_user  # noqa: E402

TASK = "tasks.auto_backup"
CATALOG = [{"name": TASK, "schedule": "<crontab: 0 2 * * *>", "timezone": "UTC", "next_due": 1.0},
           {"name": "tasks.some_new_task", "schedule": "x", "timezone": "UTC", "next_due": 1.0}]


@pytest.fixture
def admin(db_session):
    return auth_headers(create_user(db_session, "admin@example.test", "admin", is_admin=True))


@pytest.fixture
def jobs(monkeypatch):
    redis = background_jobs.connection()

    def clean():
        for key in redis.scan_iter(background_jobs.PREFIX + "*"):
            redis.delete(key)

    clean()
    redis.set(background_jobs.PREFIX + "catalog", json.dumps(CATALOG))
    send, revoke = MagicMock(), MagicMock()
    monkeypatch.setattr(background_jobs._celery_app, "send_task", send)
    monkeypatch.setattr(background_jobs, "_revoke", revoke)
    yield redis, send, revoke
    clean()


def row(client, admin, task=TASK):
    return next(j for j in client.get("/api/admin/jobs", headers=admin).json()["jobs"] if j["name"] == task)


def test_jobs_have_plain_english_details(client, admin, jobs):
    known = row(client, admin)
    assert known["title"] == "Daily database backup"
    assert len(known["description"]) > 20
    assert known["schedule_text"]
    assert known["can_start"] is True
    unknown = row(client, admin, "tasks.some_new_task")
    assert unknown["title"] == "Some new task"


def test_start_queues_the_task_once_and_refuses_while_active(client, admin, jobs):
    _, send, _ = jobs
    started = client.post(f"/api/admin/jobs/{TASK}/start", headers=admin)
    assert started.status_code == 202
    run_id = started.json()["job_id"]
    assert send.call_args.args[0] == TASK and send.call_args.kwargs["task_id"] == run_id
    assert row(client, admin)["status"] == "queued"
    assert client.post(f"/api/admin/jobs/{TASK}/start", headers=admin).status_code == 409


def test_start_rejects_unknown_tasks_and_non_admins(client, db_session, admin, jobs):
    assert client.post("/api/admin/jobs/tasks.not_real/start", headers=admin).status_code == 404
    member = auth_headers(create_user(db_session, "m@example.test", "member"))
    for action in ("start", "stop", "restart"):
        assert client.post(f"/api/admin/jobs/{TASK}/{action}", headers=member).status_code == 403


def test_stop_revokes_queued_run_without_killing_anything(client, admin, jobs):
    _, _, revoke = jobs
    run_id = client.post(f"/api/admin/jobs/{TASK}/start", headers=admin).json()["job_id"]
    stopped = client.post(f"/api/admin/jobs/{TASK}/stop", headers=admin)
    assert stopped.status_code == 200
    revoke.assert_called_once_with(run_id, False)
    assert row(client, admin)["status"] == "stopped"


def test_stop_terminates_a_running_task(client, admin, jobs):
    redis, _, revoke = jobs
    run_id = client.post(f"/api/admin/jobs/{TASK}/start", headers=admin).json()["job_id"]
    background_jobs.record(redis, TASK, run_id, "running")
    assert client.post(f"/api/admin/jobs/{TASK}/stop", headers=admin).status_code == 200
    revoke.assert_called_once_with(run_id, True)


def test_stop_with_nothing_running_is_a_conflict(client, admin, jobs):
    assert client.post(f"/api/admin/jobs/{TASK}/stop", headers=admin).status_code == 409


def test_restart_stops_the_active_run_and_starts_a_new_one(client, admin, jobs):
    _, send, revoke = jobs
    first = client.post(f"/api/admin/jobs/{TASK}/start", headers=admin).json()["job_id"]
    second = client.post(f"/api/admin/jobs/{TASK}/restart", headers=admin)
    assert second.status_code == 202
    assert second.json()["job_id"] != first
    revoke.assert_called_once_with(first, False)
    assert send.call_count == 2
    assert row(client, admin)["status"] == "queued"


def test_restart_works_when_nothing_is_running(client, admin, jobs):
    _, send, revoke = jobs
    assert client.post(f"/api/admin/jobs/{TASK}/restart", headers=admin).status_code == 202
    revoke.assert_not_called()
    assert send.call_count == 1


def test_revoked_task_is_recorded_as_stopped_by_the_worker(monkeypatch):
    recorded = []
    monkeypatch.setattr(job_monitor, "record", lambda store, name, run_id, outcome: recorded.append(outcome))
    monkeypatch.setattr(job_monitor, "monitored_name", lambda *a, **k: TASK)
    sender = MagicMock()
    job_monitor.completed(sender=sender, task_id="abc", retval=None, state="REVOKED")
    assert recorded == ["stopped"]


def test_concurrent_start_is_refused_while_another_start_is_in_flight(client, admin, jobs):
    redis, send, _ = jobs
    redis.set(background_jobs.PREFIX + "starting:" + TASK, "1", ex=30)
    assert client.post(f"/api/admin/jobs/{TASK}/start", headers=admin).status_code == 409
    send.assert_not_called()


def test_stop_is_not_recorded_when_no_worker_confirms_the_revoke(client, admin, jobs):
    _, _, revoke = jobs
    client.post(f"/api/admin/jobs/{TASK}/start", headers=admin)
    revoke.return_value = []
    assert client.post(f"/api/admin/jobs/{TASK}/stop", headers=admin).status_code == 503
    assert row(client, admin)["status"] == "queued"
