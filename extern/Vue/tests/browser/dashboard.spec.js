import { test, expect } from "@playwright/test";

test("六页可用，地图区域透明且没有替代场景", async ({ page }) => {
  const errors = [];
  const externalRequests = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    if (!request.url().startsWith("http://127.0.0.1:4173/"))
      externalRequests.push(request.url());
  });
  await page.goto("/");
  await expect(page.locator("#hud")).toContainText("等待 UE 场景连接");
  const labels = [
    "流域总览",
    "水循环",
    "三水业务",
    "淹没分析",
    "风险防控",
    "系统数据",
  ];
  for (const label of labels) {
    await page
      .getByRole("navigation")
      .getByRole("button", { name: label, exact: true })
      .click();
    await expect(
      page
        .getByRole("navigation")
        .getByRole("button", { name: label, exact: true }),
    ).toHaveAttribute("aria-current", "page");
    await expect(page.locator("#left .panel").first()).toBeVisible();
    await expect(page.locator("#right .panel").first()).toBeVisible();
    await expect(
      page.locator(
        "img, canvas, video, iframe, #terrain, #basemap, #surface, #markers, #shade",
      ),
    ).toHaveCount(0);
    const transparent = await page.evaluate(() =>
      ["html", "body", "#app", "#stage"].every((selector) => {
        const style = getComputedStyle(document.querySelector(selector));
        return (
          style.backgroundColor === "rgba(0, 0, 0, 0)" &&
          style.backgroundImage === "none"
        );
      }),
    );
    expect(transparent).toBe(true);
  }
  expect(errors).toEqual([]);
  expect(externalRequests).toEqual([]);
});

test("核查记录按水系保存，重新加载保留且支持导出", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "风险防控", exact: true })
    .click();
  await page.getByRole("button", { name: "填写核查记录", exact: true }).click();
  await page
    .getByRole("radio", { name: "现场与记录有差异，需复测", exact: true })
    .check();
  await page.getByRole("button", { name: "保存核查记录", exact: true }).click();
  await expect(page.locator("#right")).toContainText(
    "核查记录　现场与记录有差异，需复测",
  );
  await page.reload();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "风险防控", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "编辑核查记录", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: /赣江水系.*长江流域/ }).click();
  await expect(
    page.getByRole("button", { name: "填写核查记录", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "系统数据", exact: true })
    .click();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "导出演示数据", exact: true }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("三江观澜-赣江水系演示数据.json");
});

test("UE 晚连接同步状态，回传结果校验，换帧拒绝过期结果", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "淹没分析", exact: true })
    .click();
  await page.getByRole("button", { name: /情景三/ }).click();
  await page.getByRole("button", { name: /跳至峰值/ }).click();
  await page.evaluate(() => {
    window.commands = [];
    window.ue = {
      daswebbridge: {
        onmessage: (message) => {
          window.commands.push(JSON.parse(message));
        },
      },
    };
  });
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.commands.some((m) => m.action === "app.ready"),
      ),
    )
    .toBe(true);
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.commands.some(
          (m) =>
            m.action === "scene.sync" &&
            m.payload.flood.hour === 8 &&
            m.payload.flood.scenario === 2,
        ),
      ),
    )
    .toBe(true);
  await expect(page.locator("#hud")).toContainText("等待场景");
  await page.evaluate(() =>
    window.SanjiangUE.receive({ action: "scene.ready", payload: {} }),
  );
  await expect(page.locator("#hud")).toContainText("UE 场景已就绪");
  for (const depths of [{}, 1, "bad", null]) {
    await page.evaluate(
      (depths) =>
        window.SanjiangUE.receive({
          action: "flood.result",
          payload: {
            systemIndex: 0,
            scenario: 2,
            hour: 8,
            area: 4,
            max: 2,
            depths,
          },
        }),
      depths,
    );
  }
  await page.evaluate(() =>
    window.SanjiangUE.receive({
      action: "flood.result",
      payload: {
        systemIndex: 0,
        scenario: 2,
        hour: 8,
        area: 4,
        max: 2,
        depths: [0, 1, 1.5, 2],
      },
    }),
  );
  await expect(page.locator("#left")).toContainText("UE 分析结果");
  await expect(page.locator("#right .sample").last()).toContainText("2.00 m");
  await page.locator("#hour").fill("7");
  await expect(page.locator("#left")).toContainText("模拟推演");
  await page.evaluate(() =>
    window.SanjiangUE.receive({
      action: "flood.result",
      payload: {
        systemIndex: 0,
        scenario: 2,
        hour: 8,
        area: 99,
        max: 99,
        depths: [99, 99, 99, 99],
      },
    }),
  );
  await expect(page.locator("#left")).not.toContainText("99.00");
  await page.getByRole("button", { name: "卷帘对比", exact: true }).click();
  await page
    .getByRole("slider", { name: "UE 场景对比分界", exact: true })
    .fill("65");
  await expect
    .poll(() => page.evaluate(() => window.commands.at(-1).payload.flood.split))
    .toBe(65);
  await page.getByRole("button", { name: "放大", exact: true }).click();
  await expect
    .poll(() => page.evaluate(() => window.commands.at(-1).action))
    .toBe("scene.zoom");
  await page.getByRole("button", { name: "重置推演", exact: true }).click();
  await page.getByRole("button", { name: "播放推演", exact: true }).click();
  await expect(page.locator(".playback strong")).toHaveText("+1 h", {
    timeout: 3000,
  });
  await page.getByRole("button", { name: "暂停推演", exact: true }).click();
  expect(errors).toEqual([]);
});

test("手机布局可操作、收起面板后保留透明场景", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: "图层管理", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "图层管理", exact: true }).click();
  await page.getByRole("button", { name: "雨量站", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "雨量站", exact: true }),
  ).toHaveAttribute("aria-pressed", "false");
  await page.getByRole("button", { name: "收起面板", exact: true }).click();
  await expect(page.locator("#left")).toBeHidden();
  await expect(
    page.getByRole("button", { name: "展开面板", exact: true }),
  ).toBeVisible();
  const stage = await page.locator("#stage").boundingBox();
  expect(stage.height).toBeGreaterThan(600);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
