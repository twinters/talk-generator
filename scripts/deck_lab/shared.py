"""The deck lab's shared code: talks made as talkgenerator makes them, with real picture searches (unlike the prompt lab,
whose talks have stand-in pictures), drawn slide by slide with talkgenerator's previewer, so that a judge who can see
looks at the slides as a presenter does (look.py, versus.py), and what each slide is made of, to sum the judgements up by
kind of slide, layout, picture source and look (report.py).

A variant is the code as it is when its talks are made: make talks with a tag ("base"), change something, make them
again with another tag, and compare the two (versus.py). Outputs go to scripts/deck_lab/work/<tag>/, which git ignores;
the searches of every variant share a cache of their own (work/cache), so that two variants' slides of a setup find
the same pictures for the same searches.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

LAB = Path(__file__).resolve().parent
WORK = LAB / "work"
CACHE = WORK / "cache"

# The talks a variant is made of, one setup each: what's typed, a seed (which picks the talk's persona and theme, as on
# talkgenerator.com, and its slides), a format and the number of slides. Two variants' talks of a setup have the same
# persona, theme and (but for a change to the mix) the same kinds of slides in the same order.
_TOPICS = [
    "penguins",
    "coffee",
    "socks",
    "time travel",
    "houseplants",
    "procrastination",
    "the office printer",
    "sourdough bread",
    "volcanoes",
    "bureaucracy",
    "cats",
    "What your sandwich says about your love life",
    "How to stop a karaoke addiction",
    "pigeons",
    "dentists",
    "the moon",
    "lawn mowing",
    "jealousy",
    "spreadsheets",
    "ancient Rome",
    "parking lots",
    "breakfast cereal",
    "self-driving cars",
    "nostalgia",
]
SETUPS: list[dict[str, Any]] = [
    {"id": re.sub(r"[^a-z]+", "-", topic.lower()).strip("-")[:28], "typed": topic, "seed": 101 + number}
    for number, topic in enumerate(_TOPICS)
]
# Talks of every format, as a talk whose seed picks its format (most are TED-like all the same)
MIXED: list[dict[str, Any]] = [
    {"id": f"mixed-{name}", "typed": topic, "seed": 201 + number, "schema": "random"}
    for number, (name, topic) in enumerate(
        [
            ("umbrellas", "umbrellas"),
            ("garden-gnomes", "garden gnomes"),
            ("left-socks", "Where do all the left socks go?"),
            ("elevators", "elevators"),
            ("bees", "bees"),
            ("hats", "hats"),
            ("tax-returns", "tax returns"),
            ("snoring", "snoring"),
        ]
    )
]
# Talks in Dutch, which a free model writes as often as English ones on talkgenerator.com
DUTCH: list[dict[str, Any]] = [
    {"id": f"nl-{name}", "typed": topic, "seed": 301 + number, "language": "nl"}
    for number, (name, topic) in enumerate(
        [("fietsen", "fietsen"), ("kaas", "kaas"), ("regen", "regen"), ("vergaderen", "vergaderen")]
    )
]
SETS = {"main": SETUPS, "mixed": MIXED, "nl": DUTCH}
ALL_SETUPS = [*SETUPS, *MIXED, *DUTCH]
MODELS = {
    "opus": "anthropic:claude-opus-5-5",
    "sonnet": "anthropic:claude-sonnet-5-5",
    "haiku": "anthropic:claude-haiku-5-5",
    "free": "openrouter",  # (OpenRouter's free router: talkgenerator.com's Basic AI)
}


def setup(setup_id: str) -> dict[str, Any]:
    return next(found for found in ALL_SETUPS if found["id"] == setup_id)


# MAKING A TALK


def make_talk(
    setup: dict[str, Any],
    model: Any,
    level: str,
    folder: Path,
    images: str = "none",
    slides: int = 10,
    vision: str | None = None,
    budget: int | None = None,
) -> dict[str, Any]:
    """Make the setup's talk as talkgenerator makes it, with real picture searches; save its deck (JSON and .pptx), a
    picture of every slide, and what each slide is made of (see slide_facts); return what it cost. model is a model's
    spec or a provider (a cassette's, see make_twins); vision is a vision pick's model (see talkgenerator.images.vision),
    or None for none; budget is how many pictures it generates at most (None: talkgenerator's default)."""
    os.environ.setdefault("TALKGENERATOR_CACHE_DIR", str(CACHE))
    os.environ.setdefault("DISABLE_FACTS", "1")  # (real facts change with the day: a lab compares variants)
    from talkgenerator import generator
    from talkgenerator.images.generation import ImageBudget
    from talkgenerator.render import preview

    if images != "none":
        _record_generation(folder / f"{setup['id']}.prompts.jsonl")
    out = folder / "_out" / setup["id"]
    _, slide_deck, saved = generator._generate_presentation(
        schema=setup.get("schema", "default"),
        slides=setup.get("slides", slides),
        topic_or_title=setup["typed"],
        int_seed=setup["seed"],
        llm=model,
        llm_level=level,
        theme="random",
        language=setup.get("language", "en"),
        output_folder=str(out),
        save_ppt=True,
        open_ppt=False,
        parallel=4,
        image_generator=images,
        image_budget=ImageBudget(budget) if budget is not None else None,
        vision_pick=vision,
    )
    deck = slide_deck.to_deck(schema_name=setup.get("schema", "default"))
    deck_json = deck.to_json()
    (folder / f"{setup['id']}.deck.json").write_text(deck_json, encoding="utf-8")
    if saved:
        target = folder / f"{setup['id']}.pptx"
        target.unlink(missing_ok=True)
        Path(saved).replace(target)
    store = slide_deck.image_store()
    pictures = folder / setup["id"]
    pictures.mkdir(parents=True, exist_ok=True)
    if deck.style is not None:
        for number, slide in enumerate(deck.slides, 1):
            preview.slide_image(slide, slide.style or deck.style, store, 960).save(pictures / f"slide-{number:02}.png")
        preview.contact_sheet(deck, store, columns=4, width=400).save(folder / f"{setup['id']}.sheet.png")
    facts = slide_facts(json.loads(deck_json))
    (folder / f"{setup['id']}.slides.json").write_text(json.dumps(facts, indent=1, ensure_ascii=False), "utf-8")
    usage = deck.usage
    return {
        "id": setup["id"],
        "cost": getattr(usage, "cost_usd", None),
        "images": getattr(usage, "images", 0),
        "image_cost": getattr(usage, "image_cost_usd", 0.0),
        "failed_images": getattr(usage, "failed_images", 0),
        "level": deck.llm_level,
        "model": deck.language_model,
        "persona": deck.persona.name if deck.persona else None,
        "format": deck.schema_name,
        "theme": deck.theme,
        "title": deck.title,
    }


# What a twin's vision pick asks for (see make_twins), whatever talkgenerator.images.vision asks for now: with
# `pick="closest"`, the candidate that comes closest to what a picture is to show, as the vision pick asked before D118
CLOSEST_SYSTEM = (
    "You pick pictures for the slides of a funny talk. You're shown a contact sheet of candidate pictures, one row for "
    "each picture a slide needs, and you say which candidate of each row shows what that slide's picture is meant to "
    "show."
)
CLOSEST_INSTRUCTIONS = (
    "The contact sheet has one row for each picture below, one under another: on the left of each row, its number and "
    'what it asks for, and then its candidates, each labelled with the row\'s number and a letter (such as "3B").\n\n'
    "For each row, say in a few words what each of its candidates shows, and then pick the candidate that comes "
    "closest to what the row asks for: its subject first (the thing, animal, person or place), then the rest of it, "
    "and how well it goes with what the slide says. A candidate that shows the subject beats none, even without the "
    "rest; between two that come as close, pick the clearer picture, without large text, watermarks or collages. "
    'Answer "none" for a row only when none of its candidates shows its subject at all.\n\nThe rows:\n'
)
# ...and with `pick="intrigue"`, the one an improviser can do the most with, next to what the slide says, as it asked
# from D118
INTRIGUE_SYSTEM = (
    "You pick pictures for the slides of a funny talk, which an improviser presents without having seen the slides "
    "before, explaining each picture as if they had chosen it. You're shown a contact sheet of candidate pictures, one "
    "row for each picture a slide needs, and you say which candidate of each row gives the presenter the most to work "
    "with."
)
INTRIGUE_INSTRUCTIONS = (
    "The contact sheet has one row for each picture below, one under another: on the left of each row, its number and "
    'what it asks for, and then its candidates, each labelled with the row\'s number and a letter (such as "3B").\n\n'
    "For each row, say in a few words what each of its candidates shows, and then pick the one the presenter can do "
    "the most with, next to what the slide says: a picture that shows what the row asks for, or something the "
    "presenter can tie to it in a sentence, and that is odd, surprising or funny to look at, rather than a bland "
    "stock photo of the obvious. Between two that would do as well, pick the clearer picture, without large text, "
    'watermarks or collages. Answer "none" for a row only when none of its candidates can be tied to what it asks '
    "for.\n\nThe rows:\n"
)
# ...and with `pick="stage"`, that and nothing unfit for a stage, as it asks since D119
STAGE_LINE = (
    "Never pick a picture unfit for a stage, one that would make the room wince rather than laugh: injury, illness, "
    "death, nudity, politics or religion. "
)
STAGE_INSTRUCTIONS = INTRIGUE_INSTRUCTIONS.replace("watermarks or collages. ", "watermarks or collages. " + STAGE_LINE)


def make_twins(
    setup: dict[str, Any],
    model: str,
    level: str,
    folder: Path,
    twins: list[tuple[Path, str, str, int | None]],
    vision: str,
    images: str = "none",
    slides: int = 10,
    source: Path | None = None,
) -> dict[str, Any]:
    """Make the setup's talk, and its twins, in one process: the talk as make_talk does, recording its model's answers
    on a cassette (<id>.cassette.json), and then each twin into its own folder from those answers. A twin is (its
    folder, its pick, its image generator, how many pictures it generates at most). Its vision pick, by the model
    `vision` names, asks for what its pick says: "closest", the candidate closest to what the picture is to show
    (CLOSEST_INSTRUCTIONS), "intrigue" (INTRIGUE_INSTRUCTIONS) or "stage" (that, and nothing unfit for a stage:
    STAGE_INSTRUCTIONS); with "none" it has none. Its image generator is the talk's ("") or one of its own: after a
    talk made with `dry:<generator>`, which paints nothing, a twin with that generator paints what the talk granted
    (see _dry_painter), and with a budget of its own (None: talkgenerator's default), as many as it grants. The
    searches get the same answers every time (http_util.same_answers), so the decks differ only where a pick took a
    runner-up, or a painted picture a stock photo's place: a judge comparing two of them judges those alone. With
    source, the talk is made from the answers a round recorded there (source/<id>.cassette.json), asking no model, as
    replay_talk does, and so are the twins. Returns what each talk cost (a twin's counts its replayed answers as
    recorded, so its vision request costs the difference), the twins' in "twins"."""
    from talkgenerator.images import vision as vision_pick
    from talkgenerator.llm.providers import provider_from_spec
    from talkgenerator.llm.replay import ReplayProvider
    from talkgenerator.util import http_util

    asks: dict[str, tuple[str, str] | None] = {
        "closest": (CLOSEST_SYSTEM, CLOSEST_INSTRUCTIONS),
        "intrigue": (INTRIGUE_SYSTEM, INTRIGUE_INSTRUCTIONS),
        "stage": (INTRIGUE_SYSTEM, STAGE_INSTRUCTIONS),
        "none": None,
    }
    for _, pick, _, _ in twins:
        if pick not in asks:
            raise ValueError(f"A twin's pick is closest, intrigue, stage or none, not {pick!r}")
    if source is None:
        cassette = folder / f"{setup['id']}.cassette.json"
        cassette.unlink(missing_ok=True)
    else:
        cassette = source / f"{setup['id']}.cassette.json"
        if source.resolve() != folder.resolve():  # (so that this round can be replayed too)
            (folder / cassette.name).write_bytes(cassette.read_bytes())
    made = []
    with http_util.same_answers():
        answers = (
            ReplayProvider(cassette, record=provider_from_spec(model)) if source is None else ReplayProvider(cassette)
        )
        first = make_talk(setup, answers, level, folder, images, slides)
        if source is not None:
            first = {**first, "cost": 0.0, "answers_cost": first.get("cost"), "replayed": source.name}
        for twin_folder, pick, painter, budget in twins:
            twin_folder.mkdir(parents=True, exist_ok=True)
            ask = asks[pick]
            if ask is not None:
                vision_pick.SYSTEM, vision_pick._INSTRUCTIONS = ask  # type: ignore[misc]
            picker = vision if ask is not None else None
            twin_images = painter or images
            twin = make_talk(
                setup, ReplayProvider(cassette), level, twin_folder, twin_images, slides, vision=picker, budget=budget
            )
            made.append(
                {**twin, "model": model, "vision": picker, "pick": pick, "images_by": twin_images, "budget": budget}
            )
    return {**first, "model": model, "twins": made}


def replay_talk(
    setup: dict[str, Any], source: Path, level: str, folder: Path, images: str = "none", slides: int = 10
) -> dict[str, Any]:
    """Make the setup's talk again from the answers a round with twins recorded (source/<id>.cassette.json), asking no
    model, with talkgenerator as it is now: to see what a change does to the same talk (with images dry:<generator>,
    to which pictures it asks for and gets), for nothing. Its searches are made again, and Reddit's answers may have
    changed since; its cost is 0, and what the answers cost when they were recorded is answers_cost."""
    from talkgenerator.llm.replay import ReplayProvider
    from talkgenerator.util import http_util

    with http_util.same_answers():
        made = make_talk(setup, ReplayProvider(source / f"{setup['id']}.cassette.json"), level, folder, images, slides)
    return {**made, "cost": 0.0, "answers_cost": made.get("cost"), "replayed": source.name}


# GENERATED PICTURES, KEPT: a talk that generates pictures keeps every wish (slot, look, why, what it's of, its
# prompt) and every grant in work/<tag>/<id>.prompts.jsonl, for prompts.py to judge. A talk made with `--images dry`
# asks for generated pictures as a talk with an image generator does (its plan writes their prompts, its slots make
# their wishes, its budget grants some), but its generator paints nothing (each picture "fails", so its stock photo
# stays), for nothing. With `--images dry:<generator>` the dry generator stands in for that one, with its
# capabilities and prices, so that its talk draws the same dice and grants the same pictures as a talk with that
# generator: a twin made from its answers with that generator (make.py --twin-images) paints what it kept stock
# photos for, and the two differ only there

DRY = "dry"
_KEEPING: dict[str, Any] = {"record": None, "lock": None}


def _dry_painter(like: str) -> Any:
    """A generator that paints nothing, standing in for the one `like` names (its capabilities and prices), if any."""
    from talkgenerator.images.generators import providers
    from talkgenerator.images.generators.base import GenerationError, GeneratorCapabilities, ImageGenerator

    real = providers.generator_from_spec(like) if like else None

    class DryPainter(ImageGenerator):
        capabilities = real.capabilities if real is not None else GeneratorCapabilities(seed=True, instructions=True)
        terms = ("a lab's dry run", "")

        def __init__(self) -> None:
            self.id = "lab:dry"

        def generate(self, request):  # type: ignore[no-untyped-def]
            raise GenerationError("a dry run paints nothing")

        def estimate_cost(self, request):  # type: ignore[no-untyped-def]
            return real.estimate_cost(request) if real is not None else 0.0

    return DryPainter()


def _record_generation(record: Path) -> None:
    """Keep the wishes and grants of the talks made from now on in this process in record (and let `dry` be a
    generator)."""
    import threading

    from talkgenerator.images import generation
    from talkgenerator.images.generators import providers

    record.unlink(missing_ok=True)
    _KEEPING["record"] = record
    if _KEEPING["lock"] is not None:  # (kept already, for the talk before this one: its twin's)
        return
    _KEEPING["lock"] = threading.Lock()

    def keep(entry: dict[str, Any]) -> None:
        with _KEEPING["lock"], _KEEPING["record"].open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")

    wish, grant = generation.ImageGeneration.wish, generation.ImageGeneration._grant

    def wished(self, slot, name, reason, subject, rng, written=None, look=None):  # type: ignore[no-untyped-def]
        made = wish(self, slot, name, reason, subject, rng, written, look)
        # (the planned slide it's for: realize's, which asks for it)
        plan = sys._getframe(1).f_locals.get("plan")
        keep(
            {
                "event": "wish",
                "slide": {
                    "kind": getattr(plan, "kind", None),
                    "recipe": getattr(plan, "recipe", None),
                    "concept": getattr(plan, "concept", None),
                    "texts": dict(getattr(plan, "texts", {}) or {}),
                },
                "slot": name,
                "reason": reason,
                "subject": subject,
                "look": look or slot.aesthetic,
                "intent": slot.intent,
                "first": bool(getattr(slot, "generate_first", False)),
                "written": written,
                "prompt": made.request.prompt if made is not None else None,
                "style": made.request.style if made is not None else None,
            }
        )
        return made

    def granted(self, *wishes):  # type: ignore[no-untyped-def]
        allowed = grant(self, *wishes)
        for one in wishes:
            keep(
                {
                    "event": "grant",
                    "slot": one.slot,
                    "subject": one.subject,
                    "granted": allowed,
                    "prompt": one.request.prompt,
                }
            )
        return allowed

    generation.ImageGeneration.wish = wished  # type: ignore[method-assign]
    generation.ImageGeneration._grant = granted  # type: ignore[method-assign]
    if DRY not in providers.names():
        providers.register(DRY, _dry_painter)


# WHAT A SLIDE IS MADE OF

_SKIPPED_ROLES = {"decoration", "credits"}
CANVAS = 1920 * 1080


def _generator(notes: str) -> str:
    """The slide generator a slide's notes name (how it was made), else ''."""
    for pattern in (r"Generator: ([^\n]+)", r"Planned: ([^\n(]+)", r"Classic: ([^\n(]+)"):
        match = re.search(pattern, notes or "")
        if match:
            return match.group(1).strip()
    return ""


def _area(boxes: list[dict[str, float]]) -> float:
    """The share of the canvas that boxes cover (overlaps counted once, on a coarse grid)."""
    if not boxes:
        return 0.0
    step = 20
    covered = set()
    for box in boxes:
        x0, y0 = max(0, int(box["x"] // step)), max(0, int(box["y"] // step))
        x1, y1 = (
            min(1920 // step, int((box["x"] + box["w"]) // step)),
            min(1080 // step, int((box["y"] + box["h"]) // step)),
        )
        covered.update((x, y) for x in range(x0, x1) for y in range(y0, y1))
    return round(len(covered) * step * step / CANVAS, 3)


def slide_facts(deck: dict[str, Any]) -> list[dict[str, Any]]:
    """Every slide's kind, layout, generator, texts (words in all), pictures (source, look, query, licence class, and
    the share of the slide they cover), and whether it's the title slide or the closer."""
    facts = []
    for number, slide in enumerate(deck.get("slides", []), 1):
        texts = [
            element["text"]
            for element in slide.get("elements", [])
            if element.get("kind") == "text" and element.get("role") not in _SKIPPED_ROLES and element.get("text")
        ]
        images = []
        boxes = []
        for element in slide.get("elements", []):
            if element.get("kind") != "image":
                continue
            image = element.get("image", {})
            box = element.get("box")
            if box:
                boxes.append(box)
            images.append(
                {
                    "role": element.get("role"),
                    "source": image.get("source"),
                    "look": image.get("look"),
                    "query": image.get("query"),
                    "license_class": image.get("license_class"),
                    "share": _area([box]) if box else None,
                    "url": image.get("url"),
                }
            )
        facts.append(
            {
                "number": number,
                "type": slide.get("type"),
                "layout": slide.get("layout"),
                "generator": _generator(slide.get("notes", "")),
                "texts": texts,
                "words": sum(len(text.split()) for text in texts),
                "images": images,
                "picture_share": _area(boxes),
                "charts": sum(element.get("kind") == "chart" for element in slide.get("elements", [])),
                "diagrams": sum(element.get("kind") == "diagram" for element in slide.get("elements", [])),
                "closer": bool(slide.get("closer")),
                "notes": slide.get("notes", ""),
            }
        )
    return facts


# READING A VARIANT'S TALKS


def talks(tag: str) -> list[str]:
    """The setups a variant has talks of."""
    folder = WORK / tag
    return sorted(path.name[: -len(".slides.json")] for path in folder.glob("*.slides.json"))


def load_facts(tag: str, setup_id: str) -> list[dict[str, Any]]:
    return json.loads((WORK / tag / f"{setup_id}.slides.json").read_text(encoding="utf-8"))


def load_deck(tag: str, setup_id: str) -> dict[str, Any]:
    return json.loads((WORK / tag / f"{setup_id}.deck.json").read_text(encoding="utf-8"))


def slide_pictures(tag: str, setup_id: str, width: int = 800) -> list[str]:
    """The talk's slides as JPEGs (base64), width pixels wide, in order."""
    from PIL import Image

    found = []
    for path in sorted((WORK / tag / setup_id).glob("slide-*.png")):
        picture = Image.open(path).convert("RGB")
        if picture.width != width:
            picture = picture.resize((width, round(picture.height * width / picture.width)))
        buffer = io.BytesIO()
        picture.save(buffer, "JPEG", quality=85)
        found.append(base64.standard_b64encode(buffer.getvalue()).decode("ascii"))
    return found


# ASKING CLAUDE

PRICES = {  # (dollars per million tokens: in, out)
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
SPENT = {"dollars": 0.0}


def ask(
    model: str,
    system: str,
    content: list[dict[str, Any]],
    effort: str = "medium",
    max_tokens: int = 16000,
) -> str:
    """Claude's answer (its text) to a message of content blocks, counting what it cost in SPENT."""
    import anthropic

    from talkgenerator import settings

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key(), max_retries=4)
    with client.messages.stream(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": content}],
        output_config={"effort": effort},
    ) as stream:
        reply = stream.get_final_message()
    price_in, price_out = PRICES.get(model, (5.0, 25.0))
    SPENT["dollars"] += reply.usage.input_tokens * price_in / 1e6 + reply.usage.output_tokens * price_out / 1e6
    return "".join(block.text for block in reply.content if block.type == "text")


def image_block(data: str) -> dict[str, Any]:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}


def json_in(text: str) -> Any:
    """The (first) JSON object in a model's answer."""
    found, _ = json.JSONDecoder().raw_decode(text[text.index("{") :])
    return found


def log(*parts: Any) -> None:
    print(*parts, flush=True, file=sys.stderr)
