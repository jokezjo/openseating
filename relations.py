"""Relation graph layer: rule list -> relation matrix.

A rule is (A, relation, B, strength): person A's wish about person B.
The matrix M has shape (N, N, 4): M[a, b, r] is the strength of A's wish of
relation r about B. Rules are directed, so M[a, b] and M[b, a] are separate.
sit_alone has no partner (B = None) and is stored as A's wish about A: M[a, a, SIT_ALONE].
Every rule counts as it is; two rules with the same A, relation and B add up.
"""

import csv

import numpy as np

RELATIONS = ["next_to", "not_next_to", "same_table", "different_table", "sit_alone"]
NEXT_TO, NOT_NEXT_TO, SAME_TABLE, DIFFERENT_TABLE, SIT_ALONE = range(len(RELATIONS))
NO_PARTNER = ["sit_alone"]  # relations whose B is None
MAX_STRENGTH = 5

# Pairs of relations that contradict each other (used for warnings).
CONTRADICTIONS = [(NEXT_TO, NOT_NEXT_TO), (SAME_TABLE, DIFFERENT_TABLE)]


def load_names(path):
    """Read the guest names from a CSV file with a "Names" column."""
    with open(path, newline="", encoding="utf-8") as f:
        names = [row["Names"].strip() for row in csv.DictReader(f)]
    names = [n for n in names if n]
    duplicates = {n for n in names if names.count(n) > 1}
    if duplicates:
        raise ValueError(f"Names must be unique, found duplicates: {sorted(duplicates)}")
    return names


def load_rules(path, names):
    """Read and check rules from a CSV file with columns A, relation, B, strength."""
    known = set(names)
    rules = []
    with open(path, newline="", encoding="utf-8") as f:
        for line, row in enumerate(csv.DictReader(f), start=2):
            a, relation, b = row["A"].strip(), row["relation"].strip(), row["B"].strip()
            where = f"{path}, line {line}"
            if a not in known:
                raise ValueError(f"{where}: unknown person A '{a}'")
            if relation not in RELATIONS:
                raise ValueError(f"{where}: unknown relation '{relation}', use one of {RELATIONS}")
            if relation in NO_PARTNER:
                if b and b != "None":
                    raise ValueError(f"{where}: {relation} takes no partner B, write None")
                b = None
            elif not b or b == "None":
                raise ValueError(f"{where}: {relation} needs a partner B")
            elif b not in known:
                raise ValueError(f"{where}: unknown person B '{b}'")
            elif a == b:
                raise ValueError(f"{where}: a rule needs two different people")
            strength = float(row["strength"])
            if not 0 <= strength <= MAX_STRENGTH:
                raise ValueError(f"{where}: strength must be between 0 and {MAX_STRENGTH}")
            rules.append((a, relation, b, strength))
    return rules


def build_matrix(rules, names):
    """Turn the rule list into the (N, N, 5) relation matrix."""
    index = {name: i for i, name in enumerate(names)}
    M = np.zeros((len(names), len(names), len(RELATIONS)))
    for a, relation, b, strength in rules:
        M[index[a], index[a if b is None else b], RELATIONS.index(relation)] += strength
    return M


def find_contradictions(M, names):
    """List wishes where one person asks for two contradicting relations about the same partner."""
    messages = []
    for r1, r2 in CONTRADICTIONS:
        for a, b in zip(*np.nonzero((M[:, :, r1] > 0) & (M[:, :, r2] > 0))):
            messages.append(
                f"{names[a]} -> {names[b]}: {RELATIONS[r1]} {M[a, b, r1]:g} "
                f"and {RELATIONS[r2]} {M[a, b, r2]:g} (both count)"
            )
    return messages
