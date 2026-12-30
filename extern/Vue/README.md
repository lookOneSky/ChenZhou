# 三江观澜 Vue

原型 `../原型/三江观澜.html` 的 Vue 3 发布工程，使用 Vite 构建。

六个页面包括流域总览、水循环、三水业务、淹没分析、风险防控、系统数据。保留水系选择、水雨情曲线、站点详情、情景时间轴、倍速播放、采样点、核查记录和 JSON 导出。监测值为原型内置样例；UE 回传淹没结果时标明来源。

地图直接显示 UE 原生场景。页面背景透明，移除了原型的两张地图图片、固定坐标点位、水流、洪水 SVG 和全屏遮罩。独立浏览器中的中央区域为空，放入启用透明的 UE WebView 后显示下方场景。

## 生成并使用发布版

1. 首次使用先安装下文要求的 Node.js，双击 `Build.bat` 生成 `dist/`。构建产物不提交到 GitHub；生成后可直接部署到静态 HTTP 服务，无 CDN 依赖。
2. 本机安装 Python 3.10 或更新版本后，双击 `Start.bat`。
3. 打开 **http://10.100.5.49:18090/**（本机也可用 `http://127.0.0.1:18090/`）。启动窗口按 Ctrl+C 停止；`serve.json` 统一设置监听地址和固定端口。
4. 将 UE 的 `ADasWebViewManager.HtmlFilePath` 或项目根目录 `DasWebView.json` 中的 `webViewUrl` 指向该地址。配置示例见 [docs/DasWebView.json.example](docs/DasWebView.json.example)。

发布服务器只提供 `dist/`，默认监听 `0.0.0.0:18090`，允许局域网访问。`10.100.5.49` 是发布电脑的 IP，`49` 是 IP 最后一段；端口沿用 `18090`。更换电脑后修改 UE 网页地址，并确保系统防火墙允许该端口。相对资源路径支持部署在网站子目录；应通过 HTTP 加载页面。

`Start.bat`、`npm run dev` 和 `npm run preview` 启动前会按目标 TCP 监听端口查找并关闭占用进程，确认释放后再启动。Windows 使用内置 PowerShell；其他系统需要 `lsof`。无法关闭或释放端口时直接报错，端口不会自动递增。开发、预览与发布共用固定端口，同一时间运行一个模式；不要直接运行 `vite` 绕过启动清理。此操作会关闭占用端口的程序，请将 `serve.json` 中的端口专用于本项目。

## 开发和重新发布

需要 Node.js `^22.18.0 || >=24.12.0`。双击 `Build.bat` 会使用锁文件安装依赖并重建 `dist/`，也可以运行：

```powershell
npm ci
npm run dev
npm run build
```

开发和预览默认同样使用 `http://10.100.5.49:18090/`。构建后的全部发布文件在 `dist/`；`Start.bat` 用于启动发布版。`npm run preview` 用于临时检查构建；可通过 `npm run preview -- --port 4173` 显式指定其他固定端口。

## UE 交互

复用本工程已有的 `window.ue.daswebbridge.onmessage(JSON字符串)`，支持桥晚注入、断线和重新同步当前状态。UE 使用 `window.SanjiangUE.receive(...)` 回传。

页面已提供完整的场景选择状态、视角复位、图层、推演、对比、缩放和站点定位消息，场景固定为流域场景。**UE 端仍需按协议绑定实际业务；本次未修改关卡、蓝图和 UE 配置。** 通道可用与场景就绪分别显示，发送消息不会冒充场景执行完成。协议、回包示例、透明配置和原生输入穿透限制见 [docs/UE接入.md](docs/UE接入.md)。

核查记录按水系与预警编号保存在浏览器 `localStorage`，沿用 `sanjiang-check-v1` 键。预警不会因保存本地记录而被解除。没有实时站网数据时，应保持界面的演示数据标识。

## 验证

```powershell
python -B -m unittest discover -s tools -p test_serve.py
npm test
npm run build
npm run test:browser
```

浏览器测试在 Windows 上使用已安装的 Edge，以后台无头模式运行。其他环境先运行 `npx playwright install chromium`。覆盖六页导航、透明区域、无外部资源请求、记录持久化与导出、UE 晚连接、异常及过期结果、播放和移动端布局。

图标来自原型内嵌的 Lucide/Feather，许可与 Vue 许可见 [public/THIRD_PARTY_LICENSES.txt](public/THIRD_PARTY_LICENSES.txt)，随构建复制到发布目录。

构建方式参考 [Vue 官方快速开始](https://vuejs.org/guide/quick-start.html) 与 [Vite 静态发布文档](https://vite.dev/guide/static-deploy.html)。
