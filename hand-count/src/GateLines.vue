<script setup lang="ts">
import { gateColor, type Gate } from "./api";

// Draws inside an <svg> whose viewBox is the video's pixel size. With `focus`, only that road shows.
defineProps<{ gates: Gate[]; focus?: number }>();

// Label sits at the mean of the corners.
const mid = (poly: Gate["polygon"], k: 0 | 1) => poly.reduce((s, p) => s + p[k], 0) / poly.length;
</script>

<template>
  <template v-for="(g, i) in gates" :key="i">
    <g v-if="focus === undefined || focus === i" :style="{ color: gateColor(i) }">
      <polygon :points="g.polygon.join(' ')" vector-effect="non-scaling-stroke" />
      <text :x="mid(g.polygon, 0)" :y="mid(g.polygon, 1)">
        {{ g.name || `Road ${i + 1}` }}
      </text>
    </g>
  </template>
</template>

<style scoped>
polygon {
  fill: currentColor;
  fill-opacity: 0.18;
  stroke: currentColor;
  stroke-width: 3;
  stroke-linejoin: round;
}

text {
  fill: currentColor;
  stroke: var(--asphalt);
  stroke-width: 6px;
  paint-order: stroke;
  font-size: 34px;
  font-weight: 800;
  text-anchor: middle;
}
</style>
