"""Deterministic exact checks; never depend on a statistical flake."""

import itertools
import unittest
from unittest.mock import patch

from app.services import santa_draw


class Ticket:
    def __init__(self, value, total):
        self.value, self.total = value, total

    def randrange(self, total):
        assert self.total == total
        return self.value


class FixedInvalidShuffle:
    def shuffle(self, values):
        pass

    def randrange(self, total):
        return 0


def all_valid(ids, exclusions):
    return {
        tuple(p)
        for p in itertools.permutations(ids)
        if all(
            g != r and (g, r) not in exclusions and (r, g) not in exclusions
            for g, r in zip(ids, p)
        )
    }


class SantaRandomnessTests(unittest.TestCase):
    def test_each_exact_ticket_is_one_unique_valid_draw(self):
        fixtures = [
            ([1, 2], set()),
            ([1, 2, 3, 4], set()),
            ([4, 2, 1, 3], {(1, 2)}),
            ([11, 7, 4, 9, 15, 2], {(11, 7), (4, 9), (15, 2)}),
            ([1, 2, 3], {(1, 2), (1, 3)}),
        ]
        for ids, exclusions in fixtures:
            with self.subTest(ids=ids, exclusions=exclusions):
                valid = all_valid(ids, exclusions)
                masks = santa_draw._allowed_masks(ids, exclusions)
                self.assertEqual(santa_draw._has_perfect_matching(masks), bool(valid))
                outcomes = []
                for ticket in range(len(valid)):
                    result = santa_draw._exact_draw(ids, masks, Ticket(ticket, len(valid)))
                    outcomes.append(tuple(result[i] for i in ids))
                self.assertEqual(set(outcomes), valid)
                self.assertEqual(len(outcomes), len(set(outcomes)))
                if not valid:
                    self.assertIsNone(santa_draw._exact_draw(ids, masks, Ticket(0, 0)))

    def test_all_smaller_exclusion_graphs_are_exactly_uniform(self):
        ids = list(range(4))
        edges = list(itertools.combinations(ids, 2))
        for flags in range(1 << len(edges)):
            exclusions = {edge for i, edge in enumerate(edges) if flags & (1 << i)}
            valid = all_valid(ids, exclusions)
            masks = santa_draw._allowed_masks(ids, exclusions)
            self.assertEqual(santa_draw._has_perfect_matching(masks), bool(valid))
            outcomes = [
                santa_draw._exact_draw(ids, masks, Ticket(ticket, len(valid)))
                for ticket in range(len(valid))
            ]
            self.assertEqual({tuple(d[i] for i in ids) for d in outcomes}, valid)
            self.assertEqual(len(outcomes), len(valid))
    def test_forced_exhaustion_uses_exact_uniform_fallback(self):
        ids = list(range(6))
        exclusions = {(0, 1), (2, 3), (4, 5)}
        with patch.object(santa_draw, "_RANDOM", FixedInvalidShuffle()):
            result = santa_draw.generate_derangement(ids, exclusions)
        self.assertIn(tuple(result[i] for i in ids), all_valid(ids, exclusions))

    def test_impossible_versus_large_feasible_retry_exhaustion(self):
        with patch.object(santa_draw, "_RANDOM", FixedInvalidShuffle()):
            self.assertIsNone(santa_draw.generate_derangement([0, 1], {(0, 1)}))
            with self.assertRaises(santa_draw.DrawRetryExhausted):
                santa_draw.generate_derangement(list(range(17)), set())

    def test_system_random_and_mutual_exclusions(self):
        self.assertIsInstance(santa_draw._RANDOM, santa_draw.SystemRandom)
        ids = list(range(6))
        exclusions = {(0, 1), (2, 3), (4, 5)}
        valid = all_valid(ids, exclusions)
        for _ in range(100):
            result = santa_draw.generate_derangement(ids, exclusions)
            self.assertIn(tuple(result[i] for i in ids), valid)


if __name__ == "__main__":
    unittest.main()

