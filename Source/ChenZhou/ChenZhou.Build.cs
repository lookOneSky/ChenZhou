// Fill out your copyright notice in the Description page of Project Settings.

using UnrealBuildTool;

public class ChenZhou : ModuleRules
{
	public ChenZhou(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
	
		// 主控公开继承 DasUnrealCore 的关卡控制类。
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "VictoryBPLibrary", "VaRest", "CesiumRuntime", "DasUnrealCore" });

		// Android 输入兼容组件保留 Pixel Streaming 的 JSON 辅助功能。
		PrivateDependencyModuleNames.AddRange(new string[] { "Json" });

		// Uncomment if you are using Slate UI
		// PrivateDependencyModuleNames.AddRange(new string[] { "Slate", "SlateCore" });
		
		// Uncomment if you are using online features
		// PrivateDependencyModuleNames.Add("OnlineSubsystem");

		// To include OnlineSubsystemSteam, add it to the plugins section in your uproject file with the Enabled attribute set to true
	}
}
