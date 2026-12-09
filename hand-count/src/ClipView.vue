<script setup lang="ts">
import { computed, onMounted, onUnmounted, shallowRef, useTemplateRef } from "vue";
import GateLines from "./GateLines.vue";
import {
  addEvent,
  CLASSES,
  deleteEvent,
  describe,
  fetchEvents,
  gateColor,
  setDone,
  type Clip,
  type Cls,
  type CountEvent,
} from "./api";

const { clip } = defineProps<{ clip: Clip }>();
const emit = defineEmits<{ changed: [] }>();

const KEYS: Record<string, Cls> = { b: "cyclist", p: "pedestrian", c: "car" };
const META: Record<Cls, { icon: string; label: string; key: string }> = {
  cyclist: { icon: "🚲", label: "Cyclist", key: "B" },
  pedestrian: { icon: "🚶", label: "Pedestrian", key: "P" },
  car: { icon: "🚗", label: "Car", key: "C" },
};

const video = useTemplateRef("video");
const events = shallowRef<CountEvent[]>([]);
const rate = shallowRef(1);
const error = shallowRef("");
const title = computed(() => describe(clip));

// Count one line at a time. Events whose line no longer exists (renamed, deleted, or counted before
// lines were drawn) go under "Other" so they can be reviewed or deleted.
const lines = computed(() => clip.gates?.gates.map((g, i) => g.name || `Line ${i + 1}`) ?? []);
const focus = shallowRef(0);
const focused = computed(() => lines.value[focus.value] ?? null);
const lineOf = (e: CountEvent) => (e.gate !== null && lines.value.includes(e.gate) ? e.gate : null);
const hasOther = computed(
  () => lines.value.length > 0 && events.value.some((e) => lineOf(e) === null),
);
const shown = computed(() => events.value.filter((e) => lineOf(e) === focused.value));
const canCount = computed(() => !lines.value.length || focused.value !== null);

const totals = computed(() =>
  Object.fromEntries(CLASSES.map((cls) => [cls, shown.value.filter((e) => e.cls === cls).length])),
);

// Report save failures instead of silently losing counts.
async function save(fn: () => Promise<unknown>) {
  try {
    await fn();
    error.value = "";
    emit("changed");
  } catch (e) {
    error.value = `Not saved: ${e}`;
  }
}

const count = (cls: Cls) =>
  canCount.value &&
  save(async () => {
    const e = await addEvent(clip.file, cls, video.value!.currentTime, focused.value);
    events.value = [...events.value, e].sort((a, b) => a.t - b.t || a.id - b.id);
  });

const remove = (id: number) =>
  save(async () => {
    await deleteEvent(id);
    events.value = events.value.filter((e) => e.id !== id);
  });

// Undo removes the most recently added event on this line, not the latest in video time.
const undo = () => {
  const last = shown.value.reduce<CountEvent | null>((m, e) => (!m || e.id > m.id ? e : m), null);
  if (last) remove(last.id);
};

const setRate = (r: number) => {
  rate.value = r;
  video.value!.playbackRate = r;
};

function onKey(e: KeyboardEvent) {
  const target = e.target as HTMLElement;
  if (target.tagName === "INPUT" || e.metaKey || e.ctrlKey || e.altKey) return;
  // Keyboard-focused button: let Space/Enter press it rather than also play/pause.
  if (target.tagName === "BUTTON" && (e.key === " " || e.key === "Enter")) return;
  const v = video.value!;
  const key = e.key.toLowerCase();
  if (KEYS[key]) count(KEYS[key]);
  else if (key >= "1" && key <= "9" && Number(key) <= lines.value.length)
    focus.value = Number(key) - 1;
  else if (key === "z" || key === "backspace") undo();
  // A focused <video> already handles space/arrows natively; don't double-toggle.
  else if (target === v) return;
  else if (key === " ") v.paused ? v.play() : v.pause();
  else if (key === "arrowleft") v.currentTime -= 2;
  else if (key === "arrowright") v.currentTime += 2;
  else return;
  e.preventDefault();
}

// Mouse clicks shouldn't leave a button focused, or the next Space would press it again.
function onClick(e: MouseEvent) {
  if (e.detail > 0) (e.target as HTMLElement).closest("button")?.blur();
}
onMounted(async () => {
  window.addEventListener("keydown", onKey);
  window.addEventListener("click", onClick);
  events.value = await fetchEvents(clip.file);
});
onUnmounted(() => {
  window.removeEventListener("keydown", onKey);
  window.removeEventListener("click", onClick);
});
</script>

<template>
  <div class="view">
    <header class="head">
      <div>
        <h2 class="place">{{ title.place }}</h2>
        <p class="detail">{{ title.detail }} in the source video, {{ clip.split }} set</p>
      </div>
      <button
        class="done-toggle"
        :aria-pressed="clip.done"
        @click="save(() => setDone(clip.file, !clip.done))"
      >
        {{ clip.done ? "✓ Counted" : "Mark as counted" }}
      </button>
    </header>

    <div v-if="lines.length" class="lines" role="tablist" aria-label="Count line">
      <button
        v-for="(name, i) in lines"
        :key="i"
        role="tab"
        class="line-tab"
        :style="{ borderLeftColor: gateColor(i) }"
        :aria-selected="focus === i"
        @click="focus = i"
      >
        {{ name }}
        <span class="line-n">{{ events.filter((e) => e.gate === name).length }}</span>
        <kbd v-if="i < 9">{{ i + 1 }}</kbd>
      </button>
      <button
        v-if="hasOther"
        role="tab"
        class="line-tab"
        :aria-selected="focused === null"
        @click="focus = lines.length"
      >
        Other
        <span class="line-n">{{ events.filter((e) => lineOf(e) === null).length }}</span>
      </button>
    </div>

    <div class="frame">
      <video ref="video" class="video" :src="clip.url" controls muted />
      <svg
        v-if="clip.gates"
        class="overlay"
        :viewBox="`0 0 ${clip.gates.size.join(' ')}`"
        aria-hidden="true"
      >
        <GateLines :gates="clip.gates.gates" :focus="focus" />
      </svg>
    </div>

    <div class="counters">
      <button
        v-for="cls in CLASSES"
        :key="cls"
        class="counter"
        :disabled="!canCount"
        @click="count(cls)"
      >
        <span class="icon">{{ META[cls].icon }}</span>
        <span class="num">{{ totals[cls] }}</span>
        <span class="label">{{ META[cls].label }} <kbd>{{ META[cls].key }}</kbd></span>
      </button>
    </div>

    <div class="toolbar">
      <button class="tool" @click="undo">Undo <kbd>Z</kbd></button>
      <div class="speed" role="group" aria-label="Playback speed">
        <button
          v-for="r in [0.5, 1, 1.5, 2]"
          :key="r"
          class="tool"
          :aria-pressed="rate === r"
          @click="setRate(r)"
        >
          {{ r }}×
        </button>
      </div>
      <p class="help">
        <kbd>Space</kbd> play or pause, <kbd>←</kbd><kbd>→</kbd> skip 2 s<template
          v-if="lines.length > 1"
          >, <kbd>1</kbd>–<kbd>{{ Math.min(lines.length, 9) }}</kbd> switch line</template
        >
      </p>
    </div>

    <p v-if="error" class="error">{{ error }}</p>

    <section class="log">
      <h3 class="log-title">
        {{ shown.length ? `${shown.length} counted` : "No counts yet" }}
        <template v-if="focused"> on {{ focused }}</template>
      </h3>
      <p v-if="!canCount" class="help">
        Counts not tied to a current line. Jump to each to check it, delete it, or recount on a
        line.
      </p>
      <p v-else-if="!shown.length" class="help">
        Press a key when a road user crosses<template v-if="focused"> the line</template>. Each
        count keeps its video time, so you can jump back and check it.
      </p>
      <ul class="chips">
        <li v-for="e in shown" :key="e.id" class="chip">
          <button class="chip-seek" title="Jump to this moment" @click="video!.currentTime = e.t">
            {{ e.t.toFixed(1) }} s {{ META[e.cls].icon }}
          </button>
          <button
            class="chip-del"
            :aria-label="`Delete ${META[e.cls].label} at ${e.t.toFixed(1)} s`"
            @click="remove(e.id)"
          >
            ×
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.view {
  max-width: 1100px;
}

.head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 16px;
}

.place {
  margin: 0;
  font-size: 30px;
  font-weight: 800;
  line-height: 1.1;
  letter-spacing: -0.015em;
}

.detail {
  margin: 4px 0 0;
  color: var(--muted);
}

.done-toggle {
  flex: none;
  padding: 10px 16px;
  border: 2px solid var(--sign);
  border-radius: 8px;
  background: none;
  color: var(--sign);
  font-weight: 700;
}

.done-toggle[aria-pressed="true"] {
  background: var(--sign);
  color: #fff;
}

.lines {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.line-tab {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border: 1px solid var(--line);
  border-left-width: 8px;
  border-radius: 6px;
  background: var(--paper);
  font-weight: 700;
}

.line-tab[aria-selected="true"] {
  background: var(--asphalt);
  color: #fff;
}

.line-n {
  font-weight: 500;
  opacity: 0.7;
}

.frame {
  position: relative;
}

/* Default preserveAspectRatio letterboxes like the video does, so lines sit on the picture. */
.overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.video {
  display: block;
  width: 100%;
  max-height: 60vh;
  border-radius: 10px;
  background: #000;
}

.counters {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-top: 16px;
}

/* Styled after a hand tally clicker: one big number per class. */
.counter {
  display: grid;
  grid-template-columns: auto 1fr;
  grid-template-rows: auto auto;
  column-gap: 14px;
  align-items: center;
  padding: 14px 18px;
  border: 1px solid var(--line);
  border-bottom-width: 4px;
  border-radius: 12px;
  background: var(--paper);
  text-align: left;
}

.counter:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.counter:hover {
  border-color: var(--asphalt);
}

.counter:active {
  border-bottom-width: 1px;
  transform: translateY(3px);
}

.icon {
  grid-row: span 2;
  font-size: 34px;
}

.num {
  font-size: 40px;
  font-weight: 800;
  line-height: 1;
}

.label {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--muted);
  font-weight: 600;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
}

.speed {
  display: flex;
  gap: 2px;
  padding: 2px;
  border-radius: 8px;
  background: var(--line);
}

.tool {
  padding: 6px 12px;
  border: none;
  border-radius: 6px;
  background: var(--paper);
  font-weight: 600;
}

.speed .tool {
  background: none;
}

.speed .tool[aria-pressed="true"] {
  background: var(--paper);
}

.help {
  margin: 0;
  color: var(--muted);
  font-size: 14px;
}

.error {
  padding: 10px 14px;
  border-radius: 8px;
  background: #f6dcd9;
  color: var(--stop);
  font-weight: 600;
}

.log {
  margin-top: 24px;
}

.log-title {
  margin: 0 0 8px;
  font-size: 17px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.chip {
  display: flex;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--paper);
  overflow: hidden;
}

.chip-seek,
.chip-del {
  border: none;
  background: none;
  padding: 4px 6px 4px 12px;
}

.chip-seek:hover {
  background: var(--concrete);
}

.chip-del {
  padding: 4px 10px 4px 6px;
  color: var(--muted);
}

.chip-del:hover {
  color: var(--stop);
}

@media (max-width: 800px) {
  .counters {
    grid-template-columns: 1fr;
  }
}
</style>
