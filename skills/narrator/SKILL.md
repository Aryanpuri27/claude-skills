---
name: narrator
description: Generate documentary or explainer narration locally on Apple Silicon with Qwen3-TTS (MLX) - design a narrator from a one-sentence description, clone it across a whole script in one or more languages, and keep only takes that pass a quality gate (speaking rate and dead air), with per-sentence timings for subtitles. Use when the user wants a voiceover, narration, a narrator voice, TTS for a script or video, multi-language dubbing, or voice cloning for a film, on a Mac, without a cloud TTS service.
---

# Narrator

Narration that sounds like one person from the first line to the last, generated on the laptop.
`scripts/narrate.py` does the work in two passes and checks every take before keeping it.

## Requirements

- Apple Silicon Mac, Python 3.11+, `pip install mlx-audio numpy soundfile`.
- The two Qwen3-TTS 1.7B models as mlx-audio builds: **VoiceDesign** (makes a voice from a description)
  and **Base** (clones it). Point to them with `--design-model` / `--base-model` or
  `QWEN_TTS_DESIGN` / `QWEN_TTS_BASE`.
- About 6 GB of free memory. On a 24 GB machine run one large model at a time: stop image or video
  generation first, or both jobs slow down from swapping.

## Script format

One JSON file per language, a list of lines in reading order:

```json
[{"id": "c1_01", "text": "In 1696, in Edinburgh, a book lay open on a table."}]
```

Keep ids stable across languages and edits: every later step (timeline, mix, subtitles) keys on them.

## Pass 1: design the voice

```bash
python scripts/narrate.py design --lang en --out voice \
  --voice "A deep, warm, middle-aged documentary narrator, a native {name} speaker. Calm, measured pace, natural pauses."
```

Writes `voice/en/_ref.wav`. **Listen to it before going on.** If it is wrong, change the description
(age, warmth, pace, accent, recording quality) and run again with `--force`. Reference paragraphs exist
for en, de, es, pt, fr and ja; for other languages pass `--ref-text` with three calm sentences.

## Pass 2: read the script

```bash
python scripts/narrate.py lines --lang en --out voice --script script/segments_en.json
```

For every sentence, up to four seeds are tried. Each take is scored on:

- **speaking rate** against the language's normal narration speed (15 characters a second for English,
  7.2 for Japanese), and
- **dead air**, the longest silence inside the sentence.

The first take inside the limits is kept; otherwise the best-scoring one. Very short sentences are
folded into a neighbour first, since the model reads "Malaria." far better inside a longer line.

Output per line: `voice/<lang>/<id>.wav` and `<id>.json` with each sentence's start and end inside the
line. Those timings drive the subtitles (film-master skill) with no speech recognition needed.

## Fixing lines

- Re-do specific lines: `--only c3_04,c3_05 --force`.
- A line that keeps sounding off: `--seed-offset 7` re-rolls every take for it.
- A mispronounced name: respell it phonetically in that language's script only.
- Check a run without a GPU or models: add `--dry-run` (synthetic voice, same files and timings).

## Several languages

Run `design` once per language (each gets its own native narrator from the same description), then
`lines` per language. Translations must keep the same ids. Speaking rates differ by language, so lines
end at different times; the documentary-director skill's `timeline.py` gives every line a slot as long as
its longest language so one picture fits every dub.

## Report back

Minutes of audio generated, wall time, how many retakes, and any line whose best take still failed the
gate (name the id and the reason: too fast, too slow, or a gap) so it can be re-rolled or rewritten.
