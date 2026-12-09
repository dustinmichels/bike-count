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
const t = shallowRef(60);
const error = shallowRef("");
const svg = useTemplateRef("svg");
let drag: { i: number; end: 0 | 1; isNew: boolean } | null = null;

const frameUrl = computed(
  () =>
    current.value &&
    `/api/frame?${new URLSearchParams({ source: current.value.source, t: String(t.value) })}`,
);

// "after_glen-broadway" -> "After, Glen / Broadway"
const label = (s: Source) => {
  const cap = (w: string) => w[0].toUpperCase() + w.slice(1);
  const [phase, place] = s.name.split("_");
  return `${cap(phase)}, ${place.split("-").map(cap).join(" / ")}`;
};

function select(s: Source) {
  currentId.value = s.source;
  gates.value = JSON.parse(JSON.stringify(s.gates));
  t.value = Math.min(60, Math.floor(s.duration));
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

function start(e: PointerEvent, i?: number, end?: 0 | 1) {
  if (e.button !== 0) return;
  if (i === undefined) {
    const p = toPixel(e);
    gates.value.push({ name: "", line: [p, [...p]] });
    drag = { i: gates.value.length - 1, end: 1, isNew: true };
  } else drag = { i, end: end!, isNew: false };
  svg.value!.setPointerCapture(e.pointerId);
}

function move(e: PointerEvent) {
  if (drag) gates.value[drag.i].line[drag.end] = toPixel(e);
}

async function stop() {
  if (!drag) return;
  const { i, isNew } = drag;
  drag = null;
  const [[x1, y1], [x2, y2]] = gates.value[i].line;
  // A click without dragging out a line adds nothing.
  if (isNew && Math.hypot(x2 - x1, y2 - y1) < 10) return void gates.value.splice(i, 1);
  await save();
  if (isNew) {
    await nextTick();
    document.querySelectorAll<HTMLInputElement>(".gate-name")[i]?.focus();
  }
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
      <h1 class="title">Count lines</h1>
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
        Drag across a road to add a count line, then name its street. Drag an end to move it. Lines
        save at once to <code>data/gates/{{ current.name }}.json</code> and apply to every clip from this
        video.
      </p>

      <svg
        ref="svg"
        class="canvas"
        :viewBox="`0 0 ${current.width} ${current.height}`"
        @pointerdown="start($event)"
        @pointermove="move"
        @pointerup="stop"
        @pointercancel="stop"
      >
        <image :href="frameUrl!" :width="current.width" :height="current.height" />
        <GateLines :gates="gates" />
        <template v-for="(g, i) in gates" :key="i">
          <circle
            v-for="end in [0, 1] as const"
            :key="end"
            class="handle"
            :cx="g.line[end][0]"
            :cy="g.line[end][1]"
            r="14"
            @pointerdown.stop="start($event, i, end)"
          />
        </template>
      </svg>

      <label class="time">
        Frame at {{ fmtTime(t) }}
        <input
          type="range"
          min="0"
          :max="Math.floor(current.duration)"
          step="10"
          :value="t"
          @change="t = Number(($event.target as HTMLInputElement).value)"
        />
      </label>

      <p v-if="error" class="error">{{ error }}</p>

      <ol class="gates">
        <li v-for="(g, i) in gates" :key="i" class="gate">
          <input
            v-model="g.name"
            class="gate-name"
            :style="{ borderLeftColor: gateColor(i) }"
            :placeholder="`Line ${i + 1}: street name`"
            :aria-label="`Street name for line ${i + 1}`"
            @change="save"
          />
          <button class="del" :aria-label="`Delete line ${i + 1}`" @click="remove(i)">×</button>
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

.canvas {
  display: block;
  width: 100%;
  border-radius: 10px;
  background: #000;
  cursor: crosshair;
  touch-action: none;
}

.handle {
  fill: var(--paper);
  stroke: var(--asphalt);
  stroke-width: 3;
  cursor: move;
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
