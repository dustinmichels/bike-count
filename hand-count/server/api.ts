// Counts API, mounted into the Vite dev server. Needs the Bun runtime (`bun --bun vite`) for bun:sqlite.
import { Database } from "bun:sqlite";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { basename, resolve } from "node:path";
import type { Plugin } from "vite";

export const CLASSES = ["cyclist", "pedestrian", "car"] as const;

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

  type Gate = { name: string; line: [number, number][] };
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
      return json(
        res,
        manifest().map((c) => ({
          ...c,
          url: "/" + c.file.replace(/^vid_samples\//, ""),
          done: done.has(c.file),
          counts: Object.fromEntries(
            CLASSES.map((cls) => [
              cls,
              counts.find((r) => r.file === c.file && r.cls === cls)?.n ?? 0,
            ]),
          ),
          gates: readGates(c.source),
        })),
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

    const del = url.pathname.match(/^\/events\/(\d+)$/);
    if (req.method === "DELETE" && del) {
      db.run("DELETE FROM events WHERE id = ?", [Number(del[1])]);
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

    if (req.method === "GET" && url.pathname === "/sources") {
      return json(
        res,
        sources().map((source) => ({
          source,
          name: basename(source, ".mp4"),
          ...probe(source),
          gates: readGates(source)?.gates ?? [],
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

    if (req.method === "PUT" && url.pathname === "/gates") {
      const { source, gates } = await readBody(req);
      if (!sources().includes(source) || !Array.isArray(gates) || !gates.every(isGate))
        return json(res, { error: "bad gates" }, 400);
      const { width, height } = probe(source);
      mkdirSync(resolve(repoRoot, "data/gates"), { recursive: true });
      const data = {
        source,
        size: [width, height],
        gates: gates.map((g) => ({
          name: g.name.trim(),
          line: g.line.map((p) => p.map(Math.round)),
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
