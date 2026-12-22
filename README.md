# ChenZhou

Unreal Engine 5.4 工程，包含洪水时序数据读取与相关 C++ 类型。

仓库保留项目源码、默认配置、工程描述，以及 VaRest 和 VictoryBPLibrary 插件源码。所有 `Content/`（包括插件内的同名目录）、大型数据资产、编译产物、缓存和生成的 IDE 工程文件暂不提交。地图、蓝图和数据需要另行取得，仅克隆此仓库无法还原完整场景。

## 开发环境

- Unreal Engine 5.4 与对应的 C++ 编译工具链。
- 安装兼容 UE 5.4 的 Cesium for Unreal；项目依赖 `CesiumRuntime`，仓库未附带 Cesium 插件。
- 本地插件位于 `Plugins/VaRestPlugin` 和 `Plugins/VictoryPlugin`；它们保留现有源码及插件描述，其中 `EngineVersion` 仍为 `5.1.0`。

安装依赖后，右键 `ChenZhou.uproject` 生成 Visual Studio 工程文件，再编译 `ChenZhouEditor`。

## 本机配置

公开配置不包含 Cesium ion 访问令牌或 Android File Server 安全令牌。需要时将 `Config/UserEngine.ini.example` 复制为 `Config/UserEngine.ini`，在本机填写。该文件由 Unreal 的用户配置层级加载，已加入 Git 忽略规则。参见 [Unreal 配置文件文档](https://dev.epicgames.com/documentation/en-us/unreal-engine/configuration-files-in-unreal-engine)。

当前 `DefaultEngine.ini` 仍引用原工程的地图和 GameInstance；使用完整场景前需恢复相应 `Content/`。

## 第三方插件

- [VaRest](https://github.com/ufna/VaRest)：Vladimir Alyamkin，许可见 `Plugins/VaRestPlugin/LICENSE`。
- [VictoryPlugin](https://github.com/EverNewJoy/VictoryPlugin)：Rama，许可见 `Plugins/VictoryPlugin/LICENSE.md`。
