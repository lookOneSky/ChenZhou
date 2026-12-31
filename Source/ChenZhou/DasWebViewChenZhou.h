#pragma once

#include "CoreMinimal.h"
#include "DasUserWidget.h"
#include "DasWebViewChenZhou.generated.h"

class SWebBrowser;
class IWebBrowserWindow;

// 为 VR 面板提供透明网页和现有 daswebbridge 消息入口。
// 复用界面内射线光标，随网页纹理一起提交到 Pico 合成层。
UCLASS()
class CHENZHOU_API UDasWebViewChenZhou : public UDasUserWidget
{
	GENERATED_BODY()

public:
	void InitializeWebView(const FString& strUrl, UObject* pBridge);
	void LoadURL(const FString& strUrl);
	void ExecuteJavascript(const FString& strScript);
	// Android 浏览器额外接收未按扳机的原生鼠标悬停。
	virtual void SetRayCursor(const FVector2D& posUV) override;
	// 宿主结束播放时立即撤销桥，避免等待 GC 才关闭网页。
	void ShutdownWebView();

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;
	virtual void NativeTick(const FGeometry& geoWidget, float fDeltaTime) override;
	virtual FReply NativeOnFocusReceived(const FGeometry& geoWidget, const FFocusEvent& eFocus) override;
	virtual void ReleaseSlateResources(bool bReleaseChildren) override;

private:
	void HandleLoadCompleted();
	// 按桌面鼠标位置读取网页 Alpha，透明区域不参与命中测试。
	void SampleMouseTransparency(const FGeometry& geoWidget);

	// 桥由宿主 Actor 持有，网页不延长其生命周期。
	UPROPERTY(Transient)
	TWeakObjectPtr<UObject> Bridge;

	// Slate 重建时保留最后一次请求的网页地址。
	FString mstrUrl;
	TSharedPtr<SWebBrowser> mpWebBrowser;
	// 保留浏览器窗口用于读取透明度，Android 额外固定离屏纹理尺寸。
	TSharedPtr<IWebBrowserWindow> mpBrowserWindow;
	FVector2D mposLastHover = FVector2D(-1.0, -1.0); // 合并静止射线，离开时清除网页悬停。
	FColor mLastMousePixel = FColor::Transparent; // 首次像素就绪前默认穿透。
	float mfTransparencySampleDelay = 0.0f; // 合并高频鼠标采样。
	uint32 mnBrowserGeneration = 0; // 丢弃重建或关闭前发出的读回结果。
	bool mbTransparencyReadPending = false; // 同时只保留一次像素读回。
};
