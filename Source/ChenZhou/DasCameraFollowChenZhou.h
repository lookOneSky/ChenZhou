// Copyright Das. All Rights Reserved.
#pragma once

#include "CoreMinimal.h"
#include "Camera/CameraActor.h"
#include "DasCameraFollowChenZhou.generated.h"

class APlayerController;

// 仅在本地 PC 接管视图，不改变原 Pawn 的相机和输入状态。
UCLASS(Transient, NotPlaceable)
class CHENZHOU_API ADasCameraFollowChenZhou : public ACameraActor
{
	GENERATED_BODY()

public:
	ADasCameraFollowChenZhou();

	// 每帧平滑跟随 Pico 世界姿态；首次配对或瞬移直接定位。
	void UpdateFollow(APlayerController* PlayerController, const FVector& TargetLocation, const FRotator& TargetRotation, float DeltaSeconds, bool bSnap);

	// 撤销本类接管的视图并恢复控制器自动相机设置。
	void StopFollowing();

protected:
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	// 保留原视图的视野和活动相机后处理。
	void CopyViewSettings(APlayerController* PlayerController, AActor* ViewTarget);

private:
	TWeakObjectPtr<APlayerController> mpPlayerController; // 当前接管的本地控制器。
	TWeakObjectPtr<AActor> mpRestoreViewTarget; // 停止跟随时恢复的视图目标。
	bool mbRestoreAutoManageCamera = true; // 首次接管前的自动相机管理设置。
};
