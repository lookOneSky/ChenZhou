// Fill out your copyright notice in the Description page of Project Settings.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "VaRestSubsystem.h"
#include "Common.h"
#include "FloodEffectBase.generated.h"

DECLARE_DYNAMIC_MULTICAST_DELEGATE(FOnReadDataFinish);

UCLASS()
class CHENZHOU_API AFloodEffectBase : public AActor
{
	GENERATED_BODY()
	
public:	
	// Sets default values for this actor's properties
	AFloodEffectBase();

protected:
	// Called when the game starts or when spawned
	virtual void BeginPlay() override;

public:	
	// Called every frame
	virtual void Tick(float DeltaTime) override;

	UFUNCTION(BlueprintCallable, Category="FloodActor")
	void ReadFloodTimeLineData(const FString& DataBasePath, const FString& TimeFileNames, const TArray<double>& GroundHeight, const FString& IndexFileName, const FString& CacheFileName);

private:
	TArray<UVaRestJsonValue*> ReadFileToJsonValue(const FString& FileNamesPath) const;
	
	void ReadTriangleIndexData(const FString& FullPath);
	
public:
	UPROPERTY(BlueprintAssignable, BlueprintCallable, Category = "Events")
	FOnReadDataFinish ReadTimeLineDataFinish;
	
private:
	int ReadDataIndex;
	TArray<int32> TriangleIndex;
	// TArray<FString> FileNamesArr;
	// TArray<FFloodDataStruct> TimelineData;
};
