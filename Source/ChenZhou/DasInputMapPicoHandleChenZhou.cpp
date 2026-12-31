#include "DasInputMapPicoHandleChenZhou.h"

#include "Blueprint/UserWidget.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "DasComponentInputPico.h"
#include "DasMenuInteraction.h"
#include "DasPicoHandleLine.h"
#include "DasWidgetChenZhou.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"

bool ADasInputMapPicoHandleChenZhou::InitializeInteraction(APlayerController* pPlayer, ADasToolControl* pToolControl, UDasComponentInputPico* pPicoInput)
{
	ADasWidgetChenZhou* pPanel = Cast<ADasWidgetChenZhou>(GetOwner());
	if (!IsValid(pPanel) || !pPanel->GetWidget())
	{
		return false;
	}
	if (!pPicoInput)
	{
		// 与 GAJ 一样直接接入玩家视口，默认铺满并由 UMG 接收鼠标。
		DesktopWidget = pPanel->GetWidget();
		pPanel->SetWidget(nullptr);
		pPanel->SetPanelVisible(false);
		DesktopWidget->SetOwningPlayer(pPlayer);
		if (!DesktopWidget->AddToPlayerScreen(100))
		{
			pPanel->SetWidget(DesktopWidget);
			DesktopWidget = nullptr;
			return false;
		}
		mpDesktopPlayer = pPlayer;
		mbPreviousMouseCursor = pPlayer->bShowMouseCursor;
		FInputModeGameAndUI sInputMode;
		sInputMode.SetHideCursorDuringCapture(false);
		sInputMode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		pPlayer->SetInputMode(sInputMode);
		pPlayer->bShowMouseCursor = true;
		// 网页由鼠标点击取得焦点，启动时保留场景键盘输入。
		UWidgetBlueprintLibrary::SetFocusToGameViewport();
		return true;
	}

	// 复用预置射线；关卡未提供时补齐，手柄采样由映射基类挂接的组件负责。
	ADasPicoHandleLine* pLine = Cast<ADasPicoHandleLine>(UGameplayStatics::GetActorOfClass(this, ADasPicoHandleLine::StaticClass()));
	if (!pLine)
	{
		FActorSpawnParameters sParams;
		sParams.Owner = this;
		sParams.OverrideLevel = GetLevel();
		sParams.ObjectFlags |= RF_Transient;
		pLine = GetWorld()->SpawnActor<ADasPicoHandleLine>(sParams);
		mpOwnedLine = pLine;
	}
	if (!IsValid(pLine))
	{
		return false;
	}
	// 菜单优先于已有通用手柄输入（-10），仍让鼠标和触屏优先。
	pPicoInput->InputPriority = -9;
	UDasMenuInteraction* pInteraction = pPanel->GetWidgetInteraction();
	pInteraction->SetupPointer(pPanel->GetWidgetComponent(), pLine);
	pPicoInput->SetMenuInteraction(pInteraction);
	return true;
}

void ADasInputMapPicoHandleChenZhou::ReleaseInteraction()
{
	// 基类先撤销手柄捕获，这里只清理本映射提供的桌面显示和射线。
	if (DesktopWidget)
	{
		DesktopWidget->RemoveFromParent();
		DesktopWidget = nullptr;
	}
	if (APlayerController* pPlayer = mpDesktopPlayer.Get())
	{
		pPlayer->bShowMouseCursor = mbPreviousMouseCursor;
		pPlayer->SetInputMode(FInputModeGameOnly());
	}
	mpDesktopPlayer.Reset();
	if (ADasPicoHandleLine* pLine = mpOwnedLine.Get())
	{
		pLine->Destroy();
	}
	mpOwnedLine.Reset();
}
