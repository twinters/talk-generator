"""Split a variant's judged slides by slide generator and the kind of slide it came out as (picture-first or not).

python scripts/deck_lab/split.py --tag base [--match Chart]
"""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--match", default="")
    args = parser.parse_args()
    slides, _ = report.rows(args.tag)
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for row in slides:
        name = (
            row["generator"].split(" for ")[-1].split(", about")[0] if " for " in row["generator"] else row["generator"]
        )
        if args.match.lower() not in name.lower():
            continue
        groups[(name, row["type"], row["layout"])].append(row)
    for (name, kind, layout), group in sorted(groups.items()):
        verdicts = [row["verdict"] for row in group]
        print(
            f"{name:34} {kind:18} {layout:24} n={len(group):2} "
            f"playable {statistics.mean(float(v['playable']) for v in verdicts):.2f} "
            f"intrigue {statistics.mean(float(v['intrigue']) for v in verdicts):.2f} "
            f"share {statistics.mean(r['picture_share'] for r in group):.0%}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
