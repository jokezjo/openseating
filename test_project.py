import numpy as np

from extraction import Rule
from people import Person, load_people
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
    assert any(line.strip().startswith('["A", [], 1]') for line in lines)  # one person per line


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


def test_moving_a_table_keeps_seat_numbers():
    project = make_project()
    spec = project.tables[1]
    before = spec.build().chairs - [spec.x, spec.y]
    spec.x, spec.y = 9, 7
    after = spec.build().chairs - [spec.x, spec.y]
    assert np.allclose(before, after)
