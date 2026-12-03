"""Have a judge who can see compare two variants' talks of the same setups, blind, as pictures of their slides.

    python scripts/deck_lab/versus.py --a base --b v2 [--judge claude-opus-5-5] [--only id,id] [--jobs 6]

Each judge sees both decks of a setup, in an order that alternates, and says which does better on five questions; the
score is wins of b - wins of a - ties. work/versus-<a>-<b>.md has the score, every reason, and what it cost.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared  # noqa: E402

QUESTIONS = ("pictures", "playable", "glance", "funny", "overall")

SYSTEM = """\
You are a seasoned improv performer who has presented hundreds of PowerPoint karaoke decks and improvised TED talks: \
decks you have never seen before, which you present as an expert, making every slide make sense, live, for an \
audience that came to laugh. Pictures carry such a talk: the fun is in explaining why an intriguing, odd picture is \
relevant; a few words anchor a slide, but sentences to read out, lists, unreadable charts and small pictures get in \
the way. Half of a good deck sets things up (a chart with absurd labels, a question, a person in a photo to give a \
story), half lands punchlines (an odd picture the presenter sets up before clicking to it).

You will see two decks made by two versions of a generator for the same setup (the same typed topic, presenter \
persona and theme). For each question, pick the deck that does better, or "tie" when you honestly can't separate \
them:
- pictures: its pictures are more intriguing and carry more of the talk (odd, surprising, big enough to see, and \
explainable), rather than bland, literal, tiny or unreadable.
- playable: every slide hands the presenter something to run with; fewer duds.
- glance: every slide reads at a glance: few words, nothing to read out first.
- funny: an audience would laugh more.
- overall: the deck you would rather present tonight.

Answer with JSON only:
{"pictures": "1"|"2"|"tie", "playable": "1"|"2"|"tie", "glance": "1"|"2"|"tie", "funny": "1"|"2"|"tie", \
"overall": "1"|"2"|"tie", "reason": "two or three sentences naming the slides that decided it"}"""


def compare(a: str, b: str, setup_id: str, judge: str, flip: bool, effort: str) -> dict:
    found = shared.setup(setup_id)
    first, second = (b, a) if flip else (a, b)
    content: list[dict] = [{"type": "text", "text": f"The setup: a talk on {found['typed']!r}."}]
    for label, tag in (("DECK 1", first), ("DECK 2", second)):
        pictures = shared.slide_pictures(tag, setup_id, width=640)
        content.append({"type": "text", "text": f"{label}, {len(pictures)} slides:"})
        for number, picture in enumerate(pictures, 1):
            content.append({"type": "text", "text": f"{label}, slide {number}:"})
            content.append(shared.image_block(picture))
    content.append({"type": "text", "text": "Compare the two decks in JSON as asked."})
    answer = shared.json_in(shared.ask(judge, SYSTEM, content, effort=effort))

    def who(value: str) -> str:
        value = str(value).strip()
        return "tie" if value not in ("1", "2") else (a if (value == "1") != flip else b)

    return {
        "setup": setup_id,
        "judge": judge,
        **{question: who(answer.get(question, "tie")) for question in QUESTIONS},
        "reason": answer.get("reason", "") + (" (deck 1 was " + first + ")"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--a", required=True)
    parser.add_argument("--b", required=True)
    parser.add_argument("--judge", default="claude-opus-5-5")
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--only", default="")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--name", default="")
    args = parser.parse_args()
    both = sorted(set(shared.talks(args.a)) & set(shared.talks(args.b)))
    if args.only:
        both = [name for name in both if name in args.only.split(",")]
    jobs = [(setup_id, index % 2 == 1) for index, setup_id in enumerate(both)]

    def one(job: tuple[str, bool]) -> dict:
        setup_id, flip = job
        try:
            return compare(args.a, args.b, setup_id, args.judge, flip, args.effort)
        except Exception as error:
            return {"setup": setup_id, "error": repr(error)[:300]}

    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(one, jobs))
    name = args.name or f"versus-{args.a}-{args.b}"
    (shared.WORK / f"{name}.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    ok = [row for row in results if "error" not in row]

    def score(question: str) -> str:
        wins_b = sum(row[question] == args.b for row in ok)
        wins_a = sum(row[question] == args.a for row in ok)
        return f"{wins_b}-{wins_a}-{len(ok) - wins_a - wins_b}"

    lines = [
        f"# {args.b} against {args.a} (wins {args.b} - wins {args.a} - ties), {len(ok)} setups",
        "",
        "| " + " | ".join(QUESTIONS) + " |",
        "|" + " --- |" * len(QUESTIONS),
        "| " + " | ".join(score(question) for question in QUESTIONS) + " |",
        "",
        "## Reasons",
        "",
    ]
    for row in ok:
        lines.append(f"- **{row['setup']}**: overall {row['overall']}. {row['reason']}")
    for row in results:
        if "error" in row:
            lines.append(f"- error, {row['setup']}: {row['error']}")
    lines += ["", f"Judging cost about ${shared.SPENT['dollars']:.2f}."]
    (shared.WORK / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:5]))
    print(f"Judging cost about ${shared.SPENT['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
