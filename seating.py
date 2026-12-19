"""Mapping people to seats: scoring a seating and searching for a good one.

A seating is an array `seat_of`, where seat_of[person] is that person's seat.

Score of one wish (strength s, distance d between the two seats):
- next_to:         s * g(d)   (1 when adjacent, 0 at d0, floor -k)
- not_next_to:     s * h(d)   (-k when adjacent, approaching 1 far away)
- same_table:      +s if at the same table, else -k * s
- different_table: +s if at different tables, else -k * s
- sit_alone:       s * (1 - crowding), crowding = sum over other seated people of
                   e^(-(d-1)/tau) (1 per neighbour, fading with distance)
Each score is then multiplied by its relation's weight (RELATION_WEIGHTS).
Both directions are scored, so mutual wishes count twice, and opposite wishes
count against each other: the stronger one wins.
"""

import numpy as np

from relations import DIFFERENT_TABLE, NEXT_TO, NOT_NEXT_TO, RELATIONS, SAME_TABLE, SIT_ALONE

EPSILON = 1e-9  # a move must improve the score by more than this to count
# Weight per relation type (later: settings). Negative wishes count a little more.
RELATION_WEIGHTS = {"next_to": 1.0, "not_next_to": 1.1, "same_table": 1.0, "different_table": 1.1, "sit_alone": 1.0}
WEIGHTS = np.array([RELATION_WEIGHTS[r] for r in RELATIONS])  # in the order of M's last axis


def wish_scores(M, room, seat_of, placed=None):
    """Score of every wish for this seating, shape like M. With `placed`, only placed people crowd."""
    rows, cols = seat_of[:, None], seat_of[None, :]
    same = room.same_table[rows, cols]
    k = room.k

    scores = np.empty_like(M)
    scores[:, :, NEXT_TO] = M[:, :, NEXT_TO] * room.g[rows, cols]
    scores[:, :, NOT_NEXT_TO] = M[:, :, NOT_NEXT_TO] * room.h[rows, cols]
    scores[:, :, SAME_TABLE] = M[:, :, SAME_TABLE] * np.where(same, 1, -k)
    scores[:, :, DIFFERENT_TABLE] = M[:, :, DIFFERENT_TABLE] * np.where(same, -k, 1)
    crowd = room.crowd[rows, cols] if placed is None else room.crowd[rows, cols] * placed[None, :]
    scores[:, :, SIT_ALONE] = np.diag(np.diag(M[:, :, SIT_ALONE]) * (1 - crowd.sum(axis=1)))
    return scores * WEIGHTS


def total_score(M, room, seat_of, placed=None):
    """Sum of all wish scores. With `placed`, only pairs of placed people count."""
    scores = wish_scores(M, room, seat_of, placed)
    if placed is not None:
        scores = scores * (placed[:, None] & placed[None, :])[:, :, None]
    return float(scores.sum())


def greedy_start(M, room, rng):
    """Place people one by one, each at the free seat that scores best so far.

    The next person is the one with the strongest wishes (both directions)
    towards the people already placed; ties are broken at random.
    """
    n = M.shape[0]
    connection = M.sum(axis=2)
    connection = connection + connection.T
    seat_of = np.zeros(n, dtype=int)
    placed = np.zeros(n, dtype=bool)
    free = set(range(room.n_seats))

    while not placed.all():
        strength = connection[:, placed].sum(axis=1)
        strength[placed] = -1
        person = rng.choice(np.flatnonzero(strength == strength.max()))
        placed[person] = True

        best_seat, best_value = None, -np.inf
        for seat in rng.permutation(sorted(free)):
            seat_of[person] = seat
            value = total_score(M, room, seat_of, placed)
            if value > best_value:
                best_seat, best_value = seat, value
        seat_of[person] = best_seat
        free.remove(best_seat)
    return seat_of


def improve(M, room, seat_of, max_passes=100):
    """Move people to other seats (swapping with whoever sits there) while the score strictly improves."""
    seat_of = seat_of.copy()
    person_at = np.full(room.n_seats, -1)
    person_at[seat_of] = np.arange(len(seat_of))
    current = total_score(M, room, seat_of)

    for _ in range(max_passes):
        improved = False
        for a in range(len(seat_of)):
            for target in range(room.n_seats):
                source, b = seat_of[a], person_at[target]
                if target == source:
                    continue
                seat_of[a] = target
                if b >= 0:
                    seat_of[b] = source
                value = total_score(M, room, seat_of)
                if value > current + EPSILON:
                    current, improved = value, True
                    person_at[target], person_at[source] = a, b
                else:  # undo the move
                    seat_of[a] = source
                    if b >= 0:
                        seat_of[b] = target
        if not improved:
            break
    return seat_of, current


def find_seating(M, room, runs=3, seed=None):
    """Best seating out of several greedy-start + improvement runs."""
    if M.shape[0] > room.n_seats:
        raise ValueError(f"{M.shape[0]} people but only {room.n_seats} seats")
    rng = np.random.default_rng(seed)
    best_seat_of, best_value = None, -np.inf
    for _ in range(runs):
        seat_of, value = improve(M, room, greedy_start(M, room, rng))
        if value > best_value:
            best_seat_of, best_value = seat_of, value
    return best_seat_of, best_value
