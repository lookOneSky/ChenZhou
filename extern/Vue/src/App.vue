<script setup>
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  reactive,
  ref,
  watch,
} from "vue";
import AppIcon from "./components/AppIcon.vue";
import DashboardPanel from "./components/DashboardPanel.vue";
import SystemPanel from "./components/SystemPanel.vue";
import HydroPanel from "./components/HydroPanel.vue";
import BusinessPanel from "./components/BusinessPanel.vue";
import AlertsPanel from "./components/AlertsPanel.vue";
import {
  systems,
  pages,
  business,
  cycleSteps,
  scenarios,
  inspectionPoints,
  results,
  getAlerts,
  getStationRows,
  getFloodStats,
  getDepth,
} from "./data.js";
import { createUeBridge } from "./ueBridge.js";

const state = reactive({
  page: "home",
  system: 0,
  metric: 0,
  focus: 0,
  period: 24,
  step: 0,
  clean: false,
  layers: false,
  visible: [true, true, true, true],
  speed: 1,
  scenario: 1,
  hour: 6,
  compare: false,
  split: 50,
  playing: false,
  point: -1,
});
const checks = reactive({});
const connection = ref("offline");
const sceneReady = ref(false);
const fullscreen = ref(false);
const toastText = ref("");
const dialog = ref(null);
const dialogType = ref("");
const stationIndex = ref(0);
const recordResult = ref(results[0]);
const ueFlood = ref(null);
const system = computed(() => systems[state.system]);
const alerts = computed(() => getAlerts(system.value));
const stations = computed(() => getStationRows(system.value));
const metric = computed(() => business[state.metric]);
const metricValue = computed(
  () =>
    [system.value.flow, system.value.quality, system.value.ecology][
      state.metric
    ],
);
const flood = computed(
  () =>
    ueFlood.value || getFloodStats(system.value, state.scenario, state.hour),
);
const floodView = computed(() => state.page === "flood");
const connectionText = computed(() =>
  sceneReady.value
    ? "UE 控制已就绪"
    : connection.value === "online"
      ? "UE 通道可用 · 等待控制器"
      : connection.value === "error"
        ? "UE 通道异常"
        : "等待 UE 场景连接",
);
const layerLabels = ["水文站与水闸", "雨量站", "水质断面", "水流方向"];
const layerIds = ["stations", "rainfall", "quality", "flow"];
const conceptLevels = ["场景一", "场景二", "场景三", "场景四"];
const sequenceCommands = [
  ["play", "播放"],
  ["pause", "暂停"],
  ["resume", "继续"],
  ["stop", "停止"],
];
const checkKey = () => `${state.system}-${state.focus}`;
const record = computed(() => checks[checkKey()]);
const checkCount = computed(
  () => [0, 1, 2].filter((i) => checks[`${state.system}-${i}`]).length,
);
const workFacts = computed(
  () =>
    [
      [
        ["主控站", system.value.sites[0]],
        ["当前水位", `${system.value.level} m`],
        ["累计降雨（24 h）", `${system.value.rain} mm`],
      ],
      [
        ["监测断面", system.value.sites[4]],
        ["溶解氧", "6.2 mg/L"],
        ["氨氮", "0.32 mg/L"],
      ],
      [
        ["下游断面", system.value.sites[2]],
        ["生态流量目标", "22 m³/s"],
        ["当前断面流量", `${stations.value[2][2]} m³/s`],
      ],
    ][state.metric],
);
const stationFacts = computed(() => {
  const i = stationIndex.value;
  const values =
    i < 3
      ? [
          ["水位", `${stations.value[i][1]} m`],
          ["流量", `${stations.value[i][2]} m³/s`],
          ["状态", i ? "正常" : "超警"],
        ]
      : i === 3
        ? [
            ["1 小时降雨量", `${(system.value.rain * 0.53).toFixed(1)} mm`],
            ["24 小时降雨量", `${system.value.rain} mm`],
          ]
        : [
            ["溶解氧", "6.2 mg/L"],
            ["氨氮", "0.32 mg/L"],
            ["溶解氧变化", "−0.8 mg/L"],
          ];
  return [["示例时点", "06月18日 14:00"], ...values];
});
const dialogTitle = computed(
  () =>
    ({
      about: "三江观澜 · 数据说明",
      systems: "切换示范河段",
      record: "现场核查记录",
      station: system.value.sites[stationIndex.value],
    })[dialogType.value] || "",
);

let bridge, playbackTimer, toastTimer;
function toast(message) {
  toastText.value = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toastText.value = "";
  }, 3000);
}
function scene(action, payload = {}) {
  const sent = bridge?.send(action, payload);
  if (!sent) toast("UE 场景未连接，请连接后重试");
  return sent;
}
// 发送成功只表示请求到达通道，执行结果以 UE 回执为准。
function controlScene(action, payload, label) {
  if (scene(action, payload)) toast(`已发送${label}请求`);
}
function sceneState() {
  return {
    page: state.page,
    systemIndex: state.system,
    systemName: system.value.name,
    river: system.value.river,
    view: "map",
    metric: state.metric,
    focus: state.focus,
    cycleStep: state.step,
    layers: Object.fromEntries(layerIds.map((id, i) => [id, state.visible[i]])),
    flood: {
      scenario: state.scenario,
      rainfall: [60, 100, 150][state.scenario],
      hour: state.hour,
      playing: state.playing,
      speed: state.speed,
      compare: state.compare,
      split: state.split,
      point: state.point,
    },
  };
}
function syncScene() {
  bridge?.send("scene.sync", sceneState());
}
function receive(message) {
  const payload = message.payload || {};
  if (typeof payload !== "object" || Array.isArray(payload)) return;
  if (message.action === "scene.ready") {
    sceneReady.value = true;
    syncScene();
  } else if (
    message.action === "command.result" &&
    typeof payload.success === "boolean" &&
    typeof payload.message === "string"
  ) {
    toast(
      payload.success
        ? payload.message.slice(0, 200)
        : `操作未完成：${payload.message.slice(0, 180)}`,
    );
  } else if (
    message.action === "station.select" &&
    Number.isInteger(payload.index) &&
    payload.index >= 0 &&
    payload.index < 5
  ) {
    stationIndex.value = payload.index;
    openDialog("station");
  } else if (
    message.action === "scene.notice" &&
    typeof payload.message === "string"
  ) {
    toast(payload.message.slice(0, 200));
  } else if (message.action === "flood.result") {
    // Ignore delayed results from another river, scenario or frame.
    const sameFrame =
      payload.systemIndex === state.system &&
      payload.scenario === state.scenario &&
      payload.hour === state.hour;
    const valid =
      Array.isArray(payload.depths) &&
      payload.depths.length === 4 &&
      [payload.area, payload.max, ...payload.depths].every(
        (n) => typeof n === "number" && Number.isFinite(n) && n >= 0,
      );
    if (sameFrame && valid) {
      ueFlood.value = {
        ...payload,
        area: payload.area.toFixed(2),
        max: payload.max.toFixed(2),
      };
    }
  }
}
function stop() {
  clearTimeout(playbackTimer);
  state.playing = false;
}
function scheduleFrame() {
  clearTimeout(playbackTimer);
  playbackTimer = setTimeout(() => {
    if (!state.playing) return;
    state.hour = Math.min(12, state.hour + 1);
    if (state.hour === 12) stop();
    syncScene();
    if (state.playing) scheduleFrame();
  }, 1100 / state.speed);
}
function navigate(page) {
  stop();
  Object.assign(state, {
    page,
    clean: false,
    layers: false,
    point: -1,
    compare: false,
    split: 50,
  });
}
function changeHour(event) {
  stop();
  state.hour = Number(event.target.value);
  syncScene();
}
function sampleDepth(index) {
  return ueFlood.value
    ? ueFlood.value.depths[index].toFixed(2)
    : getDepth(inspectionPoints[index], flood.value.intensity).toFixed(2);
}
async function openDialog(type) {
  dialogType.value = type;
  await nextTick();
  if (dialog.value?.isConnected && !dialog.value.open) dialog.value.showModal();
}
function closeDialog() {
  dialog.value?.close();
  dialogType.value = "";
}
function saveRecord() {
  checks[checkKey()] = recordResult.value;
  try {
    localStorage.setItem("sanjiang-check-v1", JSON.stringify(checks));
    toast("核查记录已保存至本机");
  } catch {
    toast("本地存储不可用，记录仅在本次页面中生效");
  }
  closeDialog();
}
function exportData() {
  const data = {
    说明: "课题5.2 · 专题三，监测数据为演示样例，不可用于实际调度",
    时点: "06-18 14:00",
    水系: system.value.name,
    河段: system.value.river,
    场景: "Unreal Engine",
    水雨情: {
      水位: system.value.level,
      流量: system.value.flow,
      降雨: system.value.rain,
    },
    水环境: { 优良率: system.value.quality, 溶解氧: 6.2, 氨氮: 0.32 },
    水生态: { 达标率: system.value.ecology },
    淹没分析: {
      来源: ueFlood.value ? "UE 场景回传" : "内置演示样例",
      情景: scenarios[state.scenario],
      小时: state.hour,
      面积: flood.value.area,
      最大水深: flood.value.max,
      采样点: inspectionPoints.map((p, i) => ({
        名称: p[0],
        水深: sampleDepth(i),
      })),
    },
    预警: alerts.value.map((a, i) => ({
      类型: a[0],
      站点: a[1],
      变化: a[2],
      时间: a[3],
      核查: checks[`${state.system}-${i}`] || "待核查",
    })),
  };
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = `三江观澜-${system.value.name}水系演示数据.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch {
    toast("当前窗口不支持全屏");
  }
}
function action(command) {
  const [name, arg] = command.split(":");
  const index = Number(arg);
  if (dialog.value?.open) closeDialog();
  switch (name) {
    case "page":
      navigate(arg);
      break;
    case "system":
      state.system = index;
      state.layers = false;
      state.point = -1;
      break;
    case "select":
      openDialog("systems");
      return;
    case "about":
      openDialog("about");
      return;
    case "period":
      state.period = state.period === 24 ? 12 : 24;
      return;
    case "step":
      state.step = index;
      break;
    case "metric":
      navigate("work");
      state.metric = index;
      break;
    case "alert":
      navigate("risk");
      state.focus = index;
      break;
    case "station":
      stationIndex.value = index;
      openDialog("station");
      scene("scene.focusStation", {
        systemIndex: state.system,
        index,
        name: system.value.sites[index],
      });
      return;
    case "record":
      recordResult.value = record.value || results[0];
      openDialog("record");
      return;
    case "export":
      exportData();
      return;
    case "scenario":
      state.scenario = index;
      break;
    case "point":
      state.point = state.point === index ? -1 : index;
      break;
    case "compare":
      state.compare = !state.compare;
      state.split = 50;
      break;
    case "peak":
      stop();
      state.hour = 8;
      break;
    case "restart":
      stop();
      state.hour = 0;
      break;
    case "speed":
      state.speed = state.speed === 4 ? 1 : state.speed * 2;
      if (state.playing) scheduleFrame();
      break;
    case "play":
      if (state.playing) stop();
      else {
        if (state.hour === 12) state.hour = 0;
        state.playing = true;
        scheduleFrame();
      }
      break;
    case "layers":
      state.layers = !state.layers;
      return;
    case "layer":
      state.visible[index] = !state.visible[index];
      break;
    case "clean":
      state.clean = !state.clean;
      return;
    case "reset":
      scene("scene.reset", { systemIndex: state.system, view: "map" });
      return;
    case "zoom":
      scene("scene.zoom", { delta: index });
      return;
    case "fullscreen":
      toggleFullscreen();
      return;
  }
  syncScene();
  if (connection.value !== "online") toast("UE 场景未连接，操作已保留在界面中");
}
function onKeydown(event) {
  if (dialog.value?.open || event.target.closest("input, textarea, select"))
    return;
  if (event.key === "Escape") {
    if (state.layers) state.layers = false;
    else if (state.clean) state.clean = false;
    else action("page:home");
  }
}
function updateFullscreen() {
  fullscreen.value = Boolean(document.fullscreenElement);
}
watch(
  () => `${state.system}/${state.scenario}/${state.hour}`,
  () => {
    ueFlood.value = null;
  },
  { flush: "sync" },
);
onMounted(() => {
  try {
    const saved = JSON.parse(localStorage.getItem("sanjiang-check-v1"));
    if (saved && typeof saved === "object")
      Object.entries(saved).forEach(([key, value]) => {
        if (/^[0-2]-[0-2]$/.test(key) && results.includes(value))
          checks[key] = value;
      });
  } catch {
    /* A blocked or invalid local store must not prevent the dashboard opening. */
  }
  bridge = createUeBridge(receive, (status) => {
    connection.value = status;
    if (status !== "online") sceneReady.value = false;
    else nextTick(syncScene);
  });
  document.addEventListener("keydown", onKeydown);
  document.addEventListener("fullscreenchange", updateFullscreen);
});
onBeforeUnmount(() => {
  stop();
  clearTimeout(toastTimer);
  bridge?.dispose();
  document.removeEventListener("keydown", onKeydown);
  document.removeEventListener("fullscreenchange", updateFullscreen);
});
</script>

<template>
  <header>
    <button
      class="brand"
      aria-label="三江观澜首页"
      @click="action('page:home')"
    >
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <path
          d="M6 45 19 16l13 22L44 9l14 36"
          fill="none"
          stroke="#65dfff"
          stroke-width="3"
        />
        <path
          d="M6 48q9-8 18 0t18 0t18 0M6 56q9-8 18 0t18 0t18 0"
          fill="none"
          stroke="#4bdcde"
          stroke-width="3"
        />
      </svg>
      <div><strong>三江观澜</strong><span>郴州水域数字孪生管理平台</span></div>
    </button>
    <nav id="nav" aria-label="主导航">
      <button
        v-for="[key, label, icon] in pages"
        :key="key"
        :class="{ current: state.page === key }"
        :aria-current="state.page === key ? 'page' : undefined"
        @click="action(`page:${key}`)"
      >
        <AppIcon :name="icon" />{{ label }}
      </button>
    </nav>
    <div id="utility">
      <button class="demo" @click="action('about')"><i />演示数据</button
      ><span class="date">06月18日 <b>14:00</b></span
      ><button
        class="tool"
        :aria-label="fullscreen ? '退出全屏' : '全屏显示'"
        @click="action('fullscreen')"
      >
        <AppIcon :name="fullscreen ? 'Minimize' : 'Maximize'" />
      </button>
    </div>
  </header>

  <main id="stage" :class="[state.page, { clean: state.clean }]">
    <!-- The transparent area belongs to the native UE viewport. No image or map canvas is rendered here. -->
    <div id="hud">
      <button class="place glass" @click="action('select')">
        <AppIcon name="MapPin" :size="17" />{{ system.name }}水系<AppIcon
          name="ChevronRight"
          :size="14"
        />{{ system.river }}示范段<AppIcon name="ChevronDown" :size="15" />
      </button>
      <span class="caption" :class="{ good: sceneReady }" role="status"
        >{{ connectionText }} · 流域场景</span
      >
    </div>

    <aside
      v-show="!state.clean"
      id="left"
      class="rail"
      aria-label="左侧业务面板"
    >
      <SystemPanel
        v-if="!['cycle', 'flood'].includes(state.page)"
        :system-index="state.system"
        @action="action"
      />
      <HydroPanel
        v-if="['home', 'data'].includes(state.page)"
        :system-index="state.system"
        :period="state.period"
        @action="action"
      />
      <BusinessPanel
        v-if="state.page === 'work'"
        :system-index="state.system"
        :metric="state.metric"
        active
        @action="action"
      />
      <AlertsPanel
        v-if="state.page === 'risk'"
        :system-index="state.system"
        :focus="state.focus"
        :checks="checks"
        active
        @action="action"
      />

      <DashboardPanel
        v-if="state.page === 'cycle'"
        title="水循环过程"
        icon="RefreshCcw"
        badge="过程示意"
        class="steps"
      >
        <div class="body steps">
          <button
            v-for="([title, icon, detail, label], i) in cycleSteps"
            :key="title"
            class="step"
            :class="{ chosen: state.step === i }"
            @click="action(`step:${i}`)"
          >
            <AppIcon :name="icon" :size="20" /><span
              >{{ title }}<small>{{ label }}</small></span
            ><b>{{
              [system.rain + " mm", "32.6%", system.flow + " m³/s", "2.7 mm"][i]
            }}</b>
          </button>
          <p class="note">{{ cycleSteps[state.step][2] }}</p>
          <button
            class="primary"
            @click="action(`step:${(state.step + 1) % 4}`)"
          >
            下一环节<AppIcon name="ArrowRight" />
          </button>
        </div>
      </DashboardPanel>

      <DashboardPanel
        v-if="state.page === 'flood'"
        title="淹没情景"
        icon="Waves"
        :badge="ueFlood ? 'UE 分析结果' : '模拟推演'"
      >
        <div class="body">
          <div class="scenarios">
            <button
              v-for="(name, i) in scenarios"
              :key="name"
              :class="{ chosen: state.scenario === i }"
              @click="action(`scenario:${i}`)"
            >
              {{ name }}<small>{{ [60, 100, 150][i] }} mm</small>
            </button>
          </div>
          <p class="note">
            按 12 小时累计降雨设定情景。{{
              ueFlood
                ? "当前结果由 UE 场景回传。"
                : "当前统计为预设演示值，仅供交互体验。"
            }}
          </p>
          <div class="stats">
            <div>
              <span>淹没面积</span><b class="num">{{ flood.area }}</b
              ><small>km²</small>
            </div>
            <div>
              <span>最大水深</span><b class="num">{{ flood.max }}</b
              ><small>m</small>
            </div>
          </div>
          <button
            class="ghost"
            :class="{ chosen: state.compare }"
            @click="action('compare')"
          >
            <AppIcon name="Columns2" />{{
              state.compare ? "退出卷帘对比" : "卷帘对比"
            }}</button
          ><label v-if="state.compare" class="compare-control"
            >UE 场景对比分界 {{ state.split }}%<input
              v-model.number="state.split"
              type="range"
              min="10"
              max="90"
              aria-label="UE 场景对比分界"
              @input="syncScene" /></label
          ><button class="ghost" @click="action('peak')">跳至峰值　+8 h</button>
        </div>
      </DashboardPanel>
      <button
        v-if="state.page === 'cycle'"
        class="flood-link"
        @click="action('page:flood')"
      >
        <div><AppIcon name="Waves" :size="24" />淹没分析</div>
        <span>情景推演<AppIcon name="ArrowRight" /></span>
      </button>
    </aside>

    <aside
      v-show="!state.clean"
      id="right"
      class="rail"
      aria-label="右侧业务面板"
    >
      <template v-if="state.page === 'home'"
        ><BusinessPanel
          :system-index="state.system"
          :metric="state.metric"
          @action="action" /><AlertsPanel
          :system-index="state.system"
          :focus="state.focus"
          :checks="checks"
          @action="action"
      /></template>
      <template v-if="state.page === 'cycle'"
        ><SystemPanel
          :system-index="state.system"
          @action="action" /><HydroPanel
          :system-index="state.system"
          :period="state.period"
          @action="action"
      /></template>

      <DashboardPanel
        v-if="state.page === 'work'"
        :title="metric[0] + '分析'"
        :icon="metric[3]"
        badge="模拟监测"
      >
        <div class="body">
          <div class="big-value">
            <span>{{ metric[1] }}</span
            ><b class="num">{{ metricValue }}</b
            ><small>{{ metric[2] }}</small>
          </div>
          <div class="facts">
            <div v-for="[key, value] in workFacts" :key="key">
              <span>{{ key }}</span
              ><strong>{{ value }}</strong>
            </div>
          </div>
          <p class="note">{{ metric[5] }}</p>
          <button
            class="primary"
            @click="action(`station:${[0, 4, 2][state.metric]}`)"
          >
            查看监测点<AppIcon name="MapPin" />
          </button>
        </div>
      </DashboardPanel>

      <DashboardPanel
        v-if="state.page === 'risk'"
        title="预警核查"
        icon="ClipboardCheck"
        :badge="record ? '已核查' : '待核查'"
        :badge-class="record ? 'good' : 'orange'"
      >
        <div class="body">
          <h3>{{ alerts[state.focus][1] }} · {{ alerts[state.focus][0] }}</h3>
          <div class="facts">
            <div>
              <span>记录时间</span
              ><strong>06月18日 {{ alerts[state.focus][3] }}</strong>
            </div>
            <div>
              <span>监测信号</span><strong>{{ alerts[state.focus][2] }}</strong>
            </div>
            <div>
              <span>所属水系</span><strong>{{ system.name }}水系</strong>
            </div>
          </div>
          <p class="note">{{ alerts[state.focus][6] }}</p>
          <p v-if="record" class="note">核查记录　{{ record }}</p>
          <button class="primary" @click="action('record')">
            {{ record ? "编辑核查记录" : "填写核查记录" }}
          </button>
        </div>
      </DashboardPanel>

      <DashboardPanel
        v-if="state.page === 'data'"
        title="系统数据"
        icon="Database"
        badge="本地示例"
      >
        <div class="body">
          <div class="facts">
            <div>
              <span>空间场景</span><strong>Unreal Engine 原生场景</strong>
            </div>
            <div>
              <span>场景通道</span><strong>{{ connectionText }}</strong>
            </div>
            <div>
              <span>水雨情</span><strong>{{ system.sites[0] }}</strong>
            </div>
            <div>
              <span>水质断面</span><strong>{{ system.sites[4] }}</strong>
            </div>
            <div><span>示例时点</span><strong>06月18日 14:00</strong></div>
            <div><span>淹没情景</span><strong>3 组 · 每组 13 帧</strong></div>
            <div>
              <span>本水系核查记录</span><strong>{{ checkCount }} 条</strong>
            </div>
          </div>
          <p class="note">
            监测值为内置样例，未连接实时站网。核查记录保存在本机浏览器中。
          </p>
          <button class="primary" @click="action('export')">
            导出演示数据<AppIcon name="Download" /></button
          ><button class="ghost" @click="action('about')">查看数据说明</button>
        </div>
      </DashboardPanel>

      <DashboardPanel
        v-if="state.page === 'flood'"
        title="水深查询"
        icon="WavesLadder"
        :badge="ueFlood ? 'UE 场景采样' : '4 个示例点'"
      >
        <div class="body">
          <button
            v-for="(point, i) in inspectionPoints"
            :key="point[0]"
            class="sample"
            :class="{ chosen: state.point === i }"
            @click="action(`point:${i}`)"
          >
            <span>0{{ i + 1 }}</span
            >{{ point[0] }}<b>{{ sampleDepth(i) }} m</b>
          </button>
          <div class="depth-labels">
            <span
              v-for="(label, i) in ['0 – 0.5 m', '0.5 – 1.5 m', '> 1.5 m']"
              :key="label"
              ><i
                :style="{ background: ['#38e5f9', '#2485ff', '#8065ff'][i] }"
              />{{ label }}</span
            >
          </div>
          <p class="note">
            点选采样点，请求 UE 定位。{{
              ueFlood
                ? "水深由场景回传。"
                : "当前数值为演示水深，0 表示尚未受淹。"
            }}
          </p>
          <button class="primary" @click="action('page:risk')">
            查看预警与核查<AppIcon name="ShieldAlert" />
          </button>
        </div>
      </DashboardPanel>
      <button
        v-if="['home', 'work', 'risk'].includes(state.page)"
        class="flood-link"
        @click="action('page:flood')"
      >
        <div><AppIcon name="Waves" :size="24" />淹没分析</div>
        <span>情景推演<AppIcon name="ArrowRight" /></span>
      </button>
    </aside>

    <div id="controls">
      <!-- 关卡组独立于三大水系，序列操作复用 UE 当前序列控制器。 -->
      <section class="ue-controls glass" aria-label="UE 场景与序列控制">
        <div class="ue-control-row" role="group" aria-label="概念场景控制">
          <b>场景</b>
          <button
            v-for="(label, index) in conceptLevels"
            :key="label"
            class="sub"
            @click="controlScene('level.load', { index }, `加载${label}`)"
          >
            {{ label }}
          </button>
          <button
            class="sub"
            @click="controlScene('level.unload', {}, '卸载当前场景')"
          >
            卸载
          </button>
        </div>
        <div class="ue-control-row" role="group" aria-label="当前序列控制">
          <b>序列</b>
          <button
            v-for="[command, label] in sequenceCommands"
            :key="command"
            class="sub"
            @click="controlScene(`sequence.${command}`, {}, `${label}序列`)"
          >
            {{ label }}
          </button>
        </div>
      </section>
      <div class="maptools">
        <button
          class="tool"
          :aria-label="state.clean ? '展开面板' : '收起面板'"
          :title="state.clean ? '展开面板' : '收起面板'"
          @click="action('clean')"
        >
          <AppIcon :name="state.clean ? 'PanelRightOpen' : 'PanelRightClose'" />
        </button>
        <button
          class="tool"
          aria-label="图层管理"
          title="图层管理"
          :aria-expanded="state.layers"
          @click="action('layers')"
        >
          <AppIcon name="Layers" />
        </button>
        <button
          class="tool"
          aria-label="复位视角"
          title="复位视角"
          @click="action('reset')"
        >
          <AppIcon name="LocateFixed" />
        </button>
        <button
          class="tool"
          aria-label="放大"
          title="放大"
          @click="action('zoom:1')"
        >
          <AppIcon name="Plus" />
        </button>
        <button
          class="tool"
          aria-label="缩小"
          title="缩小"
          @click="action('zoom:-1')"
        >
          <AppIcon name="Minus" />
        </button>
        <div v-if="state.layers" class="glass layer-menu">
          <b>图层管理</b
          ><button
            v-for="(label, i) in layerLabels"
            :key="label"
            :aria-pressed="state.visible[i]"
            @click="action(`layer:${i}`)"
          >
            {{ label
            }}<AppIcon :name="state.visible[i] ? 'Eye' : 'EyeOff'" :size="16" />
          </button>
        </div>
      </div>
    </div>

    <div v-if="floodView" id="dock">
      <div class="timeline glass">
        <div class="playback">
          <button
            class="tool"
            :aria-label="state.playing ? '暂停推演' : '播放推演'"
            @click="action('play')"
          >
            <AppIcon :name="state.playing ? 'Pause' : 'Play'" /></button
          ><strong>+{{ state.hour }} h</strong><span>推演时间</span
          ><button class="sub" @click="action('speed')">
            {{ state.speed }}×</button
          ><button
            class="tool"
            aria-label="重置推演"
            @click="action('restart')"
          >
            <AppIcon name="RotateCcw" />
          </button>
        </div>
        <input
          id="hour"
          type="range"
          min="0"
          max="12"
          :value="state.hour"
          :style="{ '--progress': `${(state.hour / 12) * 100}%` }"
          aria-label="推演时间（小时）"
          @input="changeHour"
        />
        <div class="ticks">
          <span v-for="hour in [0, 3, 6, 9, 12]" :key="hour"
            >+{{ hour }} h</span
          >
        </div>
      </div>
    </div>
  </main>

  <dialog
    id="detail"
    ref="dialog"
    @click="
      (event) => {
        if (event.target === dialog) closeDialog();
      }
    "
    @cancel="dialogType = ''"
    @close="dialogType = ''"
  >
    <div class="section-head">
      <h2>{{ dialogTitle }}</h2>
      <button class="tool" aria-label="关闭" @click="closeDialog">
        <AppIcon name="X" />
      </button>
    </div>
    <div class="body">
      <template v-if="dialogType === 'systems'"
        ><button
          v-for="(item, i) in systems"
          :key="item.name"
          class="sample"
          :class="{ chosen: state.system === i }"
          @click="action(`system:${i}`)"
        >
          {{ item.basin }}流域 · {{ item.name }}水系<b>{{ item.river }}</b>
        </button>
        <p class="note">河段切换交由 UE 场景处理。</p></template
      >
      <template v-if="dialogType === 'station'"
        ><span class="badge">{{ system.name }}水系 · 演示数据</span>
        <div class="facts">
          <div v-for="[key, value] in stationFacts" :key="key">
            <span>{{ key }}</span
            ><strong>{{ value }}</strong>
          </div>
        </div>
        <button
          v-if="stationIndex === 0"
          class="primary"
          @click="action('page:flood')"
        >
          进入淹没分析<AppIcon name="Waves" /></button
        ><button
          class="ghost"
          @click="
            action(
              stationIndex === 0 || stationIndex >= 3
                ? `alert:${stationIndex === 0 ? 0 : stationIndex - 2}`
                : 'metric:0',
            )
          "
        >
          {{
            stationIndex === 0 || stationIndex >= 3
              ? "核查相关预警"
              : "查看水资源分析"
          }}
        </button></template
      >
      <template v-if="dialogType === 'record'"
        ><h3>{{ alerts[state.focus][1] }} · {{ alerts[state.focus][0] }}</h3>
        <div class="choices">
          <label v-for="result in results" :key="result"
            ><input
              v-model="recordResult"
              type="radio"
              name="check"
              :value="result"
            />{{ result }}</label
          >
        </div>
        <p class="note">
          记录仅保存在本机，用于演示核查流程，不会解除预警或下发调度指令。
        </p>
        <button class="primary" @click="saveRecord">
          保存核查记录<AppIcon name="Check" /></button
      ></template>
      <template v-if="dialogType === 'about'"
        ><span class="badge">课题 5.2 · 专题三</span>
        <p class="note">
          郴州地跨长江、珠江两大流域，涉及湘江、赣江、北江三大水系。三水业务按水资源、水环境、水生态组织。
        </p>
        <p class="note">
          地图由 UE
          原生场景显示。网页只显示业务面板、工具栏和时间轴，场景视角、图层、淹没和对比效果均交由
          UE 实现。
        </p>
        <p class="note">
          监测值和预警为内置演示样例；淹没结果未收到 UE
          回传前采用示例统计，不可用于实际预报或调度。
        </p>
        <button class="primary" @click="action('page:data')">
          查看系统数据<AppIcon name="Database" /></button
      ></template>
    </div>
  </dialog>
  <div id="toast" :class="{ show: toastText }" role="status">
    {{ toastText }}
  </div>
</template>

<style scoped>
.ue-controls {
  position: absolute;
  top: calc(var(--outer) + 3.7rem);
  left: 50%;
  transform: translateX(-50%);
  width: max-content;
  max-width: max(270px, calc(100% - 2 * var(--rail) - 4 * var(--outer)));
  padding: 0.45rem 0.6rem;
  border-radius: 8px;
  pointer-events: auto;
}
.ue-control-row {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 0.2rem;
}
.ue-control-row + .ue-control-row {
  margin-top: 0.3rem;
  padding-top: 0.3rem;
  border-top: 1px solid var(--line);
}
.ue-control-row b {
  margin-right: 0.25rem;
  color: var(--cyan);
  font-size: var(--small);
}
.ue-control-row .sub {
  justify-content: center;
  min-height: 2rem;
  padding: 0.2rem 0.4rem;
  border: 1px solid var(--line);
  border-radius: 5px;
  white-space: nowrap;
}
.ue-control-row .sub:hover {
  color: var(--ink);
  background: #1675a344;
}
@media (max-width: 980px) {
  .ue-controls {
    top: 3.9rem;
    max-width: calc(100% - 24px);
  }
}
</style>
