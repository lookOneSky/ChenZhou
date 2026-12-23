#pragma once

#include "Components/ActorComponent.h"
#include "AndroidPixelStreamingInput.generated.h"

// Android 保留原 Pixel Streaming 输入组件的蓝图接口和 JSON 功能。
UCLASS(Blueprintable, ClassGroup = (PixelStreaming), meta = (BlueprintSpawnableComponent))
class CHENZHOU_API UAndroidPixelStreamingInput : public UActorComponent
{
	GENERATED_BODY()

public:
	DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnInput, const FString&, Descriptor);

	UAndroidPixelStreamingInput(const FObjectInitializer& ObjectInitializer);

	UFUNCTION(BlueprintCallable, Category = "PixelStreaming Input")
	void SendPixelStreamingResponse(const FString& Descriptor);

	UFUNCTION(BlueprintPure, Category = "PixelStreaming Input")
	void GetJsonStringValue(FString Descriptor, FString FieldName, FString& StringValue, bool& Success);

	UFUNCTION(BlueprintPure, Category = "PixelStreaming Input")
	void AddJsonStringValue(const FString& Descriptor, FString FieldName, FString StringValue, FString& NewDescriptor, bool& Success);

	// 保持原组件事件名称与参数，供 Android Cook 重定向使用。
	UPROPERTY(BlueprintAssignable, Category = "PixelStreaming Input")
	FOnInput OnInputEvent;
};
