#include "AndroidPixelStreamingInput.h"

#include "Dom/JsonObject.h"
#include "Policies/CondensedJsonPrintPolicy.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"

UAndroidPixelStreamingInput::UAndroidPixelStreamingInput(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	bAutoActivate = true;
	PrimaryComponentTick.bCanEverTick = true;
	SetComponentTickEnabled(true);
}

void UAndroidPixelStreamingInput::SendPixelStreamingResponse(const FString& Descriptor)
{
	// Android 不支持 Pixel Streaming 服务端，保留调用入口但不发送响应。
}

void UAndroidPixelStreamingInput::GetJsonStringValue(FString Descriptor, FString FieldName, FString& StringValue, bool& Success)
{
	Success = false;
	TSharedPtr<FJsonObject> pJsonObject;
	TSharedRef<TJsonReader<>> pJsonReader = TJsonReaderFactory<>::Create(Descriptor);
	if (!FJsonSerializer::Deserialize(pJsonReader, pJsonObject) || !pJsonObject.IsValid())
	{
		return;
	}

	const TSharedPtr<FJsonObject>* pCurrentObject = &pJsonObject;
	const FString strOriginalFieldName = FieldName;
	if (FieldName.Contains(TEXT(".")))
	{
		// 与原接口一致，优先解析嵌套对象，再尝试包含句点的字段名。
		TArray<FString> arrFieldComponents;
		FieldName.ParseIntoArray(arrFieldComponents, TEXT("."));
		if (arrFieldComponents.IsEmpty())
		{
			return;
		}
		FieldName = arrFieldComponents.Pop();
		for (const FString& strFieldComponent : arrFieldComponents)
		{
			if (!(*pCurrentObject)->TryGetObjectField(strFieldComponent, pCurrentObject))
			{
				Success = (*pCurrentObject)->TryGetStringField(strOriginalFieldName, StringValue);
				return;
			}
		}
	}
	Success = (*pCurrentObject)->TryGetStringField(FieldName, StringValue);
}

void UAndroidPixelStreamingInput::AddJsonStringValue(const FString& Descriptor, FString FieldName, FString StringValue, FString& NewDescriptor, bool& Success)
{
	Success = false;
	TSharedPtr<FJsonObject> pJsonObject = MakeShared<FJsonObject>();
	if (!Descriptor.IsEmpty())
	{
		TSharedRef<TJsonReader<>> pJsonReader = TJsonReaderFactory<>::Create(Descriptor);
		if (!FJsonSerializer::Deserialize(pJsonReader, pJsonObject) || !pJsonObject.IsValid())
		{
			return;
		}
	}

	// 保留原接口的字符串字段和紧凑 JSON 输出格式。
	pJsonObject->SetStringField(FieldName, StringValue);
	TSharedRef<TJsonWriter<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>> pJsonWriter = TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&NewDescriptor);
	Success = FJsonSerializer::Serialize(pJsonObject.ToSharedRef(), pJsonWriter);
}
