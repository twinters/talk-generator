"""Make a variant's talks (see shared.py): every setup of a set, or some, with a model at a level, a few at a time.

    python scripts/deck_lab/make.py --tag base --model opus [--set main] [--only id,id] [--jobs 4] [--images none]

Each talk runs in a process of its own (talkgenerator keeps state per talk) and leaves, in work/<tag>/: its deck
(<id>.deck.json and <id>.pptx), a picture of every slide (<id>/slide-01.png...), a contact sheet (<id>.sheet.png), what
each slide is made of (<id>.slides.json), its log (<id>.log), and what the variant's talks cost (costs.json).
--images takes an image generator spec (such as openai), for talks that generate some of their pictures; `dry` makes
them ask for generated pictures with a generator that paints nothing (see shared.py), keeping what they asked for, and
`dry:<generator>` with one that stands in for that generator (its capabilities and prices).

--twin <tag> makes every talk a second time, into work/<tag>/, from the first one's recorded answers and with a vision
pick (talkgenerator.images.vision) by the model --vision names (the talks' own by default): the twins differ only in
the pictures the pick changed, for versus.py to judge the pick alone (see shared.make_twins). Several tags, separated
by commas, make a twin each, and --pick says what each one's pick asks for: the closest candidate, as talkgenerator
asked before D118 (closest), the one an improviser can do the most with, as it asked from D118 (intrigue), or that and
nothing unfit for a stage, as it asks since D119 (stage); or none (none). --twin-images gives each twin an image
generator of its own: after talks made with --images dry:openai, twins with --pick none --twin-images openai paint
what those talks kept stock photos for, so that versus.py judges the painted pictures alone.

--twin-budget gives each twin a budget of its own, how many pictures it generates at most (talkgenerator's default, 3,
when it's left out): twins painting 3 and 5, say, differ only in the pictures past the third.

--replay <tag> makes the talks again from the answers that tag's talks recorded (a round made with --twin keeps them),
asking no model, with talkgenerator as it is now (see shared.replay_talk): with --images dry:<generator>, what a change
does to which pictures the same talks ask for and get, for nothing. With --twin, the twins come from those answers too.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--model", default="opus", help=f"one of {', '.join(shared.MODELS)}, or provider:model")
    parser.add_argument("--level", default="advanced")
    parser.add_argument("--set", default="main", help=f"one of {', '.join(shared.SETS)}, or several, comma-separated")
    parser.add_argument("--only", default="")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--images", default="none")
    parser.add_argument("--slides", type=int, default=10)
    parser.add_argument("--twin", default="", help="tags for every talk's twins with a vision pick, comma-separated")
    parser.add_argument("--vision", default="", help="the twins' vision pick's model (the talks' own by default)")
    parser.add_argument(
        "--pick", default="closest", help="what each twin's pick asks for: closest, intrigue, stage, none"
    )
    parser.add_argument("--twin-images", default="", help="each twin's image generator, comma-separated (the talks')")
    parser.add_argument("--twin-budget", default="", help="each twin's most generated pictures, comma-separated (3)")
    parser.add_argument("--replay", default="", help="a tag whose recorded answers make the talks, asking no model")
    parser.add_argument("--one", default="", help=argparse.SUPPRESS)  # (a child process: one setup)
    args = parser.parse_args()
    model = shared.MODELS.get(args.model, args.model)
    vision = shared.MODELS.get(args.vision, args.vision) or model
    twin_tags = [tag for tag in args.twin.split(",") if tag]
    picks = args.pick.split(",")
    picks = picks * len(twin_tags) if len(picks) == 1 else picks
    if len(picks) != len(twin_tags) and twin_tags:
        parser.error("--pick takes one value, or one for each --twin tag")
    painters = args.twin_images.split(",")
    painters = painters * len(twin_tags) if len(painters) == 1 else painters
    if len(painters) != len(twin_tags) and twin_tags:
        parser.error("--twin-images takes one value, or one for each --twin tag")
    budgets = [int(budget) if budget else None for budget in args.twin_budget.split(",")]
    budgets = budgets * len(twin_tags) if len(budgets) == 1 else budgets
    if len(budgets) != len(twin_tags) and twin_tags:
        parser.error("--twin-budget takes one value, or one for each --twin tag")
    source = shared.WORK / args.replay if args.replay else None
    folder = shared.WORK / args.tag
    folder.mkdir(parents=True, exist_ok=True)
    if args.one:
        setup = shared.setup(args.one)
        if twin_tags:
            twins = [
                (shared.WORK / tag, pick, painter, budget)
                for tag, pick, painter, budget in zip(twin_tags, picks, painters, budgets, strict=True)
            ]
            made = shared.make_twins(
                setup, model, args.level, folder, twins, vision, args.images, args.slides, source=source
            )
        elif source is not None:
            made = shared.replay_talk(setup, source, args.level, folder, args.images, args.slides)
        else:
            made = shared.make_talk(setup, model, args.level, folder, args.images, args.slides)
        print("RESULT " + json.dumps(made))
        return 0
    wanted = [name for name in args.only.split(",") if name] or [
        found["id"] for name in args.set.split(",") for found in shared.SETS[name]
    ]

    def run(name: str) -> dict:
        started = time.monotonic()
        command = [sys.executable, *(["-P"] if sys.flags.safe_path else []), __file__, "--tag", args.tag]
        command += ["--model", model, "--level", args.level, "--images", args.images, "--slides", str(args.slides)]
        command += ["--twin", args.twin, "--vision", vision, "--pick", args.pick] if twin_tags else []
        command += ["--twin-images", args.twin_images] if twin_tags and args.twin_images else []
        command += ["--twin-budget", args.twin_budget] if twin_tags and args.twin_budget else []
        command += ["--replay", args.replay] if args.replay else []
        command += ["--one", name]
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        (folder / f"{name}.log").write_text(done.stderr, encoding="utf-8")
        line = next((line for line in done.stdout.splitlines() if line.startswith("RESULT ")), None)
        result = json.loads(line[7:]) if line else {"id": name, "error": done.stderr[-2000:]}
        result["seconds"] = round(time.monotonic() - started)
        painted = [twin.get("images", 0) for twin in result.get("twins", [])]
        print(
            name,
            result.get("cost"),
            result.get("seconds"),
            "s",
            painted or "",
            result.get("error", "")[-300:],
            flush=True,
        )
        return result

    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(run, wanted))
    outputs = [(folder, results)]
    for index, tag in enumerate(twin_tags):
        twins = [{"id": result["id"], **result["twins"][index]} for result in results if "twins" in result]
        outputs.append((shared.WORK / tag, twins))
    for result in results:
        result.pop("twins", None)
    for where, made in outputs:
        if not made:
            continue
        costs = where / "costs.json"
        earlier = json.loads(costs.read_text(encoding="utf-8")) if costs.exists() else {}
        earlier.update({result["id"]: result for result in made})
        costs.write_text(json.dumps(earlier, indent=1), encoding="utf-8")
        total = sum(result.get("cost") or 0 for result in made)
        painted = sum(result.get("images") or 0 for result in made)
        paint = sum(result.get("image_cost") or 0 for result in made)
        print(
            f"{where.name}: {len(made)} talks, ${total:.3f}"
            + (f", {painted} pictures painted, ${paint:.3f}" if painted else "")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
