// Fill out your copyright notice in the Description page of Project Settings.


#include "FloodEffectBase.h"
#include "Subsystems/SubsystemBlueprintLibrary.h"
#include "Misc/FileHelper.h"
#include "CesiumGeoreference.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/DefaultValueHelper.h"

// Sets default values
AFloodEffectBase::AFloodEffectBase()
{
 	// Set this actor to call Tick() every frame.  You can turn this off to improve performance if you don't need it.
	PrimaryActorTick.bCanEverTick = false;
	ReadDataIndex = 0;
}

// Called when the game starts or when spawned
void AFloodEffectBase::BeginPlay()
{
	Super::BeginPlay();
}

// Called every frame
void AFloodEffectBase::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
}

void AFloodEffectBase::ReadFloodTimeLineData(const FString& DataBasePath, const FString& TimeFileNames, const TArray<double>& GroundHeight, const FString& IndexFileName, const FString& CacheFileName)
{
	const FString FileNamesPath = FPaths::Combine(DataBasePath, TimeFileNames);
	TArray<FString> FileNamesArr;
	FString FileNamesStr;
	FFileHelper::LoadFileToString(FileNamesStr, *FileNamesPath);
	FileNamesStr.ParseIntoArray(FileNamesArr, TEXT(";"));
	TArray<FFloodDataStruct> TimelineData;
	TArray<FFloodDataWaterStruct> TimelineWaterData;
	FString CoordinateStr;
	TArray<FString> CoordinateArr;
	TArray<FString> CoordinateData;
	FString WaterDataStr;
	TArray<FString> WaterArr;
	TArray<FString> WaterDataArr;
	FFloodDataStruct FirstTimelineStruct;
	double ZDiff = 0.f;
	// FileNamesArr.Num()
	for(int f = 0; f < FileNamesArr.Num(); f++)
	{
		FString DataTimeFilePath = FileNamesArr[f];
		DataTimeFilePath = FPaths::Combine(DataBasePath, DataTimeFilePath.Append(".txt"));
		/*if(!FPaths::FileExists(DataTimeFilePath))
		{
			GEngine->AddOnScreenDebugMessage(0, 60.f, FColor::Red, *DataTimeFilePath);
		}*/
		FFileHelper::LoadFileToString(CoordinateStr, *DataTimeFilePath);
		CoordinateStr.ParseIntoArray(CoordinateArr, TEXT(";"));
		FFloodDataStruct TimelineStruct;
		
		for (int i = 0; i < CoordinateArr.Num(); ++i)
		{
			FVector3d UECoordinate = FVector3d(0.f, 0.f, 0.f);
			CoordinateArr[i].ParseIntoArray(CoordinateData, TEXT(","));
			double Z = 0.f;
			FDefaultValueHelper::ParseDouble(CoordinateData[0], UECoordinate.X);
			FDefaultValueHelper::ParseDouble(CoordinateData[1], UECoordinate.Y);
			FDefaultValueHelper::ParseDouble(CoordinateData[2], Z);
			UECoordinate = ACesiumGeoreference::GetDefaultGeoreference(this)->TransformLongitudeLatitudeHeightToUnreal(UECoordinate);
			UECoordinate.Z = Z * 100.f;
			if(TimelineData.Num() > 0)
			{
				ZDiff = UECoordinate.Z - FirstTimelineStruct.Vertices[i].Z; // TimelineData[0].Vertices[i].Z;
				if(FMath::IsNearlyZero(ZDiff))
				{
					UECoordinate.Z = GroundHeight[i] - 500.f;
				}
				else
				{
					UECoordinate.Z = GroundHeight[i] + abs(ZDiff);
				}
			}
			else
			{
				FirstTimelineStruct.Vertices.Add(UECoordinate);
				UECoordinate.Z = GroundHeight[i] - 500.f;
			}
			TimelineStruct.Vertices.Add(UECoordinate);
		}
		TimelineData.Add(TimelineStruct);
		
		FString WaterFilePath = FileNamesArr[f];
		WaterFilePath = FPaths::Combine(DataBasePath, WaterFilePath.Append("_water.txt"));
		FFileHelper::LoadFileToString(WaterDataStr, *WaterFilePath);
		WaterDataStr.ParseIntoArray(WaterArr, TEXT(";"));
		FFloodDataWaterStruct WaterTimeLineStruct;
		for(int i = 0; i < WaterArr.Num(); i++)
		{
			float Depth = 0.f;
			float Level = 0.f;
			WaterArr[i].ParseIntoArray(WaterDataArr, TEXT(","));
			FDefaultValueHelper::ParseFloat(WaterDataArr[0], Depth);
			FDefaultValueHelper::ParseFloat(WaterDataArr[1], Level);
			WaterTimeLineStruct.WaterDepth.Add(Depth);
			WaterTimeLineStruct.WaterLevel.Add(Level);
		}
		TimelineWaterData.Add(WaterTimeLineStruct);
	}

	if (UTimelineWaterSaveData* SaveGameInstance = Cast<UTimelineWaterSaveData>(UGameplayStatics::CreateSaveGameObject(UTimelineWaterSaveData::StaticClass())))
	{
		// 设置savegame对象上的数据。
		FString CacheName = CacheFileName;
		CacheName.Append("_water");
		SaveGameInstance->TimelineWaterData.Empty();
		SaveGameInstance->TimelineWaterData.Append(TimelineWaterData);
		UGameplayStatics::SaveGameToSlot(SaveGameInstance, CacheName, 0);
	}
	
	FString IndexFilePath = FPaths::Combine(DataBasePath, IndexFileName);
	ReadTriangleIndexData(IndexFilePath);
	if (UTimelineSaveData* SaveGameInstance = Cast<UTimelineSaveData>(UGameplayStatics::CreateSaveGameObject(UTimelineSaveData::StaticClass())))
	{
		// 设置savegame对象上的数据。
		SaveGameInstance->TimelineData.Empty();
		SaveGameInstance->TimelineData.Append(TimelineData);
		SaveGameInstance->IndexBuffer.Empty();
		SaveGameInstance->IndexBuffer.Append(TriangleIndex);
		UGameplayStatics::SaveGameToSlot(SaveGameInstance, CacheFileName, 0);
	}
	ReadTimeLineDataFinish.Broadcast();
}

void AFloodEffectBase::ReadTriangleIndexData(const FString& FullPath)
{
	FString TriangleIndexStr;
	TArray<FString> TriangleIndexArr;
	TArray<FString> IndexArr;
	FFileHelper::LoadFileToString(TriangleIndexStr, *FullPath);
	TriangleIndexStr = TriangleIndexStr.Replace(TEXT("],["), TEXT(";"));
	TriangleIndexStr.RemoveFromStart("[[");
	TriangleIndexStr.RemoveFromEnd("]]");
	TriangleIndexStr.ParseIntoArray(TriangleIndexArr, TEXT(";"));
	for (FString IndexStr : TriangleIndexArr)
	{
		IndexStr.ParseIntoArray(IndexArr, TEXT(","));
		TriangleIndex.Add(FCString::Atoi(*IndexArr[0]));
		TriangleIndex.Add(FCString::Atoi(*IndexArr[1]));
		TriangleIndex.Add(FCString::Atoi(*IndexArr[2]));
	}
}

TArray<UVaRestJsonValue*> AFloodEffectBase::ReadFileToJsonValue(const FString& FileNamesPath) const
{
	TArray<UVaRestJsonValue*> ValueArr;
	FString FileNamesStr;
	FFileHelper::LoadFileToString(FileNamesStr, *FileNamesPath);
	UVaRestSubsystem* VaRestSubsystem = CastChecked<UVaRestSubsystem>(USubsystemBlueprintLibrary::GetEngineSubsystem(UVaRestSubsystem::StaticClass()), ECastCheckedType::NullChecked);
	if(VaRestSubsystem && !FileNamesStr.IsEmpty())
	{
		const UVaRestJsonValue* FileNamesJson = VaRestSubsystem->DecodeJsonValue(FileNamesStr);
		if(FileNamesJson)
		{
			ValueArr = FileNamesJson->AsArray();
		}
	}
	return ValueArr;
}

