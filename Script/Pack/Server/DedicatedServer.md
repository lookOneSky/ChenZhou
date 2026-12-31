# Dedicated Server 打包与验证

运行 `PackDedicatedServer.bat --nopause`，完成 Win64 专服构建、Cook、归档、体积检查和后台启动验证。双击入口也可运行，失败时保留窗口。使用工程注册的 UE，引擎也可通过 `UE_ENGINE_ROOT` 或 `--engine-root` 指定。

```bat
PackDedicatedServer.bat --dry-run --nopause
PackDedicatedServer.bat --nopause
VerifyDedicatedServer.bat "D:\UEPack\郴州水利VR\DedicatedServer\本次版本" --nopause
```

配置位于 `pack_dedicated_server.json` 的 `server` 对象。默认 Development，地图为 `/Game/MAP/Map_Main`，部署体积上限为 2048 MiB。可用 `--configuration shipping` 或 `--configuration debuggame` 切换。首次构建需要可构建 Server 的 UE 5.8 安装及对应 C++ 工具链。

打包使用 `Config/Custom/DedicatedServer`，清除客户端强制 Cook 的地图和影片目录，只打包指定地图及其真实依赖；保留原地图路径、GameMode 和玩家类以维持联机行为。`Map_Main` 引用的流式子关卡仍会随依赖 Cook。服务端禁用 NNEDenoiser、PicoSpatialAudio 和 nDisplay，启用 Pak / IoStore 压缩，不暂存调试信息；若归档中仍有 PDB，会移入同批 `DebugSymbols`。

专服编译输出位于 `Binaries/Win64/DedicatedServer`，避免覆盖编辑器正在使用的运行库；归档后脚本会恢复标准 `Binaries/Win64` 运行层级，并同步移动 GDAL 数据，保证 UE 能定位工程和 ICU 数据。每次归档输出到配置目录下的新版本文件夹，不覆盖旧包。仅部署其中的 `WindowsServer`，运行 `WindowsServer\StartServer.bat`；启动参数可直接追加，例如 `-port=7777`。归档旁的 `DebugSymbols`、验证日志及报告无需部署。运行期间会在项目目录生成业务日志和 `DSHttpServer.json`。

`PackageSize.json` 列出部署体积和最大的 20 个文件。超过 `max_package_mib` 会使打包失败，不能将其作为验证通过的产物。

验证会检查真实 EXE、Pak / IoStore 容器配套、PDB 分离和包体上限，然后后台启动本次 EXE。必须确认指定地图加载、游戏 UDP 和 HTTP 监听属于该进程、`GET /status` 格式正确，并持续正常至少 5 秒。验证使用空闲游戏端口和回环地址，只停止自己创建的进程。`Verification.json` 记录结果，`VerificationLogs` 保存启动日志。该验证不替代 Pico / PC 客户端实际接入、配对和断线重连测试。

完整 UAT 命令、日志和 `Result.json` 保存在 `Saved/PackagingLogs/DedicatedServer/版本/`。构建、Cook、体积检查或启动验证任一步失败，入口均返回非零退出码。
