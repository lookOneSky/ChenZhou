#pragma once

#include "CoreMinimal.h"
#include "DasWidgetVRFullScreen.h"
#include "Engine/TimerHandle.h"
#include "DasWidgetChenZhou.generated.h"

class ADasManagerChenZhou;
class ADasInputMapPicoHandleChenZhou;
class ADasWidgetChenZhou;
class UDasWebBridgeChenZhou;
class UDasWebViewChenZhou;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_ThreeParams(FDasChenZhouWebMessage, ADasWidgetChenZhou*, Widget, const FString&, Action, const FString&, PayloadJson);

// 将郴州 Vue 页面接入 VR 面板和现有关卡、序列控制接口。
UCLASS(Blueprintable, Config = Game)
class CHENZHOU_API ADasWidgetChenZhou : public ADasWidgetVRFullScreen
{
	GENERATED_BODY()

public:
	ADasWidgetChenZhou();
	void SetManager(ADasManagerChenZhou* pManager);

	UFUNCTION(BlueprintCallable, Category = "ChenZhou|WebView")
	void ReloadWebView();

	// 与现有 Vue 的 window.ue.daswebbridge.onmessage 保持一致。
	UFUNCTION()
	void onmessage(const FString& Message);

	// PayloadJson 必须是 JSON 对象，供蓝图回传站点、提示和真实推演结果。
	UFUNCTION(BlueprintCallable, Category = "ChenZhou|WebView")
	void SendWebMessage(const FString& Action, const FString& PayloadJson);

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	void CaptureDebugPanel();
	void SendSceneReady();
	void SendCommandResult(bool bSuccess, const FString& strMessage);
	bool HandleControlMessage(const FString& strAction, const TSharedPtr<class FJsonObject>& pPayload);

public:
	// 默认使用 .49 主机的固定发布端口，可在配置或蓝图中修改。
	UPROPERTY(Config, EditAnywhere, BlueprintReadWrite, Category = "ChenZhou|WebView")
	FString WebViewUrl = TEXT("http://10.100.5.49:18090/");

	// 未内置实现的水系、图层、定位等业务通过此事件接入蓝图。
	UPROPERTY(BlueprintAssignable, Category = "ChenZhou|WebView")
	FDasChenZhouWebMessage OnWebViewMessage;

private:
	// 网页只绑定窄接口，避免导出 Actor 的全部继承函数。
	UPROPERTY(Transient)
	TObjectPtr<UDasWebBridgeChenZhou> WebBridge;

	// 面板持有网页控件，主控只提供业务接口。
	UPROPERTY(Transient)
	TObjectPtr<UDasWebViewChenZhou> WebView;

	UPROPERTY(Transient)
	TWeakObjectPtr<ADasManagerChenZhou> Manager;

	// 沿用通用映射的玩家就绪检查、输入挂接与释放。
	UPROPERTY(Transient)
	TObjectPtr<ADasInputMapPicoHandleChenZhou> InputMapping;
	// 只在网页握手或主控重新接入时通知，避免与 scene.sync 循环。
	bool mbWebReady = false;
	// 结束播放后忽略尚未送达的 JS 调用。
	bool mbShuttingDown = false;
	// 复用诊断定时器，避免连续请求排队读回或离场后截图。
	FTimerHandle mDebugCaptureTimer;
};
