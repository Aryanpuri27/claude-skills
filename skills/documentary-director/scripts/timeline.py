"""Master timeline shared by the picture, every narrated language, the sound design and the subtitles.

Every narrated line gets one slot. The slot lasts as long as the LONGEST language's recording of that
line, plus a breath, so a single picture stays in sync with every dub: each language starts its line at
the slot start, and shorter languages simply breathe longer.

Real WAV durations are used where they exist (voice/<lang>/<id>.wav); otherwise durations are estimated
from characters per second, so the edit can be blocked out before any audio exists.

Script format (script/segments_en.json):
  [{"id": "c0_01", "chapter": 0, "chapter_title": "Cold open", "text": "..."}, ...]
Translations (script/segments_<lang>.json): {"c0_01": "...", ...}

Usage:
  python timeline.py --script script/segments_en.json --langs en de fr --voice voice --out video/src/timeline.json
         [--fps 30] [--preroll 3] [--chapter-card 3.6] [--gap 0.45] [--tail 8] [--hold c0_04=4.2 c3_01=1.0]
"""
import argparse, json, wave
from pathlib import Path

RATE = {"en": 15.0, "de": 15.5, "es": 16.5, "pt": 16.0, "fr": 16.0, "it": 16.0, "ru": 14.5,
        "ja": 7.2, "zh": 5.5, "ko": 7.5}


def real_dur(voice, lang, sid):
    p = voice / lang / f"{sid}.wav"
    if not p.exists():
        return None
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True)
    ap.add_argument("--langs", nargs="+", default=["en"])
    ap.add_argument("--voice", default="voice")
    ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--preroll", type=float, default=3.0, help="picture before the first word")
    ap.add_argument("--chapter-card", type=float, default=3.6, help="silent card before each chapter")
    ap.add_argument("--gap", type=float, default=0.45, help="breath after every line")
    ap.add_argument("--tail", type=float, default=8.0, help="end card")
    ap.add_argument("--hold", nargs="*", default=[], help="extra silence before a line: id=seconds")
    a = ap.parse_args()

    script_path = Path(a.script)
    segs = json.load(open(script_path))
    base_lang = a.langs[0]
    trans = {}
    for l in a.langs[1:]:
        p = script_path.with_name(script_path.name.replace(f"_{base_lang}", f"_{l}"))
        trans[l] = json.load(open(p))
    holds = {k: float(v) for k, v in (h.split("=") for h in a.hold)}
    voice = Path(a.voice)

    out, chapters, t, prev, estimated = [], [], a.preroll, None, 0
    for s in segs:
        sid, ch = s["id"], s.get("chapter", 0)
        if ch != prev:
            t += a.chapter_card
            chapters.append(dict(n=ch, title=s.get("chapter_title", ""), start=round(t - a.chapter_card, 3)))
            prev = ch
        t += holds.get(sid, 0)
        dur = {}
        for l in a.langs:
            text = s["text"] if l == base_lang else trans[l][sid]
            d = real_dur(voice, l, sid)
            if d is None:
                d = len(text) / RATE.get(l, 15.0); estimated += 1
            dur[l] = round(d, 3)
        slot = max(dur.values()) + a.gap
        out.append(dict(id=sid, chapter=ch, start=round(t, 3), dur=round(slot, 3), voice=dur))
        t += slot

    total = t + a.tail
    tl = dict(fps=a.fps, total=round(total, 3), frames=int(round(total * a.fps)), segments=out,
              chapters=chapters, chapterCard=a.chapter_card, holds=holds, estimated=estimated > 0)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(tl, open(a.out, "w"), indent=1)
    print(f"{len(out)} lines, {len(chapters)} chapters, {total / 60:.1f} min"
          + (f" ({estimated} durations estimated)" if estimated else ""))


if __name__ == "__main__":
    main()
