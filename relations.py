"""Relation graph layer: rule list -> relation matrix.

A rule is (A, relation, B, strength): A's wish about B. A side is a person ("Anna"),
a tag ("tag:student", expanded into its people in people.py) or, for close_to / far_from,
a focus point ("focus:stage"). alternating is only allowed between tags.
The matrix M has shape (N, N, 6) over PAIR_RELATIONS: M[a, b, r] is the strength of
A's wish of relation r about B. Rules are directed, so M[a, b] and M[b, a] are separate.
sit_alone has no partner (B = None) and is stored as A's wish about A: M[a, a, SIT_ALONE].
not_alone is its opposite and stored in the same place with a negative sign, so it rewards
having people around instead of punishing it.
Every rule counts as it is; two rules with the same A, relation and B add up.
"""

import csv

import numpy as np

PAIR_RELATIONS = ["next_to", "not_next_to", "same_table", "different_table", "sit_alone", "alternating"]
NEXT_TO, NOT_NEXT_TO, SAME_TABLE, DIFFERENT_TABLE, SIT_ALONE, ALTERNATING = range(len(PAIR_RELATIONS))
FOCUS_RELATIONS = ["close_to", "far_from"]  # wishes about a focus point (scored per person and seat)
CLOSE_TO, FAR_FROM = range(len(FOCUS_RELATIONS))
NOT_ALONE = "not_alone"  # the opposite of sit_alone, stored as -strength in M[a, a, SIT_ALONE]
RELATIONS = PAIR_RELATIONS + [NOT_ALONE] + FOCUS_RELATIONS
TAG_ONLY = ["alternating"]  # relations allowed only between two tags
NO_PARTNER = ["sit_alone", NOT_ALONE]  # relations whose B is None
MAX_STRENGTH = 5

# Pairs of relations that contradict each other (used for warnings).
CONTRADICTIONS = [(NEXT_TO, NOT_NEXT_TO), (SAME_TABLE, DIFFERENT_TABLE)]


def load_names(path):
    """Read the guest names from a CSV file with a "Names" column."""
    from people import load_people

    return [p.name for p in load_people(path)]


def load_rules(path, names, tags=(), focus_points=()):
    """Read and check rules from a CSV file with columns A, relation, B, strength.

    A and B are names, "tag:<tag>", or (B of close_to / far_from) "focus:<point name>".
    """
    known, tags, points = set(names), set(tags), set(focus_points)

    def kind(side):
        if side == "everyone":
            return "tag"  # a group like a tag
        if side.startswith("tag:"):
            return "tag" if side[4:] in tags else None
        if side.startswith("focus:"):
            return "focus" if side[6:] in points else None
        return "person" if side in known else None

    rules = []
    with open(path, newline="", encoding="utf-8") as f:
        for line, row in enumerate(csv.DictReader(f), start=2):
            a, relation, b = row["A"].strip(), row["relation"].strip(), row["B"].strip()
            where = f"{path}, line {line}"
            if relation not in RELATIONS:
                raise ValueError(f"{where}: unknown relation '{relation}', use one of {RELATIONS}")
            kind_a = kind(a)
            if kind_a not in ("person", "tag"):
                raise ValueError(f"{where}: unknown person or tag A '{a}'")
            if relation in NO_PARTNER:
                if b and b != "None":
                    raise ValueError(f"{where}: {relation} takes no partner B, write None")
                b = None
            elif not b or b == "None":
                raise ValueError(f"{where}: {relation} needs a partner B")
            elif relation in FOCUS_RELATIONS:
                if kind(b) != "focus":
                    raise ValueError(f"{where}: {relation} needs a known focus point B, like focus:stage")
            elif kind(b) not in ("person", "tag"):
                raise ValueError(f"{where}: unknown person or tag B '{b}'")
            elif a == b and kind_a == "person":
                raise ValueError(f"{where}: a rule needs two different people")
            if relation in TAG_ONLY and not (kind_a == "tag" and kind(b) == "tag"):
                raise ValueError(f"{where}: {relation} is only allowed between two tags")
            strength = float(row["strength"])
            if not 0 <= strength <= MAX_STRENGTH:
                raise ValueError(f"{where}: strength must be between 0 and {MAX_STRENGTH}")
            rules.append((a, relation, b, strength))
    return rules


def build_matrix(rules, names):
    """Turn person rules (see people.expand_rules) into the (N, N, 6) relation matrix."""
    index = {name: i for i, name in enumerate(names)}
    M = np.zeros((len(names), len(names), len(PAIR_RELATIONS)))
    for a, relation, b, strength in rules:
        if relation == NOT_ALONE:
            M[index[a], index[a], SIT_ALONE] -= strength
        else:
            M[index[a], index[a if b is None else b], PAIR_RELATIONS.index(relation)] += strength
    return M


def build_focus(focus_rules, names, point_names):
    """(N, P, 2) strengths of every person's close_to / far_from wish about every focus point."""
    index = {name: i for i, name in enumerate(names)}
    points = {name: i for i, name in enumerate(point_names)}
    W = np.zeros((len(names), len(point_names), len(FOCUS_RELATIONS)))
    for person, relation, point, strength in focus_rules:
        W[index[person], points[point], FOCUS_RELATIONS.index(relation)] += strength
    return W


def find_contradictions(M, names):
    """List wishes where one person asks for two contradicting relations about the same partner."""
    messages = []
    for r1, r2 in CONTRADICTIONS:
        for a, b in zip(*np.nonzero((M[:, :, r1] > 0) & (M[:, :, r2] > 0))):
            messages.append(
                f"{names[a]} -> {names[b]}: {PAIR_RELATIONS[r1]} {M[a, b, r1]:g} "
                f"and {PAIR_RELATIONS[r2]} {M[a, b, r2]:g} (both count)"
            )
    return messages
