// Copyright Das. All Rights Reserved.
#include "DasCameraFollowChenZhou.h"

#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"

ADasCameraFollowChenZhou::ADasCameraFollowChenZhou()
{
	// 姿态由 PlayerState 每帧推送，本地相机不参与网络复制。
	PrimaryActorTick.bCanEverTick = false;
	PrimaryActorTick.bStartWithTickEnabled = false;
	bReplicates = false;
	SetReplicateMovement(false);
	GetCameraComponent()->bLockToHmd = false;
	GetCameraComponent()->bUsePawnControlRotation = false;
	GetCameraComponent()->bConstrainAspectRatio = false;
}

void ADasCameraFollowChenZhou::UpdateFollow(APlayerController* PlayerController, const FVector& TargetLocation, const FRotator& TargetRotation, float DeltaSeconds, bool bSnap)
{
	if (!IsValid(PlayerController) || !PlayerController->IsLocalController())
	{
		StopFollowing();
		return;
	}

	const bool bNewController = mpPlayerController.Get() != PlayerController;
	if (bNewController)
	{
		StopFollowing();
		mpPlayerController = PlayerController;
		mbRestoreAutoManageCamera = PlayerController->bAutoManageActiveCameraTarget;
	}

	AActor* pViewTarget = PlayerController->GetViewTarget();
	if (pViewTarget != this)
	{
		// 外部切换相机后继续跟随，并把最新目标作为停止时的恢复目标。
		mpRestoreViewTarget = pViewTarget;
		CopyViewSettings(PlayerController, pViewTarget);
	}

	// 响应速度为 20/s，超过 300cm 的跳变不拖动插值。
	const bool bTeleport = bSnap || bNewController || FVector::DistSquared(GetActorLocation(), TargetLocation) > FMath::Square(300.f);
	const float fAlpha = bTeleport ? 1.f : 1.f - FMath::Exp(-20.f * FMath::Max(DeltaSeconds, 0.f));
	const FVector vLocation = FMath::Lerp(GetActorLocation(), TargetLocation, fAlpha);
	const FQuat qRotation = FQuat::Slerp(GetActorQuat(), TargetRotation.Quaternion(), fAlpha).GetNormalized();
	SetActorLocationAndRotation(vLocation, qRotation, false, nullptr, ETeleportType::TeleportPhysics);

	PlayerController->bAutoManageActiveCameraTarget = false;
	if (pViewTarget != this)
	{
		PlayerController->SetViewTarget(this);
	}
}

void ADasCameraFollowChenZhou::StopFollowing()
{
	APlayerController* pPlayerController = mpPlayerController.Get();
	if (pPlayerController)
	{
		// 外部已经接管视图时保留其选择，仅撤销本类修改的管理开关。
		if (pPlayerController->GetViewTarget() == this)
		{
			AActor* pRestoreTarget = mpRestoreViewTarget.Get();
			if (!pRestoreTarget || pRestoreTarget == this)
			{
				pRestoreTarget = IsValid(pPlayerController->GetPawn()) ? static_cast<AActor*>(pPlayerController->GetPawn()) : pPlayerController;
			}
			pPlayerController->SetViewTarget(pRestoreTarget);
		}
		pPlayerController->bAutoManageActiveCameraTarget = mbRestoreAutoManageCamera;
	}
	mpPlayerController.Reset();
	mpRestoreViewTarget.Reset();
	mbRestoreAutoManageCamera = true;
}

void ADasCameraFollowChenZhou::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	// 销毁或切换关卡时，先解除对本地控制器的相机接管。
	StopFollowing();
	Super::EndPlay(EndPlayReason);
}

void ADasCameraFollowChenZhou::CopyViewSettings(APlayerController* PlayerController, AActor* ViewTarget)
{
	UCameraComponent* pCamera = GetCameraComponent();
	pCamera->SetFieldOfView(PlayerController->PlayerCameraManager ? PlayerController->PlayerCameraManager->GetFOVAngle() : 90.f);
	// 无原相机时保持全屏，避免 ACameraActor 默认强制 16:9。
	pCamera->bConstrainAspectRatio = false;
	pCamera->PostProcessSettings = FPostProcessSettings();
	pCamera->PostProcessBlendWeight = 0.f;
	if (!IsValid(ViewTarget))
	{
		return;
	}

	// 只复制活动相机的后处理，避免重复应用 CameraManager 的修饰。
	TArray<UCameraComponent*> aCameras;
	ViewTarget->GetComponents<UCameraComponent>(aCameras);
	for (UCameraComponent* pSourceCamera : aCameras)
	{
		if (IsValid(pSourceCamera) && pSourceCamera->IsActive())
		{
			pCamera->bConstrainAspectRatio = pSourceCamera->bConstrainAspectRatio;
			pCamera->AspectRatio = pSourceCamera->AspectRatio;
			pCamera->PostProcessSettings = pSourceCamera->PostProcessSettings;
			pCamera->PostProcessBlendWeight = pSourceCamera->PostProcessBlendWeight;
			return;
		}
	}
}
