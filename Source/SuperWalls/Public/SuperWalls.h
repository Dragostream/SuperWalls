#pragma once

#include "Buildables/FGBuildableCornerWall.h"
#include "Buildables/FGBuildableFoundation.h"
#include "Buildables/FGBuildableRamp.h"
#include "Buildables/FGBuildableWall.h"
#include "FGRecipe.h"
#include "FGSchematic.h"
#include "Module/GameWorldModule.h"
#include "Resources/FGBuildingDescriptor.h"
#include "Unlocks/FGUnlockRecipe.h"
#include "SuperWalls.generated.h"

class UBoxComponent;
class UStaticMeshComponent;

// Pareti di Super Walls. Ogni pezzo è un Blueprint di queste classi con la mesh impostata sul componente
// (WallMesh, Part0..Part7): così anche gli ologrammi del gioco (Holo_Wall, Holo_Foundation) la copiano e il
// pezzo si aggancia come le pareti e le fondazioni originali. Niente istanze leggere e niente colori.

UCLASS(Abstract, Blueprintable)
class SUPERWALLS_API ASuperWallsWall : public AFGBuildableWall
{
    GENERATED_BODY()

public:
    ASuperWallsWall(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
    virtual bool ManagedByLightweightBuildableSubsystem() const override { return false; }

protected:
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> WallMesh;
};

// Blocco pieno 8 x 8 m: una fondazione (origine a metà altezza, come quelle del gioco).
UCLASS(Abstract, Blueprintable)
class SUPERWALLS_API ASuperWallsBlock : public AFGBuildableFoundation
{
    GENERATED_BODY()

public:
    ASuperWallsBlock(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
    virtual bool ManagedByLightweightBuildableSubsystem() const override { return false; }

protected:
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> WallMesh;
};

// Rampe, rampe rovesciate e doppie, scale e tetti (dalla 0.3.0): rampe del gioco (Holo_Ramp, Holo_RampDouble,
// Holo_Roof), origine a metà altezza come le fondazioni; la rampa scende verso +X.
UCLASS(Abstract, Blueprintable)
class SUPERWALLS_API ASuperWallsRamp : public AFGBuildableRamp
{
    GENERATED_BODY()

public:
    ASuperWallsRamp(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
    virtual bool ManagedByLightweightBuildableSubsystem() const override { return false; }

protected:
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> WallMesh;
};

// Angoli dei tetti (dalla 0.3.0): angoli di parete del gioco (Holo_CornerWall), il punto più alto verso +X e +Y.
UCLASS(Abstract, Blueprintable)
class SUPERWALLS_API ASuperWallsCorner : public AFGBuildableCornerWall
{
    GENERATED_BODY()

public:
    ASuperWallsCorner(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
    virtual bool ManagedByLightweightBuildableSubsystem() const override { return false; }

protected:
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> WallMesh;
};

UENUM(BlueprintType)
enum class ESuperWallsStepKind : uint8
{
    Move,
    Rotate,
    Scale
};

// Un passo del movimento di una parte mobile. Agisce tra Start e End (frazioni dell'apertura, da 0 chiusa a 1
// aperta) con andamento smoothstep. Move: spostamento Offset (cm) a fine passo. Rotate: Degrees attorno ad Axis
// passante per Pivot. Scale: scala 1 + Offset a fine passo attorno a Pivot. I passi si compongono come in
// Blender (Tools/superwalls_doors.py): M = S0 · S1 · ..., cioè l'ultimo passo agisce per primo.
USTRUCT(BlueprintType)
struct FSuperWallsMotionStep
{
    GENERATED_BODY()

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    ESuperWallsStepKind Kind = ESuperWallsStepKind::Move;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    FVector Offset = FVector::ZeroVector;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    FVector Axis = FVector::UpVector;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    FVector Pivot = FVector::ZeroVector;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    float Degrees = 0.0f;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    float Start = 0.0f;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    float End = 1.0f;
};

USTRUCT(BlueprintType)
struct FSuperWallsPartMotion
{
    GENERATED_BODY()

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Super Walls")
    TArray<FSuperWallsMotionStep> Steps;
};

// Parete 8 x 4 m con una porta che si apre da sola quando arriva un giocatore o un veicolo e si richiude dopo.
// Ogni macchina (server e client) guarda da sé chi c'è vicino e anima la sua copia: niente stato replicato.
// Quando è chiusa un blocco invisibile chiude il vano; si toglie appena la porta comincia ad aprirsi.
UCLASS(Abstract, Blueprintable)
class SUPERWALLS_API ASuperWallsDoor : public ASuperWallsWall
{
    GENERATED_BODY()

public:
    static constexpr int32 MaxParts = 8;

    ASuperWallsDoor(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
    virtual void Tick(float DeltaSeconds) override;

    // Posa di una parte all'apertura Alpha (0 chiusa, 1 aperta), nel sistema della parete.
    static FTransform PoseAt(const TArray<FSuperWallsMotionStep>& Steps, float Alpha);

protected:
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part0;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part1;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part2;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part3;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part4;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part5;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part6;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Super Walls")
    TObjectPtr<UStaticMeshComponent> Part7;

    // Movimento di ogni parte, nello stesso ordine di Part0..Part7.
    UPROPERTY(EditDefaultsOnly, Category="Super Walls")
    TArray<FSuperWallsPartMotion> Motions;

    // Vano chiuso dalla porta (centro e mezze misure in cm, nel sistema della parete).
    UPROPERTY(EditDefaultsOnly, Category="Super Walls")
    FVector PassageCenter = FVector(0.0, 0.0, 150.0);

    UPROPERTY(EditDefaultsOnly, Category="Super Walls")
    FVector PassageExtent = FVector(25.0, 130.0, 150.0);

    // Distanza davanti e dietro la parete a cui un giocatore o un veicolo apre la porta (cm).
    UPROPERTY(EditDefaultsOnly, Category="Super Walls")
    float TriggerDistance = 350.0f;

    // Tempo per aprirsi del tutto (e per richiudersi), in secondi.
    UPROPERTY(EditDefaultsOnly, Category="Super Walls")
    float OpenSeconds = 1.4f;

private:
    UStaticMeshComponent* GetPart(int32 Index) const;
    void CheckForVisitors();
    void SetOpen(bool bNewOpen);
    void ApplyPose();

    UPROPERTY(Transient)
    TObjectPtr<UBoxComponent> Blocker;

    bool bOpen = false;
    float Progress = 0.0f;
    FTimerHandle VisitorTimer;
};

UCLASS(Blueprintable)
class SUPERWALLS_API USuperWallsDescriptor : public UFGBuildingDescriptor
{
    GENERATED_BODY()
};

UCLASS(Blueprintable)
class SUPERWALLS_API USuperWallsRecipe : public UFGRecipe
{
    GENERATED_BODY()
};

UCLASS()
class SUPERWALLS_API USuperWallsRecipeUnlock : public UFGUnlockRecipe
{
    GENERATED_BODY()

public:
    void SetRecipes(const TArray<TSubclassOf<UFGRecipe>>& Recipes) { mRecipes = Recipes; }
};

UCLASS(Blueprintable)
class SUPERWALLS_API USuperWallsSchematic : public UFGSchematic
{
    GENERATED_BODY()

public:
    USuperWallsSchematic();
    void InitializeUnlock();
    const TArray<TSubclassOf<UFGRecipe>>& GetWallRecipes() const { return WallRecipes; }

protected:
    UPROPERTY(EditDefaultsOnly, Category="Super Walls")
    TArray<TSubclassOf<UFGRecipe>> WallRecipes;

private:
    UPROPERTY(Instanced)
    TObjectPtr<USuperWallsRecipeUnlock> WallUnlock;
};

UCLASS(Abstract, Blueprintable)
class SUPERWALLS_API USuperWallsWorldModule : public UGameWorldModule
{
    GENERATED_BODY()

public:
    USuperWallsWorldModule();
    virtual void DispatchLifecycleEvent(ELifecyclePhase Phase) override;
};
