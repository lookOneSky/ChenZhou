// Fill out your copyright notice in the Description page of Project Settings.

using UnrealBuildTool;
using System.Collections.Generic;

public class ChenZhouEditorTarget : TargetRules
{
	public ChenZhouEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		// 与参考工程使用相同的 UE 5.8 构建设置。
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;

		ExtraModuleNames.AddRange( new string[] { "ChenZhou" } );
	}
}
