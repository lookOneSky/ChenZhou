#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "DasWebBridgeChenZhou.generated.h"

class ADasWidgetChenZhou;

// Android 只导出消息接口，避免 Actor 继承函数的 Class 参数生成非法 JavaScript。
UCLASS()
class CHENZHOU_API UDasWebBridgeChenZhou : public UObject
{
	GENERATED_BODY()

public:
	void Initialize(ADasWidgetChenZhou* pPanel);

	UFUNCTION()
	void onmessage(const FString& Message);

private:
	// 面板拥有桥接对象，反向弱引用避免延长 Actor 生命周期。
	UPROPERTY(Transient)
	TWeakObjectPtr<ADasWidgetChenZhou> Panel;
};
