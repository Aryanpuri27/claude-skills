---
name: documentary-director
description: Direct and build a narrated documentary or video essay entirely in code - sourced research, a treatment, a script built for retention, a style test, then a one-command build from script to finished film (narration, shared multi-language timeline, Remotion shot plan with cues tied to spoken words, sound and masters). Use when the user wants to make a documentary, history video, explainer film or YouTube video essay with code or Remotion, plan or script one, or set up a repeatable film pipeline.
---

# Documentary director

A film as a build: the script is data, every stage reads what the stage before it wrote, and
`./build.sh` turns a script into finished files. Change a line the night before release and rebuild.

This skill directs. It uses two sibling skills for the heavy lifting:
**narrator** (voice) and **film-master** (mix, loudness, subtitles).

## The folder

```
film/
  research/research.md      facts, each with its source
  TREATMENT.md              logline, structure, look, signature move, sound
  script/segments_en.json   the narration, one entry per line (+ segments_<lang>.json)
  voice/<lang>/             narrator output
  video/                    Remotion project; src/timeline.json, src/plan.ts
  audio/                    score, ambience, sfx, events.json, out/
  subs/  out/
  build.sh                  from templates/build.sh
```

## 1. Research before writing

Write `research/research.md` first. Every fact the film will state gets a line with its source link.
Mark contested claims and say whose estimate a number is. Look for the detail that turns the story:
the twist, the person who profited, the number that sounds wrong but is true. Nothing goes in the
script without a line here.

## 2. Treatment

Copy `templates/TREATMENT.md` and fill it in. It decides, before any picture exists:

- **Logline**: the whole story in one sentence with its turn in it.
- **Structure**: write down two or three ways to tell it, pick one, say why.
- **Look**: one visual language that belongs to the story's own time and place (engravings for the
  1690s, folk painting for 17th-century Sweden, shadow theatre for an industrial disaster). Never reuse
  the previous film's look. Write one rule that holds it together, like "only the gold shines".
- **Signature move**: one image that returns at the open, the turn and the close (a ledger that
  fills, drains and closes).
- **Transitions inside the medium**: sheets slid onto the table, a dive into a map. No crossfades.
- **Sound**: ambience per place, foley for every visible action, a score palette from the setting.
- **Benchmarks**: name films whose grammar you are learning from. Take the grammar, never the look,
  music or shots.

## 3. Script for retention

`script/segments_en.json` (see `templates/segments_en.example.json`):

```json
{"id": "c0_01", "chapter": 0, "chapter_title": "Cold open",
 "visual": "black. A wax seal cracks. Slow push into a ledger.", "text": "In 1696, in Edinburgh..."}
```

Rules, all checkable:

- **Cold open**: one strange, true moment before the title. No greeting, no channel intro.
- **Hook question** within the first 30 seconds that the film promises to answer.
- **Title card** after the hook, with a beat of silence (`--hold c0_04=4.2` in the timeline).
- **Every chapter ends on a turn**: a reversal, a new question or a cost.
- **Open loop**: plant something early that only pays off near the end.
- **A new picture every 8 to 15 seconds.** Write the `visual` for each line with that in mind.
- **Budget**: narration runs at about 2.5 words a second. 10 minutes is about 1,400 words.
- **Dubbing**: if the film will have several audio tracks, keep on-screen text language-neutral
  (names, places, dates, numbers, quoted documents).

Read the script aloud once. Cut every sentence that explains what the picture already shows.

## 4. Style test before the film

Build the cold open fully, about 40 seconds with voice, picture, sound and grade, before anything else.
Show it to the user. A look is cheap to change here and expensive later.

## 5. Narration

Use the **narrator** skill: `design` once per language, then `lines`.

## 6. Timeline

```bash
python scripts/timeline.py --script script/segments_en.json --langs en de fr \
  --voice voice --out video/src/timeline.json --fps 30 --hold c0_04=4.2
```

Each line gets a slot as long as its longest language plus a breath, so one picture fits every dub.
Before any audio exists it estimates from characters per second, so the edit can be blocked out on
day one.

## 7. Shot plan and picture

In the Remotion project, build the shot list from `templates/plan.ts`:

- Shots read their times from `timeline.json`, never hard-coded seconds.
- `at(id, phrase)` cues a move or a sound to the moment a phrase is spoken.
- Each shot carries its own sound cues; `events()` flattens them into `audio/events.json` for the mix,
  so sound follows the edit.
- Every shot has a reason in the treatment. Keep the camera moving slowly; a still frame reads as a
  freeze.

Render muted: `npx remotion render <Comp> ../out/picture.mp4 --muted --codec h264 --crf 16`.
For long films render in chunks (`--frames=0-2999`, ...) and join them; a crash then costs one chunk.

## 8. Sound and masters

Use the **film-master** skill: `mix.py`, `srt.py`, `master.sh`.

## 9. One command

Copy `templates/build.sh` into the film folder and set its paths. It runs narration, timeline, events,
mix, subtitles, picture and masters in order, skipping narration lines that already exist.
`./build.sh --no-render` does everything except the picture.

## Before calling it done

- Watch the first 30 seconds as a stranger. Is there a reason to keep watching by second 15?
- Every claim in the script has a line in `research.md`.
- Subtitles match the voice at three random points in every language.
- Loudness is -14 LUFS on every audio track (master.sh prints the measured value).
