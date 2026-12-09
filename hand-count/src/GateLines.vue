<script setup lang="ts">
import { gateColor, type Gate } from "./api";

// Draws inside an <svg> whose viewBox is the video's pixel size. With `focus`, only that line shows.
defineProps<{ gates: Gate[]; focus?: number }>();
</script>

<template>
  <template v-for="(g, i) in gates" :key="i">
    <g v-if="focus === undefined || focus === i" :style="{ color: gateColor(i) }">
      <line
        :x1="g.line[0][0]"
        :y1="g.line[0][1]"
        :x2="g.line[1][0]"
        :y2="g.line[1][1]"
        vector-effect="non-scaling-stroke"
      />
      <text :x="(g.line[0][0] + g.line[1][0]) / 2" :y="(g.line[0][1] + g.line[1][1]) / 2 - 16">
        {{ g.name || `Line ${i + 1}` }}
      </text>
    </g>
  </template>
</template>

<style scoped>
line {
  stroke: currentColor;
  stroke-width: 3;
  stroke-linecap: round;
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
