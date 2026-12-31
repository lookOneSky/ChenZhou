# Windows 打包与 nDisplay 启动

双击 `PackWindow.bat` 打包 Win64 游戏，默认 Development。引擎沿用工程关联，也可通过 `UE_ENGINE_ROOT` 或 `--engine-root` 指定。需准备完整场景资源、对应 UE 和 C++ 工具链。

```bat
PackWindow.bat --dry-run --nopause
PackWindow.bat --nopause
PackWindow.bat --configuration debuggame --nopause
```

配置位于 `pack_window.json` 的 `windows` 对象。默认输出到 `D:/UEPack/郴州水利VR/Windows/年月日时分/`，同名版本追加序号。打包包括 `Content/MAP` 下的业务地图及其依赖，生成 Pak / IoStore，并保留现有归档。命令、日志和结果记录在 `Saved/PackagingLogs/Windows/版本/`；失败返回非零退出码，双击入口失败时保留窗口。`--dry-run` 只显示计划，不生成文件或运行 UE。

支持 Development 和 DebugGame。UE 5.8 的普通 Shipping 客户端忽略启动时的 `-ini:` 覆写，本脚本会拒绝该配置，避免生成无法按本入口启用 nDisplay 的包。

打包完成后，运行本次成品目录的 **`StartWindow.bat`**，自动启用 nDisplay。启动器与 `ChenZhou`、`Engine` 目录同级；兼容 UAT 直接归档到版本目录或放入 `Windows` 子目录的布局。可追加游戏启动参数。将包含启动器的整个成品目录复制到目标电脑即可使用，启动入口不依赖 Python 或编辑器。

启动器使用真实游戏 EXE，附带外部 `Config/nDisplay/FourSurface.ndisplay`，并设置 nDisplay 的 GameEngine、ViewportClient、PlayerInput、窗口尺寸和无边框显示；本入口关闭 HMD / XR 立体输出及 `bStartInVR`。直接双击游戏 EXE 不会附加这些 nDisplay 参数。

四路画面沿用 `Script/ndisplay/settings.json`，默认每路 **960×540**：

| 视口 | 总窗口内位置 `(x, y)` | 分辨率 |
| --- | --- | --- |
| 左侧 | `(0, 0)` | 960×540 |
| 正面 | `(1000, 0)` | 960×540 |
| 右侧 | `(2000, 0)` | 960×540 |
| 地面 | `(1000, 580)` | 960×540 |

这是单个窗口内的四个视口，沿用现有四面展开布局；总窗口 **2960×1120**，画面之间间隔 40 像素。原尺寸完整显示需要足够的桌面区域。物理尺寸、视点与输出位置可在上述 JSON 修改，详见 [四面显示说明](../../ndisplay/README.md)。打包时生成一份配置放入归档，不改写编辑器已有的配置文件；修改设置后需重新打包，或更新成品配置和启动器中的窗口尺寸。

参考：[Epic nDisplay 启动流程](https://dev.epicgames.com/documentation/en-us/unreal-engine/ndisplay-quick-start-for-unreal-engine)、[nDisplay 配置文件](https://dev.epicgames.com/documentation/en-us/unreal-engine/ndisplay-configuration-file-reference-for-unreal-engine)。
