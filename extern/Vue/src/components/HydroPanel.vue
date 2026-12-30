<script setup>
import { computed } from "vue";
import { systems, getStationRows, getHydroHistory } from "../data.js";
import AppIcon from "./AppIcon.vue";
import DashboardPanel from "./DashboardPanel.vue";

const props = defineProps({
  systemIndex: { type: Number, default: 0 },
  period: { type: Number, default: 24 },
});
defineEmits(["action"]);
const system = computed(() => systems[props.systemIndex]);
const series = computed(() => getHydroHistory(system.value, props.period));
const stations = computed(() => getStationRows(system.value));
const totalRain = computed(() =>
  series.value.reduce((sum, point) => sum + point.rain, 0).toFixed(1),
);
const base = computed(() => Math.floor(system.value.level) - 2);
const chartX = (index) => 36 + (index * 246) / (series.value.length - 1);
const chartY = (level) => 110 - (level - base.value) * 32;
const levelPath = computed(() =>
  series.value.reduce((path, point, index) => {
    const x = chartX(index),
      y = chartY(point.level);
    if (!index) return `M${x} ${y}`;
    const previous = series.value[index - 1];
    const middle = (x + chartX(index - 1)) / 2;
    return `${path} C${middle} ${chartY(previous.level)} ${middle} ${y} ${x} ${y}`;
  }, ""),
);
const ticks = computed(() =>
  [0, 1, 2, 3, 4].map((index) =>
    Math.round((index * (series.value.length - 1)) / 4),
  ),
);
</script>

<template>
  <DashboardPanel title="水雨情监测" icon="CloudRain" class="hydro">
    <template #header>
      <button type="button" class="sub" @click="$emit('action', 'period')">
        近 {{ period }} 小时 <AppIcon name="RefreshCcw" :size="13" />
      </button>
    </template>
    <div class="hydro-kpis">
      <div>
        <p><i class="key line"></i>当前水位 <small>m</small></p>
        <b class="num">{{ system.level.toFixed(2) }}</b
        ><AppIcon name="ArrowUp" :size="16" />
      </div>
      <div>
        <p><i class="key bar"></i>累计降雨 <small>mm</small></p>
        <b class="num">{{ totalRain }}</b>
      </div>
    </div>
    <div class="chart-wrap">
      <svg
        viewBox="0 0 318 138"
        preserveAspectRatio="none"
        class="chart"
        role="img"
        aria-label="分时降雨柱形图与水位曲线，演示数据"
      >
        <defs>
          <linearGradient id="hydro-rain" x2="0" y2="1">
            <stop stop-color="#488eff" />
            <stop offset="1" stop-color="#2770f0" stop-opacity=".37" />
          </linearGradient>
          <linearGradient id="hydro-level" x2="0" y2="1">
            <stop stop-color="#20f8ec" stop-opacity=".35" />
            <stop offset="1" stop-color="#14cdb7" stop-opacity=".01" />
          </linearGradient>
        </defs>
        <g v-for="index in [0, 1, 2, 3]" :key="index">
          <path
            :d="`M30 ${110 - index * 32}h258`"
            stroke="#aacefc"
            stroke-opacity=".21"
            stroke-dasharray="3 4"
          />
          <text x="1" :y="114 - index * 32">{{ base + index }}</text>
          <text x="315" :y="114 - index * 32" text-anchor="end">
            {{ 6 * index }}
          </text>
        </g>
        <rect
          v-for="(point, index) in series"
          :key="`rain-${point.hour}`"
          :x="chartX(index) - 4"
          :y="110 - (point.rain * 96) / 18"
          :width="period === 24 ? 7 : 10"
          :height="(point.rain * 96) / 18"
          rx="1.6"
          fill="url(#hydro-rain)"
        />
        <path :d="`${levelPath} L282 110H36Z`" fill="url(#hydro-level)" />
        <path :d="levelPath" fill="none" stroke="#3becd9" stroke-width="2.2" />
        <circle
          cx="282"
          :cy="chartY(system.level)"
          r="3.5"
          fill="#25dac9"
          stroke="white"
          stroke-width="1.4"
        />
        <text
          v-for="index in ticks"
          :key="`tick-${index}`"
          :x="chartX(index)"
          y="132"
          text-anchor="middle"
        >
          {{ series[index].hour }}
        </text>
        <rect
          v-for="(point, index) in series"
          :key="`hover-${point.hour}`"
          class="hoverbar"
          :x="chartX(index) - 110 / series.length"
          :width="245 / series.length"
          y="0"
          height="115"
        >
          <title>
            {{ point.hour }}　水位 {{ point.level.toFixed(2) }} m　降雨
            {{ point.rain.toFixed(1) }} mm
          </title>
        </rect>
      </svg>
    </div>
    <div class="stations">
      <div class="row">
        <span>重点站点</span><span>水位 (m)</span><span>流量 (m³/s)</span
        ><span>状态</span>
      </div>
      <button
        v-for="(row, index) in stations"
        :key="row[0]"
        type="button"
        class="row"
        @click="$emit('action', `station:${index}`)"
      >
        <span v-for="(value, column) in row" :key="column">{{ value }}</span>
        <span :class="index ? 'good' : 'orange'"
          ><i></i>{{ index ? "正常" : "超警" }}</span
        >
      </button>
    </div>
  </DashboardPanel>
</template>
