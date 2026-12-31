using UnrealBuildTool;

// 专服沿用项目模块和安装版引擎的预编译 Server 配置。
public class ChenZhouServerTarget : TargetRules
{
	public ChenZhouServerTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Server;
		// 专服运行库独立输出，避免覆盖正在运行的编辑器 DLL。
		ExeBinariesSubFolder = "DedicatedServer";
		// 仅调整输出位置，编译设置仍与预编译 UnrealServer 相同。
		bOverrideBuildEnvironment = true;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		// 归档运行时只查找同目录符号，避免锁住下一次构建的工程 PDB。
		if (Target.Platform == UnrealTargetPlatform.Win64)
		{
			WindowsPlatform.PdbAlternatePath = "%_PDB%";
		}
		ExtraModuleNames.Add("ChenZhou");
	}
}
