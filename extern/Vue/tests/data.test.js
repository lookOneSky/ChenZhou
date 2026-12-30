import assert from "node:assert/strict";
import test from "node:test";
import {
  getDepth,
  getFloodStats,
  getHydroHistory,
  inspectionPoints,
  scenarios,
  systems,
} from "../src/data.js";

test("24 小时雨量守恒，12 小时视图使用同一序列的最近记录", () => {
  for (const system of systems) {
    const history = getHydroHistory(system, 24);
    assert.equal(history.length, 24);
    assert.equal(new Set(history.map((record) => record.hour)).size, 24);
    const rainfall = history.reduce((total, record) => total + record.rain, 0);
    assert.ok(
      Math.abs(rainfall - system.rain) < 1e-9,
      `${system.name}累计雨量不一致`,
    );
    assert.deepEqual(getHydroHistory(system, 12), history.slice(-12));
    assert.equal(history.at(-1).level, system.level);
    for (const record of history) {
      assert.ok(Number.isFinite(record.level));
      assert.ok(Number.isFinite(record.rain) && record.rain >= 0);
    }
  }
});

test("各水系、情景、时点的淹没结果有效，起点未淹没且第 8 小时达到峰值", () => {
  for (const system of systems) {
    for (let scenario = 0; scenario < scenarios.length; scenario++) {
      const start = getFloodStats(system, scenario, 0);
      const peak = getFloodStats(system, scenario, 8);
      assert.equal(start.intensity, 0);
      assert.equal(Number(start.area), 0);
      assert.equal(Number(start.max), 0);
      for (const point of inspectionPoints)
        assert.equal(getDepth(point, start.intensity), 0);

      for (let hour = 0; hour <= 12; hour++) {
        const stats = getFloodStats(system, scenario, hour);
        assert.ok(
          Number.isFinite(stats.intensity) &&
            stats.intensity >= 0 &&
            stats.intensity <= 1,
        );
        assert.ok(
          Number.isFinite(Number(stats.area)) && Number(stats.area) >= 0,
        );
        assert.ok(Number.isFinite(Number(stats.max)) && Number(stats.max) >= 0);
        assert.ok(
          stats.intensity <= peak.intensity,
          `${system.name}情景 ${scenario + 1}峰值时点错误`,
        );
        assert.ok(Number(stats.area) <= Number(peak.area));
        assert.ok(Number(stats.max) <= Number(peak.max));
        for (const point of inspectionPoints) {
          const depth = getDepth(point, stats.intensity);
          assert.ok(
            Number.isFinite(depth) &&
              depth >= 0 &&
              depth <= Number(stats.max) + 0.01,
          );
        }
      }
    }
  }
});

test("相同水系的降雨情景越强，峰值淹没面积与水深越大", () => {
  for (const system of systems) {
    const peaks = scenarios.map((_, scenario) =>
      getFloodStats(system, scenario, 8),
    );
    for (let index = 1; index < peaks.length; index++) {
      assert.ok(Number(peaks[index].area) > Number(peaks[index - 1].area));
      assert.ok(Number(peaks[index].max) > Number(peaks[index - 1].max));
    }
  }
});
