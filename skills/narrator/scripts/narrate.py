"""Documentary narration on Apple Silicon with Qwen3-TTS (MLX), with a quality gate on every take.

Two passes:
  design : describe the narrator in words; the VoiceDesign model reads a reference paragraph in that
           voice -> <out>/<lang>/_ref.wav + _ref.txt. Tries a few seeds, keeps the first clean one.
  lines  : the Base model clones that reference and reads every line of the script, sentence by
           sentence. Each sentence is scored (speaking rate vs. the language's normal rate, plus the
           longest silence inside it) and re-generated with a new seed until it passes (max 4 takes).
           -> <out>/<lang>/<id>.wav and <id>.json (sentence start/end inside the line, for subtitles)

Script format (JSON): [{"id": "c1_01", "text": "..."}, ...]   one file per language.

Usage:
  python narrate.py design --lang en --out voice --voice "A deep, warm, middle-aged documentary narrator..."
  python narrate.py lines  --lang en --out voice --script script/segments_en.json [--only c1_01,c1_02] [--force]
  add --dry-run to exercise the whole flow with a synthetic voice (no model download, no GPU).

Models: --design-model / --base-model paths, or env QWEN_TTS_DESIGN / QWEN_TTS_BASE
        (mlx-audio builds of Qwen3-TTS-12Hz-1.7B-VoiceDesign and -Base).
"""
import argparse, json, os, re, sys, time
from pathlib import Path

import numpy as np
import soundfile as sf

LANG = {"en": "english", "de": "german", "es": "spanish", "pt": "portuguese", "fr": "french",
        "ja": "japanese", "zh": "chinese", "ko": "korean", "it": "italian", "ru": "russian"}
NAME = {"en": "English", "de": "German", "es": "Spanish", "pt": "Brazilian Portuguese", "fr": "French",
        "ja": "Japanese", "zh": "Mandarin Chinese", "ko": "Korean", "it": "Italian", "ru": "Russian"}
# normal narration speed in characters per second, measured on documentary reads
RATE = {"en": 15.0, "de": 15.5, "es": 16.5, "pt": 16.0, "fr": 16.0, "it": 16.0, "ru": 14.5,
        "ja": 7.2, "zh": 5.5, "ko": 7.5}
REF_TEXT = {
    "en": "History rarely announces itself. It arrives quietly, in ledgers and letters, in decisions that seemed reasonable at the time. Only later do we see what they cost.",
    "de": "Geschichte kündigt sich selten an. Sie kommt leise, in Rechnungsbüchern und Briefen, in Entscheidungen, die damals vernünftig schienen. Erst später sehen wir, was sie gekostet haben.",
    "es": "La historia rara vez se anuncia. Llega en silencio, en libros de cuentas y en cartas, en decisiones que en su momento parecían razonables. Solo después vemos lo que costaron.",
    "pt": "A história raramente se anuncia. Ela chega em silêncio, em livros de contas e cartas, em decisões que pareciam razoáveis na época. Só depois vemos o quanto custaram.",
    "fr": "L'histoire s'annonce rarement. Elle arrive en silence, dans des registres et des lettres, dans des décisions qui semblaient raisonnables à l'époque. Ce n'est que plus tard que l'on voit ce qu'elles ont coûté.",
    "ja": "歴史は、めったに自らを告げない。それは静かに訪れる。帳簿や手紙の中に、その時は妥当に思えた決断の中に。その代償に気づくのは、いつも後になってからだ。",
}
DEFAULT_VOICE = ("A deep, warm, middle-aged documentary narrator, a native {name} speaker with a neutral accent. "
                 "Calm, measured pace, slightly grave, with natural pauses. Clear studio-quality recording, no background noise.")
PAUSE = 0.32       # silence between sentences inside a line
PEAK = 0.89        # normalise each line to this peak


# ------------------------------------------------------------------ audio checks
def trim(a, sr, thr_db=-45):
    """Cut leading/trailing silence (20 ms frames, keep a little air)."""
    fr = int(sr * 0.02); n = len(a) // fr
    if n == 0:
        return a
    rms = np.sqrt(np.mean(a[: n * fr].reshape(n, fr) ** 2, axis=1) + 1e-12)
    on = np.where(20 * np.log10(rms) > thr_db)[0]
    if not len(on):
        return a[:0]
    return a[max(0, on[0] - 2) * fr: min(n, on[-1] + 3) * fr]


def max_gap(a, sr, thr_db=-45):
    """Longest run of silence inside the take, in seconds."""
    fr = int(sr * 0.02); n = len(a) // fr
    if n == 0:
        return 9.0
    rms = 20 * np.log10(np.sqrt(np.mean(a[: n * fr].reshape(n, fr) ** 2, axis=1) + 1e-12))
    gap = best = 0
    for v in rms:
        gap = gap + 1 if v < thr_db else 0
        best = max(best, gap)
    return best * 0.02


def score_take(text, a, sr, lang):
    """Lower is better. 0 = exactly the expected speed and no dead air."""
    dur = len(a) / sr
    rate = len(text) / max(dur, 0.05)
    gap = max_gap(a, sr) if len(a) else 9.0
    score = abs(np.log(rate / RATE[lang])) + max(0, gap - 0.7) * 2
    ok = 0.6 * RATE[lang] < rate < 1.6 * RATE[lang] and gap < 0.8
    return score, ok, rate, gap


def sentences(text, lang):
    """Split a line into sentences; fold very short ones ("Malaria.") into a neighbour, which TTS reads better."""
    if lang in ("ja", "zh"):
        parts = re.findall(r"[^。！？]+[。！？」]*", text)
    else:
        parts = re.split(r'(?<=[.!?…])["”»“]?\s+(?=[A-ZÀ-ÖØ-Þ¿¡"“«])', text)
    parts = [p.strip() for p in parts if p.strip()]
    out = []
    for p in parts:
        if out and (len(p) < 18 or len(out[-1]) < 18) and len(out[-1]) + len(p) < 90:
            out[-1] = out[-1] + ("" if lang in ("ja", "zh") else " ") + p
        else:
            out.append(p)
    return out


# ------------------------------------------------------------------ models
class FakeModel:
    """Synthetic voice for --dry-run: a filtered tone shaped like speech, at the language's normal rate."""
    sample_rate = 24000

    def __init__(self, lang):
        self.lang = lang

    def say(self, text, seed):
        rng = np.random.default_rng(seed)
        dur = len(text) / (RATE[self.lang] * rng.uniform(0.85, 1.15))
        t = np.arange(int(dur * self.sample_rate)) / self.sample_rate
        syll = 0.5 + 0.5 * np.sin(2 * np.pi * 4.0 * t) ** 2
        return (0.3 * np.sin(2 * np.pi * 140 * t) * syll).astype(np.float32)


def load(kind, args):
    if args.dry_run:
        return FakeModel(args.lang)
    import mlx.core as mx  # noqa: F401  (imported here so --dry-run needs no MLX)
    from mlx_audio.tts.utils import load_model
    path = getattr(args, f"{kind}_model") or os.environ.get(f"QWEN_TTS_{kind.upper()}")
    if not path:
        sys.exit(f"set --{kind}-model or QWEN_TTS_{kind.upper()} to the Qwen3-TTS {kind} model")
    return load_model(str(path))


def generate(model, text, lang, seed, **kw):
    if isinstance(model, FakeModel):
        return model.say(text, seed)
    import mlx.core as mx
    mx.random.seed(seed)
    res = list(model.generate(text=text, lang_code=LANG[lang], **kw))
    return np.concatenate([np.array(r.audio, dtype=np.float32) for r in res])


# ------------------------------------------------------------------ passes
def design(args):
    d = Path(args.out) / args.lang
    d.mkdir(parents=True, exist_ok=True)
    if (d / "_ref.wav").exists() and not args.force:
        print(args.lang, "reference exists (use --force to redo)"); return
    ref_text = args.ref_text or REF_TEXT.get(args.lang)
    if not ref_text:
        sys.exit(f"no reference paragraph for '{args.lang}': pass --ref-text")
    voice = (args.voice or DEFAULT_VOICE).format(name=NAME.get(args.lang, args.lang))
    model = load("design", args)
    sr = model.sample_rate
    best = None
    for seed in (7, 11, 23, 42):
        a = trim(generate(model, ref_text, args.lang, seed, instruct=voice), sr)
        rate = len(ref_text) / max(len(a) / sr, 0.05)
        ok = 0.7 * RATE[args.lang] < rate < 1.35 * RATE[args.lang] and max_gap(a, sr) < 0.9
        print(f"{args.lang} reference seed {seed}: {len(a) / sr:.1f}s, {rate:.1f} chars/s, ok={ok}", flush=True)
        best = a if (ok or best is None) else best
        if ok:
            break
    sf.write(d / "_ref.wav", best, sr)
    (d / "_ref.txt").write_text(ref_text)
    (d / "_voice.txt").write_text(voice)


def lines(args):
    d = Path(args.out) / args.lang
    if not (d / "_ref.wav").exists():
        sys.exit(f"no reference voice in {d}: run the design pass first")
    script = json.load(open(args.script))
    if isinstance(script, dict):  # translation files: {"c1_01": "text", ...}
        script = [{"id": k, "text": v} for k, v in script.items()]
    only = set(args.only.split(",")) if args.only else None
    model = load("base", args)
    sr = model.sample_rate
    ref, ref_text = str(d / "_ref.wav"), (d / "_ref.txt").read_text()
    t0, audio_s, retries = time.time(), 0.0, 0
    for line in script:
        sid, text = line["id"], line["text"]
        if (only and sid not in only) or ((d / f"{sid}.wav").exists() and not args.force):
            continue
        chunks, timing, t = [], [], 0.0
        for k, sent in enumerate(sentences(text, args.lang)):
            best, best_score = None, 1e9
            for attempt in range(4):
                seed = 1000 + k * 17 + attempt * 101 + args.seed_offset
                a = trim(generate(model, sent, args.lang, seed, ref_audio=ref, ref_text=ref_text), sr)
                score, ok, rate, gap = score_take(sent, a, sr, args.lang)
                if score < best_score:
                    best, best_score = a, score
                if ok:
                    break
                retries += 1
                print(f"  retry {sid}#{k}: {rate:.1f} chars/s, longest gap {gap:.2f}s", flush=True)
            if k:
                chunks.append(np.zeros(int(sr * PAUSE), np.float32)); t += PAUSE
            timing.append(dict(text=sent, start=round(t, 3), end=round(t + len(best) / sr, 3)))
            chunks.append(best); t += len(best) / sr
        a = np.concatenate(chunks)
        a = a / max(1e-6, np.abs(a).max()) * PEAK
        sf.write(d / f"{sid}.wav", a, sr)
        json.dump(dict(id=sid, dur=round(len(a) / sr, 3), sentences=timing),
                  open(d / f"{sid}.json", "w"), ensure_ascii=False, indent=1)
        audio_s += len(a) / sr
        print(f"{args.lang} {sid}: {len(a) / sr:.1f}s", flush=True)
    el = time.time() - t0
    print(f"== {args.lang}: {audio_s / 60:.1f} min of audio in {el / 60:.1f} min, {retries} retakes", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["design", "lines"])
    ap.add_argument("--lang", required=True, choices=sorted(RATE))
    ap.add_argument("--out", default="voice")
    ap.add_argument("--script", help="lines: JSON list of {id, text}")
    ap.add_argument("--voice", help="design: one-sentence description of the narrator ({name} = language)")
    ap.add_argument("--ref-text", help="design: reference paragraph (defaults exist for en de es pt fr ja)")
    ap.add_argument("--only", help="lines: comma-separated ids to (re)generate")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--seed-offset", type=int, default=0, help="lines: re-roll every take")
    ap.add_argument("--design-model"); ap.add_argument("--base-model")
    ap.add_argument("--dry-run", action="store_true", help="synthetic voice, no model")
    a = ap.parse_args()
    if a.mode == "lines" and not a.script:
        ap.error("lines needs --script")
    (design if a.mode == "design" else lines)(a)
