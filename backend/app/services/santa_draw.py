"""Uniform, unpredictable Secret Santa draws without exposing participant data."""

from functools import lru_cache
from secrets import SystemRandom

_RANDOM = SystemRandom()
_RANDOM_ATTEMPTS = 200
_EXACT_LIMIT = 16


class DrawRetryExhausted(Exception):
    """A feasible large draw exceeded the bounded uniform sampling budget."""


def _allowed_masks(ids, exclusions):
    return [
        sum(
            1 << i
            for i, receiver in enumerate(ids)
            if giver != receiver
            and (giver, receiver) not in exclusions
            and (receiver, giver) not in exclusions
        )
        for giver in ids
    ]


def _has_perfect_matching(masks):
    """Test feasibility only; never use this deterministic matching as a draw."""
    matched = {}

    def augment(giver, seen):
        remaining = masks[giver]
        while remaining:
            bit = remaining & -remaining
            remaining ^= bit
            if bit in seen:
                continue
            seen.add(bit)
            if bit not in matched or augment(matched[bit], seen):
                matched[bit] = giver
                return True
        return False

    return all(augment(giver, set()) for giver in range(len(masks)))


def _exact_draw(ids, masks, rng):
    """Each admissible assignment owns exactly one uniformly sampled ticket."""
    size = len(ids)
    # Constrained rows first reduces the number of explored states.
    order = sorted(range(size), key=lambda i: masks[i].bit_count())
    masks = [masks[i] for i in order]

    @lru_cache(maxsize=None)
    def count(available):
        if not available:
            return 1
        choices = available & masks[size - available.bit_count()]
        total = 0
        while choices:
            bit = choices & -choices
            choices ^= bit
            total += count(available ^ bit)
        return total

    available = (1 << size) - 1
    total = count(available)
    if not total:
        return None
    ticket = rng.randrange(total)
    mapping = {}
    for giver in order:
        choices = available & masks[size - available.bit_count()]
        while choices:
            bit = choices & -choices
            choices ^= bit
            ways = count(available ^ bit)
            if ticket < ways:
                mapping[ids[giver]] = ids[bit.bit_length() - 1]
                available ^= bit
                break
            ticket -= ways
    return mapping


def generate_derangement(ids, exclusions):
    """Return a uniform valid permutation, or None only when impossible.

    Rejection sampling is efficient for ordinary events and every accepted
    permutation is equally likely. For small constrained events use exact
    counting and unranking on exhaustion; it cannot favour backtracking order.
    Larger feasible events are never reported as impossible merely on timeout.
    """
    if not ids or len(set(ids)) != len(ids):
        return None
    masks = _allowed_masks(ids, exclusions)
    if not _has_perfect_matching(masks):
        return None
    index = {pid: i for i, pid in enumerate(ids)}
    for _ in range(_RANDOM_ATTEMPTS):
        shuffled = ids[:]
        _RANDOM.shuffle(shuffled)
        if all(mask & (1 << index[receiver]) for mask, receiver in zip(masks, shuffled)):
            return dict(zip(ids, shuffled))
    if len(ids) <= _EXACT_LIMIT:
        return _exact_draw(ids, masks, _RANDOM)
    raise DrawRetryExhausted

