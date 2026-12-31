// Copyright Das. All Rights Reserved.
#include "DasPlayerStateChenZhou.h"

#include "DasCameraFollowChenZhou.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Net/UnrealNetwork.h"

DEFINE_LOG_CATEGORY_STATIC(LogDasPlayerStateChenZhou, Log, All);

ADasPlayerStateChenZhou::ADasPlayerStateChenZhou()
{
	// 每帧显示相机，网络姿态单独限制为 30Hz。
	PrimaryActorTick.TickInterval = 0.f;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	SetNetUpdateFrequency(30.f);
	SetMinNetUpdateFrequency(2.f);
#if PLATFORM_ANDROID
	LocalPlatform = EDasChenZhouPlatform::Pico;
#endif
}

void ADasPlayerStateChenZhou::BeginPlay()
{
	Super::BeginPlay();
	mdJoinedAt = GetWorld()->GetRealTimeSeconds();
	// 便于使用独立桌面进程模拟 Pico；不修改 GameInstance 或连接配置。
	FString sPlatform;
	if (FParse::Value(FCommandLine::Get(), TEXT("ChenZhouPlatform="), sPlatform))
	{
		if (sPlatform.Equals(TEXT("Pico"), ESearchCase::IgnoreCase))
		{
			LocalPlatform = EDasChenZhouPlatform::Pico;
		}
		else if (sPlatform.Equals(TEXT("PC"), ESearchCase::IgnoreCase))
		{
			LocalPlatform = EDasChenZhouPlatform::PC;
		}
	}
}

void ADasPlayerStateChenZhou::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ADasPlayerStateChenZhou, PlayerInfo);
	DOREPLIFETIME_CONDITION(ADasPlayerStateChenZhou, CameraPose, COND_SkipOwner);
	DOREPLIFETIME_CONDITION(ADasPlayerStateChenZhou, CameraPair, COND_OwnerOnly);
}

void ADasPlayerStateChenZhou::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (HasAuthority() && PlayerInfo.bRegistered && PlayerInfo.Platform == EDasChenZhouPlatform::PC)
	{
		const double dNow = GetWorld()->GetRealTimeSeconds();
		if (dNow >= mdNextPairCheckAt)
		{
			mdNextPairCheckAt = dNow + 0.25;
			UpdateServerPair();
		}
	}

	// 远端 PlayerState 和 DS 不读取本机相机，也不创建观察相机。
	APlayerController* pPlayerController = GetLocalPlayerController();
	if (!pPlayerController)
	{
		return;
	}
	if (!mbPlatformReported)
	{
		mbPlatformReported = true;
		ClientCallServer_RegisterPlatform(LocalPlatform);
	}
	if (!PlayerInfo.bRegistered)
	{
		return;
	}
	if (PlayerInfo.Platform == EDasChenZhouPlatform::Pico)
	{
		UpdateLocalPicoPose(pPlayerController);
	}
	else
	{
		UpdateLocalPCFollow(pPlayerController, DeltaSeconds);
	}
}

void ADasPlayerStateChenZhou::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	ReleaseFollowCamera();
	Super::EndPlay(EndPlayReason);
}

APlayerController* ADasPlayerStateChenZhou::GetLocalPlayerController() const
{
	if (GetNetMode() == NM_DedicatedServer)
	{
		return nullptr;
	}
	APlayerController* pPlayerController = Cast<APlayerController>(GetOwner());
	return pPlayerController && pPlayerController->IsLocalController() && pPlayerController->PlayerState == this ? pPlayerController : nullptr;
}

void ADasPlayerStateChenZhou::ClientCallServer_RegisterPlatform_Implementation(EDasChenZhouPlatform NewPlatform)
{
	if (PlayerInfo.bRegistered || (NewPlatform != EDasChenZhouPlatform::PC && NewPlatform != EDasChenZhouPlatform::Pico))
	{
		return;
	}
	// 复用 UE 唯一连接 ID，避免与父类 PlayerId 的反射名称冲突。
	PlayerInfo.PlayerID = GetPlayerId();
	PlayerInfo.Platform = NewPlatform;
	PlayerInfo.bRegistered = true;
	ForceNetUpdate();
	UE_LOG(LogDasPlayerStateChenZhou, Log, TEXT("[DS] 玩家登记 PlayerID=%d Platform=%s"), PlayerInfo.PlayerID, NewPlatform == EDasChenZhouPlatform::Pico ? TEXT("Pico") : TEXT("PC"));
	OnRep_PlayerInfo();
}

void ADasPlayerStateChenZhou::OnRep_PlayerInfo()
{
	if (PlayerInfo.bRegistered && PlayerInfo.Platform == EDasChenZhouPlatform::PC)
	{
		OnRep_CameraPair();
	}
}

void ADasPlayerStateChenZhou::UpdateLocalPicoPose(APlayerController* PlayerController)
{
	const double dNow = GetWorld()->GetRealTimeSeconds();
	if (dNow < mdNextSampleAt || !PlayerController->PlayerCameraManager)
	{
		return;
	}
	// 保持采样节拍；低帧率时每帧最多发送一次，不追发历史姿态。
	mdNextSampleAt = dNow + 1. / 30. - FMath::Fmod(dNow - mdNextSampleAt, 1. / 30.);
	// 读取最终游戏视图，包含世界位置及完整旋转，不依赖 Pawn 相机层级。
	FDasChenZhouCameraPose stPose;
	stPose.Location = PlayerController->PlayerCameraManager->GetCameraLocation();
	stPose.Rotation = PlayerController->PlayerCameraManager->GetCameraRotation();
	if (stPose.Location.ContainsNaN() || stPose.Rotation.ContainsNaN())
	{
		return;
	}
	const bool bMoved = FVector::DistSquared(stPose.Location, mLastSentPose.Location) >= FMath::Square(0.5f);
	const bool bRotated = FMath::RadiansToDegrees(stPose.Rotation.Quaternion().AngularDistance(mLastSentPose.Rotation.Quaternion())) >= 0.25;
	if (mLastSentPose.Sequence != 0 && !bMoved && !bRotated && dNow - mdLastSentAt < 0.5)
	{
		return;
	}
	stPose.Sequence = mLastSentPose.Sequence + 1;
	if (stPose.Sequence == 0)
	{
		stPose.Sequence = 1;
	}
	mLastSentPose = stPose;
	mdLastSentAt = dNow;
	ClientCallServer_UpdateCameraPose(stPose);
}

void ADasPlayerStateChenZhou::ClientCallServer_UpdateCameraPose_Implementation(const FDasChenZhouCameraPose& NewPose)
{
	// 仅已登记的 Pico 可以更新自身姿态，过滤非有限值及乱序旧包。
	const uint32 nSequenceDelta = NewPose.Sequence - CameraPose.Sequence;
	if (!PlayerInfo.bRegistered || PlayerInfo.Platform != EDasChenZhouPlatform::Pico || NewPose.Sequence == 0 || nSequenceDelta == 0 || nSequenceDelta >= 0x80000000u || NewPose.Location.ContainsNaN() || NewPose.Rotation.ContainsNaN())
	{
		return;
	}
	const double dNow = GetWorld()->GetRealTimeSeconds();
	// 容许网络抖动导致的包聚集，仍限制服务端接收频率不超过 60Hz。
	if (mdLastPoseReceivedAt >= 0. && dNow - mdLastPoseReceivedAt < 1. / 60.)
	{
		return;
	}
	CameraPose = NewPose;
	CameraPose.Rotation.Normalize();
	mdLastPoseReceivedAt = dNow;
	ForceNetUpdate();
}

void ADasPlayerStateChenZhou::OnRep_CameraPose()
{
	mdLastPoseReceivedAt = GetWorld()->GetRealTimeSeconds();
}

bool ADasPlayerStateChenZhou::HasFreshCameraPose() const
{
	// 两秒未收到移动包或心跳视为丢失，给正常抖动留出余量。
	return !IsInactive() && PlayerInfo.bRegistered && PlayerInfo.Platform == EDasChenZhouPlatform::Pico && CameraPose.Sequence != 0 && mdLastPoseReceivedAt >= 0. && GetWorld()->GetRealTimeSeconds() - mdLastPoseReceivedAt <= 2.;
}

ADasPlayerStateChenZhou* ADasPlayerStateChenZhou::FindPicoByPlayerID(int32 PlayerID) const
{
	const AGameStateBase* pGameState = GetWorld()->GetGameState();
	if (!pGameState || PlayerID == INDEX_NONE)
	{
		return nullptr;
	}
	for (APlayerState* pState : pGameState->PlayerArray)
	{
		ADasPlayerStateChenZhou* pPico = Cast<ADasPlayerStateChenZhou>(pState);
		if (IsValid(pPico) && !pPico->IsInactive() && pPico->PlayerInfo.bRegistered && pPico->PlayerInfo.Platform == EDasChenZhouPlatform::Pico && pPico->PlayerInfo.PlayerID == PlayerID)
		{
			return pPico;
		}
	}
	return nullptr;
}

ADasPlayerStateChenZhou* ADasPlayerStateChenZhou::FindFirstPico(bool bRequireFreshPose) const
{
	const AGameStateBase* pGameState = GetWorld()->GetGameState();
	ADasPlayerStateChenZhou* pFirstPico = nullptr;
	if (pGameState)
	{
		for (APlayerState* pState : pGameState->PlayerArray)
		{
			ADasPlayerStateChenZhou* pPico = Cast<ADasPlayerStateChenZhou>(pState);
			if (!IsValid(pPico) || pPico->IsInactive() || !pPico->PlayerInfo.bRegistered || pPico->PlayerInfo.Platform != EDasChenZhouPlatform::Pico || (bRequireFreshPose && !pPico->HasFreshCameraPose()))
			{
				continue;
			}
			if (!pFirstPico || pPico->mdJoinedAt < pFirstPico->mdJoinedAt || (pPico->mdJoinedAt == pFirstPico->mdJoinedAt && pPico->PlayerInfo.PlayerID < pFirstPico->PlayerInfo.PlayerID))
			{
				pFirstPico = pPico;
			}
		}
	}
	return pFirstPico;
}

ADasPlayerStateChenZhou* ADasPlayerStateChenZhou::FindOriginalPicoBySN() const
{
	const AGameStateBase* pGameState = GetWorld()->GetGameState();
	ADasPlayerStateChenZhou* pOriginalPico = nullptr;
	if (pGameState && !msPairedPicoSN.IsEmpty())
	{
		for (APlayerState* pState : pGameState->PlayerArray)
		{
			ADasPlayerStateChenZhou* pPico = Cast<ADasPlayerStateChenZhou>(pState);
			if (IsValid(pPico) && pPico->HasFreshCameraPose() && pPico->ReplicatedSN == msPairedPicoSN)
			{
				// 重复 SN 时不能确认原设备，继续保留当前配对。
				if (pOriginalPico)
				{
					return nullptr;
				}
				pOriginalPico = pPico;
			}
		}
	}
	return pOriginalPico;
}

void ADasPlayerStateChenZhou::UpdateServerPair()
{
	ADasPlayerStateChenZhou* pPico = FindPicoByPlayerID(CameraPair.PlayerID);
	if (!pPico || !pPico->HasFreshCameraPose())
	{
		// 设备重连会获得新连接 ID，同一 SN 的原设备优先恢复。
		pPico = FindOriginalPicoBySN();
	}
	if (pPico && pPico->HasFreshCameraPose())
	{
		mdPairLostAt = -1.;
		mdLastPairedPoseAt = pPico->mdLastPoseReceivedAt;
		SetCameraPair(pPico->PlayerInfo.PlayerID, true);
		return;
	}
	if (CameraPair.PlayerID != INDEX_NONE)
	{
		const double dNow = GetWorld()->GetRealTimeSeconds();
		if (mdPairLostAt < 0.)
		{
			mdPairLostAt = mdLastPairedPoseAt >= 0. ? mdLastPairedPoseAt : dNow;
			SetCameraPair(CameraPair.PlayerID, false);
		}
		// 锁定原 ID 满一分钟，期间其他 Pico 上线不会抢占。
		if (dNow - mdPairLostAt < 60.)
		{
			return;
		}
	}
	// 初次选择最早接入的已登记 Pico，即使其相机还未就绪也不抢配后来者。
	pPico = FindFirstPico(CameraPair.PlayerID != INDEX_NONE);
	if (pPico)
	{
		const bool bAvailable = pPico->HasFreshCameraPose();
		mdLastPairedPoseAt = bAvailable ? pPico->mdLastPoseReceivedAt : GetWorld()->GetRealTimeSeconds();
		mdPairLostAt = bAvailable ? -1. : mdLastPairedPoseAt;
		SetCameraPair(pPico->PlayerInfo.PlayerID, bAvailable);
	}
	else if (!mbWaitingForPicoLogged)
	{
		mbWaitingForPicoLogged = true;
		UE_LOG(LogDasPlayerStateChenZhou, Log, TEXT("[DS] PC PlayerID=%d 未配对，等待可用 Pico"), PlayerInfo.PlayerID);
	}
}

void ADasPlayerStateChenZhou::SetCameraPair(int32 PlayerID, bool bAvailable)
{
	ADasPlayerStateChenZhou* pPico = FindPicoByPlayerID(PlayerID);
	const bool bOriginalDevice = pPico && !msPairedPicoSN.IsEmpty() && pPico->ReplicatedSN == msPairedPicoSN;
	if (pPico && (CameraPair.PlayerID != PlayerID || !pPico->ReplicatedSN.IsEmpty()))
	{
		// SN 可能晚于姿态就绪；当前设备的 SN 到达后补记。
		msPairedPicoSN = pPico->ReplicatedSN;
	}
	if (CameraPair.PlayerID == PlayerID && CameraPair.bAvailable == bAvailable)
	{
		return;
	}
	const int32 nOldPlayerID = CameraPair.PlayerID;
	CameraPair.PlayerID = PlayerID;
	CameraPair.bAvailable = bAvailable;
	mbWaitingForPicoLogged = false;
	ForceNetUpdate();
	const TCHAR* pEvent = nullptr;
	if (!bAvailable)
	{
		pEvent = nOldPlayerID == INDEX_NONE ? TEXT("已锁定首个 Pico，等待相机姿态") : TEXT("配对丢失，满 60 秒才允许切换");
	}
	else
	{
		pEvent = nOldPlayerID == INDEX_NONE ? TEXT("配对成功") : bOriginalDevice || nOldPlayerID == PlayerID ? TEXT("原设备恢复") : TEXT("切换配对成功");
	}
	UE_LOG(LogDasPlayerStateChenZhou, Log, TEXT("[DS] PC PlayerID=%d PicoID=%d -> %d SN=%s %s"), PlayerInfo.PlayerID, nOldPlayerID, PlayerID, *msPairedPicoSN, pEvent);
	OnRep_CameraPair();
}

void ADasPlayerStateChenZhou::OnRep_CameraPair()
{
	if (!GetLocalPlayerController())
	{
		return;
	}
	const TCHAR* pStatus = CameraPair.PlayerID == INDEX_NONE ? TEXT("未配对，等待 Pico") : CameraPair.bAvailable ? TEXT("配对成功") : TEXT("配对丢失，等待原设备恢复或超时改配");
	const FString sStatus = FString::Printf(TEXT("[PC] PlayerID=%d PicoID=%d %s"), GetPlayerId(), CameraPair.PlayerID, pStatus);
	UE_LOG(LogDasPlayerStateChenZhou, Log, TEXT("%s"), *sStatus);
	if (GEngine)
	{
		GEngine->AddOnScreenDebugMessage(-1, 5.f, CameraPair.bAvailable ? FColor::Green : FColor::Yellow, sStatus);
	}
}

void ADasPlayerStateChenZhou::UpdateLocalPCFollow(APlayerController* PlayerController, float DeltaSeconds)
{
	ADasPlayerStateChenZhou* pPico = FindPicoByPlayerID(CameraPair.PlayerID);
	if (!CameraPair.bAvailable || !pPico || !pPico->HasFreshCameraPose())
	{
		// 丢失期间保留最后视图，不能在一分钟保护期内跳到其他设备。
		return;
	}
	const bool bSnap = mnFollowingPlayerID != CameraPair.PlayerID;
	if (!IsValid(FollowCamera))
	{
		FActorSpawnParameters stSpawnParameters;
		stSpawnParameters.Owner = this;
		stSpawnParameters.ObjectFlags |= RF_Transient;
		stSpawnParameters.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		FollowCamera = GetWorld()->SpawnActor<ADasCameraFollowChenZhou>(ADasCameraFollowChenZhou::StaticClass(), FTransform::Identity, stSpawnParameters);
	}
	if (IsValid(FollowCamera))
	{
		FollowCamera->UpdateFollow(PlayerController, pPico->CameraPose.Location, pPico->CameraPose.Rotation, DeltaSeconds, bSnap);
		mnFollowingPlayerID = CameraPair.PlayerID;
	}
}

void ADasPlayerStateChenZhou::ReleaseFollowCamera()
{
	if (IsValid(FollowCamera))
	{
		FollowCamera->StopFollowing();
		FollowCamera->Destroy();
	}
	FollowCamera = nullptr;
	mnFollowingPlayerID = INDEX_NONE;
}
