<script setup>
import { computed } from "vue";
import { systems, business } from "../data.js";
import AppIcon from "./AppIcon.vue";
import DashboardPanel from "./DashboardPanel.vue";

const props = defineProps({
  systemIndex: { type: Number, default: 0 },
  metric: { type: Number, default: 0 },
  active: Boolean,
});
defineEmits(["action"]);
const values = computed(() => {
  const system = systems[props.systemIndex];
  return [system.flow, system.quality, system.ecology];
});
const sparkValues = [
  [20, 18, 21, 19, 16, 18, 13, 9, 14, 12, 17, 15, 12, 13, 8, 10, 7, 4],
  [21, 19, 14, 15, 12, 15, 11, 12, 8, 11, 6, 3, 9, 8, 12, 10, 6, 7],
  [21, 17, 18, 14, 16, 12, 10, 7, 12, 16, 14, 13, 8, 9, 6, 9, 12, 7],
];
const sparkPath = (index) =>
  sparkValues[index].reduce((path, value, position) => {
    const x = position * 5 + 1,
      y = value + ((position % 3) - 1) * props.systemIndex;
    if (!position) return `M${x} ${y}`;
    const previousY =
      sparkValues[index][position - 1] +
      (((position - 1) % 3) - 1) * props.systemIndex;
    const middle = x - 2.5;
    return `${path} C${middle} ${previousY} ${middle} ${y} ${x} ${y}`;
  }, "");
</script>

<template>
  <DashboardPanel title="三水业务" icon="Layers3" class="business">
    <template #header>
      <span v-if="active" class="badge">选择业务</span>
      <button
        v-else
        type="button"
        class="more"
        @click="$emit('action', 'page:work')"
      >
        业务详情<AppIcon name="ChevronRight" :size="14" />
      </button>
    </template>
    <div class="business-list">
      <button
        v-for="(item, index) in business"
        :key="item[0]"
        type="button"
        class="metric"
        :class="{ chosen: active && metric === index }"
        :style="{ '--tone': item[4] }"
        @click="$emit('action', `metric:${index}`)"
      >
        <span class="medal"><AppIcon :name="item[3]" :size="23" /></span>
        <span class="metric-name"
          >{{ item[0] }}<small>{{ item[1] }}</small></span
        >
        <span
          ><b class="num">{{ values[index] }}</b
          ><small>{{ item[2] }}</small></span
        >
        <svg
          class="spark"
          viewBox="0 0 89 30"
          role="img"
          :aria-label="`${item[0]}近期变化示意`"
        >
          <path
            :d="`${sparkPath(index)}V30H1Z`"
            fill="currentColor"
            opacity=".12"
          />
          <path
            :d="sparkPath(index)"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
          />
        </svg>
      </button>
    </div>
  </DashboardPanel>
</template>
