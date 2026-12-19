"""Benchmark the extraction (LLM + checks in code) on the test sentences in cases.json.

Usage (from the project folder):
    python bench/benchmark.py bench/models/*.gguf            # all models, all languages
    python bench/benchmark.py bench/models/x.gguf --langs en de

Each model runs in its own process, so its memory use can be measured separately.
Results: bench/results/<model>.json (every answer) and bench/results/summary.md.
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from extraction import Extractor  # noqa: E402

LANGS = ["en", "de", "fr", "es", "pt", "zh"]


def peak_memory_mb():
    try:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / 1024 if sys.platform != "darwin" else peak / 1024 / 1024
    except ImportError:  # Windows: watch the Task Manager instead
        return None


def score_case(case, extraction):
    """Compare one extraction with the expected rules and marks."""
    found = {(r.person, r.relation, r.partner): r for r in extraction.rules}
    matched, strength_ok = 0, 0
    used = set()
    for person, relations, partner, strength in case["expected"]:
        relations = relations if isinstance(relations, list) else [relations]
        for relation in relations:
            key = (person, relation, partner)
            if key in found and key not in used:
                used.add(key)
                matched += 1
                strength_ok += found[key].strength == {"weak": 2, "normal": 3, "strong": 5}[strength]
                break
    marked = sorted(i + 1 for i in extraction.marked)
    return {
        "expected": len(case["expected"]),
        "found": len(found),
        "matched": matched,
        "strength_ok": strength_ok,
        "marks_ok": marked == sorted(case["marked"]),
        "marked": marked,
        "rules": [list(r.as_tuple()) + [r.notes] for r in extraction.rules],
        "rejected": extraction.rejected,
        "raw": extraction.raw,
    }


def run_one(model, langs, out):
    data = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    start = time.perf_counter()
    extractor = Extractor(model)
    load_s = time.perf_counter() - start
    results = []
    for lang in langs:
        for case in data["cases"]:
            text = case["texts"][lang]
            start = time.perf_counter()
            extraction = extractor.extract(text, data["names"])
            seconds = time.perf_counter() - start
            result = score_case(case, extraction) | {"lang": lang, "case": case["id"], "text": text, "seconds": seconds}
            results.append(result)
            ok = result["matched"] == result["expected"] == result["found"] and result["marks_ok"]
            print(f"  {lang} {case['id']:<16} {seconds:5.1f} s  {'ok' if ok else 'MISS'}", flush=True)
    Path(out).write_text(json.dumps({"model": Path(model).name, "load_s": load_s, "peak_mb": peak_memory_mb(),
                                     "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")


def summary_rows(report, langs):
    rows = []
    for lang in langs + ["all"]:
        rs = [r for r in report["results"] if lang == "all" or r["lang"] == lang]
        if not rs:
            continue
        expected = sum(r["expected"] for r in rs)
        found = sum(r["found"] for r in rs)
        matched = sum(r["matched"] for r in rs)
        rows.append([
            report["model"], lang,
            f"{matched / expected:.0%}" if expected else "-",  # recall: expected rules found
            f"{matched / found:.0%}" if found else "-",  # precision: found rules that were right
            f"{sum(r['strength_ok'] for r in rs) / matched:.0%}" if matched else "-",
            f"{sum(r['marks_ok'] for r in rs) / len(rs):.0%}",
            f"{sum(r['seconds'] for r in rs) / len(rs):.1f}",
        ])
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="+")
    parser.add_argument("--langs", nargs="+", default=LANGS)
    parser.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--out", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.one:
        run_one(args.models[0], args.langs, args.out)
        return

    results_dir = HERE / "results"
    results_dir.mkdir(exist_ok=True)
    lines = ["| Model | Lang | Rules found | Rules correct | Strength correct | Marks correct | s / text |",
             "|---|---|---|---|---|---|---|"]
    extra = ["", "| Model | Load s | Peak RAM MB |", "|---|---|---|"]
    for model in args.models:
        out = results_dir / (Path(model).stem + ".json")
        print(f"{Path(model).name}:", flush=True)
        subprocess.run([sys.executable, __file__, model, "--one", "--out", str(out), "--langs", *args.langs], check=True)
        report = json.loads(out.read_text(encoding="utf-8"))
        lines += ["| " + " | ".join(row) + " |" for row in summary_rows(report, args.langs)]
        peak = f"{report['peak_mb']:.0f}" if report["peak_mb"] else "see Task Manager"
        extra.append(f"| {report['model']} | {report['load_s']:.1f} | {peak} |")
    (results_dir / "summary.md").write_text("\n".join(lines + extra) + "\n", encoding="utf-8")
    print("\n".join(lines + extra))


if __name__ == "__main__":
    main()
