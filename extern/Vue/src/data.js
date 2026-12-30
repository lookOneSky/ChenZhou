export const systems = [
  {
    name: "湘江",
    basin: "长江",
    river: "郴江",
    rivers: ["耒水", "郴江", "舂陵水", "永乐江"],
    sites: ["郴州水文站", "东街桥闸", "苏仙湖闸", "燕泉河雨量站", "同心河断面"],
    level: 128.36,
    flow: 286,
    rain: 68.4,
    quality: 96.8,
    ecology: 92.4,
    factor: 1,
  },
  {
    name: "赣江",
    basin: "长江",
    river: "集龙河",
    rivers: ["集龙河", "泉江"],
    sites: [
      "集龙河水文站",
      "上游水位站",
      "下游水位站",
      "集龙河雨量站",
      "集龙河断面",
    ],
    level: 423.18,
    flow: 98,
    rain: 52.6,
    quality: 94.2,
    ecology: 95.8,
    factor: 0.67,
  },
  {
    name: "北江",
    basin: "珠江",
    river: "武江",
    rivers: ["武江", "浈水"],
    sites: ["临武水文站", "上游水位站", "下游水位站", "武江雨量站", "武江断面"],
    level: 246.27,
    flow: 177,
    rain: 61.2,
    quality: 98.1,
    ecology: 93.6,
    factor: 0.86,
  },
];

export const pages = [
  ["home", "流域总览", "LayoutDashboard"],
  ["cycle", "水循环", "RefreshCcw"],
  ["work", "三水业务", "Layers3"],
  ["flood", "淹没分析", "Waves"],
  ["risk", "风险防控", "ShieldAlert"],
  ["data", "系统数据", "Database"],
];

export const business = [
  [
    "水资源",
    "河道流量",
    "m³/s",
    "Droplet",
    "#4bc7ff",
    "主控站过水流量，结合降雨与水位过程判断来水变化。",
  ],
  [
    "水环境",
    "水质优良率",
    "%",
    "FlaskConical",
    "#3de1ce",
    "本月优良断面占比。点选水质断面，核对溶解氧、氨氮及采样时间。",
  ],
  [
    "水生态",
    "生态流量达标率",
    "%",
    "Leaf",
    "#94e478",
    "本月生态流量达标时段占比。结合下游断面和岸带巡查记录，识别生态用水不足的时段。",
  ],
];

export const cycleSteps = [
  [
    "降水",
    "CloudRain",
    "降雨落到山地和城区，雨量站记录时段雨量。",
    "累计降雨（24 h）",
  ],
  [
    "下渗",
    "ArrowDown",
    "部分降雨进入土壤，补给地下水。土壤含水量会影响后续产流。",
    "土壤含水率",
  ],
  [
    "产汇流",
    "Waves",
    "坡面径流汇入支流、干流，河道水位和流量随之变化。",
    "主控站流量",
  ],
  [
    "蒸散发",
    "Wind",
    "水面蒸发和植被蒸腾将水分送回大气，参与下一轮水循环。",
    "日蒸散量",
  ],
];

export const scenarios = ["情景一", "情景二", "情景三"];

export const inspectionPoints = [
  ["滨河街区", 834, 388, 0.28, 2.708333333],
  ["西岸低地", 694, 468, 0.37, 2.738095238],
  ["东岸居民区", 1004, 454, 0.37, 2.777777778],
  ["沿河农田", 912, 608, 0.2, 3.25],
];

export const results = [
  "现场情况与示例相符",
  "现场与记录有差异，需复测",
  "无法确认，需补充资料",
];

export function getAlerts(system) {
  return [
    [
      "水位超警",
      system.sites[0],
      `超警戒水位 ${(system.level % 1).toFixed(2)} m`,
      "14:00",
      "Waves",
      "orange",
      "复核水位过程与测站记录，比对沿岸低地在不同降雨情景下的受淹顺序。",
    ],
    [
      "短时强降雨",
      system.sites[3],
      `1 小时降雨 ${(system.rain * 0.53).toFixed(1)} mm`,
      "13:45",
      "CloudRain",
      "yellow",
      "核对雨量站记录与周边站点的一致性，关注支流来水变化。",
    ],
    [
      "水质波动",
      system.sites[4],
      "溶解氧较上次下降 0.8 mg/L",
      "13:20",
      "FlaskConical",
      "blue",
      "比对上下游断面的同期采样记录，记录水色、气味和岸线异常。",
    ],
  ];
}

export function getStationRows(system) {
  return [0, 1, 2].map((index) => [
    system.sites[index],
    (system.level + [0, 1.52, -2.19][index]).toFixed(2),
    Math.round(system.flow * [1, 0.64, 1.03][index]),
  ]);
}

const rainWeights = [
  0, 0, 1, 2, 3, 1, 0, 0, 4, 6, 3, 5, 4, 2, 1, 6, 9, 4, 3, 5, 7, 13, 21, 33,
];
const levelDeltas = [
  1.76, 1.81, 1.68, 1.6, 1.54, 1.34, 1.36, 1.44, 1.42, 1.21, 1.05, 0.85, 0.92,
  0.97, 1.12, 1.04, 0.88, 0.68, 0.56, 0.61, 0.52, 0.35, 0.13, 0,
];
const floodIntensities = [
  0, 0.08, 0.17, 0.31, 0.47, 0.65, 0.81, 0.93, 1, 0.95, 0.85, 0.68, 0.52,
];

export function getHydroHistory(system, period = 24) {
  const totalWeight = rainWeights.reduce((total, value) => total + value, 0);
  return levelDeltas
    .map((delta, index) => ({
      hour: String((15 + index) % 24).padStart(2, "0") + ":00",
      level: system.level - delta,
      rain: (rainWeights[index] / totalWeight) * system.rain,
    }))
    .slice(-period);
}

export function getFloodStats(system, scenario, hour) {
  const intensity = floodIntensities[hour] * [0.52, 0.81, 1][scenario];
  return {
    intensity,
    area: (3.74 * intensity ** 1.2 * system.factor).toFixed(2),
    max: (3.25 * intensity).toFixed(2),
  };
}

export function getDepth(point, intensity) {
  return Math.max(0, (intensity - point[3]) * point[4]);
}
