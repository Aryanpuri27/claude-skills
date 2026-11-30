# Claude skills for making films in code

Three [Claude Code skills](https://docs.anthropic.com/en/docs/claude-code/skills) from the pipeline behind
[Ducat](https://www.youtube.com/@DucatHistory), a history channel where every film is built from a script
with one command. They work together, or on their own.

| Skill | What it does |
|---|---|
| [`documentary-director`](skills/documentary-director/SKILL.md) | Research with sources, a treatment, a script built for retention, a style test, then a one-command build: shared multi-language timeline, a Remotion shot plan with cues tied to spoken words, sound and masters. |
| [`narrator`](skills/narrator/SKILL.md) | Narration on Apple Silicon with Qwen3-TTS (MLX). Design a narrator from one sentence, clone it across a whole script in several languages, keep only takes that pass a quality gate on speaking rate and dead air, and get per-sentence timings. |
| [`film-master`](skills/film-master/SKILL.md) | Mix and master per language: narration on top, music and ambience ducked automatically, sound effects from timed cues, two-pass loudness to -14 LUFS, tagged MP4s and audio tracks, subtitles from sentence timings. |

## Install

```bash
npx skills add Aryanpuri27/claude-skills
```

or by hand:

```bash
git clone https://github.com/Aryanpuri27/claude-skills
cp -r claude-skills/skills/* ~/.claude/skills/
```

Then ask Claude Code for what you want, for example *"make a 10-minute documentary about the Darien
scheme"*, *"narrate script/segments_en.json in English and German"* or *"master this film for YouTube in
three languages"*.

## Requirements

- **narrator**: Apple Silicon Mac, `pip install mlx-audio numpy soundfile`, and the Qwen3-TTS 1.7B
  VoiceDesign and Base models as mlx-audio builds. Every script has a `--dry-run` mode that runs the whole
  flow with a synthetic voice, so you can try the pipeline before downloading anything.
- **film-master**: `pip install numpy scipy soundfile`, ffmpeg.
- **documentary-director**: the two above, plus Node and a [Remotion](https://www.remotion.dev/) project
  for the picture.

## How the pieces fit

```
script/segments_<lang>.json
        │  narrator: design once per language, then lines
        ▼
voice/<lang>/<id>.wav + <id>.json (sentence timings)
        │  timeline.py: one slot per line, as long as its longest language
        ▼
video/src/timeline.json ──► Remotion shot plan (plan.ts) ──► picture.mp4 (muted)
        │                         │ sound cues per shot
        ▼                         ▼
film-master: mix.py (ducking, per language) ─► master.sh (-14 LUFS, tagged files) + srt.py (subtitles)
```

## License

MIT
