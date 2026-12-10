<script setup lang="ts">
import { computed, shallowRef, watch } from "vue";
import { fetchClips, type Clip } from "./api";
import ClipSidebar from "./ClipSidebar.vue";
import ClipView from "./ClipView.vue";
import GatesView from "./GatesView.vue";
import PlaceView from "./PlaceView.vue";

const clips = shallowRef<Clip[]>([]);
const split = shallowRef("train");
const selectedFile = shallowRef<string | null>(null);
const visible = computed(() => clips.value.filter((c) => c.split === split.value));
const selected = computed(() => clips.value.find((c) => c.file === selectedFile.value) ?? null);

// Keep the selection inside the current split, preferring the first clip still to count.
function pick() {
  if (visible.value.some((c) => c.file === selectedFile.value)) return;
  selectedFile.value = (visible.value.find((c) => !c.done) ?? visible.value[0])?.file ?? null;
}

async function loadClips() {
  clips.value = await fetchClips();
  pick();
}

// J/K in the clip view: move through the current split's list, stopping at either end.
function step(dir: 1 | -1) {
  const i = visible.value.findIndex((c) => c.file === selectedFile.value);
  selectedFile.value = visible.value[i + dir]?.file ?? selectedFile.value;
}

watch(split, pick);
loadClips();

// #gates opens the count-line editor; reload clips on the way back so their overlays update.
const page = shallowRef(location.hash);
window.addEventListener("hashchange", () => (page.value = location.hash));
watch(page, loadClips);
</script>

<template>
  <GatesView v-if="page === '#gates'" />
  <PlaceView v-else-if="page === '#place'" />
  <div v-else class="layout">
    <ClipSidebar v-model:split="split" v-model:selected="selectedFile" :clips="clips" />
    <main class="main">
      <ClipView
        v-if="selected"
        :key="selected.file"
        :clip="selected"
        @changed="loadClips"
        @step="step"
      />
    </main>
  </div>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: 320px 1fr;
  height: 100vh;
}

.main {
  overflow: auto;
  padding: 28px 36px;
}

@media (max-width: 800px) {
  .layout {
    grid-template-columns: 1fr;
    height: auto;
  }

  .main {
    padding: 16px;
  }
}
</style>
