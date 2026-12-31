#include "DasWebViewChenZhou.h"

#include "Async/Async.h"
#include "Framework/Application/SlateApplication.h"
#include "Misc/CommandLine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/Parse.h"
#include "RHICommandList.h"
#include "RenderingThread.h"
#include "Textures/SlateShaderResource.h"
#include "SWebBrowser.h"
#include "IWebBrowserSingleton.h"
#include "IWebBrowserWindow.h"
#include "WebBrowserModule.h"

void UDasWebViewChenZhou::InitializeWebView(const FString& strUrl, UObject* pBridge)
{
	if (mpWebBrowser.IsValid() && Bridge.IsValid())
	{
		mpWebBrowser->UnbindUObject(TEXT("daswebbridge"), Bridge.Get(), true);
	}
	Bridge = pBridge;
	if (mpWebBrowser.IsValid() && Bridge.IsValid())
	{
		mpWebBrowser->BindUObject(TEXT("daswebbridge"), Bridge.Get(), true);
	}
	LoadURL(strUrl);
}

void UDasWebViewChenZhou::LoadURL(const FString& strUrl)
{
	mstrUrl = strUrl;
	if (mpWebBrowser.IsValid())
	{
		mpWebBrowser->LoadURL(mstrUrl);
	}
}

void UDasWebViewChenZhou::ExecuteJavascript(const FString& strScript)
{
	if (mpWebBrowser.IsValid())
	{
		mpWebBrowser->ExecuteJavascript(strScript);
	}
}

void UDasWebViewChenZhou::SetRayCursor(const FVector2D& posUV)
{
	Super::SetRayCursor(posUV);
#if PLATFORM_ANDROID
	const bool bInside = posUV.X >= 0.0 && posUV.X < 1.0 && posUV.Y >= 0.0 && posUV.Y < 1.0;
	const FVector2D posHover = bInside ? posUV : FVector2D(-1.0, -1.0);
	if (mpWebBrowser.IsValid() && !mposLastHover.Equals(posHover, 0.00001))
	{
		// 系统 WebView 的原生鼠标事件才能更新 CSS :hover，派发 JS 事件无效。
		ExecuteJavascript(FString::Printf(TEXT("window.ChenZhouPointer && window.ChenZhouPointer.move(%.6f,%.6f);"), posHover.X, posHover.Y));
		mposLastHover = posHover;
	}
#endif
}

TSharedRef<SWidget> UDasWebViewChenZhou::RebuildWidget()
{
	Super::RebuildWidget();
	// 每次重建都独立采样，旧窗口的异步结果不能修改新窗口。
	++mnBrowserGeneration;
	mbTransparencyReadPending = false;
	mLastMousePixel = FColor::Transparent;
	mfTransparencySampleDelay = 0.0f;
	FCreateBrowserWindowSettings sSettings;
	sSettings.InitialURL = TEXT("about:blank");
	sSettings.bUseTransparency = true;
	sSettings.BackgroundColor = FColor::Transparent;
#if !PLATFORM_ANDROID
	sSettings.bThumbMouseButtonNavigation = true;
	// 保留引擎的禁用开关，不能因显式创建窗口绕过 -nocef 或配置。
	bool bBrowserEnabled = true;
	GConfig->GetBool(TEXT("Browser"), TEXT("bEnabled"), bBrowserEnabled, GEngineIni);
	mpBrowserWindow.Reset();
	if (!FParse::Param(FCommandLine::Get(), TEXT("nocef")) && bBrowserEnabled && IWebBrowserModule::IsAvailable() && IWebBrowserModule::Get().IsWebModuleAvailable())
	{
		mpBrowserWindow = IWebBrowserModule::Get().GetSingleton()->CreateBrowserWindow(sSettings);
	}
#else
	mpBrowserWindow = IWebBrowserModule::Get().GetSingleton()->CreateBrowserWindow(sSettings);
#endif
#if PLATFORM_ANDROID
	// 引擎 Android 三维浏览器默认停留在 1024x768，显式固定离屏纹理尺寸。
	if (mpBrowserWindow.IsValid())
	{
		mpBrowserWindow->SetViewportSize(FIntPoint(1920, 1080), FIntPoint::ZeroValue);
	}
#endif
	mpWebBrowser = SNew(SWebBrowser, mpBrowserWindow)
		.InitialURL(TEXT("about:blank"))
		.ShowControls(false)
		.ShowAddressBar(false)
		.ShowInitialThrobber(false)
		.SupportsTransparency(true)
		.OnLoadCompleted(FSimpleDelegate::CreateUObject(this, &UDasWebViewChenZhou::HandleLoadCompleted))
		.BackgroundColor(FColor::Transparent);
#if !PLATFORM_ANDROID
	// 视觉透明不会自动穿透，首次桌面采样前先放行鼠标。
	mpWebBrowser->SetVisibility(EVisibility::HitTestInvisible);
#endif
	// 先永久绑定再导航，首次脚本和页面刷新都能发现 UE 通道。
	if (Bridge.IsValid())
	{
		mpWebBrowser->BindUObject(TEXT("daswebbridge"), Bridge.Get(), true);
	}
	if (!mstrUrl.IsEmpty())
	{
		mpWebBrowser->LoadURL(mstrUrl);
	}
	return mpWebBrowser.ToSharedRef();
}

void UDasWebViewChenZhou::NativeTick(const FGeometry& geoWidget, float fDeltaTime)
{
	Super::NativeTick(geoWidget, fDeltaTime);
#if !PLATFORM_ANDROID
	if (!mpWebBrowser.IsValid())
	{
		return;
	}
	// 世界面板继续使用射线命中，只有桌面视口读取系统鼠标下的像素。
	if (!IsInViewport())
	{
		mpWebBrowser->SetVisibility(EVisibility::Visible);
		return;
	}
	if (!FSlateApplication::IsInitialized())
	{
		return;
	}
	// 按下期间保留命中状态，让网页和场景拖动都能收到松键。
	if (FSlateApplication::Get().GetPressedMouseButtons().Num() == 0)
	{
		mpWebBrowser->SetVisibility(mLastMousePixel.A < 10 ? EVisibility::HitTestInvisible : EVisibility::Visible);
	}
	mfTransparencySampleDelay += fDeltaTime;
	if (mfTransparencySampleDelay < 0.05f || mbTransparencyReadPending)
	{
		return;
	}
	mfTransparencySampleDelay = 0.0f;
	SampleMouseTransparency(geoWidget);
#endif
}

void UDasWebViewChenZhou::SampleMouseTransparency(const FGeometry& geoWidget)
{
#if !PLATFORM_ANDROID
	const FVector2D vLocalSize = geoWidget.GetLocalSize();
	const FVector2D vMousePosition = FSlateApplication::Get().GetCursorPos();
	const FVector2D vLocalMouse = geoWidget.AbsoluteToLocal(vMousePosition);
	if (!mpBrowserWindow.IsValid() || vLocalMouse.ContainsNaN() || vLocalSize.X <= 0.0 || vLocalSize.Y <= 0.0
		|| vLocalMouse.X < 0.0 || vLocalMouse.Y < 0.0 || vLocalMouse.X >= vLocalSize.X || vLocalMouse.Y >= vLocalSize.Y)
	{
		mLastMousePixel = FColor::Transparent;
		return;
	}
	FSlateShaderResource* pResource = mpBrowserWindow->GetTexture();
	if (!pResource || pResource->GetType() != ESlateShaderResource::NativeTexture || pResource->GetWidth() == 0 || pResource->GetHeight() == 0)
	{
		return;
	}
	const FTextureRHIRef pTextureRHI = static_cast<TSlateTexture<FTextureRHIRef>*>(pResource)->GetTypedResource();
	if (!pTextureRHI.IsValid())
	{
		return;
	}
	const int32 nWidth = pResource->GetWidth();
	const int32 nHeight = pResource->GetHeight();
	const int32 nX = FMath::Clamp(FMath::FloorToInt(vLocalMouse.X / vLocalSize.X * nWidth), 0, nWidth - 1);
	const int32 nY = FMath::Clamp(FMath::FloorToInt(vLocalMouse.Y / vLocalSize.Y * nHeight), 0, nHeight - 1);
	const FIntRect sRect(nX, nY, nX + 1, nY + 1);
	const uint32 nGeneration = mnBrowserGeneration;
	const TWeakObjectPtr<UDasWebViewChenZhou> pWeakThis(this);
	mbTransparencyReadPending = true;
	// 纹理保留到渲染命令结束，像素和弱引用按值传递，UObject 只在游戏线程访问。
	ENQUEUE_RENDER_COMMAND(ReadChenZhouWebAlpha)([pTextureRHI, sRect, nGeneration, pWeakThis, vMousePosition](FRHICommandListImmediate& RHICmdList)
	{
		TArray<FColor> aPixels;
		RHICmdList.ReadSurfaceData(pTextureRHI, sRect, aPixels, FReadSurfaceDataFlags());
		const FColor sPixel = aPixels.Num() > 0 ? aPixels[0] : FColor::Transparent;
		AsyncTask(ENamedThreads::GameThread, [sPixel, nGeneration, pWeakThis, vMousePosition]()
		{
			UDasWebViewChenZhou* pWidget = pWeakThis.Get();
			if (pWidget && pWidget->mnBrowserGeneration == nGeneration)
			{
				pWidget->mbTransparencyReadPending = false;
				// 鼠标已移动时丢弃旧位置的像素，下一次采样重新判断。
				if (pWidget->IsInViewport() && FSlateApplication::IsInitialized() && FSlateApplication::Get().GetCursorPos().Equals(vMousePosition, 1.0))
				{
					pWidget->mLastMousePixel = sPixel;
				}
			}
		});
	});
#endif
}

void UDasWebViewChenZhou::HandleLoadCompleted()
{
#if PLATFORM_ANDROID
	// 新页面即使射线没有移动，也需要重新接收悬停坐标。
	mposLastHover = FVector2D(-2.0, -2.0);
	// 离屏面板使用桌面逻辑宽度，抵消 Android 密度，避免手机布局超出 VR 视口。
	ExecuteJavascript(TEXT("(()=>{let m=document.querySelector('meta[name=viewport]');if(!m){m=document.createElement('meta');m.name='viewport';document.head.appendChild(m);}m.content='width=1920,initial-scale='+(1/(window.devicePixelRatio||1));})()"));
#endif
}

FReply UDasWebViewChenZhou::NativeOnFocusReceived(const FGeometry& geoWidget, const FFocusEvent& eFocus)
{
	// 将宿主获得的键盘焦点继续送入浏览器，网页输入框才能收到按键。
	if (mpWebBrowser.IsValid())
	{
		return FReply::Handled().SetUserFocus(mpWebBrowser.ToSharedRef(), eFocus.GetCause());
	}
	return Super::NativeOnFocusReceived(geoWidget, eFocus);
}

void UDasWebViewChenZhou::ReleaseSlateResources(bool bReleaseChildren)
{
	ShutdownWebView();
	Super::ReleaseSlateResources(bReleaseChildren);
}

void UDasWebViewChenZhou::ShutdownWebView()
{
	// 撤销在途读回，避免退出或重建后修改已关闭的浏览器。
	++mnBrowserGeneration;
	mbTransparencyReadPending = false;
	SetRayCursor(FVector2D(-1.0, -1.0));
	if (mpWebBrowser.IsValid())
	{
		if (Bridge.IsValid())
		{
			mpWebBrowser->UnbindUObject(TEXT("daswebbridge"), Bridge.Get(), true);
		}
		mpWebBrowser->StopLoad();
		mpWebBrowser.Reset();
	}
	if (mpBrowserWindow.IsValid())
	{
		// 原生窗口由此控件创建，退出时主动释放其离屏表面。
		mpBrowserWindow->CloseBrowser(true);
	}
	mpBrowserWindow.Reset();
}
