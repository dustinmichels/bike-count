<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, useTemplateRef } from "vue";
import GateLines from "./GateLines.vue";
import {
  fetchSources,
  fmtTime,
  gateColor,
  saveGates,
  type Gate,
  type Point,
  type Source,
} from "./api";

const sources = ref<Source[]>([]);
const currentId = shallowRef("");
const current = computed(() => sources.value.find((s) => s.source === currentId.value) ?? null);
const gates = ref<Gate[]>([]);
const draft = ref<Point[]>([]); // corners of the road being drawn
const t = shallowRef(60);
const playing = shallowRef(false);
const video = useTemplateRef("video");
// Fixed per source: the still poster shows at once (and stays if the browser can't decode HEVC).
const media = shallowRef({ src: "", poster: "" });
const error = shallowRef("");
const svg = useTemplateRef("svg");
let drag: { i: number; v: number } | null = null;

// "after_glen-broadway" -> "After, Glen / Broadway"
const label = (s: Source) => {
  const cap = (w: string) => w[0].toUpperCase() + w.slice(1);
  const [phase, place] = s.name.split("_");
  return `${cap(phase)}, ${place.split("-").map(cap).join(" / ")}`;
};

function select(s: Source) {
  currentId.value = s.source;
  gates.value = JSON.parse(JSON.stringify(s.gates));
  draft.value = [];
  t.value = Math.min(60, Math.floor(s.duration));
  const q = new URLSearchParams({ source: s.source });
  media.value = { src: `/api/video?${q}#t=${t.value}`, poster: `/api/frame?${q}&t=${t.value}` };
}

async function save() {
  const src = current.value!;
  try {
    const saved = await saveGates(src.source, gates.value);
    src.gates = saved.gates;
    error.value = "";
  } catch (e) {
    error.value = `Not saved: ${e}`;
  }
}

function toPixel(e: PointerEvent): Point {
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(
    svg.value!.getScreenCTM()!.inverse(),
  );
  const { width, height } = current.value!;
  return [
    Math.round(Math.min(Math.max(p.x, 0), width)),
    Math.round(Math.min(Math.max(p.y, 0), height)),
  ];
}

async function finish() {
  if (draft.value.length < 3) return;
  gates.value.push({ name: "", polygon: draft.value });
  draft.value = [];
  await save();
  await nextTick();
  document.querySelectorAll<HTMLInputElement>(".gate-name")[gates.value.length - 1]?.focus();
}

function grab(e: PointerEvent, i: number, v: number) {
  if (e.button !== 0) return;
  drag = { i, v };
  svg.value!.setPointerCapture(e.pointerId);
}

function move(e: PointerEvent) {
  if (drag) gates.value[drag.i].polygon[drag.v] = toPixel(e);
}

function stop() {
  if (!drag) return;
  drag = null;
  save();
}

function remove(i: number) {
  gates.value.splice(i, 1);
  save();
}

fetchSources().then((s) => {
  sources.value = s;
  if (s[0]) select(s[0]);
});
</script>

<template>
  <div class="page">
    <header class="head">
      <a class="back" href="#">← Hand count</a>
      <h1 class="title">Roads</h1>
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
        {{ label(s) }}
        <span class="n">{{ s.gates.length }}</span>
      </button>
    </div>

    <template v-if="current">
      <p class="help">
        Click the corners of one road's lanes, then click the first corner (or Finish) to close it,
        and name its street. Leave the middle of the intersection out, and leave a small gap between
        roads. Drag a corner to move it. Roads save to
        <code>data/gates/{{ current.name }}.json</code> and apply to every clip from this video.
      </p>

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
        <svg
          ref="svg"
          class="canvas"
          :viewBox="`0 0 ${current.width} ${current.height}`"
          @pointerdown="$event.button === 0 && draft.push(toPixel($event))"
          @pointermove="move"
          @pointerup="stop"
          @pointercancel="stop"
        >
          <GateLines :gates="gates" />
          <template v-for="(g, i) in gates" :key="i">
            <circle
              v-for="(p, v) in g.polygon"
              :key="v"
              class="handle"
              :cx="p[0]"
              :cy="p[1]"
              r="12"
              @pointerdown.stop="grab($event, i, v)"
            />
          </template>
          <g v-if="draft.length" class="draft">
            <polyline :points="draft.join(' ')" />
            <circle
              v-for="(p, v) in draft"
              :key="v"
              :class="['handle', { close: v === 0 && draft.length >= 3 }]"
              :cx="p[0]"
              :cy="p[1]"
              :r="v === 0 && draft.length >= 3 ? 18 : 10"
              @pointerdown.stop="v === 0 ? finish() : undefined"
            />
          </g>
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

      <div v-if="draft.length" class="time">
        {{ draft.length }} corner{{ draft.length === 1 ? "" : "s" }}
        <button class="play" :disabled="draft.length < 3" @click="finish">Finish road</button>
        <button @click="draft.pop()">Undo corner</button>
        <button @click="draft = []">Cancel</button>
      </div>

      <p v-if="error" class="error">{{ error }}</p>

      <ol class="gates">
        <li v-for="(g, i) in gates" :key="i" class="gate">
          <input
            v-model="g.name"
            class="gate-name"
            :style="{ borderLeftColor: gateColor(i) }"
            :placeholder="`Road ${i + 1}: street name`"
            :aria-label="`Street name for road ${i + 1}`"
            @change="save"
          />
          <button class="del" :aria-label="`Delete road ${i + 1}`" @click="remove(i)">×</button>
        </li>
      </ol>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 1100px;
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

.n {
  color: var(--muted);
  font-weight: 500;
}

.help {
  color: var(--muted);
}

.frame {
  position: relative;
  border-radius: 10px;
  overflow: hidden;
  background: #000;
}

/* Video and svg fill the same box sized to the video's aspect ratio, so lines sit on the picture. */
.video,
.canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.canvas {
  cursor: crosshair;
  touch-action: none;
}

.play {
  min-width: 5.5em;
  font-weight: 700;
}

.handle {
  fill: var(--paper);
  stroke: var(--asphalt);
  stroke-width: 3;
  cursor: move;
}

.draft polyline {
  fill: none;
  stroke: var(--paper);
  stroke-width: 3;
  stroke-dasharray: 8 6;
  vector-effect: non-scaling-stroke;
}

.handle.close {
  fill: #a3e635;
  cursor: pointer;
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

.error {
  padding: 10px 14px;
  border-radius: 8px;
  background: #f6dcd9;
  color: var(--stop);
  font-weight: 600;
}

.gates {
  display: grid;
  gap: 6px;
  margin: 16px 0 0;
  padding-left: 24px;
}

.gate {
  font-weight: 700;
}

.gate-name {
  width: min(360px, 70%);
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-left-width: 8px;
  border-radius: 6px;
  background: var(--paper);
  font: inherit;
}

.del {
  margin-left: 6px;
  border: none;
  background: none;
  color: var(--muted);
  font-size: 18px;
}

.del:hover {
  color: var(--stop);
}
</style>
