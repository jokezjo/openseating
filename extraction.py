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

from relations import NO_PARTNER, RELATIONS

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

Relations:
- next_to: PERSON wants to sit directly next to PARTNER
- not_next_to: PERSON does not want to sit next to PARTNER
- same_table: PERSON wants to be at the same table as PARTNER
- different_table: PERSON wants to be at a different table than PARTNER
- sit_alone: PERSON wants as few people around them as possible (partner is null)

Strength of a wish:
- weak: slight preference ("would rather", "if possible", "ideally")
- normal: a plain wish ("wants to", "does not want to")
- strong: insistence ("absolutely", "must", "really cannot stand", "under no circumstances")

Instructions:
- Each rule is one person's wish about one partner. "A and B want to sit together" gives two rules (A about B, and B about A).
- Pay attention to negation: "does not want to sit next to" is not_next_to.
- Resolve pronouns and short follow-up sentences (like "And alone.") to the person they are about, and list every sentence number a rule comes from.
- Write a name exactly as in the known list if you are sure it means that person; otherwise copy it as written.
- Give every sentence a status: "wish" if you turned its seating wish into rules, "unclear" if it holds a seating wish the relations above cannot express (for example near the door, at the front), "no_wish" if it holds no seating wish.

Sentences:
{sentences}"""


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


def match_name(name, names):
    """(known name, note) for a name from the LLM, or (None, reason) if it matches nobody."""
    if name in names:
        return name, None
    lowered = {n.lower(): n for n in names}
    if name.lower() in lowered:
        return lowered[name.lower()], None
    best = process.extractOne(name, names, scorer=fuzz.ratio, processor=str.lower)
    if best and best[1] >= NAME_CUTOFF:
        return best[0], f"'{name}' read as '{best[0]}' (possible misspelling)"
    return None, f"unknown person '{name}'"


def mentions(sentence, name):
    """Whether a known name appears in the sentence as a whole word."""
    return re.search(rf"(?<![a-zà-ÿ]){re.escape(name.lower())}(?![a-zà-ÿ])", sentence.lower()) is not None


def check(raw, texts, names):
    """Validate the LLM's answer: returns (rules, marked, rejected)."""
    n = len(texts)
    status = {s["id"] - 1: s["status"] for s in raw.get("sentences", []) if 1 <= s["id"] <= n}
    merged, rejected, failed, produced = {}, [], set(), set()

    for item in raw.get("rules", []):
        cited = sorted({i - 1 for i in item["sentences"] if 1 <= i <= n})
        notes, problem = [], None
        person, note = match_name(item["person"], names)
        if person is None:
            problem = note
        elif note:
            notes.append(note)
        partner = item["partner"]
        if item["relation"] in NO_PARTNER:
            partner = None
        elif not partner:
            problem = problem or f"{item['relation']} without a partner"
        else:
            partner, note = match_name(partner, names)
            if partner is None:
                problem = problem or note
            elif note:
                notes.append(note)
            if partner is not None and partner == person:
                problem = problem or f"{person} has a wish about themselves"
        if problem:
            rejected.append(f"{problem} (sentences {[i + 1 for i in cited]})")
            failed.update(cited)
            continue

        key = (person, item["relation"], partner)
        strength = STRENGTHS[item["strength"]]
        if key in merged:  # the same rule twice: keep it once, with the stronger strength
            rule = merged[key]
            rule.strength = max(rule.strength, strength)
            rule.sentences = sorted(set(rule.sentences) | set(cited))
            rule.notes = sorted(set(rule.notes) | set(notes))
        else:
            merged[key] = Rule(person, item["relation"], partner, strength, cited, notes)
        produced.update(cited)

    if "error" in raw:
        return [], set(range(n)), [raw["error"]]
    marked = set(failed)
    for i, text in enumerate(texts):
        state = status.get(i)
        if state == "unclear" or (state == "wish" and i not in produced):
            marked.add(i)
        elif i not in produced and state != "no_wish" and any(mentions(text, name) for name in names):
            marked.add(i)
    return list(merged.values()), marked, rejected


class Extractor:
    """Loads a GGUF model once; extract() can then be called for many texts."""

    def __init__(self, model_path, n_threads=None, n_ctx=4096):
        from llama_cpp import Llama  # imported here so the rest of the app works without a model

        self.llm = Llama(model_path=str(model_path), n_ctx=n_ctx, n_threads=n_threads, n_gpu_layers=0, verbose=False)

    def ask(self, prompt, n_sentences):
        reply = self.llm.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object", "schema": answer_schema(n_sentences)},
            temperature=0,
            max_tokens=200 + 300 * n_sentences,
        )
        try:
            return json.loads(reply["choices"][0]["message"]["content"])
        except json.JSONDecodeError:  # answer cut off at max_tokens (the model looped)
            return {"rules": [], "sentences": [], "error": "the model's answer was cut off"}

    def extract(self, text, names):
        spans = split_sentences(text)
        texts = [text[a:b] for a, b in spans]
        numbered = "\n".join(f"{i + 1}: {t}" for i, t in enumerate(texts))
        raw = self.ask(PROMPT.format(names=", ".join(names), sentences=numbered), len(texts))
        rules, marked, rejected = check(raw, texts, names)
        return Extraction(spans, rules, marked, rejected, raw)
