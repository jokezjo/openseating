"""First end-to-end slice: rules.csv -> relation matrix -> test room -> seating, printed to the console."""

import sys

import numpy as np

from people import all_tags, expand_rules, load_people, name_tag_collisions
from relations import PAIR_RELATIONS, build_matrix, find_contradictions, load_rules
from room import make_test_room
from seating import find_seating, wish_scores


def main(names_path="nodes.csv", rules_path="rules.csv"):
    people = load_people(names_path)
    names = [p.name for p in people]
    for hint in name_tag_collisions(people):
        print("Hint:", hint)
    rules = load_rules(rules_path, names, all_tags(people))
    pair_rules, _ = expand_rules(rules, people)  # focus points need the GUI (no focus rules here)
    M = build_matrix(pair_rules, names)
    room = make_test_room()

    contradictions = find_contradictions(M, names)
    if contradictions:
        print("Contradicting wishes:")
        for message in contradictions:
            print("  " + message)
        print()

    if len(names) > room.n_seats:
        sys.exit(f"{len(names)} people but only {room.n_seats} seats: add seats or remove names.")

    seat_of, score = find_seating(M, room)

    person_at = {seat: names[p] for p, seat in enumerate(seat_of)}
    for t, table in enumerate(room.tables):
        seats = np.flatnonzero(room.table_of_seat == t)
        guests = [person_at.get(seat, "(empty)") for seat in seats]
        print(f"{table.name} ({table.seats} seats): " + ", ".join(guests))
    if len(room.overlapping):
        print("Overlapping chairs (closer than 0.6 m): " + ", ".join(room.seat_label(s) for s in room.overlapping))

    print(f"\nTotal score: {score:.2f}  (d_max={room.d_max:.2f}, d0={room.d0:.2f}, k={room.k})")
    print("\nWishes:")
    scores = wish_scores(M, room, seat_of)
    for a, b, r in zip(*np.nonzero(M)):
        if a == b:  # sit_alone
            relation = PAIR_RELATIONS[r] if M[a, b, r] > 0 else "not_alone"
            print(f"  {names[a]}: {relation} {abs(M[a, b, r]):g}  score={scores[a, b, r]:+.2f}")
            continue
        d = room.distance[seat_of[a], seat_of[b]]
        print(f"  {names[a]} -> {names[b]}: {PAIR_RELATIONS[r]} {M[a, b, r]:g}  d={d:.2f}  score={scores[a, b, r]:+.2f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
