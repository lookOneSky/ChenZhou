// Fill out your copyright notice in the Description page of Project Settings.

using UnrealBuildTool;
using System.Collections.Generic;

public class ChenZhouTarget : TargetRules
{
	public ChenZhouTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.V2;
		// 与 UE 5.4 游戏目标共享构建产物时保持一致。
		WindowsPlatform.bStrictConformanceMode = true;

		ExtraModuleNames.AddRange( new string[] { "ChenZhou" } );
	}
}
