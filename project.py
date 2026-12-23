"""Project: everything one seating plan consists of, and its session file.

The GUI only shows and edits a Project; saving, the search and the drawing all read from here.

Session file: dense JSON (no spaces, short keys, coordinates rounded to mm):
  {"v": 1,
   "people": [[name, [tags], locked, excluded, placeholder, host or null], ...],
   "tables": [[id, number, name, shape, x, y, length, width, seats, rotation, long_sides_only, anchor_x, anchor_y], ...],
   "seats":  [[person index, table id, chair], ...],
   "text":   the rule text,
   "ext":    null or {"key", "spans", "rules": [[A, relation, B, strength, [sentences], [notes]]], "marked", "rejected"},
   "export": null or the settings of the export window,
   "colors": {tag: palette index}}  (a tag keeps its colour when other tags come or go)
"""

import hashlib
import json
import os
from dataclasses import dataclass, field, replace

from extraction import STRENGTHS, Rule, kind
from i18n import tr
from people import Person, all_tags, expand_rules
from relations import build_matrix
from room import Room, Table, find_overlaps

VERSION = 1
SHAPES = ["rect", "round", "oval"]



def pretty_json(value, indent=0):
    """Indented JSON like json.dumps(indent=2), but each record (a list that is not just a list of
    lists, e.g. one person ["Anna", ["student"], 0]) stays on one line."""
    def depth(v):
        if isinstance(v, dict):
            return 99
        return 1 + max((depth(x) for x in v), default=0) if isinstance(v, list) else 0

    if not isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list) and (depth(value) <= 1 or (depth(value) == 2 and not all(isinstance(x, list) for x in value))):
        return "[" + ", ".join(pretty_json(x) for x in value) + "]"
    if not value:
        return "{}" if isinstance(value, dict) else "[]"
    pad = " " * (indent + 2)
    if isinstance(value, dict):
        lines = [pad + json.dumps(k, ensure_ascii=False) + ": " + pretty_json(v, indent + 2) for k, v in value.items()]
        return "{\n" + ",\n".join(lines) + "\n" + " " * indent + "}"
    lines = [pad + pretty_json(v, indent + 2) for v in value]
    return "[\n" + ",\n".join(lines) + "\n" + " " * indent + "]"


@dataclass
class TableSpec:
    """What the user edits about a table; build() turns it into a room.Table.
    For "round", length is the diameter and width is ignored."""

    id: int  # stable, never shown; seats refer to it
    number: int  # the big number shown on the table
    name: str
    shape: str = "rect"
    x: float = 0.0
    y: float = 0.0
    length: float = 1.8
    width: float = 0.9
    seats: int = 6
    rotation: int = 0
    long_sides_only: bool = False
    anchor: tuple | None = None  # see room.Table.anchor; set on creation

    def __post_init__(self):
        if self.anchor is None:
            self.anchor = (-self.x, -self.y)

    def build(self):
        centre, anchor = (self.x, self.y), self.anchor
        if self.shape == "rect":
            return Table.rectangle(self.name, centre, self.length, self.width, self.seats,
                                   self.rotation, self.long_sides_only, anchor)
        if self.shape == "round":
            return Table.round(self.name, centre, self.length, self.seats, self.rotation, anchor)
        return Table.oval(self.name, centre, self.length, self.width, self.seats, self.rotation, anchor)


@dataclass
class Project:
    people: list[Person] = field(default_factory=list)
    tables: list[TableSpec] = field(default_factory=list)
    seat_of: dict = field(default_factory=dict)  # person name -> (table id, chair)
    text: str = ""
    extraction: dict | None = None  # see the module docstring ("ext"), with Rule objects in "rules"
    tag_colors: dict = field(default_factory=dict)  # tag -> palette index, see colour_indices

    export: dict | None = None  # settings of the export window (export.ExportOptions)

    def colour_indices(self):
        """{tag: palette index}. Tags keep their index; a new tag takes the lowest free one,
        and the index of a tag nobody has any more becomes free again."""
        tags = all_tags(self.people)
        self.tag_colors = {t: i for t, i in self.tag_colors.items() if t in tags}
        used = set(self.tag_colors.values())
        free = (i for i in range(len(tags) + len(used)) if i not in used)
        for tag in tags:
            if tag not in self.tag_colors:
                self.tag_colors[tag] = next(free)
        return dict(self.tag_colors)

    # --- people and seats -------------------------------------------------------------
    def person(self, name):
        return next(p for p in self.people if p.name == name)

    def names(self):
        return [p.name for p in self.people]

    def named(self):
        """People with a real name: the ones the text can talk about (placeholders cannot)."""
        return [p for p in self.people if not p.placeholder]

    def add_placeholder(self, host=None):
        """Add a placeholder guest ("Anna's Guest 1", or "Guest 1" without host) and return its name.
        It takes the host's tags, so tag wishes treat it like the host's party."""
        n = 1
        while (name := tr("{host}'s Guest {n}", host=host, n=n) if host else tr("Guest {n}", n=n)) in self.names():
            n += 1
        tags = list(self.person(host).tags) if host else []
        self.people.append(Person(name, tags, placeholder=True, guest_of=host))
        return name

    def table(self, table_id):
        return next(t for t in self.tables if t.id == table_id)

    def person_at(self, table_id, chair):
        for name, seat in self.seat_of.items():
            if seat == (table_id, chair):
                return name
        return None

    def place(self, name, table_id, chair):
        """Put a person on a seat. Whoever sat there moves to the person's old seat (a swap),
        or becomes unseated if the person came from the list."""
        other = self.person_at(table_id, chair)
        old = self.seat_of.get(name)
        if other and other != name:
            if old:
                self.seat_of[other] = old
            else:
                self.unseat(other)
        self.seat_of[name] = (table_id, chair)
        self.person(name).excluded = False  # seating someone by hand brings them back in

    def set_excluded(self, name, excluded):
        """Excluded people are unseated and the search leaves them out (rules about them are ignored)."""
        if excluded:
            self.unseat(name)
        self.person(name).excluded = excluded

    def included(self):
        return [p for p in self.people if not p.excluded]

    def unseat(self, name):
        self.seat_of.pop(name, None)
        self.person(name).locked = False  # a lock only means something on a seat

    def empty_all_seats(self):
        """Unseat everyone; locks are dropped too (a lock only means something on a seat)."""
        self.seat_of.clear()
        for person in self.people:
            person.locked = False

    def unseated(self):
        """Included people without a seat (excluded people are not counted)."""
        return [p.name for p in self.included() if p.name not in self.seat_of]

    def prune_seats(self):
        """Unseat people whose table is gone or whose chair no longer exists."""
        sizes = {t.id: t.seats for t in self.tables}
        for name, (table_id, chair) in list(self.seat_of.items()):
            if chair >= sizes.get(table_id, 0):
                self.unseat(name)

    def rename(self, old, new):
        person = self.person(old)
        person.name = new
        person.placeholder = False  # the real name is known now; seat and host stay
        if old in self.seat_of:
            self.seat_of[new] = self.seat_of.pop(old)
        for guest in self.people:
            if guest.guest_of == old:
                guest.guest_of = new

    def remove_person(self, name):
        self.unseat(name)
        self.people = [p for p in self.people if p.name != name]
        for guest in self.people:  # their guests stay, without a host
            if guest.guest_of == name:
                guest.guest_of = None

    def remove_everyone(self):
        """Empty the people list. Tables and wishes stay."""
        self.people, self.seat_of = [], {}

    # --- tables -------------------------------------------------------------------------
    def new_table(self, **kwargs):
        """A TableSpec with a fresh id and the next free number (not added yet)."""
        next_id = max((t.id for t in self.tables), default=0) + 1
        number = max((t.number for t in self.tables), default=0) + 1
        return TableSpec(id=next_id, number=number, name=kwargs.pop("name", tr("Table {n}", n=number)), **kwargs)

    def copy_table(self, spec, dx=0.5, dy=-0.5):
        """A copy of a table, shifted a little, with no one sitting at it."""
        fresh = self.new_table()
        return replace(spec, id=fresh.id, number=fresh.number, name=fresh.name, x=spec.x + dx, y=spec.y + dy,
                       anchor=spec.anchor)

    def remove_table(self, table_id):
        self.tables = [t for t in self.tables if t.id != table_id]
        self.prune_seats()

    def built_tables(self):
        return [t.build() for t in self.tables]

    def overlapping_seats(self, built=None):
        """{(table id, chair)} of chairs marked as overlapping."""
        built = built or self.built_tables()
        seats = [(t.id, c) for t in self.tables for c in range(t.seats)]
        return {seats[s] for s in find_overlaps(built)}

    # --- rules and search ----------------------------------------------------------------
    def extraction_key(self):
        """Changes whenever the text, a name or a tag changes: then the rules must be extracted again."""
        data = json.dumps([self.text, [[p.name, sorted(p.tags)] for p in self.named()]])
        return hashlib.sha1(data.encode()).hexdigest()[:16]

    def rules_current(self):
        return self.extraction is not None and self.extraction["key"] == self.extraction_key()

    def check_room(self):
        """Raise ValueError if the search cannot run: no tables, or more (included) people than seats."""
        if not self.tables:
            raise ValueError(tr("Add at least one table first."))
        n_seats = sum(t.seats for t in self.tables)
        n_people = len(self.included())
        if n_people > n_seats:
            raise ValueError(tr("{people} people but only {seats} seats: add tables or seats.", people=n_people, seats=n_seats))

    def search_input(self):
        """(M, room, fixed, seat_list) for seating.find_seating.
        seat_list[i] = (table id, chair) of room seat i; fixed: locked people's room seats."""
        self.check_room()
        people = self.included()
        names = [p.name for p in people]
        rules = [r.as_tuple() for r in self.extraction["rules"]] if self.extraction else []
        known = set(self.names())
        for rule in rules:
            for side in (rule[0], rule[2]):
                if side is not None and kind(side) == "person" and side not in known:
                    raise ValueError(tr("The rules mention '{name}', but nobody in the list has that name.\n\n"
                                        "Fix the name in the list or in the text, then press Submit Text again.", name=side))
        gone = {p.name for p in self.people if p.excluded}
        rules = [r for r in rules if r[0] not in gone and r[2] not in gone]  # wishes by/about excluded people
        included = set(names)
        rules += [(p.name, "same_table", p.guest_of, STRENGTHS["normal"]) for p in people if p.guest_of in included]
        pair_rules, _ = expand_rules(rules, people)  # focus points: not in the GUI yet
        M = build_matrix(pair_rules, names)
        room = Room(self.built_tables())
        seat_list = [(t.id, c) for t in self.tables for c in range(t.seats)]
        index = {seat: i for i, seat in enumerate(seat_list)}
        fixed = {i: index[self.seat_of[p.name]] for i, p in enumerate(people)
                 if p.locked and p.name in self.seat_of}
        return M, room, fixed, seat_list

    def apply_seating(self, seat_of, seat_list):
        """Store a search result (room seat per included person, in people order)."""
        self.seat_of = {p.name: seat_list[s] for p, s in zip(self.included(), seat_of)}

    # --- session file --------------------------------------------------------------------
    def to_json(self):
        index = {p.name: i for i, p in enumerate(self.people)}
        mm = lambda v: round(float(v), 3)  # noqa: E731
        data = {
            "v": VERSION,
            "people": [[p.name, p.tags, int(p.locked), int(p.excluded), int(p.placeholder), p.guest_of] for p in self.people],
            "tables": [[t.id, t.number, t.name, t.shape, mm(t.x), mm(t.y), mm(t.length), mm(t.width), t.seats,
                        t.rotation, int(t.long_sides_only), mm(t.anchor[0]), mm(t.anchor[1])] for t in self.tables],
            "seats": [[index[name], tid, chair] for name, (tid, chair) in self.seat_of.items()],
            "text": self.text,
            "ext": None,
            "colors": self.colour_indices(),
            "export": self.export,
        }
        if self.extraction:
            ext = self.extraction
            data["ext"] = {
                "key": ext["key"], "spans": [list(s) for s in ext["spans"]],
                "rules": [[r.person, r.relation, r.partner, r.strength, r.sentences, r.notes] for r in ext["rules"]],
                "marked": sorted(ext["marked"]), "rejected": ext["rejected"],
            }
        return pretty_json(data) + "\n"

    @classmethod
    def from_json(cls, text):
        data = json.loads(text)
        if data.get("v") != VERSION:
            raise ValueError(f"Unsupported session file version {data.get('v')}")
        def person(r):  # older files have fewer fields
            r = list(r) + [0, 0, None][len(r) - 3:]
            return Person(r[0], list(r[1]), bool(r[2]), bool(r[3]), bool(r[4]), r[5])
        people = [person(r) for r in data["people"]]
        tables = [TableSpec(id=r[0], number=r[1], name=r[2], shape=r[3], x=r[4], y=r[5], length=r[6], width=r[7],
                            seats=r[8], rotation=r[9], long_sides_only=bool(r[10]), anchor=(r[11], r[12]))
                  for r in data["tables"]]
        project = cls(people, tables, text=data["text"], tag_colors=data.get("colors", {}),
                      export=data.get("export"))
        project.seat_of = {people[i].name: (tid, chair) for i, tid, chair in data["seats"]}
        ext = data.get("ext")
        if ext:
            project.extraction = {
                "key": ext["key"], "spans": [tuple(s) for s in ext["spans"]],
                "rules": [Rule(*r) for r in ext["rules"]], "marked": set(ext["marked"]), "rejected": ext["rejected"],
            }
        return project

    def save(self, path):
        tmp = f"{path}.tmp"  # write then rename: a crash mid-write never destroys the old file
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(self.to_json())
        os.replace(tmp, path)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls.from_json(f.read())

