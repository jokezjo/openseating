"""Mapping people to seats: scoring a seating and searching for a good one.

A seating is an array `seat_of`, where seat_of[person] is that person's seat.

Score of one wish (strength s, distance d between the two seats):
- next_to:         s * g(d)   (1 when adjacent, 0 at d0, floor -k)
- not_next_to:     s * h(d)   (-k when adjacent, approaching 1 far away)
- same_table:      +s if at the same table, else -k * s
- different_table: +s if at different tables, else -k * s
- sit_alone:       s * (1 - crowding), crowding = sum over other seated people of
                   e^(-(d-1)/tau) (1 per neighbour, fading with distance)
- not_alone:       s * min(crowding, 1): the first neighbour counts fully, more add nothing,
                   so someone alone gains more from a neighbour than anyone from a second one.
                   Not a sum over pairs: improve() rescores it separately (needs_delta).
- alternating:     +s if the two sit directly next to each other, else 0 (tag rules only;
                   each person gains most with members of the other tag on both sides)
- close_to / far_from a focus point: per person and seat, s * e^(-d/tau) or s * (1 - e^(-d/tau)),
                   d = metres / 0.6 (never negative); held in U (people x seats), see focus_table
Each score is then multiplied by its relation's weight (RELATION_WEIGHTS).
Both directions are scored, so mutual wishes count twice, and opposite wishes
count against each other: the stronger one wins.
"""

import numpy as np

from relations import ALTERNATING, DIFFERENT_TABLE, NEXT_TO, NOT_ALONE, NOT_NEXT_TO, PAIR_RELATIONS, SAME_TABLE, SIT_ALONE

EPSILON = 1e-9  # a move must improve the score by more than this to count


class SearchCancelled(Exception):
    """The user cancelled the search."""


def _never():
    return False


def _ignore(fraction):
    pass
# Weight per relation type (later: settings). Negative wishes count a little more.
RELATION_WEIGHTS = {"next_to": 1.0, "not_next_to": 1.1, "same_table": 1.0, "different_table": 1.1, "sit_alone": 1.0, "alternating": 1.0, "not_alone": 1.0}
WEIGHTS = np.array([RELATION_WEIGHTS[r] for r in PAIR_RELATIONS])  # in the order of M's last axis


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
    scores[:, :, ALTERNATING] = M[:, :, ALTERNATING] * room.adjacent[rows, cols]
    scores[:, :, NOT_ALONE] = np.diag(np.diag(M[:, :, NOT_ALONE]) * np.minimum(crowd.sum(axis=1), 1))
    return scores * WEIGHTS


def total_score(M, room, seat_of, placed=None, U=None):
    """Sum of all wish scores (U: focus scores, people x seats). With `placed`, only placed people count."""
    scores = wish_scores(M, room, seat_of, placed)
    if placed is not None:
        scores = scores * (placed[:, None] & placed[None, :])[:, :, None]
    total = float(scores.sum())
    if U is not None:
        focus = U[np.arange(len(seat_of)), seat_of]
        total += float(focus.sum() if placed is None else focus[placed].sum())
    return total


def pair_weights(M):
    """Fold every pair's wishes (both directions, weighted) into symmetric (N, N, 5) weights.

    The total score is a sum over pairs of people plus a constant per sit_alone wish
    (s * (1 - crowding) = s - sum of s * crowd over the others). So seating or moving one
    person only changes the pairs that person is part of, and only those are rescored.
    Returns (P, alone): P[a, b] = [next_to, not_next_to, same_table, different_table, crowd]
    weights of the pair, alone[a] = a's weighted sit_alone strength (the constant).
    """
    n = M.shape[0]
    W = M * WEIGHTS
    everyone = np.arange(n)
    alone = W[everyone, everyone, SIT_ALONE]
    P = W + W.transpose(1, 0, 2)
    P[:, :, SIT_ALONE] = alone[:, None] + alone[None, :]
    P[:, :, NOT_ALONE] = 0  # not a pair score, see needs_delta
    P[everyone, everyone] = 0
    return P, alone


def seat_factors(room):
    """(5, S, S): what one unit of each pair weight is worth for two people in seats s and t."""
    same, k = room.same_table, room.k
    return np.stack([room.g, room.h, np.where(same, 1, -k), np.where(same, -k, 1), -room.crowd, room.adjacent,
                     np.zeros_like(room.crowd)])


def focus_table(W, room, points):
    """U (people x seats): each person's focus score in each seat. W from relations.build_focus.
    Recompute ("Apply") when focus points, their tags or the tables change."""
    return np.einsum("npm,spm->ns", W, room.focus_values(points))


def pair_values(P, F, person, seats, others, other_seats):
    """Score of each pair (person, other), with `person` at each of `seats`.

    Shape (len(seats), len(others)). The constant of a sit_alone wish is not included.
    """
    s, t = np.asarray(seats)[:, None], np.asarray(other_seats)[None, :]
    return np.einsum("cr,rsc->sc", P[person, others], F[:, s, t])


def needs_delta(needs, crowd, seat_of, a, b_at):
    """Change of the not_alone scores (sum of s * min(crowding, 1)) if person a moves to each seat t.
    needs: weighted not_alone strength per person; b_at[t]: who sits at t now (-1 if empty), who
    then moves to a's seat. A swap leaves everyone else's crowding as it is; a move to an empty
    seat changes the crowding of everyone near the old and the new seat."""
    source = seat_of[a]
    seats = np.arange(len(b_at))
    c = crowd[seat_of][:, seat_of].sum(axis=1)  # crowding of each person now
    row = crowd[:, seat_of].sum(axis=1)  # crowding at each seat from everyone now
    f = lambda x: np.minimum(x, 1)
    delta = np.zeros(len(b_at))
    # a after the move: everyone stays except a; on a swap, b moves from t to a's old seat
    a_new = np.where(b_at >= 0, row, row - crowd[:, source])  # crowd[t, t] = 0
    delta += needs[a] * (f(a_new) - f(c[a]))
    taken = b_at >= 0
    b = b_at[taken]
    delta[taken] += needs[b] * (f(row[source]) - f(c[b]))
    # move to an empty seat t: every other person p loses crowd[p, source] and gains crowd[p, t]
    empty = ~taken
    others = np.flatnonzero((needs > 0) & (np.arange(len(seat_of)) != a))
    if len(others) and empty.any():
        near = crowd[seat_of[others]]  # (others, seats)
        new = c[others, None] - near[:, [source]] + near[:, empty]
        delta[empty] += (needs[others, None] * (f(new) - f(c[others, None]))).sum(axis=0)
    delta[source] = 0
    return delta


def greedy_start(M, room, rng, U=None, fixed=None):
    """Place people one by one, each at the free seat that scores best so far.

    fixed: {person: seat} placed first and never moved (locked people).

    The next person is the one with the strongest wishes (both directions)
    towards the people already placed; ties are broken at random.
    Only the new person's pairs with already placed people are scored.
    """
    n = M.shape[0]
    P, _ = pair_weights(M)
    F = seat_factors(room)
    connection = M.sum(axis=2)
    connection = connection + connection.T
    seat_of = np.zeros(n, dtype=int)
    placed = np.zeros(n, dtype=bool)
    free = np.ones(room.n_seats, dtype=bool)
    for person, seat in (fixed or {}).items():
        seat_of[person], placed[person], free[seat] = seat, True, False

    while not placed.all():
        strength = connection[:, placed].sum(axis=1)
        strength[placed] = -1
        person = rng.choice(np.flatnonzero(strength == strength.max()))

        candidates = rng.permutation(np.flatnonzero(free))  # random order breaks ties at random
        others = np.flatnonzero(placed)
        values = pair_values(P, F, person, candidates, others, seat_of[others]).sum(axis=1)
        if U is not None:
            values = values + U[person, candidates]
        seat_of[person] = candidates[np.argmax(values)]
        placed[person] = True
        free[seat_of[person]] = False
    return seat_of


def improve(M, room, seat_of, max_passes=100, cancel=_never, progress=_ignore, U=None, fixed=None):
    """Move each person to their best seat (swapping with whoever sits there) while the score strictly improves.
    People in `fixed` ({person: seat}) neither move nor get swapped away.

    A move only changes the pairs of the one or two people who move, so for each person
    the change is computed for all target seats at once from those pairs only.
    Q[a, c] holds the current score of pair (a, c) and is updated after each move.
    """
    P, _ = pair_weights(M)
    F = seat_factors(room)
    n, seats = len(seat_of), np.arange(room.n_seats)
    seat_of = seat_of.copy()
    person_at = np.full(room.n_seats, -1)
    person_at[seat_of] = np.arange(n)
    locked = np.zeros(n, dtype=bool)
    locked[list(fixed or {})] = True
    needs = np.diag(M[:, :, NOT_ALONE]) * RELATION_WEIGHTS["not_alone"]
    Q = np.einsum("acr,rac->ac", P, F[:, seat_of][:, :, seat_of])

    def pair_at(a, bs, sa, sb):
        """Score of pairs (a, b) for each b in bs, with a at seats sa and b at seats sb (elementwise)."""
        sa, sb = np.broadcast_arrays(sa, sb, bs)[:2]
        return np.einsum("br,rb->b", P[a, bs], F[:, sa, sb])

    for done_passes in range(max_passes):
        improved = False
        for a in range(n):
            if cancel():
                raise SearchCancelled
            if locked[a]:
                continue
            # The number of passes isn't known in advance: each pass fills half of the remaining bar.
            progress(1 - 0.5 ** (done_passes + a / n))
            source = seat_of[a]
            current = Q.sum(axis=1)
            # a's pairs with everyone, for a at every seat (others where they sit now)
            a_at = np.einsum("cr,rtc->t", P[a], F[:, :, seat_of])
            delta = a_at - current[a]
            # seats with someone: that person b moves to a's seat (swap)
            taken = np.flatnonzero((person_at >= 0) & (seats != source))
            b = person_at[taken]
            b_at_source = np.einsum("bcr,rc->b", P[b], F[:, source, seat_of])
            delta[taken] += (b_at_source - current[b] + Q[a, b]
                             - pair_at(a, b, taken, taken) - pair_at(a, b, source, source)
                             + pair_at(a, b, taken, source))
            if needs.any():
                delta += needs_delta(needs, room.crowd, seat_of, a, person_at)
            if U is not None:  # focus scores depend only on a person's own seat
                delta += U[a] - U[a, source]
                delta[taken] += U[b, source] - U[b, taken]
            delta[source] = 0
            delta[seat_of[locked]] = -np.inf  # can't swap with a locked person
            target = int(np.argmax(delta))
            if delta[target] <= EPSILON:
                continue
            improved = True
            other = person_at[target]
            seat_of[a] = target
            person_at[target], person_at[source] = a, other
            if other >= 0:
                seat_of[other] = source
            for moved in (a, other):
                if moved >= 0:
                    Q[moved] = pair_at(moved, np.arange(n), seat_of[moved], seat_of)
                    Q[:, moved] = Q[moved]
        if not improved:
            break
    return seat_of, total_score(M, room, seat_of, U=U)


def find_seating(M, room, runs=3, seed=None, cancel=None, progress=None, U=None, fixed=None):
    """Best seating out of several greedy-start + improvement runs.

    cancel: called often; when it returns True the search stops with SearchCancelled
            (e.g. threading.Event().is_set from the GUI).
    progress: called with the finished fraction (0..1) of the whole search.
    fixed: {person index: seat} of locked people, kept where they are.
    """
    if M.shape[0] > room.n_seats:
        raise ValueError(f"{M.shape[0]} people but only {room.n_seats} seats")
    cancel = cancel or _never
    report = progress or _ignore
    rng = np.random.default_rng(seed)
    best_seat_of, best_value = None, -np.inf
    for run in range(runs):
        if cancel():
            raise SearchCancelled
        start = greedy_start(M, room, rng, U, fixed)
        seat_of, value = improve(M, room, start, cancel=cancel, progress=lambda f: report((run + f) / runs), U=U, fixed=fixed)
        if value > best_value:
            best_seat_of, best_value = seat_of, value
    report(1.0)
    return best_seat_of, best_value
