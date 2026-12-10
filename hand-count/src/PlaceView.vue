<script setup lang="ts">
import "maplibre-gl/dist/maplibre-gl.css";
import { Map, Marker, NavigationControl } from "maplibre-gl";
import { computed, onMounted, onUnmounted, ref, shallowRef, useTemplateRef } from "vue";
import GateLines from "./GateLines.vue";
import {
  COMPASS,
  fetchSources,
  fmtTime,
  gateColor,
  saveGates,
  sourceLabel,
  type Compass,
  type Gate,
  type Place,
  type Source,
} from "./api";

const sources = ref<Source[]>([]);
const currentId = shallowRef("");
const current = computed(() => sources.value.find((s) => s.source === currentId.value) ?? null);
const gates = ref<Gate[]>([]);
const place = shallowRef<Place | null>(null);
const t = shallowRef(60);
const playing = shallowRef(false);
const video = useTemplateRef("video");
const media = shallowRef({ src: "", poster: "" });
const error = shallowRef("");
const mapEl = useTemplateRef("mapEl");
let map: Map;
const marker = new Marker({ draggable: true, color: "#c2352b" });

// One map rotation orients every line: a line's direction on the ground = its direction on screen + bearing.
// Approximate: the camera is oblique. null until the user orients something.
const bearing = shallowRef<number | null>(null);
const norm = (deg: number) => Math.round(((((deg + 180) % 360) + 360) % 360) - 180);
// Direction from end 1 to end 2, degrees clockwise from straight up.
const onScreen = ({ line: [[x1, y1], [x2, y2]] }: Gate) => (Math.atan2(x2 - x1, y1 - y2) * 180) / Math.PI;

// Rotation from saved ends (circular mean over lines), for videos oriented earlier.
function bearingFromEnds(gs: Gate[]) {
  let x = 0;
  let y = 0;
  for (const g of gs) {
    if (!g.ends) continue;
    const a = ((COMPASS.indexOf(g.ends[1]) * 45 - onScreen(g)) * Math.PI) / 180;
    x += Math.cos(a);
    y += Math.sin(a);
  }
  return x || y ? norm((Math.atan2(y, x) * 180) / Math.PI) : null;
}

// Sets the rotation and snaps every line's ends to the nearest compass points. Callers save.
function setBearing(b: number | null, turnMap = true) {
  bearing.value = b === null ? null : norm(b);
  for (const g of gates.value) {
    if (b === null) {
      delete g.ends;
      continue;
    }
    const c = COMPASS[(((Math.round((onScreen(g) + b) / 45) % 8) + 8) % 8)];
    g.ends = [COMPASS[(COMPASS.indexOf(c) + 4) % 8], c];
  }
  if (turnMap) map?.easeTo({ bearing: bearing.value ?? 0 });
}

function select(s: Source) {
  currentId.value = s.source;
  gates.value = JSON.parse(JSON.stringify(s.gates));
  place.value = s.place;
  bearing.value = bearingFromEnds(gates.value);
  // Prefill the search with the first two distinct street names drawn on this video.
  const names = [...new Set(s.gates.map((g) => g.name?.trim()).filter(Boolean))];
  query.value = names.length >= 2 ? `${names[0]} & ${names[1]}` : (names[0] ?? "");
  results.value = [];
  status.value = "";
  t.value = Math.min(60, Math.floor(s.duration));
  const q = new URLSearchParams({ source: s.source });
  media.value = { src: `/api/video?${q}#t=${t.value}`, poster: `/api/frame?${q}&t=${t.value}` };
  showPlace();
}

function showPlace() {
  if (!map) return;
  const p = place.value;
  const rotate = { bearing: bearing.value ?? 0 };
  if (!p) {
    marker.remove();
    return void map.jumpTo(rotate);
  }
  marker.setLngLat([p.lon, p.lat]).addTo(map);
  map.jumpTo({ center: [p.lon, p.lat], zoom: 18, ...rotate });
}

async function save() {
  const src = current.value!;
  try {
    const saved = await saveGates(src.source, gates.value, place.value);
    src.gates = saved.gates;
    src.place = saved.place;
    error.value = "";
  } catch (e) {
    error.value = `Not saved: ${e}`;
  }
}

function setPlace(lat: number, lon: number) {
  if (!current.value) return;
  place.value = { lat: +lat.toFixed(6), lon: +lon.toFixed(6) };
  marker.setLngLat([lon, lat]).addTo(map);
  save();
}

// Picking one end's direction fixes the rotation, which re-points every other line; "?" clears them all.
function setEnd(g: Gate, end: 0 | 1, c: Compass | "") {
  setBearing(c ? COMPASS.indexOf(c) * 45 + (end === 0 ? 180 : 0) - onScreen(g) : null);
  save();
}

// --- Search: "Glen St & Oliver Street, Somerville, MA" finds the intersection; anything else is a plain place search.
const query = shallowRef("");
const results = shallowRef<{ name: string; lat: number; lon: number }[]>([]);
const status = shallowRef("");

async function nominatim(q: string) {
  const res = await fetch(
    `https://nominatim.openstreetmap.org/search?${new URLSearchParams({ format: "jsonv2", limit: "5", q })}`,
  );
  return (await res.json()) as { display_name: string; lat: string; lon: string; boundingbox: string[] }[];
}

const OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"];

// "Oliver Street" -> "Oliver": OSM spells suffixes out, people abbreviate them.
const stem = (street: string) =>
  street
    .trim()
    .replace(/\s+(street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|drive|dr|place|pl|court|ct|terrace|ter|way|parkway|pkwy|square|sq|highway|hwy)\.?$/i, "")
    .replace(/[^\p{L}\p{N} '-]/gu, "");

async function intersection(a: string, b: string, area: string) {
  let bbox: string;
  if (area) {
    const [hit] = await nominatim(area);
    if (!hit) return [];
    const [s, n, w, e] = hit.boundingbox;
    bbox = [s, w, n, e].join(",");
  } else {
    const bounds = map.getBounds();
    bbox = [bounds.getSouth(), bounds.getWest(), bounds.getNorth(), bounds.getEast()].join(",");
  }
  const way = (name: string, set: string) =>
    `way[highway][name~"^${stem(name)}( |$)",i](${bbox})->.${set};`;
  const ql = `[out:json][timeout:15];${way(a, "a")}${way(b, "b")}node(w.a)(w.b);out;`;
  // The public Overpass servers are often queued or down; ask two at once, keep the first answer, give up after 15 s.
  const done = new AbortController();
  const signal = AbortSignal.any([done.signal, AbortSignal.timeout(15_000)]);
  const ask = async (url: string) => {
    const res = await fetch(url, { method: "POST", body: new URLSearchParams({ data: ql }), signal });
    if (!res.ok) throw new Error(`Overpass ${res.status}`);
    const json = await res.json();
    if (json.remark) throw new Error(`Overpass: ${json.remark}`); // a timed-out query still returns 200 with no elements
    return json.elements as { lat: number; lon: number }[];
  };
  const nodes = await Promise.any(OVERPASS.map(ask))
    .catch((e: AggregateError) => Promise.reject(e.errors[0]))
    .finally(() => done.abort());
  // A roundabout or divided road shares several nodes; keep one per ~50 m.
  const kept: typeof nodes = [];
  for (const n of nodes)
    if (!kept.some((k) => Math.hypot(k.lat - n.lat, (k.lon - n.lon) * Math.cos((n.lat * Math.PI) / 180)) < 0.00045))
      kept.push(n);
  return kept.map((n, i) => ({ name: `${a.trim()} & ${b.trim()}${kept.length > 1 ? ` (${i + 1})` : ""}`, ...n }));
}

async function search() {
  const q = query.value.trim();
  if (!q) return;
  const [streets, ...rest] = q.split(",");
  const pair = streets.split(/\s+(?:&|and|at|\/)\s+|\s*[&/@]\s*/i);
  status.value = "Searching…";
  results.value = [];
  try {
    results.value =
      pair.length === 2
        ? await intersection(pair[0], pair[1], rest.join(",").trim())
        : (await nominatim(q)).map((r) => ({ name: r.display_name, lat: +r.lat, lon: +r.lon }));
    status.value = results.value.length ? "" : "No match. Try another spelling, or click the map.";
  } catch (e) {
    status.value = `Search failed: ${e}`;
  }
  if (results.value.length === 1) pick(results.value[0]);
}

function pick(r: { lat: number; lon: number }) {
  setPlace(r.lat, r.lon);
  map.flyTo({ center: [r.lon, r.lat], zoom: 18, bearing: bearing.value ?? 0 });
}

onMounted(() => {
  map = new Map({
    container: mapEl.value!,
    style: "https://tiles.openfreemap.org/styles/liberty",
    center: [-71.1, 42.4],
    zoom: 12,
  });
  map.addControl(new NavigationControl({ visualizePitch: false }));
  map.on("click", (e) => setPlace(e.lngLat.lat, e.lngLat.lng));
  // Rotating the map by hand (right-drag, ctrl-drag, two fingers, compass button) re-points the lines.
  // originalEvent is absent on our own easeTo/jumpTo, so this does not loop.
  map.on("rotate", (e) => e.originalEvent && current.value && setBearing(map.getBearing(), false));
  map.on("rotateend", (e) => e.originalEvent && current.value && save());
  marker.on("dragend", () => {
    const { lat, lng } = marker.getLngLat();
    setPlace(lat, lng);
  });
  showPlace();
});
onUnmounted(() => map.remove());

fetchSources().then((s) => {
  sources.value = s;
  if (s[0]) select(s[0]);
});
</script>

<template>
  <div class="page">
    <header class="head">
      <a class="back" href="#gates">← Count lines</a>
      <h1 class="title">Place on map</h1>
    </header>

    <div class="sources" role="tablist">
      <button
        v-for="s in sources"
        :key="s.source"
        role="tab"
        class="source"
        :aria-selected="s.source === currentId"
        @click="select(s)"
      >
        {{ sourceLabel(s) }}
        <span class="n">{{ s.place ? "📍" : "" }}</span>
      </button>
    </div>

    <p class="help">
      Search for the intersection (e.g. <i>Glen St &amp; Oliver St, Somerville, MA</i>) or click the
      map to drop the pin. Then orient it: set any one line end's compass direction, or rotate the map
      (slider, right-drag, or two fingers) until it matches the video. Every line follows.
    </p>
    <p v-if="error" class="error">{{ error }}</p>

    <div class="split">
      <section v-if="current">
        <div class="frame" :style="{ aspectRatio: `${current.width} / ${current.height}` }">
          <video
            ref="video"
            class="video"
            :src="media.src"
            :poster="media.poster"
            muted
            playsinline
            @timeupdate="t = video!.currentTime"
            @play="playing = true"
            @pause="playing = false"
            @emptied="playing = false"
          />
          <svg class="canvas" :viewBox="`0 0 ${current.width} ${current.height}`">
            <GateLines :gates="gates" />
            <template v-for="(g, i) in gates" :key="i">
              <g v-for="end in [0, 1] as const" :key="end" :style="{ color: gateColor(i) }">
                <circle class="handle" :cx="g.line[end][0]" :cy="g.line[end][1]" r="26" />
                <text class="end" :x="g.line[end][0]" :y="g.line[end][1] + 9">
                  {{ g.ends?.[end] ?? end + 1 }}
                </text>
              </g>
            </template>
          </svg>
        </div>

        <div class="time">
          <button class="play" @click="playing ? video!.pause() : video!.play()">
            {{ playing ? "Pause" : "Play" }}
          </button>
          {{ fmtTime(t) }}
          <input
            type="range"
            min="0"
            :max="Math.floor(current.duration)"
            step="1"
            :value="t"
            aria-label="Video time"
            @input="video!.currentTime = Number(($event.target as HTMLInputElement).value)"
          />
        </div>

        <p v-if="!gates.length" class="help">
          No count lines yet. <a href="#gates">Draw them first.</a>
        </p>
        <ol class="gates">
          <li v-for="(g, i) in gates" :key="i" class="gate" :style="{ borderLeftColor: gateColor(i) }">
            <input
              v-model="g.name"
              class="gate-name"
              :placeholder="`Line ${i + 1}: street name`"
              :aria-label="`Street name for line ${i + 1}`"
              @change="save"
            />
            <label v-for="end in [0, 1] as const" :key="end">
              End {{ end + 1 }} is
              <select
                :value="g.ends?.[end] ?? ''"
                @change="setEnd(g, end, ($event.target as HTMLSelectElement).value as Compass | '')"
              >
                <option value="">?</option>
                <option v-for="c in COMPASS" :key="c" :value="c">{{ c }}</option>
              </select>
            </label>
          </li>
        </ol>
        <label class="help rotation">
          Map rotation
          <input
            type="range"
            min="-180"
            max="180"
            step="1"
            :value="bearing ?? 0"
            aria-label="Map rotation"
            @input="setBearing(Number(($event.target as HTMLInputElement).value))"
            @change="save"
          />
          <b>{{ bearing === null ? "not set" : `${bearing}°` }}</b>
        </label>
        <p v-if="place" class="help">{{ place.lat }}, {{ place.lon }}</p>
      </section>

      <section>
        <form class="search" @submit.prevent="search">
          <input
            v-model="query"
            placeholder="Glen St & Oliver St, Somerville, MA"
            aria-label="Search for an intersection or place"
          />
          <button>Search</button>
        </form>
        <p v-if="status" class="help">{{ status }}</p>
        <ul v-if="results.length > 1" class="results">
          <li v-for="(r, i) in results" :key="i">
            <button @click="pick(r)">{{ r.name }}</button>
          </li>
        </ul>
        <div ref="mapEl" class="map" />
      </section>
    </div>
  </div>
</template>

<style scoped>
.page {
  padding: 28px 36px;
}

.head {
  display: flex;
  align-items: baseline;
  gap: 20px;
}

.back {
  color: var(--muted);
  font-weight: 600;
}

.title {
  margin: 0;
  font-size: 30px;
  font-weight: 800;
  letter-spacing: -0.015em;
}

.sources {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 16px;
  padding: 4px;
  border-radius: 10px;
  background: var(--line);
  width: fit-content;
}

.source {
  display: flex;
  gap: 8px;
  padding: 8px 12px;
  border: none;
  border-radius: 7px;
  background: none;
  font-weight: 700;
}

.source[aria-selected="true"] {
  background: var(--paper);
}

.help {
  color: var(--muted);
}

.rotation {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rotation input {
  flex: 1;
}

.split {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
  align-items: start;
}

.frame {
  position: relative;
  border-radius: 10px;
  overflow: hidden;
  background: #000;
}

.video,
.canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.handle {
  fill: var(--asphalt);
  stroke: currentColor;
  stroke-width: 4;
}

.end {
  fill: currentColor;
  font-size: 26px;
  font-weight: 800;
  text-anchor: middle;
}

.time {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 10px;
  color: var(--muted);
  font-weight: 600;
}

.time input {
  flex: 1;
}

.play {
  min-width: 5.5em;
  font-weight: 700;
}

.gates {
  display: grid;
  gap: 6px;
  margin: 16px 0 0;
  padding: 0;
  list-style: none;
}

.gate {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 6px 10px;
  border-left: 8px solid;
  border-radius: 6px;
  background: var(--paper);
}

.gate-name {
  flex: 1;
  min-width: 0;
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--paper);
  font: inherit;
  font-weight: 700;
}

.search {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}

.search input {
  flex: 1;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 6px;
  font: inherit;
}

.results {
  margin: 0 0 10px;
  padding: 0;
  list-style: none;
}

.results button {
  border: none;
  background: none;
  color: var(--sign);
  text-align: left;
  font-weight: 600;
}

.map {
  height: 70vh;
  border-radius: 10px;
}

.error {
  padding: 10px 14px;
  border-radius: 8px;
  background: #f6dcd9;
  color: var(--stop);
  font-weight: 600;
}

@media (max-width: 900px) {
  .split {
    grid-template-columns: 1fr;
  }
}
</style>
