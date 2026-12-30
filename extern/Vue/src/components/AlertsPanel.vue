<script setup>
import { computed } from "vue";
import { systems, getAlerts } from "../data.js";
import AppIcon from "./AppIcon.vue";
import DashboardPanel from "./DashboardPanel.vue";

const props = defineProps({
  systemIndex: { type: Number, default: 0 },
  focus: { type: Number, default: 0 },
  checks: { type: Object, default: () => ({}) },
  active: Boolean,
});
defineEmits(["action"]);
const alerts = computed(() => getAlerts(systems[props.systemIndex]));
const done = (index) => Boolean(props.checks[`${props.systemIndex}-${index}`]);
const pending = computed(
  () => [0, 1, 2].filter((index) => !done(index)).length,
);
</script>

<template>
  <DashboardPanel title="风险预警" icon="BellRing" class="risks">
    <template #header>
      <span v-if="active" class="badge">{{ pending }} 条待核查</span>
      <button
        v-else
        type="button"
        class="more"
        @click="$emit('action', 'page:risk')"
      >
        {{ pending }} 条待核查<AppIcon name="ChevronRight" :size="14" />
      </button>
    </template>
    <div class="alerts">
      <button
        v-for="(alert, index) in alerts"
        :key="alert[0]"
        type="button"
        class="alert"
        :class="{ chosen: active && focus === index }"
        @click="$emit('action', `alert:${index}`)"
      >
        <span class="alert-icon" :class="alert[5]"
          ><AppIcon :name="alert[4]" :size="21"
        /></span>
        <span class="grow"
          ><strong>{{ alert[0] }}</strong>
          <span v-if="done(index)" class="badge good">已核查</span
          ><small>{{ alert[1] }} · {{ alert[2] }}</small></span
        >
        <time>{{ alert[3] }}</time>
      </button>
    </div>
  </DashboardPanel>
</template>
