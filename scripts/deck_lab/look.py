"""Have a judge who can see look at a variant's talks, slide by slide, as an improviser about to present them would.

    python scripts/deck_lab/look.py --tag base [--judge claude-opus-5-5] [--only id,id] [--jobs 6]

Each talk's slides go to the judge as pictures, in order. For every slide the judge says the line it would open with,
whether the slide sets something up or lands a punchline, how much it gives the presenter to play with, how
intriguing its pictures are, how they relate to the talk, whether it has too many words or too small a picture, the
problems it sees and one fix; and for the deck, a score, what it lacks and what it has too much of. The answers go to
work/<tag>/<id>.look.json; report.py sums them up by kind of slide, layout, picture source and look.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared  # noqa: E402

PROBLEMS = (
    "too-much-text",  # more words than a presenter takes in at a glance
    "pointless-text",  # words that add nothing, or say what the picture shows
    "joke-spelled-out",  # the slide makes the joke itself, leaving the presenter nothing
    "picture-too-small",  # the picture is small on the slide, or leaves the slide mostly empty
    "picture-boring",  # a bland, generic stock picture
    "picture-too-literal",  # shows exactly what the words say: nothing to explain
    "picture-unrelated",  # no way to tie it to the talk, even with effort
    "picture-unreadable",  # can't make out what matters (a chart's tiny labels, a blurry or busy picture)
    "picture-low-quality",  # watermark, tiny, cropped badly, ugly
    "tedious-format",  # a list, form or diagram that is a chore to go through
    "confusing",  # unclear what the slide is, or what to do with it
    "repetitive",  # the same kind of slide or joke as an earlier one
    "off-tone",  # tasteless, or out of place
    "layout-awkward",  # empty space, cramped, things overlapping, hard to read
)

SYSTEM = f"""\
You are a seasoned improv performer who has presented hundreds of PowerPoint karaoke decks and improvised TED talks: \
decks you have never seen before, which you present as an expert, making every slide make sense, live, for an \
audience that came to laugh. You also coach others in it. You know what makes a slide playable:

- Pictures carry the talk. The fun is in the presenter explaining why a picture is relevant. A slide that is mostly \
words makes the presenter read instead of play, and loses the flow.
- The best pictures are intriguing: odd, surprising, a little absurd, with a story in them (people \
doing something strange, an odd object, a weird juxtaposition, a vague gif), yet explainable with some invention. A \
bland or literal stock photo gives nothing to explain; a picture with no possible tie to the talk is a dead end.
- Words anchor, they don't explain. A short title or caption that gives a direction (a claim, a label, a question \
that makes you think) helps; a sentence that spells out the joke or describes the picture gets in the way.
- Half of a good deck sets up, half lands punchlines. A setup slide is one you explain and build from (a chart with \
abstract words on its axes, a thought-provoking question, a person in a photo to give a story); a punchline slide is \
an odd picture that you set up before clicking to it ("This was the bad news. The good news is:", "I'm looking \
forward to when this becomes a reality:", "At first we thought..., but it turned out to be this:"), and then justify.
- Charts with absurd labels, before-and-after pictures, people in pictures ("Who are they? What's their story?") and \
questions to the audience are gold. Lists of many items, dense diagrams, small pictures and unreadable charts are \
chores.
- A deck needs variety and a thread: a real-sounding title to live up to, a few callbacks, and an ending that gives a \
last life lesson.

You will see a deck's slides as pictures, in order; the first is the title slide, the last usually the "thank you" \
slide after the talk. Slides that build up click by click are shown with everything on them. Judge every slide as \
the presenter who meets it live, and be honest and specific: the decks are made by a generator, and your judgement \
is used to improve it.

For every slide:
- "say": the first line you would actually say on this slide, as the presenter (one sentence, in the talk's \
language).
- "role": "setup", "punchline", "both" or "dud" (gives nothing to work with).
- "playable": 1 to 5, how much it gives you to play with (5: you can't wait to present it).
- "intrigue": 1 to 5, how intriguing its pictures are (1: bland, literal or none at all; 5: odd, curious, a story in \
it).
- "fit": how its picture relates to the talk: "literal" (shows what the words say), "odd-but-explainable", "random" \
(hard to tie in), "unrelated", or "none" (no picture).
- "words": "none", "anchor" (a few words that help), "ok", or "too-many".
- "picture_size": "big", "fine", "too-small", or "none".
- "problems": the problems you see, from this list only: {", ".join(PROBLEMS)}.
- "fix": one concrete change that would make this slide better to present (to its picture, its words, its layout \
or its kind), or "" if it's great as it is.

For the whole deck:
- "score": 1 to 10, how much you'd want to present this deck tonight.
- "lacks": what kind of slide or picture this deck lacks, in a few words.
- "too_much": what it has too much of, in a few words.
- "note": one or two sentences on how to make decks like it better.

Answer with JSON only:
{{"slides": [{{"n": 1, "say": "...", "role": "...", "playable": 3, "intrigue": 3, "fit": "...", "words": "...", \
"picture_size": "...", "problems": [], "fix": "..."}}, ...], "deck": {{"score": 6, "lacks": "...", "too_much": "...", \
"note": "..."}}}}"""


def look(tag: str, setup_id: str, judge: str, effort: str) -> dict:
    found = shared.setup(setup_id)
    deck = shared.load_deck(tag, setup_id)
    pictures = shared.slide_pictures(tag, setup_id)
    language = found.get("language", "en")
    content: list[dict] = [
        {
            "type": "text",
            "text": f"A talk on {found['typed']!r} ({language}), {len(pictures)} slides, "
            f"presented as {deck.get('persona', {}).get('label', 'a presenter') if deck.get('persona') else 'a presenter'}:",
        }
    ]
    for number, picture in enumerate(pictures, 1):
        content.append({"type": "text", "text": f"Slide {number}:"})
        content.append(shared.image_block(picture))
    content.append({"type": "text", "text": "Judge every slide, and the deck, in JSON as asked."})
    text = shared.ask(judge, SYSTEM, content, effort=effort)
    answer = shared.json_in(text)
    answer["judge"] = judge
    return answer


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--judge", default="claude-opus-5-5")
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--only", default="")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--again", action="store_true", help="judge talks that have a judgement already too")
    args = parser.parse_args()
    wanted = [name for name in args.only.split(",") if name] or shared.talks(args.tag)
    if not args.again:
        wanted = [name for name in wanted if not (shared.WORK / args.tag / f"{name}.look.json").exists()]

    def one(setup_id: str) -> None:
        try:
            answer = look(args.tag, setup_id, args.judge, args.effort)
        except Exception as error:  # (a judgement that fails is left out, and can be asked again)
            shared.log(setup_id, "failed:", repr(error)[:300])
            return
        path = shared.WORK / args.tag / f"{setup_id}.look.json"
        path.write_text(json.dumps(answer, indent=1, ensure_ascii=False), encoding="utf-8")
        shared.log(setup_id, "score", answer.get("deck", {}).get("score"), f"(${shared.SPENT['dollars']:.2f} so far)")

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(one, wanted))
    print(f"Judged {len(wanted)} talks of {args.tag}: about ${shared.SPENT['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
