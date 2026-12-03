"""Make a variant's talks (see shared.py): every setup of a set, or some, with a model at a level, a few at a time.

    python scripts/deck_lab/make.py --tag base --model opus [--set main] [--only id,id] [--jobs 4] [--images none]

Each talk runs in a process of its own (talkgenerator keeps state per talk) and leaves, in work/<tag>/: its deck
(<id>.deck.json and <id>.pptx), a picture of every slide (<id>/slide-01.png...), a contact sheet (<id>.sheet.png), what
each slide is made of (<id>.slides.json), its log (<id>.log), and what the variant's talks cost (costs.json).
--images takes an image generator spec (such as openai), for talks that generate some of their pictures; `dry` makes
them ask for generated pictures with a generator that paints nothing (see shared.py), keeping what they asked for.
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
    parser.add_argument("--one", default="", help=argparse.SUPPRESS)  # (a child process: one setup)
    args = parser.parse_args()
    model = shared.MODELS.get(args.model, args.model)
    folder = shared.WORK / args.tag
    folder.mkdir(parents=True, exist_ok=True)
    if args.one:
        result = shared.make_talk(shared.setup(args.one), model, args.level, folder, args.images, args.slides)
        print("RESULT " + json.dumps(result))
        return 0
    wanted = [name for name in args.only.split(",") if name] or [
        found["id"] for name in args.set.split(",") for found in shared.SETS[name]
    ]

    def run(name: str) -> dict:
        started = time.monotonic()
        command = [sys.executable, *(["-P"] if sys.flags.safe_path else []), __file__, "--tag", args.tag]
        command += ["--model", model, "--level", args.level, "--images", args.images, "--slides", str(args.slides)]
        command += ["--one", name]
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        (folder / f"{name}.log").write_text(done.stderr, encoding="utf-8")
        line = next((line for line in done.stdout.splitlines() if line.startswith("RESULT ")), None)
        result = json.loads(line[7:]) if line else {"id": name, "error": done.stderr[-2000:]}
        result["seconds"] = round(time.monotonic() - started)
        print(name, result.get("cost"), result.get("seconds"), "s", result.get("error", "")[-300:], flush=True)
        return result

    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(run, wanted))
    costs = folder / "costs.json"
    earlier = json.loads(costs.read_text(encoding="utf-8")) if costs.exists() else {}
    earlier.update({result["id"]: result for result in results})
    costs.write_text(json.dumps(earlier, indent=1), encoding="utf-8")
    total = sum(result.get("cost") or 0 for result in results)
    print(f"{len(results)} talks, ${total:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
