# ChenZhou

Unreal Engine 5.8 工程，包含洪水时序数据读取与相关 C++ 类型。

仓库保留项目源码、默认配置、工程描述，以及 VaRest 和 VictoryBPLibrary 插件源码。所有 `Content/`（包括插件内的同名目录）、大型数据资产、编译产物、缓存和生成的 IDE 工程文件暂不提交。地图、蓝图和数据需要另行取得，仅克隆此仓库无法还原完整场景。

## 开发环境

- Unreal Engine 5.8 与对应的 C++ 编译工具链；本机安装版本为 5.8.4。
- 安装兼容 UE 5.8 的 Cesium for Unreal；项目依赖 `CesiumRuntime`，仓库未附带 Cesium 插件。
- 安装兼容 UE 5.8 的 DLSS 和 NIS；启动界面蓝图依赖这些插件，项目同时启用了引擎内置的 Pixel Streaming。
- 本地 VaRest 和 VictoryBPLibrary 源码位于 `Plugins/VaRestPlugin` 和 `Plugins/VictoryPlugin`，升级引擎后需要重新构建插件及项目模块。

安装依赖后，右键 `ChenZhou.uproject` 生成 Visual Studio 工程文件，再编译 `ChenZhouEditor`。

本机 UE 5.8.4 的编辑器与 Android Development 模块已实际构建并通过链接。完整打包目前仍被 `Open_C` 关卡蓝图中缺失的 `GameModel.Send Data To Web` 函数阻塞，尚未生成本次 APK；需恢复该蓝图接口并刷新调用节点。本地 Cesium 为定制 2.30，原生库须与当前头文件配套。

## 本机配置

公开配置不包含 Cesium ion 访问令牌或 Android File Server 安全令牌。需要时将 `Config/UserEngine.ini.example` 复制为 `Config/UserEngine.ini`，在本机填写。该文件由 Unreal 的用户配置层级加载，已加入 Git 忽略规则。参见 [Unreal 配置文件文档](https://dev.epicgames.com/documentation/en-us/unreal-engine/configuration-files-in-unreal-engine)。

当前 `DefaultEngine.ini` 仍引用原工程的地图和 GameInstance；使用完整场景前需恢复相应 `Content/`。

## 四面显示输出

单机正面、地面、左侧、右侧的 nDisplay 脚本位于 [Script/ndisplay](Script/ndisplay/README.md)，生成配置保存在 `Config/nDisplay/FourSurface.ndisplay`。在脚本目录的 `settings.json` 中设置正面宽高、地面纵深及两侧宽度，运行 `Generate.bat` 更新配置，或运行 `Launch.bat` 生成并启动四面输出。项目已启用 nDisplay 和编辑器中的 Switchboard。

## Dedicated Server 打包

运行 [PackDedicatedServer.bat](Script/Pack/Server/PackDedicatedServer.bat) 构建并验证 Win64 专服，默认 Development、2048 MiB 部署上限。可通过 [VerifyDedicatedServer.bat](Script/Pack/Server/VerifyDedicatedServer.bat) 单独复验已有归档。配置、产物和验证范围见 [DedicatedServer.md](Script/Pack/Server/DedicatedServer.md)。

## Windows 打包

运行 [PackWindow.bat](Script/Pack/Window/PackWindow.bat) 打包 Win64 游戏，默认 Development；追加 `--dry-run --nopause` 可预览。完成后运行成品目录中与 `ChenZhou`、`Engine` 同级的 `StartWindow.bat`，自动启用 nDisplay，沿用正面、地面、左侧、右侧各 960×540 的四视口配置。输出路径和用法见 [Window.md](Script/Pack/Window/Window.md)，设置位于 [pack_window.json](Script/Pack/Window/pack_window.json)。

## Android 打包

VR 与 Android 配置参考本机 `S:/CodeAll/GuangZhouGAJ`，使用同款 UE 5.8，保留郴州地图、GameInstance、桌面输入及 Pixel Streaming 兼容组件。项目启用 DasVRSpaceExtra 与 PicoSpatialAudio，需准备完整的 DasUnreal、DasApplication、DasVRSpace、DasWaseBase 和 PICO SDK 依赖；插件源码与资源需兼容 UE 5.8。

默认以 VR 模式启动，加入 PICO 手柄映射并关闭虚拟触摸摇杆。移动端使用 Vulkan / ARM64、Mobile Multi-View 和 LDR；Android 性能参数与参考工程一致，MSAA 为 1、PICO 分辨率倍率为 0.55，保留 Niagara GPU 粒子。

运行 [Script/Pack/Android/PakAndroid.bat](Script/Pack/Android/PakAndroid.bat)，默认打包 Development / ASTC；`PakAndroid.bat shipping` 使用 Shipping，`PakAndroid.bat debug ETC2` 保留 DebugGame / ETC2 用法，追加 `--dry-run` 可预览命令。默认配置及日志采集参数位于 [pack_android.json](Script/Pack/Android/pack_android.json)。脚本使用工程关联的 Unreal Engine，可通过环境变量 `UE_ENGINE_ROOT` 指定引擎安装目录。需要完整场景资源及 UE 5.8 对应的 Android SDK、NDK 和 JDK。

定位启动崩溃时运行 [Script/Pack/Android/PackAndroidDebug.bat](Script/Pack/Android/PackAndroidDebug.bat)，默认打包 DebugGame / ASTC，复用上述配置、日志和失败处理；`PackAndroidDebug.bat ETC2` 切换纹理格式，追加 `--dry-run` 预览。安装产物目录内的 DebugGame APK 并复现崩溃后，运行 `PackAndroidDebug.bat --collect-logs` 采集设备日志。保留该次打包目录中的 `*_Symbols_v*/` 和 `SymbolizeCrashDump_*.bat`，还原原生调用栈时必须使用与崩溃 APK 匹配的符号，后续打包的符号不能混用。

仅更新原生代码时运行 [PackAnroidDebugApkOnly.bat](Script/Pack/Android/PackAnroidDebugApkOnly.bat)，默认 DebugGame / ASTC；支持 `ETC2`、`--dry-run` 和 `--collect-logs`。此入口通过临时参数关闭数据嵌入 APK，跳过 Cook、Stage、Pak/IoStore、OBB 生成与归档、发布基线和编辑器构建；保留 APK、调试符号及日志。运行产物目录内的 `Install_ChenZhou-Android-DebugGame-arm64.bat` 仅执行 `adb install -r`，保留设备上的 OBB 和应用数据；可传设备序列号作为首个参数。

APK-only 要求设备已具备对应纹理格式的外置 OBB，且包名、StoreVersion（含 ARM64 偏移）和签名与原安装一致。当前常规完整包默认把数据嵌入 APK，首次切换需先部署匹配的外置 OBB 到 `/sdcard/Android/obb/<包名>/main.<版本号>.<包名>.obb`（可从当前已安装 APK 提取 `assets/main.obb.png` 并按此命名，有 patch/overflow 时一并部署）；资源、蓝图、反射类型布局或 Cook 配置变化后需重新完整打包并更新资源，不能只换 APK。新脚本不自动连接或安装设备。

[Config/Android/AndroidEngine.ini](Config/Android/AndroidEngine.ini) 固定使用编译 SDK 36 与 Build-tools 36.0.0；NDK 使用 `27.2.12479018`（r27c），JDK 使用 21，与参考工程和本机 UE 5.8 的 `Engine/Config/Android/Android_SDK.json` 一致。Min / Target SDK 按参考工程设为 29，常规完整包的数据打入 APK。脚本仅为打包子进程设置工具链环境，不修改系统环境变量。

打包子进程的代理排除项包含 `localhost`、`127.0.0.1`、`::1` 和 `[::1]`，供 UAT 直接访问本地 Zen 服务，并保留已有的其他代理排除项。

首次打包会将引擎 Marketplace 中的 DLSS、NIS、StreamlineNGXCommon 复制到项目 `Plugins/`（已有副本不覆盖），使 Android 从源码编译并保留蓝图节点；Win64 二进制保留供 Cook 使用。插件副本与产物不提交 Git，`--dry-run` 只预览复制操作。

缺少 Android GEOS 静态库时，在 JSON 的 `android.geos_root` 指定含匹配版本头文件及 `lib/Android/arm64-v8a/libgeos.a`、`libgeos_c.a` 的本地 SDK。脚本校验版本和静态库格式后仅复制缺失文件，提前报告依赖问题；当前使用参考工程 `GuangZhouGAJ` 的 GEOS 3.14.1。

Cesium 的 Android 库由 `android.cesium_root` 指定的本地插件提供，当前使用参考工程的定制 2.30.0。脚本比对插件版本、全部原生头文件及静态库格式，补齐 `Source/ThirdParty/lib/Android-aarch64-Release`，保留已有且匹配的库；发现不匹配会提前停止。补库后会重新生成 UBT 构建信息，避免沿用缺少链接库的缓存。

打包会先构建项目编辑器模块，再构建 Android 游戏。Android 兼容输入组件保留 JSON 辅助逻辑，手机不启用 WebRTC 串流，无需修改现有蓝图。

Cook 范围为 `Content/MAP` 下的全部业务地图（含子目录）及其依赖；FluidFlux、FluidNinja 的 81 张第三方示例地图不作为打包入口。脚本会列出选中的地图，缺少业务地图时直接报错。

Android Cook 排除 VirtualProductionUtilities 和 Landmass 的蓝图笔刷工具内容，避免这些编辑器资源引用 NeverCook 内容；同时包含 `/DasVRSpace` 资源，并使用 Pak、IoStore 和压缩。该设置仅在 AndroidCook 配置层生效。

引擎默认纹理按实际运行时依赖参与 Cook，避免多边形材质引用的 `DefaultAlphaTexture` 被误排除。

脚本会为项目本地 Cesium 源码补齐 Cook 保护，烹饪时不拉取外部 3D Tiles 数据；地图中的 URL 保留，手机运行时仍需可访问的实际数据地址。

安装包输出到 JSON 的 `android.output_directory`（当前为 `D:/UEPack/郴州水利VR`）下的 `年月日时分/`，日志为同目录下的 `年月日时分-BuildCookRun.log`，发布基线位于 `Releases/年月日时分/`。重复运行会为安装包、日志和发布基线统一追加序号，保留已有产物。已有 AutomationTool 运行时会等待其结束；仅明确的 Cook 失败会跳过 Build 重试一次。构建失败时会在末尾重显第一条具体错误；双击入口失败后保留窗口，自动化调用可追加 `--nopause`，退出码保持不变。`Pack/` 中的生成文件不提交 Git。

PICO 通过 USB 连接并完成 ADB 授权后，运行 `PakAndroid.bat --collect-logs` 采集完整 logcat、独立 crash 缓冲区、UE `Saved/Logs`、设备权限和 Das 数据诊断日志，结果保存在 `Script/Logs/年月日时分/`。UE 日志从三种常见外部存储路径尝试拉取到 `UELogsExternal*/`，缺失路径和读取失败会记录在采集结果中。采集不安装或重启应用；可加 `--dry-run` 预览，多设备时在 JSON 中填写序列号。

部分水体和水下后处理材质使用 ES3.1 不支持的 SceneColor / GBuffer 功能，Cook 会记录警告并使用默认材质；对应效果仍需移动端材质适配。当前场景还引用 `C:/3DTiles/`、`D:/3DTiles/` 外部数据，这些盘符路径不能在 Android 上使用，数据也不会自动进入 APK/OBB，需要另行提供手机可访问的数据源。

## 第三方插件

- [VaRest](https://github.com/ufna/VaRest)：Vladimir Alyamkin，许可见 `Plugins/VaRestPlugin/LICENSE`。
- [VictoryPlugin](https://github.com/EverNewJoy/VictoryPlugin)：Rama，许可见 `Plugins/VictoryPlugin/LICENSE.md`。
