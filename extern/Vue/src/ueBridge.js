const managedNamespaces = new WeakSet();
let messageSequence = 0;

// 使用本工程 DasWebViewManager 已绑定的 UObject，不依赖外部串流库。
export function createUeBridge(onMessage = () => {}, onStatus = () => {}) {
  const host = typeof window === "undefined" ? null : window;
  let disposed = false;
  let status;
  let lastTransport = null;
  let readySent = false;

  function setStatus(nextStatus) {
    if (disposed || status === nextStatus) return;
    status = nextStatus;
    onStatus(nextStatus);
  }

  function findTransport() {
    const owner = host?.ue?.daswebbridge;
    return typeof owner?.onmessage === "function"
      ? { owner, method: owner.onmessage }
      : null;
  }

  function send(action, payload = {}) {
    if (disposed) return false;
    const transport = findTransport();
    if (!transport) {
      setStatus("offline");
      return false;
    }

    if (typeof action !== "string" || !action.trim()) {
      setStatus("error");
      return false;
    }

    try {
      const message = JSON.stringify({
        source: "sanjiang-vue",
        version: 1,
        id: `sanjiang-${Date.now()}-${++messageSequence}`,
        action,
        payload,
      });
      const result = transport.method.call(transport.owner, message);
      // UObject 调用可能返回 Promise；失败不能被误报为已完成场景操作。
      Promise.resolve(result).catch(() => {
        if (disposed) return;
        readySent = false;
        setStatus("error");
      });
      setStatus("online");
      return true;
    } catch {
      readySent = false;
      setStatus("error");
      return false;
    }
  }

  function receive(message) {
    if (disposed) return false;
    let parsed = message;
    try {
      if (typeof parsed === "string") parsed = JSON.parse(parsed);
    } catch {
      setStatus("error");
      return false;
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      setStatus("error");
      return false;
    }
    try {
      onMessage(parsed);
      return true;
    } catch {
      setStatus("error");
      return false;
    }
  }

  const hadNamespace = host ? Object.hasOwn(host, "SanjiangUE") : false;
  const previousNamespace = host?.SanjiangUE;
  const restorePrevious =
    previousNamespace &&
    typeof previousNamespace === "object" &&
    managedNamespaces.has(previousNamespace)
      ? false
      : hadNamespace;
  const namespace = {
    ...(previousNamespace && typeof previousNamespace === "object"
      ? previousNamespace
      : {}),
    receive,
  };
  managedNamespaces.add(namespace);
  if (host) host.SanjiangUE = namespace;

  function refreshConnection() {
    if (disposed) return;
    const transport = findTransport();
    if (!transport) {
      lastTransport = null;
      readySent = false;
      setStatus("offline");
      return;
    }
    if (
      lastTransport?.owner !== transport.owner ||
      lastTransport?.method !== transport.method
    ) {
      if (lastTransport) setStatus("offline");
      lastTransport = transport;
      readySent = false;
    }
    setStatus("online");
    if (!readySent) readySent = send("app.ready", {});
  }

  const timer = host ? host.setInterval(refreshConnection, 1000) : null;
  // 推迟首次通知，使调用方可以先保存返回的 bridge 引用。
  Promise.resolve().then(refreshConnection);

  return {
    send,
    dispose() {
      if (disposed) return;
      disposed = true;
      if (timer !== null) host.clearInterval(timer);
      // 旧实例卸载时不移除新实例注册的接收入口。
      if (host?.SanjiangUE === namespace) {
        if (restorePrevious) host.SanjiangUE = previousNamespace;
        else delete host.SanjiangUE;
      }
    },
  };
}
