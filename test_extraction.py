from extraction import check, match_name, split_sentences

NAMES = ["Anna", "Max", "Sophie", "Jonas", "Mia"]


def rule(person, relation, partner, strength="normal", sentences=(1,)):
    return {"person": person, "relation": relation, "partner": partner, "strength": strength, "sentences": list(sentences)}


def test_sentences_are_split_in_latin_and_chinese_text():
    text = "Mia sitzt gern vorne. Und allein. 聚会六点开始。Anna想坐在Max旁边。"
    assert [text[a:b] for a, b in split_sentences(text)] == ["Mia sitzt gern vorne.", "Und allein.", "聚会六点开始。", "Anna想坐在Max旁边。"]


def test_misspelled_names_are_matched_and_noted():
    assert match_name("Sofie", NAMES)[0] == "Sophie"
    assert match_name("jonass", NAMES)[0] == "Jonas"
    assert match_name("Bob", NAMES)[0] is None


def test_unknown_name_rejects_the_rule_and_marks_the_sentence():
    raw = {"rules": [rule("Anna", "next_to", "Bob")], "sentences": [{"id": 1, "status": "wish"}]}
    rules, marked, rejected = check(raw, ["Anna wants to sit next to Bob."], NAMES)
    assert rules == [] and marked == {0} and "Bob" in rejected[0]


def test_marking_rules():
    texts = ["The party starts at six.", "Max is the host.", "Mia likes the front.", "Anna wants Max.", "Jonas is here."]
    raw = {
        "rules": [rule("Anna", "next_to", "Max", sentences=[4])],
        "sentences": [{"id": 1, "status": "no_wish"}, {"id": 2, "status": "no_wish"},
                      {"id": 3, "status": "unclear"}, {"id": 4, "status": "wish"}],  # sentence 5 has no status
    }
    rules, marked, _ = check(raw, texts, NAMES)
    assert [r.as_tuple() for r in rules] == [("Anna", "next_to", "Max", 3)]
    assert marked == {2, 4}  # unclear wish, and a named person without any rule or status


def test_duplicates_merge_and_sit_alone_drops_its_partner():
    raw = {"rules": [rule("Anna", "next_to", "Max"), rule("Anna", "next_to", "Max", "strong", [2]),
                     rule("Mia", "sit_alone", "Mia", sentences=[2])],
           "sentences": [{"id": 1, "status": "wish"}, {"id": 2, "status": "wish"}]}
    rules, marked, _ = check(raw, ["a", "b"], NAMES)
    assert [(r.as_tuple(), r.sentences) for r in rules] == [(("Anna", "next_to", "Max", 5), [0, 1]), (("Mia", "sit_alone", None, 3), [1])]
    assert marked == set()


def test_broken_answer_marks_everything():
    rules, marked, _ = check({"rules": [], "sentences": [], "error": "cut off"}, ["a", "b"], NAMES)
    assert rules == [] and marked == {0, 1}


def test_last_or_first_name_alone():
    from extraction import resolve
    names = ["Wolfgang Pauli", "Max Planck", "Max Born", "Lise Meitner"]
    assert resolve("Pauli", names)[0] == "Wolfgang Pauli"
    assert resolve("lise", names)[0] == "Lise Meitner"
    side, reason = resolve("Max", names)
    assert side is None and "several people" in reason


def test_retry_fills_only_missed_sentences():
    from extraction import merge_retry, missed_sentences
    first = {"rules": [rule("Anna", "next_to", "Bob", sentences=[2])],
             "sentences": [{"id": 1, "status": "wish"}, {"id": 2, "status": "wish"}, {"id": 3, "status": "no_wish"}]}
    assert missed_sentences(first) == [1]
    retry = {"rules": [rule("Max", "next_to", "Mia", sentences=[1]), rule("Tom", "sit_alone", None, sentences=[3])],
             "sentences": [{"id": 1, "status": "wish"}, {"id": 3, "status": "wish"}]}
    merged = merge_retry(first, retry, [1])
    assert [r["person"] for r in merged["rules"]] == ["Anna", "Max"]  # Tom: sentence 3 was not asked for
    assert {s["id"]: s["status"] for s in merged["sentences"]} == {1: "wish", 2: "wish", 3: "no_wish"}
