import test from "node:test";
import assert from "node:assert/strict";
import { createUeBridge } from "../src/ueBridge.js";

// 不等待真实轮询，也不访问 Unreal 或用户浏览器。
function createHost(t, namespace) {
  const hadWindow = Object.hasOwn(globalThis, "window");
  const previousWindow = globalThis.window;
  const timers = new Map();
  let nextTimer = 0;
  const host = {
    setInterval(callback, delay) {
      assert.equal(delay, 1000);
      const id = ++nextTimer;
      timers.set(id, callback);
      return id;
    },
    clearInterval(id) {
      timers.delete(id);
    },
  };
  if (namespace !== undefined) host.SanjiangUE = namespace;
  globalThis.window = host;
  t.after(() => {
    if (hadWindow) globalThis.window = previousWindow;
    else delete globalThis.window;
  });
  return {
    host,
    timers,
    poll() {
      for (const callback of [...timers.values()]) callback();
    },
    connect(messages = []) {
      const owner = {
        onmessage(message) {
          assert.equal(this, owner);
          messages.push(JSON.parse(message));
        },
      };
      host.ue = { daswebbridge: owner };
      return { messages, owner };
    },
  };
}

async function flushPromises() {
  await Promise.resolve();
  await Promise.resolve();
}

test("离线不发送；晚注入桥后握手一次，重连后重新握手", async (t) => {
  const environment = createHost(t);
  const statuses = [];
  const bridge = createUeBridge(
    () => {},
    (status) => statuses.push(status),
  );
  t.after(() => bridge.dispose());
  await flushPromises();
  assert.deepEqual(statuses, ["offline"]);
  assert.equal(bridge.send("scene.reset"), false);
  const { messages } = environment.connect();
  environment.poll();
  assert.equal(messages.length, 1);
  assert.equal(messages[0].action, "app.ready");
  assert.deepEqual(messages[0].payload, {});
  assert.deepEqual(statuses, ["offline", "online"]);
  environment.poll();
  assert.equal(messages.length, 1);

  delete environment.host.ue;
  environment.poll();
  assert.equal(statuses.at(-1), "offline");
  environment.connect(messages);
  environment.poll();
  assert.equal(messages.length, 2);
  assert.equal(messages[1].action, "app.ready");
  assert.notEqual(messages[0].id, messages[1].id);
});

test("发送 JSON 信封、保留中文参数并拒绝不可序列化命令", async (t) => {
  const environment = createHost(t);
  const { messages } = environment.connect();
  const statuses = [];
  const bridge = createUeBridge(
    () => {},
    (status) => statuses.push(status),
  );
  t.after(() => bridge.dispose());
  await flushPromises();
  assert.equal(messages.shift().action, "app.ready");
  assert.equal(bridge.send("scene.system", { name: "湘江", index: 0 }), true);
  assert.equal(bridge.send("scene.reset"), true);
  assert.equal(messages[0].source, "sanjiang-vue");
  assert.equal(messages[0].version, 1);
  assert.match(messages[0].id, /^sanjiang-\d+-\d+$/);
  assert.equal(messages[0].action, "scene.system");
  assert.deepEqual(messages[0].payload, { name: "湘江", index: 0 });
  assert.deepEqual(messages[1].payload, {});
  assert.notEqual(messages[0].id, messages[1].id);
  assert.equal(bridge.send("  "), false);
  assert.equal(bridge.send(null), false);
  const circular = {};
  circular.self = circular;
  assert.equal(bridge.send("scene.sync", circular), false);
  assert.equal(messages.length, 2);
  assert.equal(statuses.at(-1), "error");
});

test("在线通道被替换时清除旧连接状态并重新握手", async (t) => {
  const environment = createHost(t);
  const { messages } = environment.connect();
  const statuses = [];
  const bridge = createUeBridge(
    () => {},
    (status) => statuses.push(status),
  );
  t.after(() => bridge.dispose());
  await flushPromises();
  environment.connect(messages);
  environment.poll();
  assert.deepEqual(statuses, ["online", "offline", "online"]);
  assert.equal(
    messages.filter((message) => message.action === "app.ready").length,
    2,
  );
});

test("业务接收异常转为错误状态，不穿透至宿主脚本", async (t) => {
  const { host } = createHost(t);
  const statuses = [];
  const bridge = createUeBridge(
    () => {
      throw new Error("Invalid business payload");
    },
    (status) => statuses.push(status),
  );
  t.after(() => bridge.dispose());
  await flushPromises();
  assert.equal(
    host.SanjiangUE.receive({ action: "flood.result", payload: {} }),
    false,
  );
  assert.equal(statuses.at(-1), "error");
});

test("回包支持对象与 JSON，拒绝损坏 JSON 和非对象值", async (t) => {
  const { host } = createHost(t);
  const messages = [];
  const statuses = [];
  const bridge = createUeBridge(
    (message) => messages.push(message),
    (status) => statuses.push(status),
  );
  t.after(() => bridge.dispose());
  await flushPromises();
  const objectMessage = { action: "scene.ready", payload: { river: "郴江" } };
  assert.equal(host.SanjiangUE.receive(objectMessage), true);
  assert.equal(
    host.SanjiangUE.receive(
      JSON.stringify({ action: "scene.result", payload: { depth: 1.2 } }),
    ),
    true,
  );
  assert.equal(messages[0], objectMessage);
  assert.deepEqual(messages[1], {
    action: "scene.result",
    payload: { depth: 1.2 },
  });
  for (const invalid of [
    "{",
    "null",
    "[]",
    "1",
    '"value"',
    null,
    undefined,
    [],
  ]) {
    assert.equal(host.SanjiangUE.receive(invalid), false);
  }
  assert.equal(messages.length, 2);
  assert.equal(statuses.at(-1), "error");
});

test("UObject Promise 失败报告 error，下一次轮询可重新握手", async (t) => {
  const environment = createHost(t);
  const { owner, messages } = environment.connect();
  const statuses = [];
  const bridge = createUeBridge(
    () => {},
    (status) => statuses.push(status),
  );
  t.after(() => bridge.dispose());
  await flushPromises();
  const successfulTransport = owner.onmessage;
  let rejectCommand = true;
  owner.onmessage = function (message) {
    if (rejectCommand && JSON.parse(message).action === "scene.zoom") {
      rejectCommand = false;
      return Promise.reject(new Error("UE disconnected"));
    }
    return successfulTransport.call(this, message);
  };
  assert.equal(bridge.send("scene.zoom", { delta: 1 }), true);
  await flushPromises();
  assert.equal(statuses.at(-1), "error");
  environment.poll();
  await flushPromises();
  assert.equal(statuses.at(-1), "online");
  assert.equal(messages.at(-1).action, "app.ready");
  assert.equal(
    messages.filter((message) => message.action === "app.ready").length,
    2,
  );
});

test("dispose 清理轮询与接收入口，销毁后不再收发或报告状态", async (t) => {
  const environment = createHost(t);
  const { messages } = environment.connect();
  const statuses = [];
  const incoming = [];
  const bridge = createUeBridge(
    (message) => incoming.push(message),
    (status) => statuses.push(status),
  );
  const receive = environment.host.SanjiangUE.receive;
  assert.equal(environment.timers.size, 1);
  bridge.dispose();
  bridge.dispose();
  await flushPromises();
  assert.equal(environment.timers.size, 0);
  assert.equal(Object.hasOwn(environment.host, "SanjiangUE"), false);
  assert.equal(bridge.send("scene.reset"), false);
  assert.equal(receive({ action: "scene.ready" }), false);
  environment.poll();
  assert.deepEqual(messages, []);
  assert.deepEqual(statuses, []);
  assert.deepEqual(incoming, []);
});

test("dispose 恢复原有 namespace，旧实例卸载不移除新实例入口", async (t) => {
  const original = { custom: true, receive: () => "original" };
  const environment = createHost(t, original);
  const first = createUeBridge();
  assert.equal(environment.host.SanjiangUE.custom, true);
  assert.notEqual(environment.host.SanjiangUE.receive, original.receive);
  first.dispose();
  assert.equal(environment.host.SanjiangUE, original);

  const second = createUeBridge();
  const third = createUeBridge();
  const newestNamespace = environment.host.SanjiangUE;
  second.dispose();
  assert.equal(environment.host.SanjiangUE, newestNamespace);
  third.dispose();
  await flushPromises();
  assert.equal(Object.hasOwn(environment.host, "SanjiangUE"), false);
  assert.equal(environment.timers.size, 0);
});
