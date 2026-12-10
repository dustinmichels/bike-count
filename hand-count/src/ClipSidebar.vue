<script setup lang="ts">
import { computed } from "vue";
import { describe, type Clip } from "./api";

const { clips } = defineProps<{ clips: Clip[] }>();
const split = defineModel<string>("split", { required: true });
const selected = defineModel<string | null>("selected", { required: true });

const splits = computed(() =>
  ["train", "test"].map((name) => {
    const items = clips.filter((c) => c.split === name);
    return { name, total: items.length, done: items.filter((c) => c.done).length };
  }),
);
const current = computed(() => splits.value.find((s) => s.name === split.value)!);
const rows = computed(() =>
  clips.filter((c) => c.split === split.value).map((c) => ({ ...c, ...describe(c) })),
);
</script>

<template>
  <aside class="sidebar">
    <h1 class="brand"><img class="logo" src="./favicon.svg" alt="" />Hand count</h1>
    <a class="gates-link" href="#gates">Draw roads →</a>

    <div class="tabs" role="tablist">
      <button
        v-for="s in splits"
        :key="s.name"
        role="tab"
        class="tab"
        :aria-selected="s.name === split"
        @click="split = s.name"
      >
        {{ s.name === "train" ? "Train" : "Test" }}
        <span class="tab-count">{{ s.done }}/{{ s.total }}</span>
      </button>
    </div>

    <div class="progress">
      <div
        class="bar"
        role="progressbar"
        :aria-valuenow="current.done"
        :aria-valuemax="current.total"
      >
        <div class="fill" :style="{ width: `${(100 * current.done) / (current.total || 1)}%` }" />
      </div>
      <p class="progress-text">
        <template v-if="current.total && current.done === current.total">
          All {{ current.total }} clips counted
        </template>
        <template v-else>{{ current.done }} of {{ current.total }} clips counted</template>
      </p>
    </div>

    <nav class="list">
      <button
        v-for="c in rows"
        :key="c.file"
        class="clip"
        :class="{ active: c.file === selected, done: c.done }"
        @click="selected = c.file"
      >
        <span class="status" :aria-label="c.done ? 'Counted' : 'Not counted'">
          {{ c.done ? "✓" : "" }}
        </span>
        <span class="text">
          <span class="place">{{ c.place }}</span>
          <span class="detail">{{ c.detail }}</span>
        </span>
        <span class="tally">
          <span>🚲 {{ c.counts.cyclist }}</span>
          <span>🚶 {{ c.counts.pedestrian }}</span>
          <span>🚗 {{ c.counts.car }}</span>
          <span>🏍️ {{ c.counts.motorcycle }}</span>
          <span>🚌 {{ c.counts.bus }}</span>
          <span>🚚 {{ c.counts.truck }}</span>
        </span>
      </button>
    </nav>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: var(--asphalt);
  color: #e9ecea;
}

.brand {
  margin: 0;
  padding: 22px 20px 16px;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: -0.01em;
  /* Dashed centre line under the title, the one road-paint flourish. */
  background: linear-gradient(90deg, var(--paint) 60%, transparent 0) 20px 100% / 28px 3px repeat-x;
  background-size: 28px 3px;
  background-origin: content-box;
}

.brand .logo {
  width: 28px;
  height: 28px;
  margin-right: 10px;
  vertical-align: -6px;
}

.gates-link {
  margin: 12px 20px 0;
  color: var(--paint);
  font-size: 14px;
  font-weight: 600;
}

.tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  margin: 18px 20px 0;
  padding: 4px;
  border-radius: 10px;
  background: var(--asphalt-2);
}

.tab {
  display: flex;
  justify-content: center;
  align-items: baseline;
  gap: 8px;
  padding: 8px;
  border: none;
  border-radius: 7px;
  background: none;
  color: #aeb6b9;
  font-weight: 700;
}

.tab[aria-selected="true"] {
  background: #e9ecea;
  color: var(--asphalt);
}

.tab-count {
  font-size: 13px;
  font-weight: 500;
  opacity: 0.75;
}

.progress {
  padding: 14px 20px 10px;
}

.bar {
  height: 6px;
  border-radius: 3px;
  background: var(--asphalt-2);
  overflow: hidden;
}

.fill {
  height: 100%;
  background: #3fb27f;
  transition: width 0.3s ease;
}

.progress-text {
  margin: 6px 0 0;
  font-size: 13px;
  color: #aeb6b9;
}

.list {
  flex: 1;
  overflow: auto;
  padding: 4px 10px 20px;
}

.clip {
  display: grid;
  grid-template-columns: 22px 1fr auto;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 8px 10px;
  border: none;
  border-left: 3px solid transparent;
  border-radius: 0 6px 6px 0;
  background: none;
  text-align: left;
}

.clip:hover {
  background: var(--asphalt-2);
}

.clip.active {
  border-left-color: var(--paint);
  background: var(--asphalt-2);
}

.status {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  border: 2px solid #5c6569;
  border-radius: 50%;
  font-size: 11px;
  font-weight: 800;
}

.clip.done .status {
  border-color: #3fb27f;
  background: #3fb27f;
  color: var(--asphalt);
}

.text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.place {
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.detail {
  font-size: 13px;
  color: #aeb6b9;
}

.tally {
  display: grid;
  grid-template-columns: repeat(3, auto);
  gap: 2px 8px;
  font-size: 12px;
  color: #aeb6b9;
}
</style>
