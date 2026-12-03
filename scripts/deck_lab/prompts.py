"""Judge the pictures a variant's talks would generate, by their prompts: talks made with `make.py --images dry`.

    python scripts/deck_lab/prompts.py --tag gen1 [--judge claude-opus-5-5] [--jobs 4]

A dry run keeps every picture a talk wished for (work/<tag>/<id>.prompts.jsonl: the slot, its look, the planned slide
it's for and the prompt the plan wrote) and which the talk's budget granted. A judge reads each talk's slides (their
texts, in order) and its wishes, and says for each how well the picture its prompt describes would fit and play on its
slide, drawn well; how intriguing it would be; whether a found picture (stock, Reddit) would do as well, so that
generating it is wasted; and whether it gives the slide's joke away. work/prompts-<tag>.md sums them up by slot, and
for the granted ones (what the talk would generate), and lists every prompt.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared  # noqa: E402

SYSTEM = """\
You are a seasoned improv performer who has presented hundreds of PowerPoint karaoke decks and improvised TED talks, \
and you coach others in it. In such a talk, the fun is in the presenter explaining why a picture is relevant: the best \
pictures are intriguing, odd, surprising, with a story in them, yet explainable with some invention. A bland or \
literal picture gives nothing to explain; one that tells the whole joke itself leaves the presenter nothing to add.

A deck maker can have a few of a talk's pictures drawn by an image generator, from a prompt, instead of searching for \
them: a drawn picture shows exactly what's asked, which a search can't (a made-up scene, two things that never meet), \
but costs money, so it's wasted where a found picture (a stock photo, a picture from Reddit) would do as well.

You will see a talk's slides (their texts, in order) and the pictures the deck maker would have drawn, each with the \
slide it's for, what the picture is there for, and its prompt. Imagine each drawn well, as its prompt says. For each:
- "fit": 1 to 5, how well it would fit its slide and the talk;
- "playable": 1 to 5, how much it would give the presenter to play with on that slide;
- "intrigue": 1 to 5, how intriguing it would be (1: bland or literal; 5: odd, striking, a story in it);
- "found_would_do": true if a found picture (stock photo, Reddit) would do about as well, else false;
- "gives_away": true if the picture tells the slide's joke itself, leaving the presenter nothing to add, else false;
- "note": a few words.

Answer with JSON only: {"pictures": [{"n": 1, "fit": 3, "playable": 3, "intrigue": 3, "found_would_do": false, \
"gives_away": false, "note": "..."}, ...]}"""


def wishes(tag: str, setup_id: str) -> list[dict]:
    """A talk's wishes, once each (a slide's tries wish again), with whether its budget granted them."""
    path = shared.WORK / tag / f"{setup_id}.prompts.jsonl"
    if not path.exists():
        return []
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    granted = {(event["slot"], event["prompt"]) for event in events if event["event"] == "grant" and event["granted"]}
    unique: dict[tuple, dict] = {}
    for event in events:
        if event["event"] == "wish" and event.get("prompt"):
            key = (event["slot"], event["prompt"])
            unique.setdefault(key, {**event, "granted": key in granted})
    return list(unique.values())


def slide_lines(tag: str, setup_id: str) -> list[str]:
    facts = shared.load_facts(tag, setup_id)
    lines = []
    for number, fact in enumerate(facts, 1):
        texts = " | ".join(text for text in fact["texts"] if text)[:300]
        lines.append(f"{number}. [{fact.get('generator') or fact.get('kind') or '?'}] {texts}")
    return lines


def judge_talk(tag: str, setup_id: str, judge: str) -> list[dict]:
    asked = wishes(tag, setup_id)
    if not asked:
        return []
    topic = shared.setup(setup_id)["typed"]
    pictures = []
    for number, wish in enumerate(asked, 1):
        slide = wish.get("slide") or {}
        texts = "; ".join(f"{name}: {value}" for name, value in (slide.get("texts") or {}).items() if value)[:400]
        pictures.append(
            f"Picture {number}: for a {slide.get('kind') or '?'} slide ({slide.get('recipe') or ''}) about "
            f"{slide.get('concept') or '?'!r}, whose texts are: {texts or '(none)'}. It's there as {wish['intent']}. "
            f"Prompt: {wish['prompt']}"
        )
    text = (
        f"The talk, about {topic!r}:\n"
        + "\n".join(slide_lines(tag, setup_id))
        + "\n\nThe pictures it would draw:\n"
        + "\n".join(pictures)
        + "\n\nJudge every picture in JSON as asked."
    )
    try:
        answer = shared.json_in(
            shared.ask(judge, SYSTEM, [{"type": "text", "text": text}], effort="low", max_tokens=6000)
        )
    except Exception as error:
        shared.log("judge failed", setup_id, repr(error)[:200])
        return []
    by_number = {int(verdict.get("n", 0)): verdict for verdict in answer.get("pictures", [])}
    return [{**wish, "talk": setup_id, "verdict": by_number.get(number, {})} for number, wish in enumerate(asked, 1)]


def summary(rows: list[dict]) -> str:
    judged = [row for row in rows if row["verdict"]]
    if not judged:
        return "| 0 | | | | | |"

    def mean(key: str) -> float:
        return sum(float(row["verdict"].get(key, 0)) for row in judged) / len(judged)

    found = sum(bool(row["verdict"].get("found_would_do")) for row in judged) / len(judged)
    away = sum(bool(row["verdict"].get("gives_away")) for row in judged) / len(judged)
    return (
        f"| {len(judged)} | {mean('fit'):.2f} | {mean('playable'):.2f} | {mean('intrigue'):.2f} | {found:.0%} "
        f"| {away:.0%} |"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--judge", default="claude-opus-5-5")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    talks = [setup_id for setup_id in shared.talks(args.tag) if wishes(args.tag, setup_id)]
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = [row for found in pool.map(lambda talk: judge_talk(args.tag, talk, args.judge), talks) for row in found]
    (shared.WORK / f"prompts-{args.tag}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), "utf-8")

    header = [
        "| pictures | fit | playable | intrigue | a found one would do | gives the joke away |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    granted = [row for row in rows if row["granted"]]
    lines = [
        f"# Generated pictures of {args.tag}'s talks, by their prompts",
        "",
        f"{len(talks)} talks wished for {len(rows)} pictures, of which their budgets granted {len(granted)}.",
        "",
        "## All",
        "",
        *header,
        summary(rows),
        "",
        "## Granted (what the talks would generate)",
        "",
        *header,
        summary(granted),
        "",
        "## By slot",
        "",
        "| slot | first | wished | granted | fit | playable | intrigue | a found one would do | gives away |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    by_slot: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_slot[row["intent"]].append(row)
    for intent, found in sorted(by_slot.items(), key=lambda item: -len(item[1])):
        cells = summary(found).strip("|").split("|")[1:]
        first = "yes" if any(row["first"] for row in found) else ""
        lines.append(
            f"| {intent} | {first} | {len(found)} | {sum(row['granted'] for row in found)} |" + "|".join(cells) + "|"
        )
    lines += ["", "## Every picture", ""]
    for row in rows:
        verdict = row["verdict"]
        flags = "".join(
            [
                " GRANTED" if row["granted"] else "",
                " found-would-do" if verdict.get("found_would_do") else "",
                " gives-away" if verdict.get("gives_away") else "",
            ]
        )
        lines.append(
            f"- **{row['talk']}**, {row['intent']} ({row['look']}){flags}: F{verdict.get('fit', '-')} "
            f"P{verdict.get('playable', '-')} I{verdict.get('intrigue', '-')}: {row['prompt']} *{verdict.get('note', '')}*"
        )
    lines += ["", f"Judging cost about ${shared.SPENT['dollars']:.2f}."]
    (shared.WORK / f"prompts-{args.tag}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:30]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
