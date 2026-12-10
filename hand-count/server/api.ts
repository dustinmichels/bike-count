// Counts API, mounted into the Vite dev server. Needs the Bun runtime (`bun --bun vite`) for bun:sqlite.
import { Database } from "bun:sqlite";
import { execFileSync } from "node:child_process";
import {
  createReadStream,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  statSync,
  writeFileSync,
} from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { basename, resolve } from "node:path";
import { pipeline } from "node:stream";
import type { Plugin } from "vite";

export const CLASSES = ["cyclist", "pedestrian", "car", "motorcycle", "bus"] as const;

export function countsApi(repoRoot: string): Plugin {
  mkdirSync(resolve(repoRoot, "data"), { recursive: true });
  const db = new Database(resolve(repoRoot, "data/hand_counts.sqlite"), { create: true });
  db.run("PRAGMA journal_mode = WAL");
  db.run(`CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    file TEXT NOT NULL,
    cls TEXT NOT NULL,
    t REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
  )`);
  db.run(`CREATE TABLE IF NOT EXISTS clips (
    file TEXT PRIMARY KEY,
    done INTEGER NOT NULL DEFAULT 0
  )`);
  // Which count line an event belongs to (gate name); NULL for counts made before lines existed.
  if (!db.query("SELECT 1 FROM pragma_table_info('events') WHERE name = 'gate'").get())
    db.run("ALTER TABLE events ADD COLUMN gate TEXT");
  // Trucks are counted as cars (one "Car/Truck" class).
  db.run("UPDATE events SET cls = 'car' WHERE cls = 'truck'");

  // Re-read every request so re-running make_samples.sh needs no restart.
  const manifest = () =>
    readFileSync(resolve(repoRoot, "vid_samples/manifest.csv"), "utf8")
      .trim()
      .split("\n")
      .slice(1)
      .map((line) => {
        const [split, file, source, start_s] = line.split(",");
        return { split, file, source, start_s: Number(start_s) };
      });

  // Count lines ("gates") are drawn once per source video in data/gates/<name>.json and shared by its clips.
  const gatePath = (source: string) =>
    resolve(repoRoot, "data/gates", basename(source, ".mp4") + ".json");
  const readGates = (source: string) =>
    existsSync(gatePath(source)) ? JSON.parse(readFileSync(gatePath(source), "utf8")) : null;
  // Same naming as the app: unnamed lines are "Line N". Events and done marks store this name.
  const lineNames = (source: string): string[] =>
    readGates(source)?.gates.map((g: { name: string }, i: number) => g.name || `Line ${i + 1}`) ??
    [];

  // Clips with count lines are done line by line; clips without lines use clips.done.
  if (!db.query("SELECT 1 FROM sqlite_master WHERE name = 'lines_done'").get()) {
    db.run(`CREATE TABLE lines_done (
      file TEXT NOT NULL,
      gate TEXT NOT NULL,
      PRIMARY KEY (file, gate)
    )`);
    // Clips marked done before per-line marks existed: every line was counted.
    const insert = db.query("INSERT INTO lines_done (file, gate) VALUES (?, ?)");
    for (const { file } of db
      .query<{ file: string }, []>("SELECT file FROM clips WHERE done = 1")
      .all()) {
      const clip = manifest().find((c) => c.file === file);
      for (const gate of clip ? lineNames(clip.source) : []) insert.run(file, gate);
    }
  }

  const sources = () =>
    readdirSync(resolve(repoRoot, "video"), { recursive: true, encoding: "utf8" })
      .filter((f) => f.endsWith(".mp4"))
      .sort()
      .map((f) => "video/" + f);

  const probed = new Map<string, { width: number; height: number; duration: number }>();
  function probe(source: string) {
    if (!probed.has(source)) {
      const out = JSON.parse(
        execFileSync(
          "ffprobe",
          [
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-of",
            "json",
            "-show_entries",
            "stream=width,height:format=duration",
            resolve(repoRoot, source),
          ],
          { encoding: "utf8" },
        ),
      );
      const { width, height } = out.streams[0];
      probed.set(source, { width, height, duration: Number(out.format.duration) });
    }
    return probed.get(source)!;
  }

  type Gate = { name: string; line: [number, number][]; ends?: unknown };
  const isPoint = (p: unknown) =>
    Array.isArray(p) && p.length === 2 && p.every((v) => Number.isFinite(v));
  const isGate = (g: unknown): g is Gate =>
    !!g &&
    typeof g === "object" &&
    "name" in g &&
    typeof g.name === "string" &&
    "line" in g &&
    Array.isArray(g.line) &&
    g.line.length === 2 &&
    g.line.every(isPoint);
  // Compass points of a line's two ends, e.g. ["W", "E"]; each end is opposite the other.
  const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  const isEnds = (e: unknown) =>
    Array.isArray(e) &&
    e.length === 2 &&
    COMPASS.includes(e[0]) &&
    (COMPASS.indexOf(e[0]) + 4) % 8 === COMPASS.indexOf(e[1]);
  const isPlace = (p: unknown) =>
    !!p &&
    typeof p === "object" &&
    "lat" in p &&
    "lon" in p &&
    typeof p.lat === "number" &&
    typeof p.lon === "number" &&
    Math.abs(p.lat) <= 90 &&
    Math.abs(p.lon) <= 180;

  const json = (res: ServerResponse, data: unknown, status = 200) => {
    res.statusCode = status;
    res.setHeader("Content-Type", "application/json");
    res.end(JSON.stringify(data));
  };

  const readBody = async (req: IncomingMessage) => {
    let s = "";
    for await (const chunk of req) s += chunk;
    return JSON.parse(s);
  };

  const isClip = (file: unknown) => manifest().some((c) => c.file === file);

  async function handle(req: IncomingMessage, res: ServerResponse) {
    const url = new URL(req.url ?? "/", "http://x");

    if (req.method === "GET" && url.pathname === "/clips") {
      const counts = db
        .query<{ file: string; cls: string; n: number }, []>(
          "SELECT file, cls, COUNT(*) AS n FROM events GROUP BY file, cls",
        )
        .all();
      const done = new Set(
        db
          .query<{ file: string }, []>("SELECT file FROM clips WHERE done = 1")
          .all()
          .map((r) => r.file),
      );
      const linesDone = db
        .query<{ file: string; gate: string }, []>("SELECT file, gate FROM lines_done")
        .all();
      return json(
        res,
        manifest().map((c) => {
          const names = lineNames(c.source);
          const mine = linesDone.filter((r) => r.file === c.file).map((r) => r.gate);
          return {
            ...c,
            url: "/" + c.file.replace(/^vid_samples\//, ""),
            linesDone: mine,
            done: names.length ? names.every((n) => mine.includes(n)) : done.has(c.file),
            counts: Object.fromEntries(
              CLASSES.map((cls) => [
                cls,
                counts.find((r) => r.file === c.file && r.cls === cls)?.n ?? 0,
              ]),
            ),
            gates: readGates(c.source),
          };
        }),
      );
    }

    if (req.method === "GET" && url.pathname === "/events") {
      return json(
        res,
        db
          .query("SELECT id, cls, t, gate FROM events WHERE file = ? ORDER BY t, id")
          .all(url.searchParams.get("file") ?? ""),
      );
    }

    if (req.method === "POST" && url.pathname === "/events") {
      const { file, cls, t, gate } = await readBody(req);
      if (
        !isClip(file) ||
        !CLASSES.includes(cls) ||
        !Number.isFinite(t) ||
        !(gate === null || typeof gate === "string")
      )
        return json(res, { error: "bad event" }, 400);
      return json(
        res,
        db
          .query(
            "INSERT INTO events (file, cls, t, gate) VALUES (?, ?, ?, ?) RETURNING id, cls, t, gate",
          )
          .get(file, cls, t, gate),
      );
    }

    const one = url.pathname.match(/^\/events\/(\d+)$/);
    if (req.method === "PATCH" && one) {
      const { t } = await readBody(req);
      if (!Number.isFinite(t) || t < 0) return json(res, { error: "bad time" }, 400);
      const row = db
        .query("UPDATE events SET t = ? WHERE id = ? RETURNING id, cls, t, gate")
        .get(t, Number(one[1]));
      return row ? json(res, row) : json(res, { error: "not found" }, 404);
    }

    if (req.method === "DELETE" && one) {
      db.run("DELETE FROM events WHERE id = ?", [Number(one[1])]);
      return json(res, { ok: true });
    }

    if (req.method === "PUT" && url.pathname === "/clips") {
      const { file, done } = await readBody(req);
      if (!isClip(file) || typeof done !== "boolean") return json(res, { error: "bad clip" }, 400);
      db.run(
        "INSERT INTO clips (file, done) VALUES (?, ?) ON CONFLICT (file) DO UPDATE SET done = excluded.done",
        [file, done ? 1 : 0],
      );
      return json(res, { ok: true });
    }

    if (req.method === "PUT" && url.pathname === "/lines") {
      const { file, gate, done } = await readBody(req);
      const clip = manifest().find((c) => c.file === file);
      if (!clip || !lineNames(clip.source).includes(gate) || typeof done !== "boolean")
        return json(res, { error: "bad line" }, 400);
      if (done) db.run("INSERT OR IGNORE INTO lines_done (file, gate) VALUES (?, ?)", [file, gate]);
      else db.run("DELETE FROM lines_done WHERE file = ? AND gate = ?", [file, gate]);
      return json(res, { ok: true });
    }

    if (req.method === "GET" && url.pathname === "/sources") {
      return json(
        res,
        sources().map((source) => ({
          source,
          name: basename(source, ".mp4"),
          ...probe(source),
          gates: readGates(source)?.gates ?? [],
          place: readGates(source)?.place ?? null,
        })),
      );
    }

    // One still frame of a source video (cached), to draw gates on. Also works for the HEVC source.
    if (req.method === "GET" && url.pathname === "/frame") {
      const source = url.searchParams.get("source") ?? "";
      const t = Number(url.searchParams.get("t"));
      if (!sources().includes(source) || !Number.isInteger(t) || t < 0)
        return json(res, { error: "bad frame" }, 400);
      const out = resolve(repoRoot, "cache/frames", `${basename(source, ".mp4")}_${t}.jpg`);
      if (!existsSync(out)) {
        mkdirSync(resolve(repoRoot, "cache/frames"), { recursive: true });
        execFileSync("ffmpeg", [
          "-nostdin",
          "-v",
          "error",
          "-y",
          "-ss",
          String(t),
          "-i",
          resolve(repoRoot, source),
          "-frames:v",
          "1",
          "-q:v",
          "3",
          out,
        ]);
      }
      res.setHeader("Content-Type", "image/jpeg");
      return res.end(readFileSync(out));
    }

    // A whole source video for the gate editor, with range requests so the browser can seek a multi-GB file.
    if (req.method === "GET" && url.pathname === "/video") {
      const source = url.searchParams.get("source") ?? "";
      if (!sources().includes(source)) return json(res, { error: "bad source" }, 400);
      const path = resolve(repoRoot, source);
      const size = statSync(path).size;
      res.setHeader("Content-Type", "video/mp4");
      res.setHeader("Accept-Ranges", "bytes");
      const m = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range ?? "");
      let start = 0;
      let end = size - 1;
      if (m) {
        // "a-b", "a-", or suffix "-n" (last n bytes)
        start = m[1] ? Number(m[1]) : size - Number(m[2]);
        if (m[1] && m[2]) end = Math.min(Number(m[2]), size - 1);
        if (!(m[1] || m[2]) || start < 0 || start > end) {
          res.statusCode = 416;
          res.setHeader("Content-Range", `bytes */${size}`);
          return void res.end();
        }
        res.statusCode = 206;
        res.setHeader("Content-Range", `bytes ${start}-${end}/${size}`);
      }
      res.setHeader("Content-Length", end - start + 1);
      // pipeline closes the file if the browser drops the request mid-stream (it does on every seek).
      return void pipeline(createReadStream(path, { start, end }), res, () => {});
    }

    // Also stores each line's compass ends and the map location (from the place page); a save that
    // omits the location keeps the one already on file.
    if (req.method === "PUT" && url.pathname === "/gates") {
      const { source, gates, place } = await readBody(req);
      if (
        !sources().includes(source) ||
        !Array.isArray(gates) ||
        !gates.every(isGate) ||
        !(place === undefined || place === null || isPlace(place))
      )
        return json(res, { error: "bad gates" }, 400);
      const { width, height } = probe(source);
      mkdirSync(resolve(repoRoot, "data/gates"), { recursive: true });
      const data = {
        source,
        size: [width, height],
        place: place === undefined ? (readGates(source)?.place ?? null) : place,
        gates: gates.map((g) => ({
          name: g.name.trim(),
          line: g.line.map((p) => p.map(Math.round)),
          ...(isEnds(g.ends) && { ends: g.ends }),
        })),
      };
      writeFileSync(gatePath(source), JSON.stringify(data, null, 2) + "\n");
      return json(res, data);
    }

    json(res, { error: "not found" }, 404);
  }

  return {
    name: "counts-api",
    configureServer(server) {
      server.middlewares.use("/api", (req, res) => {
        handle(req, res).catch((e) => json(res, { error: String(e) }, 500));
      });
    },
  };
}
