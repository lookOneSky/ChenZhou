#include "DasWebBridgeChenZhou.h"

#include "DasWidgetChenZhou.h"

void UDasWebBridgeChenZhou::Initialize(ADasWidgetChenZhou* pPanel)
{
	Panel = pPanel;
}

void UDasWebBridgeChenZhou::onmessage(const FString& Message)
{
	// 保持现有网页消息协议和面板业务分发逻辑。
	if (ADasWidgetChenZhou* pPanel = Panel.Get())
	{
		pPanel->onmessage(Message);
	}
}
