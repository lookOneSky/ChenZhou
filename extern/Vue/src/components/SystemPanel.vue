<script setup>
import { systems } from "../data.js";
import AppIcon from "./AppIcon.vue";
import DashboardPanel from "./DashboardPanel.vue";

defineProps({ systemIndex: { type: Number, default: 0 } });
defineEmits(["action"]);

const riverPaths = [
  "M10 -5Q37 4 31 11T41 21Q75 23 44 34T49 55Q62 58 47 68",
  "M52 -6Q26 9 48 15T39 26Q3 32 31 39T38 51L15 67",
  "M28 -4Q20 10 44 16T45 28L25 36Q18 42 47 47T54 68",
];
const tributaries = [
  "M1 12Q17 26 26 19L40 21M78 28Q60 25 44 34M12 53L31 49L39 49",
  "M4 16L29 15L40 26M78 33L63 27L45 27M9 55Q19 46 30 40",
  "M3 27Q23 15 44 16M74 36L51 34L44 29M0 56Q11 42 24 42",
];
</script>

<template>
  <DashboardPanel title="三江水系" icon="Map" class="system-panel">
    <template #header
      ><span class="sub"
        ><AppIcon name="MapPin" :size="14" /> 郴州市</span
      ></template
    >
    <div class="rivers">
      <button
        v-for="(system, index) in systems"
        :key="system.name"
        type="button"
        class="river"
        :class="{ active: systemIndex === index }"
        :aria-pressed="systemIndex === index"
        @click="$emit('action', `system:${index}`)"
      >
        <svg class="river-art" viewBox="0 0 80 60" aria-hidden="true">
          <rect width="80" height="60" fill="currentColor" opacity=".06" />
          <path
            v-for="line in 18"
            :key="line"
            :d="`M-20 ${(line - 1) * 4}q25 -19 42 -7t28 1t54 -10`"
            :transform="`rotate(${[26, -34, 66][index]} 40 31)`"
            fill="none"
            stroke="currentColor"
            stroke-width=".65"
            opacity=".33"
          />
          <g fill="none" stroke="currentColor" stroke-linecap="round">
            <path :d="riverPaths[index]" stroke-width="11" opacity=".18" />
            <path :d="riverPaths[index]" stroke-width="5" />
            <path
              :d="riverPaths[index]"
              stroke="white"
              opacity=".7"
              stroke-width="1.4"
            />
            <path :d="tributaries[index]" stroke-width="1.5" />
          </g>
        </svg>
        <div>
          <strong>{{ system.name }}水系</strong>
          <span>{{ system.basin }}流域</span>
          <p>{{ system.rivers.join(" · ") }}</p>
        </div>
        <AppIcon name="ChevronRight" :size="16" />
      </button>
    </div>
  </DashboardPanel>
</template>
