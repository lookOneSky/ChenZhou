#pragma once

#include "CoreMinimal.h"
#include "DasInputMapPicoHandle.h"
#include "DasInputMapPicoHandleChenZhou.generated.h"

class ADasPicoHandleLine;
class UUserWidget;

// 沿用 GAJ 的接入方式，基类统一管理玩家就绪与 PICO 输入生命周期。
UCLASS()
class CHENZHOU_API ADasInputMapPicoHandleChenZhou : public ADasInputMapPicoHandle
{
	GENERATED_BODY()

protected:
	virtual bool InitializeInteraction(APlayerController* pPlayer, ADasToolControl* pToolControl, UDasComponentInputPico* pPicoInput) override;
	virtual void ReleaseInteraction() override;

private:
	// 桌面直接托管网页，VR 仍由所属面板托管。
	UPROPERTY(Transient)
	TObjectPtr<UUserWidget> DesktopWidget;

	TWeakObjectPtr<APlayerController> mpDesktopPlayer; // 退出时恢复光标与游戏输入。
	bool mbPreviousMouseCursor = false;
	TWeakObjectPtr<ADasPicoHandleLine> mpOwnedLine; // 只释放自行创建的射线。
};
