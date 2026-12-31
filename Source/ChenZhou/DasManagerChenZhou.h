#pragma once

#include "CoreMinimal.h"
#include "Engine/TimerHandle.h"
#include "Tool/LevelControl.h"
#include "DasManagerChenZhou.generated.h"

class ADasLevelSequenceControlCurrent;
class ADasWidgetChenZhou;
class APawn;
class APlayerController;
class UInputComponent;
struct FKey;

// 管理概念关卡组，并注册独立的当前序列控制器。
UCLASS()
class CHENZHOU_API ADasManagerChenZhou : public ALevelControl
{
	GENERATED_BODY()

public:
	ADasManagerChenZhou();

	// Q/W/E/R 对应关卡组索引 0～3，加载不控制序列。
	UFUNCTION(BlueprintCallable, Category = "ConceptLevel")
	void LoadConceptLevel(int32 LevelIndex);
	UFUNCTION(BlueprintCallable, Category = "ConceptLevel")
	void UnloadCurrentLevel();
	// 网页面板复用主控登记的序列控制器。
	UFUNCTION(BlueprintPure, Category = "LevelSequenceControl")
	ADasLevelSequenceControlCurrent* GetSequenceControlCurrent() const;
	// 每次查询当前本地玩家的 Pawn，供关卡逻辑使用。
	UFUNCTION(BlueprintPure, Category = "ConceptLevel")
	APawn* GetScenePawn() const;

protected:
	virtual void InitializeLevelControl() override;
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	void RegisterSequenceControlCurrent();
	void RegisterWidgetChenZhou();
	void Service();
	bool IsCurrentLevelUnloaded() const;
	void UpdateInputComponent();
	void RemoveInputComponent();
	void HandleLevelKey(FKey Key);
	void Shutdown();

	// 启动时复用或创建，供蓝图访问独立的序列控制接口。
	UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Transient, Category = "LevelSequenceControl", meta = (AllowPrivateAccess = "true"))
	TObjectPtr<ADasLevelSequenceControlCurrent> SequenceControlCurrent;

	// 可指定面板蓝图子类；持久关卡已有实例时优先复用。
	UPROPERTY(EditAnywhere, Category = "ChenZhou|WebView")
	TSubclassOf<ADasWidgetChenZhou> WidgetChenZhouClass;

	UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Transient, Category = "ChenZhou|WebView", meta = (AllowPrivateAccess = "true"))
	TObjectPtr<ADasWidgetChenZhou> WidgetChenZhou;

	// 仅接收关卡组切换按键，序列输入由独立 Actor 处理。
	UPROPERTY(Transient)
	TObjectPtr<UInputComponent> LevelInput;

	// 控制器重建后重新接入输入。
	TWeakObjectPtr<APlayerController> mpInputController;
	FTimerHandle mServiceTimer;
	// 等当前组完全卸载后，再加载最后一次请求的关卡组。
	int32 mnCurrentLevelIndex = INDEX_NONE;
	int32 mnRequestedLevelIndex = INDEX_NONE;
	bool mbUnloading = false;
	// 只销毁主控自行创建的序列控制器。
	bool mbOwnsSequenceControlCurrent = false;
	// 仅销毁主控自己创建的网页面板。
	bool mbOwnsWidgetChenZhou = false;
	// 同一世界只允许一个主控入口接管关卡输入。
	bool mbManagerActive = false;
	bool mbShuttingDown = false;
};
