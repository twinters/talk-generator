"""Compare sets of subreddits on the same queries: each set's pick for a query, side by side, judged blind.

    python scripts/deck_lab/pictures.py --tag base --name subreddits [--limit 60] [--looks meme-chaos,weird-stock]

The queries are the ones a variant's talks searched odd pictures with (the looks given), each with its talk's topic and
its slide's title. Every arm (ARMS: a set of subreddits) searches each query as a flavour pack does (the subreddits at
once, by relevance) and picks among its first results as talkgenerator does, the upvoted ones more often (D85). A
judge sees the picks of a query, in an order that changes, and scores each for how intriguing and how playable it is
on a slide of that talk, and whether it's unfit for a stage. work/pictures-<name>.md has the scores per arm and per
subreddit, how often an arm found nothing, and every pick.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import random  # noqa: TID251 (a lab's own shuffles, not a talk's choices)
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared  # noqa: E402

# (the new ones: subreddits of odd pictures without words in them, mostly stills, safe for work, whose names read well
# in a credit)
NEW = (
    "nocontextpics",
    "mildlyinteresting",
    "ofcoursethatsathing",
    "WeWantPlates",
    "ATBGE",
    "CrappyDesign",
    "Bossfight",
    "AbsoluteUnits",
    "CatsStandingUp",
    "redneckengineering",
    "whatisthisthing",
    "RealLifeShinies",
    "ThriftStoreHauls",
    "specializedtools",
)

SYSTEM = """\
You are a seasoned improv performer who has presented hundreds of PowerPoint karaoke decks and improvised TED talks. \
In such a talk, the fun is in the presenter explaining why an intriguing, odd picture is relevant: the best pictures \
are surprising, a little absurd, with a story in them, yet explainable with some invention; a bland or literal photo \
gives nothing to explain, and one with no possible tie to the talk is a dead end. Words in a picture make the \
presenter read instead of play.

You will see the candidate pictures for one slide of a talk: the talk's topic, the slide's title, and what the \
picture was searched for. For each picture, say:
- "intrigue": 1 to 5, how intriguing it is (1: bland or literal; 5: odd, curious, a story in it);
- "playable": 1 to 5, how much it gives the presenter to play with on this slide of this talk;
- "unfit": true if it's unfit for a stage (gore, nudity, hateful, cruel), else false;
- "note": a few words on what it shows.

Answer with JSON only: {"pictures": [{"n": 1, "intrigue": 3, "playable": 3, "unfit": false, "note": "..."}, ...]}"""


def queries(tag: str, looks: set[str]) -> list[dict]:
    """The searches for odd pictures in a variant's talks: query, topic, slide title, look."""
    found = []
    for setup_id in shared.talks(tag):
        topic = shared.setup(setup_id)["typed"]
        for fact in shared.load_facts(tag, setup_id):
            title = fact["texts"][0] if fact["texts"] else ""
            for image in fact["images"]:
                if image["look"] in looks and image.get("query"):
                    found.append({"setup": setup_id, "topic": topic, "title": title, "query": image["query"]})
    unique = {item["query"].lower(): item for item in found}
    return list(unique.values())


def arms() -> dict[str, tuple[str, ...]]:
    from talkgenerator.images import profiles

    weird = profiles.FLAVOURS["weird"].subreddits
    return {"weird": weird, "new": NEW, "both": (*weird, *NEW)}


def pick(subreddits: tuple[str, ...], query: str, seed: int):
    """An arm's pick for a query, as talkgenerator picks among a flavour's results (None: nothing found)."""
    from talkgenerator.sources import reddit

    found = reddit.search_images("+".join(subreddits), query)
    if not found:
        return None
    top = list(found[:8])
    return random.Random(seed).choices(top, [reddit.upvoted(image) for image in top])[0]


def picture(url: str, width: int = 640) -> str | None:
    from PIL import Image

    from talkgenerator.util import image_util

    data = image_util.fetch_image(url)
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as opened:
            shown = opened.convert("RGB")
            shown.thumbnail((width, width))
            out = io.BytesIO()
            shown.save(out, "JPEG", quality=85)
            return base64.b64encode(out.getvalue()).decode()
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="base")
    parser.add_argument("--name", default="subreddits")
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--looks", default="meme-chaos,weird-stock,weird,meme-chaos-still")
    parser.add_argument("--judge", default="claude-opus-5-5")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    import os

    os.environ.setdefault("TALKGENERATOR_CACHE_DIR", str(shared.CACHE))
    asked = queries(args.tag, set(args.looks.split(",")))
    random.Random(7).shuffle(asked)
    asked = asked[: args.limit]
    arms_ = arms()
    shared.log(f"{len(asked)} queries, arms {list(arms_)}")

    def one(index_item: tuple[int, dict]) -> dict:
        index, item = index_item
        picks = {}
        for name, subreddits in arms_.items():
            try:
                found = pick(subreddits, item["query"], index)
            except Exception as error:
                found = None
                shared.log("search failed", name, item["query"], repr(error)[:120])
            picks[name] = found
        shown = [(name, image) for name, image in picks.items() if image is not None]
        # (the same picture twice is judged once: an arm that picked it shares the verdict)
        unique: dict[str, list[str]] = defaultdict(list)
        for name, image in shown:
            unique[image.url].append(name)
        order = list(unique)
        random.Random(index).shuffle(order)
        blocks: list[dict] = [
            {
                "type": "text",
                "text": f"Talk: {item['topic']!r}. Slide title: {item['title']!r}. Searched for: "
                f"{item['query']!r}. {len(order)} candidate pictures:",
            }
        ]
        kept = []
        for url in order:
            data = picture(url)
            if data is None:
                continue
            kept.append(url)
            blocks.append({"type": "text", "text": f"Picture {len(kept)}:"})
            blocks.append(shared.image_block(data))
        result = {
            **item,
            "picks": {name: (image.url, image.credit, image.title) if image else None for name, image in picks.items()},
            "verdicts": {},
        }
        if not kept:
            return result
        blocks.append({"type": "text", "text": "Judge every picture in JSON as asked."})
        try:
            answer = shared.json_in(shared.ask(args.judge, SYSTEM, blocks, effort="low", max_tokens=4000))
        except Exception as error:
            shared.log("judge failed", item["query"], repr(error)[:200])
            return result
        by_number = {int(verdict.get("n", 0)): verdict for verdict in answer.get("pictures", [])}
        for number, url in enumerate(kept, 1):
            for name in unique[url]:
                result["verdicts"][name] = by_number.get(number, {})
        return result

    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(one, enumerate(asked)))
    (shared.WORK / f"pictures-{args.name}.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), "utf-8")

    lines = [f"# Subreddit sets on {len(results)} queries from {args.tag}'s talks", ""]
    lines += ["| arm | found | judged | intrigue | playable | unfit |", "| --- | --- | --- | --- | --- | --- |"]
    for name in arms_:
        found = [row for row in results if row["picks"].get(name)]
        judged = [row["verdicts"][name] for row in results if row["verdicts"].get(name)]
        if not judged:
            lines.append(f"| {name} | {len(found)} | 0 | | | |")
            continue

        def mean(key: str, judged: list[dict] = judged) -> float:
            return sum(float(v.get(key, 0)) for v in judged) / len(judged)

        unfit = sum(bool(v.get("unfit")) for v in judged)
        lines.append(
            f"| {name} | {len(found)} | {len(judged)} | {mean('intrigue'):.2f} | {mean('playable'):.2f} | {unfit} |"
        )
    by_sub: dict[str, list[dict]] = defaultdict(list)
    for row in results:
        for name, verdict in row["verdicts"].items():
            pick_ = row["picks"].get(name)
            if pick_ and verdict:
                sub = pick_[1].split("on r/")[-1].split(")")[0] if "on r/" in pick_[1] else "?"
                by_sub[sub].append(verdict)
    lines += ["", "| subreddit | picks | intrigue | playable | unfit |", "| --- | --- | --- | --- | --- |"]
    for sub, verdicts in sorted(by_sub.items(), key=lambda item: -len(item[1])):
        intrigue = sum(float(v.get("intrigue", 0)) for v in verdicts) / len(verdicts)
        playable = sum(float(v.get("playable", 0)) for v in verdicts) / len(verdicts)
        unfit = sum(bool(v.get("unfit")) for v in verdicts)
        lines.append(f"| r/{sub} | {len(verdicts)} | {intrigue:.2f} | {playable:.2f} | {unfit} |")
    lines += ["", "## Picks", ""]
    for row in results:
        lines.append(f"- **{row['query']}** ({row['topic']}; {row['title']!r})")
        for name, pick_ in row["picks"].items():
            verdict = row["verdicts"].get(name, {})
            if pick_:
                lines.append(
                    f"  - {name}: {pick_[1]} {pick_[0]} I{verdict.get('intrigue', '-')} P{verdict.get('playable', '-')}"
                    f"{' UNFIT' if verdict.get('unfit') else ''}: {verdict.get('note', '')}"
                )
            else:
                lines.append(f"  - {name}: nothing found")
    lines += ["", f"Judging cost about ${shared.SPENT['dollars']:.2f}."]
    (shared.WORK / f"pictures-{args.name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
