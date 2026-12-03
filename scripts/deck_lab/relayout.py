"""Lay a made talk's slides out again in a layout of your choice, to see a new layout with a talk's real pictures.

    python scripts/deck_lab/relayout.py --tag base --talk procrastination --slide 8 --layout v5/columns-2-halves

Writes work/relayout/<talk>-<slide>-<layout>.png (the slide's number counts the title slide as 1).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--talk", required=True)
    parser.add_argument("--slide", type=int, required=True)
    parser.add_argument("--layout", required=True)
    args = parser.parse_args()
    from talkgenerator.design import engine
    from talkgenerator.design.themes import Theme
    from talkgenerator.models.deck import DeckSlide
    from talkgenerator.render import preview
    from talkgenerator.util import random_util

    deck = shared.load_deck(args.tag, args.talk)
    raw = deck["slides"][args.slide - 1]
    theme = Theme.model_validate(raw.get("style") or deck["style"])
    slide = DeckSlide.model_validate(raw)
    roles = {element.role for element in slide.elements}
    kept = [
        element
        for element in slide.elements
        if element.role not in ("decoration", "credits", "slide number")
        and not element.role.endswith((" band", "seam"))
    ]
    slide = slide.model_copy(update={"elements": kept})
    layouts = engine._LAYOUTS[slide.type]
    chosen = tuple(layout for layout in layouts if layout.name == args.layout)
    if not chosen:
        print(f"No layout {args.layout} for {slide.type}: {[layout.name for layout in layouts]}; roles {sorted(roles)}")
        return 1
    engine._LAYOUTS[slide.type] = chosen
    placed = engine.lay_out_slide(slide, theme, random_util.Rng(1), number=args.slide - 1, total=len(deck["slides"]))
    out = shared.WORK / "relayout"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{args.talk}-{args.slide}-{args.layout.replace('/', '_')}.png"
    preview.slide_image(placed, placed.style or theme, None, 960).save(path)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
