import numpy as np
import pytest

from extraction import check
from people import ALL_TAGS, EVERYONE, FocusPoint, Person, expand_rules, name_tag_collisions
from relations import build_focus, build_matrix, load_rules
from room import SEAT_WIDTH, Room, Table, make_test_room
from seating import find_seating, focus_table, improve, total_score

PEOPLE = [Person("Anna", ["student"]), Person("Max", ["student", "helper"]), Person("Eva", ["professor"]),
          Person("Tom", ["professor"]), Person("Lia")]
NAMES = [p.name for p in PEOPLE]


def test_tag_rules_expand_to_every_pair_without_self_pairs():
    pairs, _ = expand_rules([("tag:student", "not_next_to", "tag:helper", 3)], PEOPLE)
    assert pairs == [("Anna", "not_next_to", "Max", 3)]  # Max is in both groups: no rule about himself


def test_everyone_versus_all_tags_with_exclusions():
    point = FocusPoint("stage", (0, 0), {EVERYONE: ("close_to", 3), ALL_TAGS: ("far_from", 2)}, excluded={"helper"})
    _, focus = expand_rules(point.rules(), PEOPLE, [point])
    close = {p for p, r, _, _ in focus if r == "close_to"}
    far = {p for p, r, _, _ in focus if r == "far_from"}
    assert close == set(NAMES)  # everyone includes untagged Lia
    assert far == {"Anna", "Eva", "Tom"}  # tagged people without the excluded tag


def test_point_without_tags_affects_nobody():
    point = FocusPoint("door", (0, 0))
    assert expand_rules(point.rules(), PEOPLE, [point]) == ([], [])


def test_focus_curves_never_punish_and_flatten():
    room = make_test_room()
    point = FocusPoint("stage", (0.0, 0.0))
    values = room.focus_values([point])[:, 0]
    d = np.linalg.norm(room.chairs, axis=1) / SEAT_WIDTH
    assert np.all(values >= 0) and np.all(values <= 1)
    near, far = np.argmin(d), np.argmax(d)
    assert values[near, 0] > values[far, 0] and values[near, 1] < values[far, 1]
    assert np.allclose(values[:, 0], np.exp(-d / room.tau))


def test_close_to_pulls_people_towards_the_point():
    room = make_test_room()
    point = FocusPoint("stage", tuple(room.chairs[10]), {"professor": ("close_to", 5)})
    _, focus = expand_rules(point.rules(), PEOPLE, [point])
    U = focus_table(build_focus(focus, NAMES, ["stage"]), room, [point])
    M = build_matrix([], NAMES)
    seat_of, _ = find_seating(M, room, seed=0, U=U)
    d = np.linalg.norm(room.chairs - room.chairs[10], axis=1)
    order = np.argsort(d)
    assert set(seat_of[[2, 3]].tolist()) == set(order[:2].tolist())  # Eva and Tom get the two closest seats


def test_alternating_rewards_only_direct_neighbours():
    room = Room([Table.round("r", (5, 5), 1.6, 4), Table.round("s", (9, 5), 1.6, 4)])
    pairs, _ = expand_rules([("tag:student", "alternating", "tag:professor", 2)], PEOPLE[:4])
    M = build_matrix(pairs, NAMES[:4])
    alternate = total_score(M, room, np.array([0, 2, 1, 3]))  # A, M on seats 0, 2; E, T on 1, 3
    grouped = total_score(M, room, np.array([0, 1, 2, 3]))
    assert alternate == pytest.approx(4 * 2)  # 4 student-professor neighbour pairs, strength 2
    assert grouped < alternate


def test_delta_scoring_stays_exact_with_focus_and_alternating():
    room = make_test_room()
    rng = np.random.default_rng(2)
    people = [Person(f"P{i}", ["a"] if i % 2 else ["b"]) for i in range(15)]
    names = [p.name for p in people]
    point = FocusPoint("x", (3.0, 3.0), {"a": ("close_to", 4), "b": ("far_from", 2)})
    pairs, focus = expand_rules(point.rules() + [("tag:a", "alternating", "tag:b", 1), ("P1", "next_to", "P4", 3)],
                                people, [point])
    M, U = build_matrix(pairs, names), focus_table(build_focus(focus, names, ["x"]), room, [point])
    start = rng.permutation(room.n_seats)[:15]
    seat_of, value = improve(M, room, start, U=U)
    assert value == pytest.approx(total_score(M, room, seat_of, U=U))
    assert value >= total_score(M, room, start, U=U)


def test_rules_csv_with_tags_and_focus(tmp_path):
    path = tmp_path / "rules.csv"
    path.write_text("A,relation,B,strength\ntag:student,close_to,focus:stage,3\ntag:student,alternating,tag:professor,2\n")
    assert len(load_rules(path, NAMES, ["student", "professor"], ["stage"])) == 2
    path.write_text("A,relation,B,strength\nAnna,alternating,Max,2\n")
    with pytest.raises(ValueError, match="only allowed between two tags"):
        load_rules(path, NAMES, ["student"])


def test_names_win_over_tags_with_a_hint():
    people = [Person("Max"), Person("Anna", ["max"])]
    assert "Max" in name_tag_collisions(people)[0]
    raw = {"rules": [{"person": "Anna", "relation": "next_to", "partner": "max", "strength": "normal", "sentences": [1]}],
           "sentences": [{"id": 1, "status": "wish"}]}
    rules, _, _ = check(raw, ["Anna next to max."], ["Max", "Anna"], ["max"])
    assert rules[0].partner == "Max"


def test_extraction_resolves_tags_and_focus_points():
    raw = {"rules": [{"person": "Students", "relation": "close_to", "partner": "Stage", "strength": "strong", "sentences": [1]},
                     {"person": "student", "relation": "alternating", "partner": "Anna", "strength": "normal", "sentences": [2]}],
           "sentences": [{"id": 1, "status": "wish"}, {"id": 2, "status": "wish"}]}
    rules, marked, rejected = check(raw, ["The students sit at the stage.", "Students alternate with Anna."],
                                    NAMES, ["student", "professor"], ["stage"])
    assert [r.as_tuple() for r in rules] == [("tag:student", "close_to", "focus:stage", 5)]
    assert marked == {1} and "only allowed between two tags" in rejected[0]
