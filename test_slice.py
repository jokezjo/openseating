"""Rules, room geometry, scoring and search."""

import numpy as np
import pytest

from relations import build_matrix, find_contradictions, load_names, load_rules
from room import SEAT_WIDTH, Room, Table, make_test_room, rotate
from relations import NOT_ALONE
from seating import SearchCancelled, find_seating, improve, needs_delta, pair_values, pair_weights, seat_factors, total_score

NAMES = ["Anna", "Max"]
GUESTS = ["Einstein", "Newton", "Planck", "Lovelace", "Bohr", "Curie", "Rosen", "Turing", "Henry", "Faraday", "Celsius",
          "Brown", "Oppenheimer", "Edison", "Darwin", "Mendel", "Bernoulli", "Kopernikus", "Galilei"]
GUEST_RULES = [
    ("Einstein", "next_to", "Bohr", 4), ("Bohr", "next_to", "Einstein", 4), ("Curie", "next_to", "Lovelace", 5),
    ("Lovelace", "not_next_to", "Curie", 2), ("Newton", "same_table", "Planck", 4), ("Newton", "not_next_to", "Planck", 3),
    ("Turing", "next_to", "Henry", 3), ("Turing", "not_next_to", "Henry", 1), ("Edison", "different_table", "Faraday", 5),
    ("Darwin", "same_table", "Mendel", 2), ("Planck", "sit_alone", None, 3)]


def score_for(rules, seat_anna, seat_max, room=None):
    room = room or make_test_room()
    M = build_matrix(rules, NAMES)
    return total_score(M, room, np.array([seat_anna, seat_max])), room


def test_curves_meet_the_design():
    room = make_test_room()
    assert room.next_to_curve(1) == pytest.approx(1)
    assert room.next_to_curve(room.d0) == pytest.approx(0)
    assert room.next_to_curve(1000) == pytest.approx(-room.k)
    assert room.not_next_to_curve(1) == pytest.approx(-room.k)
    assert room.not_next_to_curve(1000) == pytest.approx(1)


def test_distances_in_the_test_room():
    room = make_test_room()  # square 7 (seats 0-6), round A 6 (seats 7-12), round B 6 (seats 13-18)
    assert room.distance[0, 1] == 1
    assert room.distance[0, 6] == 1  # the ring closes
    assert room.distance[0, 3] == 3
    assert np.allclose(room.distance, room.distance.T)
    assert len(room.overlapping) == 0


def test_distance_between_tables_goes_through_the_closest_seats():
    room = make_test_room()
    a, b = room.closest_seats[0, 1]
    metres = np.linalg.norm(room.chairs[a] - room.chairs[b])
    assert room.distance[a, b] == pytest.approx(metres / SEAT_WIDTH)
    neighbour_of_a = (a + 1) % 7  # square seats are 0-6
    assert room.distance[neighbour_of_a, b] == pytest.approx(metres / SEAT_WIDTH + 1)


def test_fill_rule_long_sides_until_short_sides_have_more_space():
    table = Table.rectangle("t", (5, 5), 2.4, 0.8, 8)
    assert sorted(table.chairs_per_side().tolist()) == [1, 1, 3, 3]


def test_square_fills_all_sides_evenly():
    assert Table.rectangle("t", (5, 5), 1.8, 1.8, 8).chairs_per_side().tolist() == [2, 2, 2, 2]


def test_long_sides_only():
    table = Table.rectangle("t", (5, 5), 2.4, 0.8, 8, long_sides_only=True)
    assert sorted(table.chairs_per_side().tolist()) == [0, 0, 4, 4]


def test_custom_triangle_gets_chairs_on_its_edge():
    table = Table("tri", (5, 5), 3, corners=[(-1, -0.5), (0, 1), (1, -0.5)])
    assert table.chairs_per_side().tolist() == [1, 1, 1]
    assert all(table.distance_to(chair) == pytest.approx(0) for chair in table.chairs)


def test_oval_spaces_chairs_equally_along_the_edge():
    table = Table.oval("o", (5, 5), 3.0, 1.0, 8)
    points, walked = table._outline(0)  # rotation 0: table-local = room minus centre
    position = [walked[np.argmin(np.linalg.norm(points - (chair - table.centre), axis=1))] for chair in table.chairs]
    along_edge = np.diff(np.unwrap(np.array(position) / walked[-1] * 2 * np.pi)) * walked[-1] / (2 * np.pi)
    assert np.allclose(along_edge, walked[-1] / 8, atol=0.01)
    assert all(table.distance_to(chair) < 1e-3 for chair in table.chairs)
    assert table.distance_to((5 + 1.5 + 0.3, 5)) == pytest.approx(0.3, abs=1e-3)


def test_seats_turn_with_the_table():
    plain = Table.rectangle("t", (5, 5), 2.4, 0.8, 8)
    turned = Table.rectangle("t", (5, 5), 2.4, 0.8, 8, rotation=90)
    assert np.allclose(turned.chairs - turned.centre, rotate(plain.chairs - plain.centre, 90))
    round_plain = Table.round("r", (5, 5), 1.4, 6)
    round_turned = Table.round("r", (5, 5), 1.4, 6, rotation=37)
    assert np.allclose(round_turned.chairs - (5, 5), rotate(round_plain.chairs - (5, 5), 37))


def test_seat_zero_is_closest_to_the_origin_and_numbering_is_clockwise():
    table = Table.round("r", (5, 5), 1.4, 6)
    distances = np.linalg.norm(table.chairs, axis=1)
    assert np.argmin(distances) == 0
    a, b = table.chairs[0] - table.centre, table.chairs[1] - table.centre
    assert a[0] * b[1] - a[1] * b[0] < 0  # turning from seat 0 to seat 1 is clockwise


def test_crowded_chairs_are_marked_not_rejected():
    room = Room([Table.rectangle("crowded", (5, 5), 2.4, 0.8, 12), Table.round("r", (10, 5), 1.4, 6)])
    assert len(room.overlapping) > 0
    assert all(room.table_of_seat[s] == 0 for s in room.overlapping)


def test_chair_close_to_another_table_is_marked():
    # Round table r's chairs reach x = 5.68; the rectangle's left edge (x = 6.0) is about 0.3 m away.
    room = Room([Table.round("r", (5, 5), 1.4, 6), Table.rectangle("t", (6.5, 5), 1.0, 1.0, 4)])
    labels = [room.seat_label(s) for s in room.overlapping]
    assert any(label.startswith("r ") for label in labels)


def test_opposite_wishes_count_against_each_other():
    # Curie/Lovelace: the stronger next_to wins, Lovelace's violated wish still costs.
    rules = [("Anna", "next_to", "Max", 5), ("Max", "not_next_to", "Anna", 2)]
    adjacent, room = score_for(rules, 0, 1)
    far, _ = score_for(rules, 3, 10)
    assert adjacent == pytest.approx(5 - 1.1 * 2 * 0.5)
    assert adjacent > far

    # next_to 4 vs not_next_to 5: the stronger negative wish wins.
    rules = [("Anna", "next_to", "Max", 4), ("Max", "not_next_to", "Anna", 5)]
    adjacent, _ = score_for(rules, 0, 1)
    far, _ = score_for(rules, 3, 10)
    assert adjacent == pytest.approx(4 - 1.1 * 5 * 0.5)  # 1.25
    d = room.distance[3, 10]
    assert far == pytest.approx(4 * room.next_to_curve(d) + 1.1 * 5 * room.not_next_to_curve(d))
    assert far > adjacent


def test_mutual_wishes_count_twice():
    rules = [("Anna", "next_to", "Max", 5), ("Max", "next_to", "Anna", 5)]
    assert score_for(rules, 0, 1)[0] == pytest.approx(10)


def test_contradicting_wishes_of_one_person_both_count():
    rules = [("Anna", "next_to", "Max", 4), ("Anna", "not_next_to", "Max", 2)]
    assert score_for(rules, 0, 1)[0] == pytest.approx(4 - 1.1 * 2 * 0.5)
    assert find_contradictions(build_matrix(rules, NAMES), NAMES)


def test_table_wishes_are_flat():
    rules = [("Anna", "same_table", "Max", 3)]
    assert score_for(rules, 0, 3)[0] == pytest.approx(3)
    assert score_for(rules, 0, 7)[0] == pytest.approx(-1.5)
    rules = [("Anna", "different_table", "Max", 3)]
    assert score_for(rules, 0, 7)[0] == pytest.approx(1.1 * 3)
    assert score_for(rules, 0, 3)[0] == pytest.approx(1.1 * -1.5)


def test_search_seats_a_mutual_pair_next_to_each_other():
    names = [f"P{i}" for i in range(18)]
    rules = [("P3", "next_to", "P11", 5), ("P11", "next_to", "P3", 5)]
    room = make_test_room()
    seat_of, score = find_seating(build_matrix(rules, names), room, seed=1)
    assert room.distance[seat_of[3], seat_of[11]] == 1
    assert score == pytest.approx(10)
    assert len(set(seat_of.tolist())) == 18  # nobody shares a seat


def test_unknown_names_are_rejected(tmp_path):
    path = tmp_path / "rules.csv"
    path.write_text("A,relation,B,strength\nAnna,next_to,Moritz,3\n")
    with pytest.raises(ValueError, match="unknown person or tag B"):
        load_rules(path, NAMES)


def test_too_small_room_is_rejected():
    with pytest.raises(ValueError):
        Room([Table.round("tiny", (1, 1), 1.0, 2)])


def test_sitting_alone_beats_having_neighbours():
    names = ["Anna", "Max", "Eva"]
    M = build_matrix([("Anna", "sit_alone", None, 3)], names)
    room = make_test_room()  # square seats 0-6
    crowded = total_score(M, room, np.array([1, 0, 2]))  # Anna between Max and Eva
    edge = total_score(M, room, np.array([0, 1, 2]))  # one neighbour
    alone = total_score(M, room, np.array([10, 0, 2]))  # other table
    assert crowded < edge < alone
    assert crowded == pytest.approx(3 * (1 - 2))
    assert edge == pytest.approx(3 * (1 - 1 - room.crowd[0, 2]))


def test_sit_alone_rule_takes_no_partner(tmp_path):
    path = tmp_path / "rules.csv"
    path.write_text("A,relation,B,strength\nAnna,sit_alone,None,3\n")
    assert load_rules(path, NAMES) == [("Anna", "sit_alone", None, 3.0)]
    path.write_text("A,relation,B,strength\nAnna,sit_alone,Max,3\n")
    with pytest.raises(ValueError, match="takes no partner"):
        load_rules(path, NAMES)


def test_pair_scores_add_up_to_the_full_score():
    names = GUESTS
    M = build_matrix(GUEST_RULES, names)
    room = make_test_room()
    seat_of = np.random.default_rng(0).permutation(room.n_seats)[: len(names)]
    P, alone = pair_weights(M)
    everyone = np.arange(len(names))
    pairs = sum(pair_values(P, seat_factors(room), a, [seat_of[a]], everyone[everyone > a], seat_of[everyone > a]).sum() for a in everyone)
    assert pairs + alone.sum() == pytest.approx(total_score(M, room, seat_of))


def test_improve_never_lowers_the_score():
    names = GUESTS
    M = build_matrix(GUEST_RULES, names)
    room = make_test_room()
    start = np.random.default_rng(1).permutation(room.n_seats)[: len(names)]
    seat_of, value = improve(M, room, start)
    assert value >= total_score(M, room, start)
    assert len(set(seat_of.tolist())) == len(names)


def test_search_reports_progress_and_can_be_cancelled():
    names = GUESTS
    M = build_matrix(GUEST_RULES, names)
    room = make_test_room()
    seen = []
    find_seating(M, room, seed=0, progress=seen.append)
    assert seen == sorted(seen) and seen[-1] == 1.0

    calls = []
    def cancel_after_ten():
        calls.append(1)
        return len(calls) > 10
    with pytest.raises(SearchCancelled):
        find_seating(M, room, seed=0, cancel=cancel_after_ten)



def test_not_alone_counts_only_the_first_neighbour():
    names = ["Anna", "Max", "Eva"]
    M = build_matrix([("Anna", "not_alone", None, 3)], names)
    room = make_test_room()
    crowded = total_score(M, room, np.array([1, 0, 2]))  # Anna between Max and Eva
    edge = total_score(M, room, np.array([0, 1, 2]))  # one neighbour
    alone = total_score(M, room, np.array([10, 0, 2]))  # other table
    assert alone < edge == pytest.approx(crowded)


def test_needs_delta_matches_the_full_score():
    names = ["Anna", "Max", "Eva", "Tom", "Lisa"]
    rules = [("Anna", "not_alone", None, 3), ("Tom", "not_alone", None, 2), ("Eva", "not_alone", None, 4)]
    M = build_matrix(rules, names)
    room = make_test_room()
    seat_of = np.array([0, 4, 10, 11, 7])
    needs = np.diag(M[:, :, NOT_ALONE])
    person_at = np.full(room.n_seats, -1)
    person_at[seat_of] = np.arange(len(names))
    before = total_score(M, room, seat_of)
    for a in range(len(names)):
        delta = needs_delta(needs, room.crowd, seat_of, a, person_at)
        for t in range(room.n_seats):
            moved = seat_of.copy()
            moved[a] = t
            if person_at[t] >= 0:
                moved[person_at[t]] = seat_of[a]
            assert delta[t] == pytest.approx(total_score(M, room, moved) - before)


def test_search_gives_the_lonely_person_a_neighbour():
    names = ["Anna", "Max", "Eva", "Tom"]
    M = build_matrix([(n, "not_alone", None, 3) for n in names], names)
    room = make_test_room()
    start = np.array([0, 1, 2, 10])  # Tom alone at the other table
    seat_of, value = improve(M, room, start)
    assert value == pytest.approx(total_score(M, room, seat_of)) and value > total_score(M, room, start)
    assert value == pytest.approx(4 * 3)  # everyone has a neighbour


def test_many_distant_people_do_not_replace_a_neighbour():
    names = ["Anna", *(f"P{i}" for i in range(11))]
    M = build_matrix([("Anna", "not_alone", None, 3)], names)
    room = make_test_room()
    lonely = np.array([0, *range(7, 18)])  # Anna alone at her table, the others full at the next ones
    assert total_score(M, room, lonely) < 3
    assert total_score(M, room, np.array([18, *range(7, 18)])) == pytest.approx(3)
