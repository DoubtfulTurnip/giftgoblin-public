import os
import sys
import threading
import time

import pytest
import redis

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))
import byparr_slots  # noqa: E402

KEY = "gg:test:byparr-slots"


@pytest.fixture
def store():
    client = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    client.delete(KEY)
    yield client
    client.delete(KEY)


def test_allows_up_to_the_limit_then_refuses(store):
    with byparr_slots.slot(store, 2, wait=0, lease=30, key=KEY) as first:
        with byparr_slots.slot(store, 2, wait=0, lease=30, key=KEY) as second:
            with byparr_slots.slot(store, 2, wait=0, lease=30, key=KEY) as third:
                assert (first, second, third) == (True, True, False)


def test_slot_is_released_on_exit_and_on_error(store):
    with pytest.raises(ValueError):
        with byparr_slots.slot(store, 1, wait=0, lease=30, key=KEY):
            raise ValueError
    assert store.zcard(KEY) == 0
    with byparr_slots.slot(store, 1, wait=0, lease=30, key=KEY) as again:
        assert again is True


def test_waits_for_a_slot_to_free_up(store):
    release = threading.Event()

    def hold():
        with byparr_slots.slot(store, 1, wait=0, lease=30, key=KEY):
            release.wait(2)

    thread = threading.Thread(target=hold)
    thread.start()
    time.sleep(0.2)
    threading.Timer(0.4, release.set).start()
    started = time.monotonic()
    with byparr_slots.slot(store, 1, wait=3, lease=30, key=KEY) as got:
        assert got is True
    assert time.monotonic() - started >= 0.3
    thread.join()


def test_expired_lease_does_not_block_forever(store):
    store.zadd(KEY, {"crashed-holder": time.time() - 1})
    with byparr_slots.slot(store, 1, wait=0, lease=30, key=KEY) as got:
        assert got is True


def test_fails_open_when_redis_is_unavailable():
    broken = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    with byparr_slots.slot(broken, 1, wait=0, lease=30, key=KEY) as got:
        assert got is True
