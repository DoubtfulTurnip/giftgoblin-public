import time
from contextlib import contextmanager
from uuid import uuid4

KEY = "gg:byparr:slots"

_ACQUIRE = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
if redis.call('ZCARD', KEYS[1]) < tonumber(ARGV[2]) then
    redis.call('ZADD', KEYS[1], ARGV[3], ARGV[4])
    return 1
end
return 0
"""


@contextmanager
def slot(client, limit, wait, lease, key=KEY):
    holder = uuid4().hex
    acquired = False
    deadline = time.monotonic() + wait
    try:
        while True:
            now = time.time()
            if client.eval(_ACQUIRE, 1, key, now, limit, now + lease, holder):
                acquired = True
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(0.25)
    except Exception:
        yield True
        return
    try:
        yield acquired
    finally:
        if acquired:
            try:
                client.zrem(key, holder)
            except Exception:
                pass
