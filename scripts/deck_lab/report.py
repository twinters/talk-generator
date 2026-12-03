"""Sum up a variant's judgements (look.py) by kind of slide, slide generator, layout, picture source and look.

    python scripts/deck_lab/report.py --tag base [--min 3]

Writes work/<tag>/report.md: the deck scores; per group, how many slides, how playable and intriguing (1 to 5), the
share of slides that are duds or have too many words or too small a picture, the most common problems, and the fixes
the judges asked for; and the slides' words and picture shares, as measured.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared  # noqa: E402


def rows(tag: str) -> tuple[list[dict], list[dict]]:
    """Every judged slide (its facts and its judgement), and every judged deck."""
    slides, decks = [], []
    for setup_id in shared.talks(tag):
        path = shared.WORK / tag / f"{setup_id}.look.json"
        if not path.exists():
            continue
        answer = json.loads(path.read_text(encoding="utf-8"))
        facts = shared.load_facts(tag, setup_id)
        judged = {int(slide.get("n", 0)): slide for slide in answer.get("slides", [])}
        decks.append({"setup": setup_id, **answer.get("deck", {})})
        for fact in facts:
            verdict = judged.get(fact["number"])
            if verdict is None:
                continue
            sources = sorted({_source(image["source"]) for image in fact["images"]}) or ["(none)"]
            looks = sorted({image["look"] or "?" for image in fact["images"]}) or ["(none)"]
            slides.append({"setup": setup_id, **fact, "verdict": verdict, "sources": sources, "looks": looks})
    return slides, decks


def _source(credit: str | None) -> str:
    """A picture's source, from its credit: "reddit r/dataisugly", "unsplash", "giphy"..."""
    text = (credit or "").lower()
    if "on r/" in text:
        return "reddit r/" + text.split("on r/")[1].split(")")[0].split()[0]
    for name in (
        "unsplash",
        "pexels",
        "pixabay",
        "giphy",
        "imgflip",
        "wikimedia",
        "openverse",
        "nasa",
        "met",
        "art institute",
        "cleveland",
        "smithsonian",
        "wellcome",
        "inspirobot",
        "shitpostbot",
        "generated",
        "flagpedia",
    ):
        if name in text:
            return name
    return text[:30] or "?"


def summary(group: list[dict]) -> dict:
    verdicts = [row["verdict"] for row in group]
    problems = Counter(problem for verdict in verdicts for problem in verdict.get("problems", []))

    def share(key: str, value: str) -> float:
        return sum(verdict.get(key) == value for verdict in verdicts) / len(verdicts)

    return {
        "n": len(group),
        "playable": statistics.mean(float(verdict.get("playable", 0)) for verdict in verdicts),
        "intrigue": statistics.mean(float(verdict.get("intrigue", 0)) for verdict in verdicts),
        "dud": share("role", "dud"),
        "too_many_words": share("words", "too-many"),
        "too_small": share("picture_size", "too-small"),
        "words": statistics.mean(row["words"] for row in group),
        "picture_share": statistics.mean(row["picture_share"] for row in group),
        "problems": problems.most_common(4),
    }


def table(title: str, groups: dict[str, list[dict]], minimum: int) -> list[str]:
    lines = [
        f"## By {title}",
        "",
        "| group | n | playable | intrigue | dud | too many words | picture too small | words | picture share | problems |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    summed = [(name, summary(group)) for name, group in groups.items() if len(group) >= minimum]
    for name, found in sorted(summed, key=lambda item: item[1]["playable"]):
        problems = ", ".join(f"{problem} {count}" for problem, count in found["problems"])
        lines.append(
            f"| {name} | {found['n']} | {found['playable']:.2f} | {found['intrigue']:.2f} | {found['dud']:.0%} | "
            f"{found['too_many_words']:.0%} | {found['too_small']:.0%} | {found['words']:.1f} | "
            f"{found['picture_share']:.0%} | {problems} |"
        )
    return [*lines, ""]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--min", type=int, default=3)
    parser.add_argument("--fixes", type=int, default=6, help="fixes listed per kind of slide")
    args = parser.parse_args()
    slides, decks = rows(args.tag)
    if not slides:
        print("Nothing judged yet")
        return 1
    content = [row for row in slides if row["type"] not in ("title", "closer")]
    scores = [float(deck.get("score", 0)) for deck in decks]
    lines = [
        f"# Deck lab: {args.tag}",
        "",
        f"{len(decks)} decks, mean score {statistics.mean(scores):.2f} (median {statistics.median(scores)}); "
        f"{len(content)} content slides: playable {statistics.mean(float(r['verdict']['playable']) for r in content):.2f}, "
        f"intrigue {statistics.mean(float(r['verdict']['intrigue']) for r in content):.2f}, "
        f"duds {sum(r['verdict'].get('role') == 'dud' for r in content) / len(content):.0%}, "
        f"words {statistics.mean(r['words'] for r in content):.1f}, "
        f"picture share {statistics.mean(r['picture_share'] for r in content):.0%}.",
        "",
        "Roles: "
        + ", ".join(
            f"{role} {count}" for role, count in Counter(r["verdict"].get("role") for r in content).most_common()
        ),
        "",
        "Problems: "
        + ", ".join(
            f"{problem} {count}"
            for problem, count in Counter(p for r in content for p in r["verdict"].get("problems", [])).most_common()
        ),
        "",
    ]
    by_type: dict[str, list[dict]] = defaultdict(list)
    by_generator: dict[str, list[dict]] = defaultdict(list)
    by_layout: dict[str, list[dict]] = defaultdict(list)
    by_source: dict[str, list[dict]] = defaultdict(list)
    by_look: dict[str, list[dict]] = defaultdict(list)
    by_share: dict[str, list[dict]] = defaultdict(list)
    for row in slides:
        by_type[row["type"]].append(row)
        name = (
            row["generator"].split(" for ")[-1].split(", about")[0] if " for " in row["generator"] else row["generator"]
        )
        by_generator[name or row["type"]].append(row)
        by_layout[row["layout"]].append(row)
        for source in row["sources"]:
            by_source[source].append(row)
        for look in row["looks"]:
            by_look[look].append(row)
        share = row["picture_share"]
        bucket = (
            "0"
            if share == 0
            else "<15%"
            if share < 0.15
            else "15-35%"
            if share < 0.35
            else "35-70%"
            if share < 0.7
            else "70%+"
        )
        by_share[bucket].append(row)
    lines += table("slide generator", by_generator, args.min)
    lines += table("kind of slide", by_type, args.min)
    lines += table("layout", by_layout, args.min)
    lines += table("picture source", by_source, args.min)
    lines += table("picture look", by_look, args.min)
    lines += table("share of the slide in pictures", by_share, 1)
    lines += ["## Decks", ""]
    for deck in sorted(decks, key=lambda deck: deck.get("score", 0)):
        lines.append(
            f"- **{deck['setup']}** {deck.get('score')}: lacks {deck.get('lacks')}; too much {deck.get('too_much')}. {deck.get('note')}"
        )
    lines += ["", "## Fixes asked for, by slide generator", ""]
    for name, group in sorted(by_generator.items(), key=lambda item: -len(item[1])):
        fixes = [row["verdict"].get("fix") for row in group if row["verdict"].get("fix")]
        if fixes:
            lines.append(f"### {name} ({len(group)})")
            lines += [f"- {fix}" for fix in fixes[: args.fixes]]
            lines.append("")
    path = shared.WORK / args.tag / "report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:8]))
    print(f"Written to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
