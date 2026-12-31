// Copyright Das. All Rights Reserved.
#pragma once

#include "CoreMinimal.h"
#include "DasPlayerStateBase.h"
#include "DasPlayerStateChenZhou.generated.h"

class ADasCameraFollowChenZhou;
class APlayerController;

// DS 只负责转发，平台类型描述连接到 DS 的客户端。
UENUM(BlueprintType)
enum class EDasChenZhouPlatform : uint8
{
	PC,
	Pico
};

// 使用 UE 分配的连接 ID，不要求 PC 与 Pico 的 ID 相同。
USTRUCT(BlueprintType)
struct FDasChenZhouPlayerInfo
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Player")
	int32 PlayerID = INDEX_NONE; // 对应继承的 GetPlayerId()，重连会重新分配。

	UPROPERTY(BlueprintReadOnly, Category = "Player")
	EDasChenZhouPlatform Platform = EDasChenZhouPlatform::PC; // 本地登记、DS 确认的平台。

	UPROPERTY(BlueprintReadOnly, Category = "Player")
	bool bRegistered = false; // 平台可靠登记完成后才开始姿态同步。
};

// 一个复制属性携带完整姿态和序号，支持迟加入和静止心跳。
USTRUCT(BlueprintType)
struct FDasChenZhouCameraPose
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Camera")
	FVector Location = FVector::ZeroVector; // 相机世界位置，保留大世界坐标精度。

	UPROPERTY(BlueprintReadOnly, Category = "Camera")
	FRotator Rotation = FRotator::ZeroRotator; // 完整 Pitch、Yaw、Roll。

	UPROPERTY()
	uint32 Sequence = 0; // 零表示尚未采样；递增序号用于丢弃旧包。
};

// ID 保留期间即使目标不可用也不立即改配。
USTRUCT(BlueprintType)
struct FDasChenZhouCameraPair
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Camera")
	int32 PlayerID = INDEX_NONE; // DS 锁定的主要 Pico 目标。

	UPROPERTY(BlueprintReadOnly, Category = "Camera")
	bool bAvailable = false; // 目标在线且近期收到过有效姿态。
};

// Pico -> DS -> PC：服务端配对，客户端仅采样或显示。
UCLASS(Blueprintable, BlueprintType)
class CHENZHOU_API ADasPlayerStateChenZhou : public ADasPlayerStateBase
{
	GENERATED_BODY()

public:
	ADasPlayerStateChenZhou();
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	virtual void Tick(float DeltaSeconds) override;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	APlayerController* GetLocalPlayerController() const;
	void UpdateLocalPicoPose(APlayerController* PlayerController);
	void UpdateServerPair();
	void SetCameraPair(int32 PlayerID, bool bAvailable);
	ADasPlayerStateChenZhou* FindPicoByPlayerID(int32 PlayerID) const;
	ADasPlayerStateChenZhou* FindOriginalPicoBySN() const;
	ADasPlayerStateChenZhou* FindFirstPico(bool bRequireFreshPose) const;
	bool HasFreshCameraPose() const;
	void UpdateLocalPCFollow(APlayerController* PlayerController, float DeltaSeconds);
	void ReleaseFollowCamera();

	// 身份仅登记一次，连续姿态使用不可靠 RPC，避免可靠队列堆积。
	UFUNCTION(Server, Reliable)
	void ClientCallServer_RegisterPlatform(EDasChenZhouPlatform NewPlatform);

	UFUNCTION(Server, Unreliable)
	void ClientCallServer_UpdateCameraPose(const FDasChenZhouCameraPose& NewPose);

	UFUNCTION()
	void OnRep_PlayerInfo();

	UFUNCTION()
	void OnRep_CameraPose();

	UFUNCTION()
	void OnRep_CameraPair();

public:
	UPROPERTY(ReplicatedUsing = OnRep_PlayerInfo, BlueprintReadOnly, Category = "ChenZhou|Player")
	FDasChenZhouPlayerInfo PlayerInfo; // DS 确认的 PlayerID 和平台。

	UPROPERTY(ReplicatedUsing = OnRep_CameraPose, BlueprintReadOnly, Category = "ChenZhou|Camera")
	FDasChenZhouCameraPose CameraPose; // DS 保存的最新 Pico 相机姿态。

	UPROPERTY(ReplicatedUsing = OnRep_CameraPair, BlueprintReadOnly, Category = "ChenZhou|Camera")
	FDasChenZhouCameraPair CameraPair; // 仅 PC 使用的粘性配对状态。

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "ChenZhou|Player")
	EDasChenZhouPlatform LocalPlatform = EDasChenZhouPlatform::PC; // 默认 Windows=PC、Android=Pico，可通过蓝图默认值测试。

private:
	UPROPERTY(Transient)
	TObjectPtr<ADasCameraFollowChenZhou> FollowCamera; // 只由本地 PC 创建的观察相机。

	FDasChenZhouCameraPose mLastSentPose; // 与上次已发送姿态比较，避免静止高频发包。
	FString msPairedPicoSN; // 原 Pico 重连后用稳定设备 SN 恢复，而非改配另一设备。
	double mdJoinedAt = 0.; // DS 记录接入时刻，用于选择最早接入的可用 Pico。
	double mdLastPoseReceivedAt = -1.; // DS 接收或客户端 OnRep 时刻。
	double mdLastPairedPoseAt = -1.; // 即使目标断线销毁，也能从最后有效包计算一分钟。
	double mdPairLostAt = -1.; // 目标连续丢失 60 秒后才允许改配。
	double mdNextPairCheckAt = 0.; // DS 每 0.25 秒检查配对，不受时间膨胀影响。
	double mdNextSampleAt = 0.; // 真实时间按 30Hz 采样，不补发积压帧。
	double mdLastSentAt = -1.; // 静止每 0.5 秒补发，不受时间膨胀影响。
	int32 mnFollowingPlayerID = INDEX_NONE; // 目标改变时首帧直接定位。
	bool mbPlatformReported = false; // 防止重复发送可靠身份 RPC。
	bool mbWaitingForPicoLogged = false; // 等待首个 Pico 时只打印一次。
};
