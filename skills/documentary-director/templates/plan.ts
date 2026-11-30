/* Shot plan for a Remotion film. Every time comes from the shared timeline (timeline.py), so a
 * rewritten line moves every shot after it. Shots are contiguous; `enter` is how a shot arrives over
 * the previous one, always inside the medium. Each shot carries its own sound cues. */
import timeline from "./timeline.json";
import script from "../../script/segments_en.json";

export type Enter = "slide-l" | "slide-r" | "slide-u" | "drop" | "dive" | "cut";
export type Cue = { t: number; file: string; gain?: number; pan?: number };
export type Shot = { id: string; kind: string; start: number; end: number; enter: Enter; props?: object; sfx: Cue[] };

type Seg = { id: string; start: number; dur: number; voice: Record<string, number> };
const seg = Object.fromEntries((timeline.segments as Seg[]).map((s) => [s.id, s]));
const text = Object.fromEntries((script as { id: string; text: string }[]).map((s) => [s.id, s.text]));

/** start of a line */
export const S = (id: string) => seg[id].start;
/** end of a line's slot */
export const E = (id: string) => seg[id].start + seg[id].dur;
/** the moment `phrase` is spoken in line `id` (by its position in the English text) */
export const at = (id: string, phrase?: string) => {
  if (!phrase) return S(id);
  const i = text[id].indexOf(phrase);
  return S(id) + (i < 0 ? 0 : i / text[id].length) * seg[id].voice.en;
};

/** Build shots in order; each ends where the next begins. */
export const buildPlan = (): Shot[] => {
  const shots: Omit<Shot, "end">[] = [
    {
      id: "open", kind: "ledger", start: 0, enter: "cut",
      sfx: [{ t: 0.4, file: "wax_crack.wav", gain: 0.9 }],
    },
    {
      id: "names", kind: "ledger-fill", start: at("c0_02", "promised"), enter: "cut",
      sfx: [{ t: 0, file: "quill.wav", gain: 0.5 }, { t: 1.2, file: "coin.wav", gain: 1.6 }],
    },
    { id: "title", kind: "title", start: S("c0_03"), enter: "drop", sfx: [{ t: 0, file: "boom.wav" }] },
    { id: "coast", kind: "map", start: S("c1_01"), enter: "dive", sfx: [{ t: 0, file: "paper_slide.wav", pan: -0.3 }] },
  ];
  return shots.map((s, i) => ({ ...s, end: i + 1 < shots.length ? shots[i + 1].start : timeline.total }));
};

/** Flatten every shot's cues into absolute times for film-master's mix.py --events. */
export const events = () =>
  buildPlan().flatMap((s) => s.sfx.map((c) => ({ ...c, t: +(s.start + c.t).toFixed(3), shot: s.id })));
