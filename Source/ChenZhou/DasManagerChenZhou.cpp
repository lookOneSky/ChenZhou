#include "DasManagerChenZhou.h"

#include "DasWidgetChenZhou.h"

#include "Components/InputComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"
#include "TimerManager.h"
#include "Utils/DasLevelSequenceControlCurrent.h"

DEFINE_LOG_CATEGORY_STATIC(LogDasManagerChenZhou, Log, All);

ADasManagerChenZhou::ADasManagerChenZhou()
{
	SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Root")));
	// 关卡按加载参数显示，关闭父类的全局 Nanite 材质开关。
	MPC_ShowLevel = nullptr;
	WidgetChenZhouClass = ADasWidgetChenZhou::StaticClass();
}

void ADasManagerChenZhou::InitializeLevelControl()
{
	// 通过父类初始化扩展点集中配置，启动时只登记映射，按键后才加载。
	StartupLevelsToLoad.Empty();
	MapName2AllLevels.Empty();
	MapLevelOrder.Empty();
	// 每个示例按编号配对加载 Pico 场景和洪水关卡。
	const TArray<FString> arrLevelPaths[] =
	{
		{ TEXT("/Game/MAP/DanTi/Pico/L_HS_1_Pico"), TEXT("/Game/MAP/Map_HongShui1") },
		{ TEXT("/Game/MAP/DanTi/Pico/L_HS_2_Pico"), TEXT("/Game/MAP/Map_HongShui2") },
		{ TEXT("/Game/MAP/DanTi/Pico/L_HS_3_Pico"), TEXT("/Game/MAP/Map_HongShui3") },
		{ TEXT("/Game/MAP/DanTi/Pico/L_HS_4_Pico"), TEXT("/Game/MAP/Map_HongShui4") }
	};
	for (const TArray<FString>& arrLevelNames : arrLevelPaths)
	{
		const FString strSupportName = FString::Printf(TEXT("Scene_%d"), MapName2AllLevels.Num());
		MapName2AllLevels.Add(FLevelMapping(strSupportName, arrLevelNames));
		MapLevelOrder.Add(strSupportName);
	}
}

void ADasManagerChenZhou::BeginPlay()
{
	Super::BeginPlay();
	UWorld* pWorld = GetWorld();
	if (GetLevel() != pWorld->PersistentLevel)
	{
		UE_LOG(LogDasManagerChenZhou, Error, TEXT("Place ADasManagerChenZhou in the persistent level: %s"), *GetPathName());
		return;
	}
	for (TActorIterator<ADasManagerChenZhou> itManager(pWorld); itManager; ++itManager)
	{
		if (*itManager != this && itManager->mbManagerActive)
		{
			UE_LOG(LogDasManagerChenZhou, Error, TEXT("Only one ADasManagerChenZhou can control the world; skipping %s."), *GetPathName());
			return;
		}
	}

	mbShuttingDown = false;
	mbManagerActive = true;
	RegisterSequenceControlCurrent();
	RegisterWidgetChenZhou();
	// 定时处理关卡切换和控制器更换，加载状态通知沿用父类 Tick。
	pWorld->GetTimerManager().SetTimer(mServiceTimer, this, &ADasManagerChenZhou::Service, 0.05f, true);
	UpdateInputComponent();
}

void ADasManagerChenZhou::LoadConceptLevel(int32 LevelIndex)
{
	if (!mbManagerActive || mbShuttingDown || !MapName2AllLevels.IsValidIndex(LevelIndex))
	{
		return;
	}

	mnRequestedLevelIndex = LevelIndex;
	Service();
}

void ADasManagerChenZhou::UnloadCurrentLevel()
{
	mnRequestedLevelIndex = INDEX_NONE;
	Service();
}

ADasLevelSequenceControlCurrent* ADasManagerChenZhou::GetSequenceControlCurrent() const
{
	return SequenceControlCurrent;
}

APawn* ADasManagerChenZhou::GetScenePawn() const
{
	// 不缓存 Pawn，保持与当前本地控制器的实际控制对象一致。
	const UGameInstance* pGameInstance = GetGameInstance();
	APlayerController* pPlayer = pGameInstance ? pGameInstance->GetFirstLocalPlayerController(GetWorld()) : nullptr;
	return IsValid(pPlayer) && IsValid(pPlayer->GetPawn()) ? pPlayer->GetPawn() : nullptr;
}

void ADasManagerChenZhou::RegisterWidgetChenZhou()
{
	UWorld* pWorld = GetWorld();
	if (!pWorld || GetNetMode() == NM_DedicatedServer)
	{
		return;
	}
	// 复用关卡中的面板，保留自定义位置和网页地址。
	for (TActorIterator<ADasWidgetChenZhou> itWidget(pWorld); itWidget; ++itWidget)
	{
		if (itWidget->GetLevel() == pWorld->PersistentLevel)
		{
			WidgetChenZhou = *itWidget;
			break;
		}
	}
	if (!IsValid(WidgetChenZhou) && WidgetChenZhouClass)
	{
		FActorSpawnParameters stSpawnParameters;
		stSpawnParameters.Owner = this;
		stSpawnParameters.OverrideLevel = pWorld->PersistentLevel;
		stSpawnParameters.ObjectFlags |= RF_Transient;
		WidgetChenZhou = pWorld->SpawnActor<ADasWidgetChenZhou>(WidgetChenZhouClass, GetActorTransform(), stSpawnParameters);
		mbOwnsWidgetChenZhou = IsValid(WidgetChenZhou);
	}
	if (IsValid(WidgetChenZhou))
	{
		WidgetChenZhou->SetManager(this);
	}
}

void ADasManagerChenZhou::RegisterSequenceControlCurrent()
{
	UWorld* pWorld = GetWorld();
	if (!pWorld || IsValid(SequenceControlCurrent))
	{
		return;
	}

	// 优先复用持久关卡中的现有控制器，保留其配置和归属。
	int32 nControlCount = 0;
	for (TActorIterator<ADasLevelSequenceControlCurrent> itControl(pWorld); itControl; ++itControl)
	{
		if (itControl->GetLevel() == pWorld->PersistentLevel)
		{
			if (!SequenceControlCurrent)
			{
				SequenceControlCurrent = *itControl;
			}
			++nControlCount;
		}
	}
	if (nControlCount > 1)
	{
		UE_LOG(LogDasManagerChenZhou, Warning, TEXT("Multiple current sequence controls are placed in the persistent level; keep only one to avoid repeated input."));
	}
	if (SequenceControlCurrent)
	{
		return;
	}

	// 自建控制器属于持久关卡，切换概念关卡时保持可用。
	FActorSpawnParameters stSpawnParameters;
	stSpawnParameters.Owner = this;
	stSpawnParameters.OverrideLevel = pWorld->PersistentLevel;
	stSpawnParameters.ObjectFlags |= RF_Transient;
	SequenceControlCurrent = pWorld->SpawnActor<ADasLevelSequenceControlCurrent>(ADasLevelSequenceControlCurrent::StaticClass(), GetActorTransform(), stSpawnParameters);
	mbOwnsSequenceControlCurrent = IsValid(SequenceControlCurrent);
	if (!mbOwnsSequenceControlCurrent)
	{
		UE_LOG(LogDasManagerChenZhou, Error, TEXT("Cannot create the current sequence control."));
	}
}

void ADasManagerChenZhou::Service()
{
	if (!mbManagerActive || mbShuttingDown)
	{
		return;
	}

	UpdateInputComponent();
	// 异步加载失败时卸载整组，允许再次选择该组重试。
	if (!mbUnloading && MapName2AllLevels.IsValidIndex(mnCurrentLevelIndex) && mnRequestedLevelIndex == mnCurrentLevelIndex)
	{
		for (const FString& strLevelName : MapName2AllLevels[mnCurrentLevelIndex].LevelNames)
		{
			const ULevelStreaming* pStreamingLevel = FindStreamingLevel(strLevelName);
			if (pStreamingLevel && pStreamingLevel->GetLevelStreamingState() == ELevelStreamingState::FailedToLoad)
			{
				UE_LOG(LogDasManagerChenZhou, Error, TEXT("Cannot load concept level: %s"), *strLevelName);
				mnRequestedLevelIndex = INDEX_NONE;
				break;
			}
		}
	}
	if (MapName2AllLevels.IsValidIndex(mnCurrentLevelIndex) && (mbUnloading || mnRequestedLevelIndex != mnCurrentLevelIndex))
	{
		if (!mbUnloading)
		{
			UnloadLevelSupportName(MapName2AllLevels[mnCurrentLevelIndex].SupportName);
			mbUnloading = true;
		}
		if (!IsCurrentLevelUnloaded())
		{
			return;
		}
		mnCurrentLevelIndex = INDEX_NONE;
		mbUnloading = false;
	}

	// 只切换关卡组，不加载序列资产，也不干预关卡内已有序列。
	if (mnCurrentLevelIndex == INDEX_NONE && MapName2AllLevels.IsValidIndex(mnRequestedLevelIndex))
	{
		mnCurrentLevelIndex = mnRequestedLevelIndex;
		if (!LoadLevelSupportName(MapName2AllLevels[mnCurrentLevelIndex].SupportName, true))
		{
			mnRequestedLevelIndex = INDEX_NONE;
		}
	}
}

bool ADasManagerChenZhou::IsCurrentLevelUnloaded() const
{
	for (const FString& strLevelName : MapName2AllLevels[mnCurrentLevelIndex].LevelNames)
	{
		const ULevelStreaming* pStreamingLevel = FindStreamingLevel(strLevelName);
		if (pStreamingLevel && (pStreamingLevel->HasLoadedLevel() || pStreamingLevel->HasLoadRequestPending()))
		{
			return false;
		}
	}
	return true;
}

void ADasManagerChenZhou::UpdateInputComponent()
{
	APlayerController* pLocalController = nullptr;
	for (FConstPlayerControllerIterator itController = GetWorld()->GetPlayerControllerIterator(); itController; ++itController)
	{
		APlayerController* pController = itController->Get();
		if (pController && pController->IsLocalController())
		{
			pLocalController = pController;
			break;
		}
	}
	if (pLocalController == mpInputController.Get())
	{
		return;
	}

	RemoveInputComponent();
	if (!pLocalController)
	{
		return;
	}

	LevelInput = NewObject<UInputComponent>(this);
	LevelInput->Priority = 10000;
	LevelInput->bBlockInput = false;
	LevelInput->RegisterComponent();
	const FKey arrLevelKeys[] = { EKeys::Q, EKeys::W, EKeys::E, EKeys::R };
	for (const FKey& oKey : arrLevelKeys)
	{
		LevelInput->BindKey(oKey, IE_Pressed, this, &ADasManagerChenZhou::HandleLevelKey).bConsumeInput = true;
	}
	pLocalController->PushInputComponent(LevelInput);
	mpInputController = pLocalController;
}

void ADasManagerChenZhou::HandleLevelKey(FKey Key)
{
	const FKey arrLevelKeys[] = { EKeys::Q, EKeys::W, EKeys::E, EKeys::R };
	for (int32 nLevelIndex = 0; nLevelIndex < UE_ARRAY_COUNT(arrLevelKeys); ++nLevelIndex)
	{
		if (Key == arrLevelKeys[nLevelIndex])
		{
			LoadConceptLevel(nLevelIndex);
			return;
		}
	}
}

void ADasManagerChenZhou::RemoveInputComponent()
{
	if (LevelInput)
	{
		if (APlayerController* pController = mpInputController.Get())
		{
			pController->PopInputComponent(LevelInput);
		}
		LevelInput->DestroyComponent();
		LevelInput = nullptr;
	}
	mpInputController.Reset();
}

void ADasManagerChenZhou::Shutdown()
{
	if (mbShuttingDown)
	{
		return;
	}

	mbShuttingDown = true;
	mbManagerActive = false;
	GetWorld()->GetTimerManager().ClearTimer(mServiceTimer);
	RemoveInputComponent();
	if (IsValid(WidgetChenZhou))
	{
		WidgetChenZhou->SetManager(nullptr);
		if (mbOwnsWidgetChenZhou)
		{
			WidgetChenZhou->Destroy();
		}
	}
	WidgetChenZhou = nullptr;
	mbOwnsWidgetChenZhou = false;
	if (mbOwnsSequenceControlCurrent && IsValid(SequenceControlCurrent))
	{
		SequenceControlCurrent->Destroy();
	}
	SequenceControlCurrent = nullptr;
	mbOwnsSequenceControlCurrent = false;
	if (MapName2AllLevels.IsValidIndex(mnCurrentLevelIndex))
	{
		UnloadLevelSupportName(MapName2AllLevels[mnCurrentLevelIndex].SupportName);
	}
	mnCurrentLevelIndex = INDEX_NONE;
	mnRequestedLevelIndex = INDEX_NONE;
	mbUnloading = false;
}

void ADasManagerChenZhou::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	Shutdown();
	Super::EndPlay(EndPlayReason);
}
