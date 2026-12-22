// Fill out your copyright notice in the Description page of Project Settings.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/SaveGame.h"
#include "Common.generated.h"

USTRUCT(BlueprintType)
struct CHENZHOU_API FFloodDataStruct
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere,BlueprintReadWrite)
	TArray<FVector> Vertices;
};

USTRUCT(BlueprintType)
struct CHENZHOU_API FFloodDataWaterStruct
{
	GENERATED_BODY()
	
	UPROPERTY(EditAnywhere,BlueprintReadWrite)
	TArray<float> WaterDepth;

	UPROPERTY(EditAnywhere,BlueprintReadWrite)
	TArray<float> WaterLevel;
};


UCLASS()
class CHENZHOU_API UGroundHeightSaveData : public USaveGame
{
	GENERATED_BODY()
public:
	UPROPERTY(VisibleAnywhere, BlueprintReadWrite)
	TArray<double> Height;
};

UCLASS()
class CHENZHOU_API UTimelineSaveData : public USaveGame
{
	GENERATED_BODY()
public:
	UPROPERTY(VisibleAnywhere, BlueprintReadWrite)
	TArray<FFloodDataStruct> TimelineData;
	
	UPROPERTY(VisibleAnywhere, BlueprintReadWrite)
	TArray<int32> IndexBuffer;
};

UCLASS()
class CHENZHOU_API UTimelineWaterSaveData : public USaveGame
{
	GENERATED_BODY()
public:
	UPROPERTY(VisibleAnywhere, BlueprintReadWrite)
	TArray<FFloodDataWaterStruct> TimelineWaterData;
};



