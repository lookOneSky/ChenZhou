// Fill out your copyright notice in the Description page of Project Settings.

using UnrealBuildTool;
using System.Collections.Generic;

public class ChenZhouEditorTarget : TargetRules
{
	public ChenZhouEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.V2;
		// 与 UE 5.4 编辑器共享构建产物时保持一致。
		WindowsPlatform.bStrictConformanceMode = true;

		ExtraModuleNames.AddRange( new string[] { "ChenZhou" } );
	}
}
