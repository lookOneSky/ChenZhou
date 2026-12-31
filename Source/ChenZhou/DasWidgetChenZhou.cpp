#include "DasWidgetChenZhou.h"
#include "DasMenuInteraction.h" // 调用交互组件方法需要完整类型。

#include "Components/WidgetComponent.h"
#include "DasInputMapPicoHandleChenZhou.h"
#include "DasManagerChenZhou.h"
#include "DasWebBridgeChenZhou.h"
#include "DasWebViewChenZhou.h"
#include "Dom/JsonObject.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "ImageUtils.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/BufferArchive.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "TimerManager.h"
#include "Utils/DasLevelSequenceControlCurrent.h"

DEFINE_LOG_CATEGORY_STATIC(LogDasWidgetChenZhou, Log, All);

ADasWidgetChenZhou::ADasWidgetChenZhou()
{
	// 网页异步加载和动画需要持续绘制，不能沿用普通菜单的手动重绘。
	GetWidgetComponent()->SetManuallyRedraw(false);
	// 网页输入框需要允许世界面板取得键盘焦点。
	GetWidgetComponent()->SetWindowFocusable(true);
	// 中指扳机按住拖动整个面板，食指扳机仍用于网页点击。
	GetWidgetInteraction()->SetPanelPanningEnabled(true);
}

void ADasWidgetChenZhou::BeginPlay()
{
	mbShuttingDown = false;
	mbWebReady = false;
	Super::BeginPlay();
	if (GetNetMode() == NM_DedicatedServer)
	{
		return;
	}
	WebView = CreateWidget<UDasWebViewChenZhou>(GetWorld());
	if (!WebView)
	{
		UE_LOG(LogDasWidgetChenZhou, Error, TEXT("Cannot create the ChenZhou WebView."));
		return;
	}
	// 视口焦点先交给 UMG 包装，再由网页控件转交实际浏览器。
	WebView->SetIsFocusable(true);
	WebBridge = NewObject<UDasWebBridgeChenZhou>(this);
	WebBridge->Initialize(this);
	WebView->InitializeWebView(WebViewUrl, WebBridge);
	SetWidget(WebView);
	// 两端接入交给输入映射，面板不再扫描或自行采样输入组件。
	FActorSpawnParameters sParams;
	sParams.Owner = this;
	sParams.OverrideLevel = GetLevel();
	sParams.ObjectFlags |= RF_Transient;
	InputMapping = GetWorld()->SpawnActor<ADasInputMapPicoHandleChenZhou>(sParams);
}

void ADasWidgetChenZhou::SetManager(ADasManagerChenZhou* pManager)
{
	if (Manager.Get() == pManager)
	{
		return;
	}
	Manager = pManager;
	SendSceneReady();
}

void ADasWidgetChenZhou::ReloadWebView()
{
	if (WebView)
	{
		mbWebReady = false;
		WebView->LoadURL(WebViewUrl);
	}
}

void ADasWidgetChenZhou::onmessage(const FString& Message)
{
	// 仅接收本页面版本的对象消息，避免无效数据进入业务事件。
	if (mbShuttingDown || Message.Len() > 65536)
	{
		return;
	}
	TSharedPtr<FJsonObject> pMessage;
	const TSharedRef<TJsonReader<>> pReader = TJsonReaderFactory<>::Create(Message);
	FString strSource;
	FString strAction;
	double fVersion = 0.0;
	const TSharedPtr<FJsonObject>* pPayload = nullptr;
	if (!FJsonSerializer::Deserialize(pReader, pMessage) || !pMessage.IsValid()
		|| !pMessage->TryGetStringField(TEXT("source"), strSource) || strSource != TEXT("sanjiang-vue")
		|| !pMessage->TryGetNumberField(TEXT("version"), fVersion) || fVersion != 1.0
		|| !pMessage->TryGetStringField(TEXT("action"), strAction) || strAction.IsEmpty()
		|| !pMessage->TryGetObjectField(TEXT("payload"), pPayload))
	{
		UE_LOG(LogDasWidgetChenZhou, Warning, TEXT("Invalid ChenZhou WebView message."));
		return;
	}

	if (strAction == TEXT("app.ready"))
	{
		// 真机日志明确记录页面已挂载且双向消息桥可用。
		UE_LOG(LogDasWidgetChenZhou, Log, TEXT("WebView app.ready received; message bridge connected."));
		mbWebReady = true;
		SendSceneReady();
#if !UE_BUILD_SHIPPING
		// 仅显式诊断请求触发 GPU 读回，正常启动不截图。
		bool bDebugCapture = false;
		if ((*pPayload)->TryGetBoolField(TEXT("debug_capture"), bDebugCapture) && bDebugCapture)
		{
			GetWorldTimerManager().SetTimer(mDebugCaptureTimer, this, &ADasWidgetChenZhou::CaptureDebugPanel, 2.0f, false);
		}
#endif
	}
	else
	{
		HandleControlMessage(strAction, *pPayload);
	}
	FString strPayloadJson;
	FJsonSerializer::Serialize(pPayload->ToSharedRef(), TJsonWriterFactory<>::Create(&strPayloadJson));
	OnWebViewMessage.Broadcast(this, strAction, strPayloadJson);
}

bool ADasWidgetChenZhou::HandleControlMessage(const FString& strAction, const TSharedPtr<FJsonObject>& pPayload)
{
	const bool bLevelCommand = strAction == TEXT("level.load") || strAction == TEXT("level.unload");
	const bool bSequenceCommand = strAction == TEXT("sequence.play") || strAction == TEXT("sequence.pause")
		|| strAction == TEXT("sequence.resume") || strAction == TEXT("sequence.stop");
	if (!bLevelCommand && !bSequenceCommand)
	{
		return false;
	}
	ADasManagerChenZhou* pManager = Manager.Get();
	if (!pManager)
	{
		SendCommandResult(false, TEXT("场景主控尚未接入"));
		return true;
	}
	if (strAction == TEXT("level.load"))
	{
		double fIndex = -1.0;
		if (!pPayload->TryGetNumberField(TEXT("index"), fIndex) || !FMath::IsFinite(fIndex)
			|| fIndex < 0.0 || fIndex > 3.0 || fIndex != FMath::FloorToDouble(fIndex))
		{
			SendCommandResult(false, TEXT("场景索引必须是 0～3 的整数"));
			return true;
		}
		pManager->LoadConceptLevel(static_cast<int32>(fIndex));
		SendCommandResult(true, FString::Printf(TEXT("已请求加载场景 %d"), static_cast<int32>(fIndex) + 1));
		return true;
	}
	if (strAction == TEXT("level.unload"))
	{
		pManager->UnloadCurrentLevel();
		SendCommandResult(true, TEXT("已请求卸载当前场景"));
		return true;
	}

	ADasLevelSequenceControlCurrent* pSequenceControl = pManager->GetSequenceControlCurrent();
	bool bSuccess = false;
	if (IsValid(pSequenceControl))
	{
		if (strAction == TEXT("sequence.play"))
		{
			bSuccess = pSequenceControl->PlaySequence();
		}
		else if (strAction == TEXT("sequence.pause"))
		{
			bSuccess = pSequenceControl->PauseSequence();
		}
		else if (strAction == TEXT("sequence.resume"))
		{
			bSuccess = pSequenceControl->ResumeSequence();
		}
		else if (strAction == TEXT("sequence.stop"))
		{
			bSuccess = pSequenceControl->StopSequence();
		}
	}
	SendCommandResult(bSuccess, bSuccess ? TEXT("序列操作已执行") : TEXT("当前没有可操作的唯一序列，请检查关卡与序列状态"));
	return true;
}

void ADasWidgetChenZhou::SendWebMessage(const FString& Action, const FString& PayloadJson)
{
	if (!WebView || Action.IsEmpty())
	{
		return;
	}
	TSharedPtr<FJsonObject> pPayload;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(PayloadJson), pPayload) || !pPayload.IsValid())
	{
		UE_LOG(LogDasWidgetChenZhou, Warning, TEXT("WebView response payload must be a JSON object."));
		return;
	}
	const TSharedRef<FJsonObject> pMessage = MakeShared<FJsonObject>();
	pMessage->SetStringField(TEXT("action"), Action);
	pMessage->SetObjectField(TEXT("payload"), pPayload);
	FString strMessage;
	FJsonSerializer::Serialize(pMessage, TJsonWriterFactory<>::Create(&strMessage));
	// 通过 JSON 序列化嵌入对象，避免直接拼接业务字符串。
	WebView->ExecuteJavascript(FString::Printf(TEXT("window.SanjiangUE && window.SanjiangUE.receive(%s);"), *strMessage));
}

void ADasWidgetChenZhou::CaptureDebugPanel()
{
#if !UE_BUILD_SHIPPING
	if (mbShuttingDown)
	{
		return;
	}
	UWidgetComponent* pPanel = GetWidgetComponent();
	UTextureRenderTarget2D* pTarget = pPanel->GetRenderTarget();
	APlayerController* pPlayer = GetWorld()->GetFirstPlayerController();
	FVector posView = FVector::ZeroVector;
	FRotator rotView = FRotator::ZeroRotator;
	if (pPlayer)
	{
		pPlayer->GetPlayerViewPoint(posView, rotView);
	}
	UE_LOG(LogDasWidgetChenZhou, Log, TEXT("PanelDebug Actor=%s Panel=%s Draw=%s Scale=%s ViewTarget=%s View=%s/%s"), *GetActorTransform().ToString(), *pPanel->GetRelativeTransform().ToString(), *pPanel->GetCurrentDrawSize().ToString(), *pPanel->GetComponentScale().ToString(), *GetNameSafe(pPlayer ? pPlayer->GetViewTarget() : nullptr), *posView.ToString(), *rotView.ToString());
	if (pTarget)
	{
		const FString strDirectory = FPaths::ProjectSavedDir() / TEXT("Diagnostics");
		IFileManager::Get().MakeDirectory(*strDirectory, true);
		FBufferArchive sImage;
		if (FImageUtils::ExportRenderTarget2DAsPNG(pTarget, sImage))
		{
			FFileHelper::SaveArrayToFile(sImage, *(strDirectory / TEXT("WebPanel.png")));
		}
	}
#endif
}

void ADasWidgetChenZhou::SendSceneReady()
{
	if (mbWebReady && Manager.IsValid())
	{
		SendWebMessage(TEXT("scene.ready"), TEXT("{}"));
	}
}

void ADasWidgetChenZhou::SendCommandResult(bool bSuccess, const FString& strMessage)
{
	const TSharedRef<FJsonObject> pPayload = MakeShared<FJsonObject>();
	pPayload->SetBoolField(TEXT("success"), bSuccess);
	pPayload->SetStringField(TEXT("message"), strMessage);
	FString strPayloadJson;
	FJsonSerializer::Serialize(pPayload, TJsonWriterFactory<>::Create(&strPayloadJson));
	SendWebMessage(TEXT("command.result"), strPayloadJson);
}

void ADasWidgetChenZhou::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	mbShuttingDown = true;
	mbWebReady = false;
	GetWorldTimerManager().ClearTimer(mDebugCaptureTimer);
	Manager.Reset();
	// 先由通用映射撤销输入和视口，再解绑网页。
	if (IsValid(InputMapping))
	{
		InputMapping->Destroy();
	}
	InputMapping = nullptr;
	// 离开关卡时先解绑消息桥并停止页面，再释放桥接对象。
	if (WebView)
	{
		WebView->ShutdownWebView();
	}
	Super::EndPlay(EndPlayReason);
	WebView = nullptr;
	WebBridge = nullptr;
}
