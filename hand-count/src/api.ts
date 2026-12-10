export const CLASSES = ["cyclist", "pedestrian", "car", "motorcycle", "bus"] as const;
export type Cls = (typeof CLASSES)[number];

export interface Clip {
  split: string;
  file: string;
  url: string;
  start_s: number;
  done: boolean; // every count line done (or, with no lines, the whole clip)
  linesDone: string[];
  counts: Record<Cls, number>;
  gates: GateFile | null;
}

export type Point = [number, number];
export const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"] as const;
export type Compass = (typeof COMPASS)[number];
export interface Gate {
  name: string;
  line: [Point, Point];
  ends?: [Compass, Compass]; // compass point of each end, opposite each other
}
export interface Place {
  lat: number;
  lon: number;
}

// data/gates/<source name>.json: count lines in source-video pixels, shared by all of its clips.
export interface GateFile {
  source: string;
  size: Point;
  place: Place | null;
  gates: Gate[];
}

export interface Source {
  source: string;
  name: string;
  width: number;
  height: number;
  duration: number;
  gates: Gate[];
  place: Place | null;
}

export interface CountEvent {
  id: number;
  cls: Cls;
  t: number;
  gate: string | null;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch("/api" + path, {
    ...init,
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error(`${init?.method ?? "GET"} ${path}: ${res.status}`);
  return res.json();
}

export const fetchClips = () => call<Clip[]>("/clips");

export const fetchEvents = (file: string) =>
  call<CountEvent[]>(`/events?${new URLSearchParams({ file })}`);

export const addEvent = (file: string, cls: Cls, t: number, gate: string | null) =>
  call<CountEvent>("/events", { method: "POST", body: JSON.stringify({ file, cls, t, gate }) });

export const deleteEvent = (id: number) => call(`/events/${id}`, { method: "DELETE" });

export const updateEvent = (id: number, t: number) =>
  call<CountEvent>(`/events/${id}`, { method: "PATCH", body: JSON.stringify({ t }) });

export const setDone = (file: string, done: boolean) =>
  call("/clips", { method: "PUT", body: JSON.stringify({ file, done }) });

export const setLineDone = (file: string, gate: string, done: boolean) =>
  call("/lines", { method: "PUT", body: JSON.stringify({ file, gate, done }) });

// Bright enough to read over asphalt and foliage; cycles after 7 lines.
const GATE_COLORS = ["#f2c11b", "#22d3ee", "#f472b6", "#a3e635", "#fb923c", "#a78bfa", "#f87171"];
export const gateColor = (i: number) => GATE_COLORS[i % GATE_COLORS.length];

export const fmtTime = (s: number) =>
  `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// "vid_samples/train/after_glen-broadway_0073s.mp4" -> { place: "Glen / Broadway", detail: "After, from 1:13" }
export function describe(clip: Clip) {
  const [phase, place] = clip.file.split("/").pop()!.split("_");
  const cap = (w: string) => w[0].toUpperCase() + w.slice(1);
  return {
    place: place.split("-").map(cap).join(" / "),
    detail: `${cap(phase)}, from ${fmtTime(clip.start_s)}`,
  };
}

export const fetchSources = () => call<Source[]>("/sources");

// "after_glen-broadway" -> "After, Glen / Broadway"
export function sourceLabel(s: Source) {
  const cap = (w: string) => w[0].toUpperCase() + w.slice(1);
  const [phase, place] = s.name.split("_");
  return `${cap(phase)}, ${place.split("-").map(cap).join(" / ")}`;
}

// Leave `place` out to keep the saved location.
export const saveGates = (source: string, gates: Gate[], place?: Place | null) =>
  call<GateFile>("/gates", { method: "PUT", body: JSON.stringify({ source, gates, place }) });
