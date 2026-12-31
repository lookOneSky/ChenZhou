// Fill out your copyright notice in the Description page of Project Settings.

using UnrealBuildTool;
using System.IO;

public class ChenZhou : ModuleRules
{
	public ChenZhou(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
	
		// 主控、网页面板和玩家状态公开继承对应模块类型。
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "VictoryBPLibrary", "VaRest", "CesiumRuntime", "DasUnrealCore", "DasVRTool", "UMG", "DasVRSpace" });

		// JSON 消息与网页透明区域的像素读回依赖。
		PrivateDependencyModuleNames.AddRange(new string[] { "Json", "Slate", "SlateCore", "WebBrowser", "RHI", "RenderCore" });

		if (Target.Platform == UnrealTargetPlatform.Android)
		{
			// 仅修正本工程打包副本中的 Android WebView 离屏绘制比例。
			AdditionalPropertiesForReceipt.Add("AndroidPlugin", Path.Combine(ModuleDirectory, "AndroidWebViewFix_UPL.xml"));
		}

		// Uncomment if you are using Slate UI
		// PrivateDependencyModuleNames.AddRange(new string[] { "Slate", "SlateCore" });
		
		// Uncomment if you are using online features
		// PrivateDependencyModuleNames.Add("OnlineSubsystem");

		// To include OnlineSubsystemSteam, add it to the plugins section in your uproject file with the Enabled attribute set to true
	}
}
