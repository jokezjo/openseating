"""NLP layer: free text -> rules (A, relation, B, strength), plus the sentences to mark as not understood.

Hybrid approach (option 7):
1. The text is split into numbered sentences.
2. A small local LLM (GGUF via llama-cpp) gets the whole text in one call and must answer
   in a fixed JSON format (enforced by a grammar): a list of rules, each citing the
   sentence numbers it came from, and a status per sentence (wish / unclear / no_wish).
3. Code checks every rule: names are matched against the name list (exact, else the
   closest name above a similarity cutoff = probable misspelling, else rejected),
   relation/partner combinations are validated, duplicates are merged.

A sentence is marked as not understood when
- the LLM says it holds a wish our relations can't express (status "unclear"), or
- it holds a wish ("wish") but no valid rule came from it, or
- a rule from it failed a check (e.g. unknown name), or
- it mentions a known person, produced no rule, and the LLM did not call it "no_wish".
"""

import json
import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

from relations import FOCUS_RELATIONS, NO_PARTNER, RELATIONS, TAG_ONLY

# Strength words are mapped by the LLM to a level, the level to a number here.
STRENGTHS = {"weak": 2, "normal": 3, "strong": 5}
NAME_CUTOFF = 70  # rapidfuzz ratio (0-100) above which an unknown name counts as a misspelling

RULES_PER_SENTENCE = 4  # upper bound that stops a looping model


def answer_schema(n_sentences):
    """JSON format the LLM must follow; array sizes are bounded by the number of sentences."""
    schema = json.loads(json.dumps(SCHEMA))
    schema["properties"]["rules"]["maxItems"] = RULES_PER_SENTENCE * n_sentences
    schema["properties"]["sentences"]["minItems"] = n_sentences
    schema["properties"]["sentences"]["maxItems"] = n_sentences
    return schema


SCHEMA = {
    "type": "object",
    "properties": {
        "rules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "person": {"type": "string"},
                    "relation": {"type": "string", "enum": RELATIONS},
                    "partner": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "strength": {"type": "string", "enum": list(STRENGTHS)},
                    "sentences": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["person", "relation", "partner", "strength", "sentences"],
            },
        },
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "status": {"type": "string", "enum": ["wish", "unclear", "no_wish"]},
                },
                "required": ["id", "status"],
            },
        },
    },
    "required": ["rules", "sentences"],
}

PROMPT = """You extract seating wishes from a text for a seating plan. The text can be in any language.

Known people: {names}
Known tags (groups of people): {tags}
Known focus points (named spots in the room): {focus}

Relations:
- next_to: PERSON wants to sit directly next to PARTNER
- not_next_to: PERSON does not want to sit directly next to PARTNER
- same_table: PERSON wants to be at the same table as PARTNER
- different_table: PERSON does not want to be at the same table as PARTNER (also "not share a table", "not at PARTNER's table")
- sit_alone: PERSON wants as few people around them as possible (partner is null)
- not_alone: PERSON should NOT sit alone, but have at least one neighbour (partner is null)
- alternating: members of tag PERSON and tag PARTNER should sit alternately (both must be tags)
- close_to: PERSON wants to sit close to the focus point PARTNER
- far_from: PERSON wants to sit far from the focus point PARTNER

Strength of a wish:
- weak: slight preference ("would rather", "if possible", "ideally")
- normal: a plain wish or rule, also when it is phrased as a ban or duty ("wants to", "does not want to", "should", "must not", "may not", "soll", "darf nicht"). This is the usual case.
- strong: only with an extra emphasis word ("absolutely", "under no circumstances", "really cannot stand", "auf keinen Fall", "unbedingt", "niemals")

Instructions:
- A rule belongs only to the person who HAS the wish. Never add the reverse wish of the partner unless the text says the partner wants it too.
  "Anna wants to sit next to Max." -> one rule: Anna next_to Max. (No rule for Max.)
  "Anna and Max both want to sit together." -> two rules: Anna next_to Max, Max next_to Anna.
- A person who is only mentioned, or who does not mind, gets no rule.
- Pay attention to negation: "does not want to sit next to" is not_next_to. Seat = next_to / not_next_to, table = same_table / different_table.
  Any mention of a table ("at a table", "share a table", "an einem Tisch", "am selben Tisch") is same_table / different_table, never next_to / not_next_to.
  "Professors and students must not sit at the same tables." -> PERSON the tag "professor", different_table, PARTNER the tag "student" (normal).
- Use sit_alone only if the text says the person wants to be alone. "should not sit alone" is not_alone, never sit_alone.
- "Nobody should sit alone" / "No one alone" -> PERSON "everyone", not_alone.
- Resolve pronouns and short follow-up sentences (like "And alone.") to the person they are about, and list every sentence number a rule comes from.
- Write a name exactly as in the known list if you are sure it means that person; otherwise copy it as written.
- PERSON and PARTNER may also be a known tag (a group, e.g. "the students" -> the tag "student", in any language or plural) or "everyone" for all people. Write the tag exactly as in the known list.
- A place in the room (front, left, stage, door) can only be used if it is a known focus point; otherwise the sentence is "unclear".
- Give every sentence a status: "wish" if you turned its seating wish into rules, "unclear" if it holds a seating wish the relations above cannot express (for example near the door, at the front), "no_wish" if it holds no seating wish.

Sentences:
{sentences}"""


# Appended to the prompt for the second pass. The full text stays in the prompt, so pronouns and
# follow-up sentences can still be resolved.
RETRY = """

Your first answer had no rules for sentence(s) {ids}, although they hold a seating wish.
Answer again for ONLY these sentences: write their rules (citing their numbers) and give each of them a status."""


def missed_sentences(raw):
    """Ids of sentences the model called "wish" but cited in no rule (the model skipped them)."""
    cited = {i for r in raw.get("rules", []) for i in r.get("sentences", [])}
    return [s["id"] for s in raw.get("sentences", []) if s.get("status") == "wish" and s.get("id") not in cited]


def merge_retry(raw, retry, missing):
    """First answer + the second pass's rules and statuses for the missed sentences only."""
    if "error" in retry:
        return raw
    wanted = set(missing)
    rules = raw["rules"] + [r for r in retry.get("rules", []) if wanted & set(r.get("sentences", []))]
    status = {s["id"]: s for s in raw["sentences"]}
    for s in retry.get("sentences", []):
        if s.get("id") in wanted:
            status[s["id"]] = s
    return {**raw, "rules": rules, "sentences": list(status.values()), "retried": missing}


class ExtractionCancelled(Exception):
    pass


@dataclass
class Rule:
    person: str
    relation: str
    partner: str | None
    strength: float
    sentences: list[int]  # 0-based sentence indices
    notes: list[str] = field(default_factory=list)  # e.g. "'Sofie' read as 'Sophie'"

    def as_tuple(self):
        return (self.person, self.relation, self.partner, self.strength)


@dataclass
class Extraction:
    sentences: list[tuple[int, int]]  # (start, end) character span of each sentence in the text
    rules: list[Rule]
    marked: set[int]  # 0-based indices of sentences not understood
    rejected: list[str]  # why a rule from the LLM was dropped
    raw: dict  # the LLM's JSON answer


def split_sentences(text):
    """Character spans of the sentences (ends at . ! ? and the Chinese 。！？)."""
    spans = []
    for match in re.finditer(r"[^.!?。！？]+(?:[.!?]+(?=\s|$)|[。！？]+|$)", text):
        start, end = match.span()
        piece = match.group()
        start += len(piece) - len(piece.lstrip())
        end -= len(piece) - len(piece.rstrip())
        if end > start:
            spans.append((start, end))
    return spans


def by_name_part(side, names):
    """Names that contain `side` as whole words, e.g. "Pauli" or "Wolfgang" -> "Wolfgang Pauli".
    Several hits mean it is ambiguous (two people called Max)."""
    words = side.lower().split()
    hits = []
    for name in names:
        parts = name.lower().split()
        if words and any(parts[i:i + len(words)] == words for i in range(len(parts))):
            hits.append(name)
    return hits


def part_match(side, names):
    """(name, note) for a unique name part, (None, reason) if ambiguous, None if no part matches."""
    hits = by_name_part(side, names)
    if len(hits) == 1:
        return hits[0], f"'{side}' read as '{hits[0]}'"
    if hits:
        return None, f"'{side}' could be several people: {', '.join(hits)}"
    return None


def match_name(name, names):
    """(known name, note) for a name from the LLM, or (None, reason) if it matches nobody."""
    if name in names:
        return name, None
    lowered = {n.lower(): n for n in names}
    if name.lower() in lowered:
        return lowered[name.lower()], None
    found = part_match(name, names)
    if found:
        return found
    best = process.extractOne(name, names, scorer=fuzz.ratio, processor=str.lower)
    if best and best[1] >= NAME_CUTOFF:
        return best[0], f"'{name}' read as '{best[0]}' (possible misspelling)"
    return None, f"unknown person '{name}'"


def resolve(side, names, tags=(), focus=()):
    """(rule side, note) for a person, tag or focus point from the LLM, or (None, reason).

    Exact matches first, in the order name > tag > focus point (names win over tags);
    then a unique part of a name ("Pauli" -> "Wolfgang Pauli"; several hits = ambiguous, rejected);
    else the most similar of all of them, as a probable misspelling.
    Tags come back as "tag:<tag>", focus points as "focus:<name>".
    """
    candidates = {n: n for n in names}
    for kind, values in (("tag:", list(tags)), ("focus:", list(focus))):
        for v in values:
            candidates.setdefault(v, kind + v)
    if side.lower() == "everyone":
        return "everyone", None
    lowered = {}
    for key in candidates:  # first spelling wins, so names come before tags and focus points
        lowered.setdefault(key.lower(), key)
    if side.lower() in lowered:
        return candidates[lowered[side.lower()]], None
    found = part_match(side, list(names))  # only person names have parts (first / last name)
    if found:
        return found
    best = process.extractOne(side, list(candidates), scorer=fuzz.ratio, processor=str.lower)
    if best and best[1] >= NAME_CUTOFF:
        return candidates[best[0]], f"'{side}' read as '{best[0]}' (possible misspelling)"
    return None, f"unknown person, tag or focus point '{side}'"


def kind(side):
    if side == "everyone" or side.startswith("tag:"):
        return "tag"
    return "focus" if side.startswith("focus:") else "person"


def mentions(sentence, name):
    """Whether a known name appears in the sentence as a whole word."""
    return re.search(rf"(?<![a-zà-ÿ]){re.escape(name.lower())}(?![a-zà-ÿ])", sentence.lower()) is not None


def check(raw, texts, names, tags=(), focus=()):
    """Validate the LLM's answer: returns (rules, marked, rejected)."""
    n = len(texts)
    status = {s["id"] - 1: s["status"] for s in raw.get("sentences", []) if 1 <= s["id"] <= n}
    if "error" in raw:
        return [], set(range(n)), [raw["error"]]
    merged, rejected, failed, produced = {}, [], set(), set()

    for item in raw.get("rules", []):
        cited = sorted({i - 1 for i in item["sentences"] if 1 <= i <= n})
        relation = item["relation"]
        notes, problem = [], None
        person, note = resolve(item["person"], names, tags, focus)
        if person is None:
            problem = note
        elif note:
            notes.append(note)
        partner = item["partner"]
        if relation in NO_PARTNER:
            partner = None
        elif not partner:
            problem = problem or f"{relation} without a partner"
        else:
            partner, note = resolve(partner, names, tags, focus)
            if partner is None:
                problem = problem or note
            elif note:
                notes.append(note)
        if person is not None and kind(person) == "focus":
            problem = problem or f"a focus point can't have a wish ({person})"
        if partner is not None and not problem:
            if relation in FOCUS_RELATIONS and kind(partner) != "focus":
                problem = f"{relation} needs a focus point, got {partner}"
            elif relation not in FOCUS_RELATIONS and kind(partner) == "focus":
                problem = f"{relation} can't be about a focus point ({partner})"
            elif relation in TAG_ONLY and not (kind(person) == kind(partner) == "tag"):
                problem = f"{relation} is only allowed between two tags"
            elif partner == person and kind(person) == "person":
                problem = f"{person} has a wish about themselves"
        if problem:
            rejected.append(f"{problem} (sentences {[i + 1 for i in cited]})")
            failed.update(cited)
            continue

        key = (person, relation, partner)
        strength = STRENGTHS[item["strength"]]
        if key in merged:  # the same rule twice: keep it once, with the stronger strength
            rule = merged[key]
            rule.strength = max(rule.strength, strength)
            rule.sentences = sorted(set(rule.sentences) | set(cited))
            rule.notes = sorted(set(rule.notes) | set(notes))
        else:
            merged[key] = Rule(person, relation, partner, strength, cited, notes)
        produced.update(cited)

    marked = set(failed)
    known = list(names) + list(tags) + list(focus)
    for i, text in enumerate(texts):
        state = status.get(i)
        if state == "unclear" or (state == "wish" and i not in produced):
            marked.add(i)
        elif i not in produced and state != "no_wish" and any(mentions(text, name) for name in known):
            marked.add(i)
    return list(merged.values()), marked, rejected


class Extractor:
    """Loads a GGUF model once; extract() can then be called for many texts."""

    def __init__(self, model_path, n_threads=None, n_ctx=4096):
        from llama_cpp import Llama  # imported here so the rest of the app works without a model

        self.llm = Llama(model_path=str(model_path), n_ctx=n_ctx, n_threads=n_threads, n_gpu_layers=0, verbose=False)

    def ask(self, prompt, n_sentences, cancel=None, progress=None):
        """The LLM's JSON answer. Streams token by token so the caller can cancel
        (cancel() -> True raises ExtractionCancelled) and see progress (fraction, rough guess)."""
        expected = 60 + 80 * n_sentences  # typical answer length in tokens, for the progress guess
        pieces = []
        for chunk in self.llm.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object", "schema": answer_schema(n_sentences)},
            temperature=0,
            max_tokens=200 + 300 * n_sentences,
            stream=True,
        ):
            if cancel and cancel():
                raise ExtractionCancelled
            pieces.append(chunk["choices"][0]["delta"].get("content") or "")
            if progress:
                progress(min(0.99, len(pieces) / expected))
        try:
            return json.loads("".join(pieces))
        except json.JSONDecodeError:  # answer cut off at max_tokens (the model looped)
            return {"rules": [], "sentences": [], "error": "the model's answer was cut off"}

    def extract(self, text, names, tags=(), focus=(), cancel=None, progress=None):
        """focus: names of the focus points. cancel/progress: see ask()."""
        spans = split_sentences(text)
        texts = [text[a:b] for a, b in spans]
        numbered = "\n".join(f"{i + 1}: {t}" for i, t in enumerate(texts))
        prompt = PROMPT.format(names=", ".join(names), tags=", ".join(tags) or "(none)",
                               focus=", ".join(focus) or "(none)", sentences=numbered)
        raw = self.ask(prompt, len(texts), cancel, progress) if texts else {"rules": [], "sentences": []}
        missing = missed_sentences(raw)
        if missing and "error" not in raw:  # second pass: ask again, only for the sentences without rules
            ids = ", ".join(str(i) for i in missing)
            retry = self.ask(prompt + RETRY.format(ids=ids), len(missing), cancel)
            raw = merge_retry(raw, retry, missing)
        rules, marked, rejected = check(raw, texts, names, tags, focus)
        return Extraction(spans, rules, marked, rejected, raw)
