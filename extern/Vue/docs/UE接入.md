# UE 场景接入

页面中央保持透明，地图、地形、岸线、淹没效果与三维标记均由 UE 场景呈现。网页不加载原型中的地图图片，也不在 UE 上方绘制替代地图。浏览器单独预览时，中央留空属于正常状态。

## 本工程已有通道

已核对以下本地源码：

- `Plugins/DasUnreal/Source/DasUnrealCore/Private/Widget/DasWebViewManager.cpp`：`ADasWebViewManager` 创建 `/DasUnreal/UMG/UMG_DasWebBrowser`，在 URL 变化时绑定 `daswebbridge`；从 UE 项目根目录的 **`DasWebView.json`** 读取 **`webViewUrl`**，覆盖 Actor 的 `HtmlFilePath`。
- `Plugins/DasUnreal/Source/DasUnrealCore/Private/Widget/DasWebBridge.cpp`：网页调用 `window.ue.daswebbridge.onmessage(JSON字符串)`，UE 转入 `OnReceiveWebMessage`，再广播 `OnWebViewMessage`。
- `ADasWebViewManager::ExcuteJavaScript` 可执行网页脚本，用于回传业务数据。注意源码中的函数拼写为 `ExcuteJavaScript`。

本工程未发现 `window.ue.interface` 入口。Vue 桥仅使用已确认的 `daswebbridge`，未引入 Pixel Streaming 依赖。项目中的 `AndroidPixelStreamingInput::SendPixelStreamingResponse` 是 Android 兼容空实现，不能用来回传网页数据。

可在完整 UE 场景中放置或复用 `ADasWebViewManager`，通过 Actor 的 `HtmlFilePath` 设置发布地址；或者手工在 UE 项目根目录添加以下配置：

```json
{
  "webViewUrl": "http://10.100.5.49:18090/"
}
```

这里是配置示例，本次未创建或覆盖 UE 配置。地址必须是 UE 进程可访问的实际 Vue 发布地址。若部署于其他主机，应替换为相应局域网地址。

## Vue 桥接口

```js
import { createUeBridge } from './src/ueBridge.js'

const bridge = createUeBridge(
  message => { /* 使用 UE 的真实回包更新界面 */ },
  status => { /* online / offline / error */ },
)

bridge.send('scene.sync', { /* 当前界面的完整选择状态 */ })
// 组件卸载时：
bridge.dispose()
```

`send(action, payload)` 返回布尔值：`true` 表示已调用已存在的消息通道，场景是否执行成功仍以 UE 回包为准；通道不存在、参数无法序列化或调用同步失败时返回 `false`。异步调用失败会切换为 `error`。未连接命令不缓存，不会在重连后补发过期场景操作。界面应在状态转为 `online` 后主动发送最新 `scene.sync`。

桥每秒检查一次通道，支持 UE 晚注入及重新绑定。首次发现通道或通道重新绑定时发送 `app.ready`。首次状态通知延后到微任务，调用方可以先保存返回的桥引用。`online` 仅表示消息入口可调用，不能据此声称 UE 已加载指定地图或完成推演。

所有出站消息格式一致：

```json
{
  "source": "sanjiang-vue",
  "version": 1,
  "id": "sanjiang-时间戳-序号",
  "action": "scene.sync",
  "payload": {}
}
```

`id` 是网页生成的消息标识。当前页面按下述 `action` 与 `payload` 工作，UE 应使用相同字段；入站消息目前不按 `id` 关联结果，淹没结果按水系、情景与小时过滤。

## 握手与状态同步

1. 网页发现可调用的 `daswebbridge` 后发送 `app.ready`，`payload` 为 `{}`。页面也会在通道转为 `online` 时发送当前 `scene.sync`。
2. UE 初始化业务场景，能够处理网页指令后，通过 `ExcuteJavaScript` 回传 `scene.ready`：

   ```js
   window.SanjiangUE.receive({ action: 'scene.ready', payload: {} })
   ```

3. 网页显示“UE 场景已就绪”，并再次发送完整 `scene.sync`。UE 在就绪前收到的快照应按业务需求保留最新一份，就绪后应用。

`scene.ready` 表示一次场景握手，不应作为每条 `scene.sync` 的应答，否则会造成双方持续互发。通道断开、错误或重新绑定时，网页清除旧就绪状态；重新建立通道后重复握手。

`scene.sync.payload` 是完整选择状态，不是局部补丁。当前初始值示例：

```json
{
  "page": "home",
  "systemIndex": 0,
  "systemName": "湘江",
  "river": "郴江",
  "view": "map",
  "metric": 0,
  "focus": 0,
  "cycleStep": 0,
  "layers": {
    "stations": true,
    "rainfall": true,
    "quality": true,
    "flow": true
  },
  "flood": {
    "scenario": 1,
    "rainfall": 100,
    "hour": 6,
    "playing": false,
    "speed": 1,
    "compare": false,
    "split": 50,
    "point": -1
  }
}
```

上例全部字段均由 `App.vue` 的 `sceneState()` 发送，含义如下：

| 字段 | 类型与取值 |
| --- | --- |
| `page` | 字符串：`home` 流域总览、`cycle` 水循环、`work` 三水业务、`flood` 淹没分析、`risk` 风险防控、`data` 系统数据。 |
| `systemIndex` | 整数：`0` 湘江、`1` 赣江、`2` 北江。 |
| `systemName`、`river` | 字符串，与水系索引对应：湘江 / 郴江、赣江 / 集龙河、北江 / 武江。 |
| `view` | 固定字符串 `map`，表示流域场景；保留该字段以兼容 UE 接口。 |
| `metric` | 整数：`0` 水资源、`1` 水环境、`2` 水生态。 |
| `focus` | 整数：`0` 水位超警、`1` 短时强降雨、`2` 水质波动，对应当前水系的预警条目。 |
| `cycleStep` | 整数：`0` 降水、`1` 下渗、`2` 产汇流、`3` 蒸散发。 |
| `layers.stations` | 布尔值：水文站与水闸是否显示。 |
| `layers.rainfall` | 布尔值：雨量站是否显示。 |
| `layers.quality` | 布尔值：水质断面是否显示。 |
| `layers.flow` | 布尔值：水流方向是否显示。 |
| `flood.scenario` | 整数：`0` 情景一、`1` 情景二、`2` 情景三。 |
| `flood.rainfall` | 数值，单位 mm：12 小时累计降雨；三个情景依次为 `60`、`100`、`150`。 |
| `flood.hour` | 整数，范围 `0`–`12`，单位小时，相对推演起点的帧时刻。 |
| `flood.playing` | 布尔值：网页时间轴是否正在播放。网页每次推进小时都会发送新快照。 |
| `flood.speed` | 数值：`1`、`2`、`4`，网页播放倍率；网页帧间隔为 `1100 / speed` 毫秒，不代表真实水动力计算步长。 |
| `flood.compare` | 布尔值：是否显示 UE 中的卷帘对比。 |
| `flood.split` | 数值，范围 `10`–`90`，单位 %，UE 对比分界位置。 |
| `flood.point` | 整数：`-1` 表示未选择采样点，`0`–`3` 对应下文四个采样点。 |

## 其他网页指令

以下指令仍使用统一的 `{ source, version, id, action, payload }` 外层结构，表中列出每种 `payload` 的全部必填字段：

| `action` | `payload` 示例 | UE 处理要求 |
| --- | --- | --- |
| `scene.focusStation` | `{ "systemIndex": 0, "index": 0, "name": "郴州水文站" }` | 定位当前水系对应监测点。`systemIndex` 为 `0`–`2`；`index` 为 `0`–`4`；`name` 为 `src/data.js` 中该水系 `sites[index]` 的名称字符串。 |
| `scene.reset` | `{ "systemIndex": 0, "view": "map" }` | 复位指定水系的流域场景视角。`view` 固定为 `map`。 |
| `scene.zoom` | `{ "delta": 1 }` | `delta` 为数值 `1` 时放大，为 `-1` 时缩小；这是离散方向值，不是距离或缩放倍率。 |

站点索引固定为：`0` 主控水文站、`1` 上游站或闸、`2` 下游站或闸、`3` 雨量站、`4` 水质断面。实际站名随水系变化，见 `src/data.js` 的 `systems[].sites`。上述瞬时指令离线时返回失败，不会重连补发；持续选择状态则通过最新 `scene.sync` 恢复。

## UE 回包

UE 使用 `ExcuteJavaScript` 回传对象或 JSON 字符串：

```js
window.SanjiangUE.receive({
  action: 'flood.result',
  payload: {
    systemIndex: 0,
    scenario: 1,
    hour: 6,
    area: 1.72,
    max: 2.14,
    depths: [1.01, 0.66, 0.83, 1.49],
  },
})
```

上面仅展示消息形状，实际值应来自 UE 计算或采样。入站顶层必须为对象；JSON 字符串会先解析。当前页面处理以下四种回包，其他 `action` 不会更新界面：

| `action` | `payload` 必填字段 | 页面行为 |
| --- | --- | --- |
| `scene.ready` | 空对象 `{}`，无业务字段。 | 标记场景已就绪，并发送当前完整 `scene.sync`。 |
| `station.select` | `{ "index": 0 }`，`index` 为 `0`–`4` 的整数。 | 打开当前所选水系对应站点的详情弹窗。当前实现不读取回包的水系字段，UE 应只回报当前水系的站点选择。 |
| `scene.notice` | `{ "message": "场景操作完成" }`，`message` 为字符串。 | 显示提示文字，最多取前 200 个字符。 |
| `flood.result` | `systemIndex`、`scenario`、`hour`、`area`、`max`、`depths`，见下表。 | 用真实结果替换当前帧的演示统计与四个点水深。 |

`flood.result.payload` 全部字段要求：

| 字段 | 类型、单位与校验 |
| --- | --- |
| `systemIndex` | 数值整数，`0`–`2`；必须与当前界面水系索引严格相等。 |
| `scenario` | 数值整数，`0`–`2`；必须与当前情景索引严格相等。 |
| `hour` | 数值整数，`0`–`12`，单位小时；必须与当前时间轴小时严格相等。 |
| `area` | 有限且非负的数值，单位 km²；页面保留两位小数。 |
| `max` | 有限且非负的数值，单位 m，最大水深；页面保留两位小数。 |
| `depths` | 恰好含 4 个元素的数组；每个元素均为有限且非负的数值，单位 m，页面保留两位小数。 |

`depths` 的顺序固定为：

| 数组索引 / `flood.point` | 采样点 |
| --- | --- |
| `0` | 滨河街区 |
| `1` | 西岸低地 |
| `2` | 东岸居民区 |
| `3` | 沿河农田 |

UE 需为这些名称绑定实际场景中的采样位置，不应将原型像素坐标当成世界坐标。`0` m 表示该采样点尚未受淹。

回包中水系、情景或小时只要有一项不匹配，整帧结果即被忽略，防止延迟结果覆盖新选择。数值字符串（例如 `"6"` 或 `"1.72"`）、负值、非有限值、非数组 `depths` 或元素数量不等于 4 的结果均不会应用。切换水系、情景或小时时会清除上一帧 UE 结果，在收到匹配的有效回包前显示明确标注的内置演示统计。

接收入口拒绝非法 JSON、数组和非对象数据；页面业务处理异常会返回 `false` 并切换为 `error`。`dispose()` 清理检查定时器与当前实例注册的全局入口；旧实例卸载不会移除新实例入口。没有通道时状态为 `offline`，网页显示待连接，并保留 UE 场景区域透明。

## UE 侧需完成的业务接线

在 `OnWebViewMessage` 中解析 JSON，按 `action` 分派 `scene.sync`、视角、图层和推演操作，读取 `payload` 中的选择状态，然后更新真实 UE 场景。当前项目源码未发现与本 Vue 消息格式对应的业务分派；本次仅实现网页与已有 UObject 通道的衔接，未修改蓝图、关卡或引擎代码。不得仅凭网页按钮状态认为 UE 业务已执行。

## 透明与输入

`UMG_DasWebBrowser` 资产包含 `bSupportsTransparency` 字段。UE 中应确认浏览器实例启用透明支持，UMG 父容器没有不透明底色。网页 `html`、`body`、应用根容器及场景区域也必须保持透明。

网页透明区域使用 `pointer-events: none`，交互面板恢复 `pointer-events: auto`。这只控制网页内部命中，**不能单独保证 UE 原生鼠标穿透**。`UDasWebBrowser` 在 UE 5.8 默认使用 `SWebBrowser`；原 `SDasWebBrowser` 的透明像素命中检测依赖 `DAS_WITH_CUSTOM_BROWSER` 及对应定制引擎支持。若当前 UE 控件仍截获中央区域输入，需要在 UE 控件命中/输入路由或已验证的定制浏览器方案中处理，不能把整个 WebView 设为不可命中而同时要求网页按钮可用。
