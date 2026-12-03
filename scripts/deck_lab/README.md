# Deck lab

See talks as an improviser meets them: made by talkgenerator itself, with real picture searches and themes, rendered
slide by slide with the previewer, and judged from those pictures by a vision model playing a seasoned PowerPoint
karaoke presenter. Where the prompt lab (`scripts/prompt_lab`) tunes a talk's words with stand-in pictures, the deck
lab tunes what a talk shows: which slides come up, their layouts, their pictures and their words, together.

A variant is the code as it is when its talks are made. Make talks with a tag, judge them, sum the judgements up, change
something, make and judge them again with another tag, and compare:

```bash
python scripts/deck_lab/make.py --tag base --model opus --jobs 5
python scripts/deck_lab/look.py --tag base
python scripts/deck_lab/report.py --tag base
python scripts/deck_lab/make.py --tag charts --model opus --jobs 5
python scripts/deck_lab/look.py --tag charts
python scripts/deck_lab/versus.py --a base --b charts
```

- `shared.py` has the setups: 24 English topics typed as a visitor of talkgenerator.com would (`--set main`), eight
  in any format (`--set mixed`) and four Dutch ones (`--set nl`), each with its own seed, so two variants' talks of a
  setup share their dice where the code doesn't change them. `--model` takes `opus`, `sonnet`, `haiku` or `free`
  (OpenRouter's free router, the site's Basic AI); `--images` an image generator for generated pictures (none by
  default, which costs nothing).
- `make.py` leaves, per talk, `work/<tag>/<id>.pptx`, its deck (`.deck.json`), a picture of every slide
  (`<id>/slide-NN.png`), a contact sheet (`.sheet.png`), the facts of its slides (`.slides.json`: kind, layout, slide
  generator, words, pictures and their sources, looks and share of the slide) and a log of its warnings.
- `look.py` shows a judge every slide of a talk, in order, and asks per slide for the line it would open with, whether
  it sets up or lands a punchline, how playable it is and how intriguing its pictures are (1 to 5), how its picture
  fits the talk, whether it has too many words or too small a picture, its problems (from a fixed list) and one fix;
  and for the deck, a score out of 10, what it lacks and what it has too much of.
- `report.py` sums a variant's judgements up by slide generator, kind of slide, layout, picture source (a subreddit,
  a stock site, a museum), look and share of the slide in pictures, lists the decks' notes and the fixes the judge
  asked for per slide generator: `work/<tag>/report.md`. `split.py` splits them by generator, kind and layout at once
  (a chart that came out as a real chart's picture, say).
- `versus.py` shows a judge a setup's two decks of two variants, blind (the order alternates), and asks which does
  better on five questions: intriguing pictures, playable, reads at a glance, funny, overall. `work/versus-<a>-<b>.md`
  has the score and every reason.
- `relayout.py` lays a made slide out again in a layout of your choice, with its real pictures, to see a new layout
  before making talks with it.
- `pictures.py` compares sets of subreddits on the queries a variant's talks searched odd pictures with: each set
  searches every query as a flavour pack does, picks as talkgenerator picks (the upvoted ones more often), and a judge
  scores the picks of a query side by side, blind, for intrigue and playability, and says which are unfit for a stage:
  `work/pictures-<name>.md` has the scores per set and per subreddit.
- `--images dry` makes talks that ask for generated pictures as a talk with an image generator does (the plan writes
  their prompts, the budget grants some), with a generator that paints nothing, so the stock photos stay, for nothing:
  `work/<tag>/<id>.prompts.jsonl` keeps every wish and grant. `prompts.py` has a judge read each talk's slides and the
  pictures it would generate, and score each prompt's picture, drawn well, for fit, playability and intrigue, and
  whether a found picture would do as well: `work/prompts-<tag>.md`.
- `--twin <tag>` makes every talk a second time, into `work/<tag>/`, from the first one's recorded answers (its
  `<id>.cassette.json`) and the same search answers, with a vision pick (`talkgenerator.images.vision`) by the model
  `--vision` names, the talks' own by default. The twins differ only in the pictures the pick changed, so
  `versus.py --a <first> --b <twin>` judges the pick alone, where two variants' talks differ in every word. Several
  tags, separated by commas, make a twin each, and `--pick` says what each twin's pick asks for: `closest`, the
  candidate closest to what the picture is to show, as talkgenerator asked before D118; `intrigue`, the one an
  improviser can do the most with, as it asked from D118; or `stage`, that and nothing unfit for a stage
  (`shared.STAGE_LINE`), as it asks since D119; or `none`, for no pick. `--twin-images` gives each twin an image
  generator of its own: after talks made with `--images dry:openai`, which ask for generated pictures as an OpenAI
  talk does (the same dice, the same grants) but paint none, twins with `--pick none --twin-images openai` paint what
  those talks kept stock photos for, so `versus.py` judges the painted pictures alone. `--twin-budget` gives each
  twin a budget of its own, how many pictures it generates at most (talkgenerator's 3 when it's left out): twins
  painting 3 and 5 differ only in the pictures past the third. A twin's talk is made in the same process as the
  first, as Reddit's answers aren't kept on disk.
- `--replay <tag>` makes the talks again from the answers that tag's talks recorded (a round made with `--twin` keeps
  them), asking no model, with talkgenerator as it is now. With `--images dry:<generator>` it shows, for nothing, what
  a change does to which pictures the same talks ask for and get: compare the two tags' `<id>.prompts.jsonl`. Its
  searches are made again, and Reddit's answers may have changed since, so its stock photos may differ. With
  `--twin`, the twins come from those answers too, in the same process as their talk, so they share its searches.

Outputs go to `scripts/deck_lab/work/`, which git ignores, with an HTTP cache of the lab's own. The keys come from the
repository's `.env` (`ANTHROPIC_API_KEY`, and the picture sources' keys). An Opus talk takes about two minutes and
$0.13, and an Opus judgement of it about $0.08.
