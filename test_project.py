import pytest
import numpy as np

from extraction import Rule
from people import Person, load_people, save_people
from project import Project
from seating import find_seating


def make_project():
    project = Project(people=[Person(n, ["a"] if i % 2 else []) for i, n in enumerate("ABCDEFGH")])
    project.tables = [project.new_table(x=2, y=2, seats=4)]
    project.tables.append(project.new_table(shape="round", x=5, y=2, length=1.4, seats=6))
    return project


def test_session_round_trip(tmp_path):
    project = make_project()
    project.text = "A wants to sit next to B. Ünïcødé 好."
    project.place("A", 1, 0)
    project.person("A").locked = True
    project.extraction = {"key": project.extraction_key(), "spans": [(0, 25)],
                          "rules": [Rule("A", "next_to", "B", 3, [0], ["note"])], "marked": {1}, "rejected": ["x"]}
    path = tmp_path / "s.json"
    project.save(path)
    loaded = Project.load(path)
    assert loaded.to_json() == project.to_json()
    assert loaded.rules_current()
    lines = path.read_text().splitlines()
    assert any(line.strip().startswith('["A", [], 1, 0, 0, null]') for line in lines)  # one person per line


def test_place_swaps_and_unseats():
    project = make_project()
    project.place("A", 1, 0)
    project.place("B", 1, 1)
    project.place("A", 1, 1)  # swap
    assert project.seat_of == {"A": (1, 1), "B": (1, 0)}
    project.place("C", 1, 1)  # from the list: A becomes unseated
    assert "A" not in project.seat_of and project.seat_of["C"] == (1, 1)


def test_removing_chairs_unseats_and_unlocks():
    project = make_project()
    project.place("A", 2, 5)
    project.person("A").locked = True
    project.tables[1].seats = 4
    project.prune_seats()
    assert "A" not in project.seat_of and not project.person("A").locked


def test_rules_go_stale_on_rename_or_tag_change():
    project = make_project()
    project.extraction = {"key": project.extraction_key(), "spans": [], "rules": [], "marked": set(), "rejected": []}
    project.person("B").tags.append("new")
    assert not project.rules_current()


def test_locked_people_keep_their_seat():
    project = make_project()
    project.extraction = {"key": "", "spans": [], "marked": set(), "rejected": [],
                          "rules": [Rule("A", "next_to", "B", 5, [0]), Rule("A", "sit_alone", None, 5, [0])]}
    project.place("A", 2, 3)
    project.person("A").locked = True
    M, room, fixed, seat_list = project.search_input()
    seat_of, _ = find_seating(M, room, runs=2, seed=1, fixed=fixed)
    assert seat_list[seat_of[0]] == (2, 3)
    assert len(set(seat_of)) == len(seat_of)


def test_import_formats(tmp_path):
    txt = tmp_path / "n.txt"
    txt.write_text("Anna Schmidt,student\nMax Müller, student ,choir\n\nTom\n", encoding="utf-8")
    people = load_people(txt)
    assert [(p.name, p.tags) for p in people] == [("Anna Schmidt", ["student"]), ("Max Müller", ["student", "choir"]),
                                                  ("Tom", [])]
    csv = tmp_path / "n.csv"
    csv.write_text("Names,Tags\nAnna,a;b\n", encoding="utf-8")
    assert load_people(csv)[0].tags == ["a", "b"]


def test_exported_list_can_be_imported_again(tmp_path):
    people = [Person("Name"), Person("Müller, Max", ["student", "choir"]), Person("Tom")]
    save_people(people, tmp_path / "n.csv")
    assert load_people(tmp_path / "n.csv") == people


def test_remove_everyone_keeps_tables_and_text():
    project = make_project()
    project.text = "A next to B"
    project.place("A", 1, 0)
    project.remove_everyone()
    assert not project.people and not project.seat_of
    assert len(project.tables) == 2 and project.text
    assert Project.from_json(project.to_json()).people == []


def test_moving_a_table_keeps_seat_numbers():
    project = make_project()
    spec = project.tables[1]
    before = spec.build().chairs - [spec.x, spec.y]
    spec.x, spec.y = 9, 7
    after = spec.build().chairs - [spec.x, spec.y]
    assert np.allclose(before, after)


def test_excluded_people_are_left_out():
    project = make_project()
    project.place("A", 1, 0)
    project.set_excluded("A", True)
    assert "A" not in project.seat_of and "A" not in project.unseated()
    project.extraction = {"key": "", "spans": [], "marked": set(), "rejected": [],
                          "rules": [Rule("A", "next_to", "B", 3, [0], [])]}  # wish by an excluded person
    M, room, fixed, seat_list = project.search_input()
    assert M.shape[0] == 7
    seat_of, _ = find_seating(M, room, seed=0, fixed=fixed)
    project.apply_seating(seat_of, seat_list)
    assert "A" not in project.seat_of and len(project.seat_of) == 7
    project.place("A", 1, 0)  # seating by hand includes again
    assert not project.person("A").excluded


def test_single_chair_bottom_middle():
    from room import Table
    for table in (Table.rectangle("r", (3, 3), 2, 1, 1), Table.oval("o", (3, 3), 2, 1, 1),
                  Table.rectangle("t", (3, 3), 2, 1, 1, rotation=90)):
        expected = (3, 2.5) if table.name != "t" else (3.5, 3)  # bottom turns right at 90° ccw
        assert np.allclose(table.chairs[0], expected)


def test_renamed_person_in_old_rules_gives_clear_error():
    project = make_project()
    project.extraction = {"key": "", "spans": [], "marked": set(), "rejected": [],
                          "rules": [Rule("A", "next_to", "B", 3, [0], [])]}
    project.rename("A", "Prof A")
    with pytest.raises(ValueError, match="'A'"):
        project.search_input()
    project.check_room()  # the room itself is fine


def test_tag_keeps_its_colour_when_other_tags_come_and_go():
    project = Project([Person("A", ["mint"]), Person("B", ["zebra"])])
    before = project.colour_indices()
    project.people.append(Person("C", ["apple"]))  # sorts before both
    after = project.colour_indices()
    assert after["mint"] == before["mint"] and after["zebra"] == before["zebra"]
    assert after["apple"] not in before.values()
    project.people.pop(0)  # "mint" is gone, its colour is free again
    project.people.append(Person("D", ["new"]))
    assert project.colour_indices()["new"] == before["mint"]
    assert Project.from_json(project.to_json()).colour_indices() == project.colour_indices()


def test_placeholder_guest_sits_at_the_hosts_table_and_becomes_a_person_when_renamed():
    project = Project([Person("Anna", ["family"]), Person("Max")])
    project.tables = [project.new_table(seats=2), project.new_table(seats=2)]
    project.tables[1].x = 5
    guest = project.add_placeholder("Anna")
    assert guest == "Anna's Guest 1" and project.add_placeholder("Anna") == "Anna's Guest 2"
    assert project.person(guest).tags == ["family"]
    key = project.extraction_key()  # placeholders do not touch the text's names: no new extraction
    project.remove_person("Anna's Guest 2")
    assert project.extraction_key() == key
    M, room, fixed, seat_list = project.search_input()
    seat_of, _ = find_seating(M, room, seed=0)
    project.apply_seating(seat_of, seat_list)
    assert project.seat_of["Anna"][0] == project.seat_of[guest][0]
    project.rename(guest, "Tom")
    tom = project.person("Tom")
    assert not tom.placeholder and tom.guest_of == "Anna" and "Tom" in project.seat_of
    project.rename("Anna", "Anna Schmidt")
    assert tom.guest_of == "Anna Schmidt"
    loaded = Project.from_json(project.to_json())
    assert loaded.person("Tom").guest_of == "Anna Schmidt"
    project.remove_person("Anna Schmidt")
    assert tom.guest_of is None
