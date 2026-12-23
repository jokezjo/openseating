"""People, tags and focus points, and how tag rules become rules about single people.

A rule side can be a person ("Anna"), a tag ("tag:student") or, for close_to / far_from,
a focus point ("focus:stage"). Tag rules are expanded here into one rule per person (pair),
so the scoring only ever sees people.
"""

import csv
from dataclasses import dataclass, field

from relations import FOCUS_RELATIONS, NO_PARTNER

TAG, FOCUS = "tag:", "focus:"
EVERYONE = "everyone"  # selector on a focus point: all people, tagged or not
ALL_TAGS = "all_tags"  # selector on a focus point: everyone with a tag, minus the excluded tags


@dataclass
class Person:
    name: str
    tags: list[str] = field(default_factory=list)
    locked: bool = False  # a locked person keeps their (hand-picked) seat during the search
    excluded: bool = False  # left out of the search for now (e.g. seated in a later step)
    placeholder: bool = False  # a guest whose name is not known yet ("Anna's Guest 1"); renaming ends it
    guest_of: str | None = None  # host: the guest gets an automatic same_table wish with them


@dataclass
class FocusPoint:
    """A named spot in the room (metres). wishes: selector -> (mode, strength), where
    selector is a tag, EVERYONE or ALL_TAGS and mode is close_to or far_from.
    excluded: tags left out of ALL_TAGS. A point without wishes affects nobody."""

    name: str
    position: tuple[float, float]
    wishes: dict[str, tuple[str, float]] = field(default_factory=dict)
    excluded: set[str] = field(default_factory=set)

    def rules(self):
        """The point's wishes as rules (selector, mode, focus:name, strength)."""
        out = []
        for selector, (mode, strength) in self.wishes.items():
            if mode not in FOCUS_RELATIONS:
                raise ValueError(f"Focus point {self.name}: unknown mode '{mode}', use {FOCUS_RELATIONS}")
            side = selector if selector in (EVERYONE, ALL_TAGS) else TAG + selector
            out.append((side, mode, FOCUS + self.name, strength))
        return out


IMPORT_FORMAT = """One person per line: name, then optional tags, separated by commas.
Works for .csv and .txt files. A first line "Names,Tags" is skipped.

Anna Schmidt,student
Max Müller,student,choir
Prof. Lena Wolf,professor
Tom Becker"""


def load_people(path):
    """Read people from a .csv or .txt file: one per line, "name,tag,tag,..." (see IMPORT_FORMAT).
    Tags may also be joined by ";" in one cell."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if rows and rows[0] and rows[0][0].strip().lower() in ("names", "name"):
        rows = rows[1:]
    people = []
    for row in rows:
        cells = [c.strip() for c in row]
        if cells and cells[0]:
            tags = [t.strip() for c in cells[1:] for t in c.split(";") if t.strip()]
            people.append(Person(cells[0], list(dict.fromkeys(tags))))
    names = [p.name for p in people]
    duplicates = {n for n in names if names.count(n) > 1}
    if duplicates:
        raise ValueError(f"Names must be unique, found duplicates: {sorted(duplicates)}")
    return people


def save_people(people, path):
    """Write names and tags as a list that load_people reads back."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # the BOM makes Excel read umlauts correctly
        writer = csv.writer(f)
        writer.writerow(["Names", "Tags"])
        writer.writerows([p.name, *p.tags] for p in people)


def all_tags(people):
    return sorted({tag for person in people for tag in person.tags})


def name_tag_collisions(people):
    """Hints for tags spelled like a name: the name wins when the text mentions it."""
    names = {p.name.lower(): p.name for p in people}
    return [f"Tag '{tag}' is spelled like the person '{names[tag.lower()]}': the text means the person."
            for tag in all_tags(people) if tag.lower() in names]


def members(side, people, excluded=()):
    """Names a rule side stands for."""
    if side == EVERYONE:
        return [p.name for p in people]
    if side == ALL_TAGS:
        return [p.name for p in people if p.tags and not set(p.tags) & set(excluded)]
    if side.startswith(TAG):
        tag = side[len(TAG):]
        return [p.name for p in people if tag in p.tags]
    return [side]


def expand_rules(rules, people, focus_points=()):
    """Split rules into (pair_rules, focus_rules), both about single people.

    pair_rules: (person, relation, person or None, strength) for the relation matrix.
    focus_rules: (person, close_to/far_from, focus point name, strength).
    A person in both groups of a tag rule gets no rule about themselves.
    Rules for the same person, relation and partner add up (both tags count).
    """
    excluded = {FOCUS + p.name: p.excluded for p in focus_points}
    pair_rules, focus_rules = [], []
    for a, relation, b, strength in rules:
        if relation in FOCUS_RELATIONS:
            point = b[len(FOCUS):]
            for name in members(a, people, excluded.get(b, ())):
                focus_rules.append((name, relation, point, strength))
        elif relation in NO_PARTNER:
            for name in members(a, people):
                pair_rules.append((name, relation, None, strength))
        else:
            for name_a in members(a, people):
                for name_b in members(b, people):
                    if name_a != name_b:
                        pair_rules.append((name_a, relation, name_b, strength))
    return pair_rules, focus_rules
