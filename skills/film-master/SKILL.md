---
name: film-master
description: Mix and master a narrated film for YouTube in one or more languages - place narration on a master timeline, duck music and ambience under the voice automatically, place sound effects from timed cues, normalise each language to -14 LUFS with two-pass loudness, build per-language MP4s and audio tracks, and write subtitles from sentence timings. Use when the user has narration and a picture (or a Remotion render) and wants a finished mix, ducking, loudness normalisation, multi-language audio tracks, dubbed versions, or SRT subtitles.
---

# Film master

From parts to files you can upload: one mix per language, loudness-matched masters, and subtitles.
Works with the narrator skill's output (`voice/<lang>/<id>.wav` + `<id>.json`) and a master timeline
(`timeline.json`, made by the documentary-director skill's `timeline.py`).

## Requirements

`pip install numpy scipy soundfile` and ffmpeg on the PATH.

## 1. Mix, per language

```bash
python scripts/mix.py --timeline video/src/timeline.json --voice voice --lang en de fr \
  --music audio/score.wav --amb audio/room.wav --events audio/events.json --sfx-dir audio/sfx \
  --out audio/out
```

- **Narration** is placed at each line's slot start, high-passed at 70 Hz, lightly compressed and
  levelled to about -20 dBFS RMS. It always sits on top.
- **Ducking** is automatic: a smoothed voice-activity envelope pulls music down 9 dB and ambience
  5 dB while the narrator speaks, and lets them back up in the pauses. Change with `--duck-music`,
  `--duck-amb`.
- **Sound effects** come from timed cues (`[{"t": 12.4, "file": "paper.wav", "gain": 0.8, "pan": -0.2}]`).
  Generate the cues from the shot plan rather than placing them by hand, so they move with the edit.
  Push the film's one or two story sounds (the coin, the cart) above the rest so they become its sound.
- Every language gets its own mix, because every narrator pauses in different places.

Music should sit low: start from music gain 0.9 with the default ducking and listen to the first two
minutes on laptop speakers and on headphones before mastering.

## 2. Subtitles

```bash
python scripts/srt.py --timeline video/src/timeline.json --voice voice --out subs --lang en de fr
python scripts/srt.py --timeline video/src/timeline.json --voice voice --out subs --lang hi \
  --translation script/subs_hi.json         # a subtitle-only language borrows the English timings
```

Cues come from the narrator's sentence timings, so they are exact without speech recognition. Long
sentences split at clause marks, every cue stays up at least 1.2 s, never overlaps the next, and wraps to
two balanced lines.

## 3. Master

```bash
bash scripts/master.sh --picture out/picture.mp4 --mixes audio/out --out out --name Film \
  --lang "en de fr" --grain 6
```

- Render the picture **muted**; sound is mixed here, not in the renderer.
- `--grain` adds film grain in ffmpeg after the render.
- Loudness is two-pass: the first pass measures each mix, the second applies the exact correction to
  -14 LUFS, true peak -1.5 dBTP, so every language plays equally loud.
- Output: `Film_<lang>.mp4` (tagged with its language) and `audio_<lang>.m4a`. For YouTube, upload the
  English MP4 and add the other `.m4a` files as extra audio tracks, plus the `.srt` files.

## Checks before upload

- Listen to the first 30 seconds and one loud scene in every language.
- `ffprobe out/Film_en.mp4` shows one video and one audio stream with the right language tag.
- Open each `.srt` in a player over the video at two random points; the text must match the voice.
