"""Small Redis records shared by the API, Beat and Celery workers."""
import os
import time

import redis

PREFIX = "gg:jobs:"
MANUAL_PRICE = "manual.price_recheck"
RETENTION = 45 * 86400


ACTIVE = ("queued", "running", "retrying")

JOB_INFO = {
    "tasks.check_all_item_prices": ("Daily price check",
        "Looks up the current price of every watched item and sends price drop alerts.",
        "Every day at 3:00 am (UTC)"),
    "tasks.send_birthday_notifications": ("Birthday reminders",
        "Reminds group members a week before someone's birthday.",
        "Every day at 9:00 am (UTC)"),
    "tasks.send_list_update_digest": ("Wishlist update digest",
        "Emails people a summary of items their group members have added to wishlists.",
        "Every day at 8:00 am (UTC)"),
    "tasks.check_item_urls": ("Monthly link check",
        "Confirms item links still open and tells owners about items whose details cannot be fetched.",
        "On the 15th of each month at 9:00 am (UTC)"),
    "tasks.send_birthday_setup_prompts": ("Birthday setup nudge",
        "Sends a notification to people who have not set their birthday yet.",
        "On the 1st of every month at 10:00 am (UTC)"),
    "tasks.auto_backup": ("Daily database backup",
        "Saves a copy of the database. It only does this if automatic backups are switched on in the Backups tab.",
        "Every day at 2:00 am (UTC)"),
    "tasks.check_unwatch_item_prices": ("Weekly check of unwatched items",
        "Quietly refreshes prices for items nobody is watching, so their price graph stays current.",
        "Every Monday at 4:00 am (UTC)"),
    "tasks.release_expired_reservations": ("Release finished reservations",
        "Makes items available again once a reservation has run its 7 days.",
        "Every hour, on the hour"),
    "tasks.send_reservation_expiry_warnings": ("Reservation ending warnings",
        "Warns people the day before their reservation ends.",
        "Every hour, at 30 minutes past"),
    MANUAL_PRICE: ("Manual price recheck",
        "A price check for a single item that an admin asked for.", "Only when requested"),
}


def describe(entry):
    title, description, schedule_text = JOB_INFO.get(entry["name"], (None, "", ""))
    if title is None:
        title = entry["name"].removeprefix("tasks.").replace("_", " ").capitalize()
    entry.update(title=title, description=description, schedule_text=schedule_text)
    entry["can_start"] = entry["name"] != MANUAL_PRICE
    entry["active"] = entry.get("status") in ACTIVE


def connection():
    return redis.Redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"),
                                decode_responses=True, socket_connect_timeout=2, socket_timeout=2)


def record(client, name, run_id, phase, now=None):
    """Keep overlapping runs separate, including a fast worker finishing before publish returns."""
    now = time.time() if now is None else now
    summary = PREFIX + name
    run = PREFIX + "run:" + run_id
    with client.pipeline() as pipe:
        while True:
            try:
                pipe.watch(run, summary)
                first_event = not pipe.exists(run)
                pipe.multi()
                if first_event:
                    pipe.hset(summary, "latest", run_id)
                if phase == "queued":
                    pipe.hsetnx(run, "status", phase)
                    pipe.hsetnx(run, "queued", now)
                elif phase in ("running", "retrying"):
                    pipe.hset(run, "status", phase)
                    if phase == "running":
                        pipe.hsetnx(run, "started", now)
                        pipe.hset(summary, "last_start", now)
                else:
                    pipe.hset(run, mapping={"status": phase, "finished": now})
                    pipe.hset(summary, mapping={"last_completion": now, "last_outcome": phase})
                    if phase in ("completed", "failed"):
                        field = "last_success" if phase == "completed" else "last_failure"
                        pipe.hset(summary, field, now)
                pipe.expire(run, RETENTION)
                pipe.expire(summary, RETENTION)
                pipe.execute()
                return
            except redis.WatchError:
                continue


def details(client, entries, now):
    with client.pipeline(transaction=False) as pipe:
        for entry in entries:
            pipe.hgetall(PREFIX + entry["name"])
        summaries = pipe.execute()
        for summary in summaries:
            pipe.hgetall(PREFIX + "run:" + summary.get("latest", ""))
        runs = pipe.execute()
    for entry, summary, run in zip(entries, summaries, runs):
        entry.update(summary)
        entry.update(run)
        entry.setdefault("status", "unknown")
        entry["overdue"] = bool(entry.get("next_due") and now > entry["next_due"] + 60)
        if run.get("finished") and run.get("started"):
            entry["duration"] = max(0, float(run["finished"]) - float(run["started"]))
        describe(entry)
    return entries
