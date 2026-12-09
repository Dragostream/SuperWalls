#include "SuperWalls.h"
#include "Components/BoxComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/OverlapResult.h"
#include "Engine/World.h"
#include "FGCharacterPlayer.h"
#include "FGRecipeManager.h"
#include "FGSchematicManager.h"
#include "FGVehicle.h"
#include "GameFramework/PlayerController.h"
#include "Modules/ModuleManager.h"
#include "TimerManager.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, SuperWalls)

namespace
{
    // Profilo di collisione delle fondazioni e delle pareti del gioco (DefaultEngine.ini di FactoryGame).
    const FName BuildingProfile(TEXT("BuildingMesh"));
    // Oltre questa distanza da ogni giocatore una porta non controlla chi arriva (cm).
    constexpr double NearbyPlayerDistance = 15000.0;
    constexpr float VisitorCheckSeconds = 0.25f;
    // Il controllo prende anche un po' di margine sopra e ai lati del vano (cm).
    constexpr double TriggerMargin = 50.0;

    UStaticMeshComponent* CreateWallMesh(AActor* Owner, const FName Name)
    {
        UStaticMeshComponent* Mesh = Owner->CreateDefaultSubobject<UStaticMeshComponent>(Name);
        if (USceneComponent* Root = Owner->GetRootComponent())
        {
            Mesh->SetupAttachment(Root);
        }
        else
        {
            Owner->SetRootComponent(Mesh);
        }
        Mesh->SetMobility(EComponentMobility::Static);
        Mesh->SetCollisionProfileName(BuildingProfile);
        Mesh->SetGenerateOverlapEvents(false);
        return Mesh;
    }
}

ASuperWallsWall::ASuperWallsWall(const FObjectInitializer& ObjectInitializer)
    : Super(ObjectInitializer)
{
    WallMesh = CreateWallMesh(this, TEXT("WallMesh"));
    PrimaryActorTick.bCanEverTick = false;
    // Le pareti e le fondazioni del gioco nascono «leggere» (istanze del LightweightBuildableSubsystem); le nostre
    // no, come le porte del gioco (AFGBuildableDoor): il flag spento evita anche l'errore di validazione
    // «Lightweight management cannot occur on with Null Instance Data».
    mManagedByLightweightBuildableSubsystem = false;
    mSkipBuildEffect = true;
    mAllowColoring = false;
    mAllowPatterning = false;
    mShouldApplyCustomizationData = false;
}

ASuperWallsBlock::ASuperWallsBlock(const FObjectInitializer& ObjectInitializer)
    : Super(ObjectInitializer)
{
    WallMesh = CreateWallMesh(this, TEXT("WallMesh"));
    PrimaryActorTick.bCanEverTick = false;
    // Le pareti e le fondazioni del gioco nascono «leggere» (istanze del LightweightBuildableSubsystem); le nostre
    // no, come le porte del gioco (AFGBuildableDoor): il flag spento evita anche l'errore di validazione
    // «Lightweight management cannot occur on with Null Instance Data».
    mManagedByLightweightBuildableSubsystem = false;
    mSkipBuildEffect = true;
    mAllowColoring = false;
    mAllowPatterning = false;
    mShouldApplyCustomizationData = false;
}

ASuperWallsRamp::ASuperWallsRamp(const FObjectInitializer& ObjectInitializer)
    : Super(ObjectInitializer)
{
    WallMesh = CreateWallMesh(this, TEXT("WallMesh"));
    PrimaryActorTick.bCanEverTick = false;
    mManagedByLightweightBuildableSubsystem = false;   // come i blocchi: niente istanze leggere
    mSkipBuildEffect = true;
    mAllowColoring = false;
    mAllowPatterning = false;
    mShouldApplyCustomizationData = false;
}

ASuperWallsCorner::ASuperWallsCorner(const FObjectInitializer& ObjectInitializer)
    : Super(ObjectInitializer)
{
    WallMesh = CreateWallMesh(this, TEXT("WallMesh"));
    PrimaryActorTick.bCanEverTick = false;
    mManagedByLightweightBuildableSubsystem = false;
    mSkipBuildEffect = true;
    mAllowColoring = false;
    mAllowPatterning = false;
    mShouldApplyCustomizationData = false;
}

ASuperWallsDoor::ASuperWallsDoor(const FObjectInitializer& ObjectInitializer)
    : Super(ObjectInitializer)
{
    TObjectPtr<UStaticMeshComponent>* Slots[MaxParts] = { &Part0, &Part1, &Part2, &Part3, &Part4, &Part5, &Part6, &Part7 };
    for (int32 Index = 0; Index < MaxParts; ++Index)
    {
        UStaticMeshComponent* Part = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("Part%d"), Index));
        Part->SetupAttachment(WallMesh);
        Part->SetMobility(EComponentMobility::Movable);
        Part->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
        Part->SetGenerateOverlapEvents(false);
        *Slots[Index] = Part;
    }
    PrimaryActorTick.bCanEverTick = true;
    PrimaryActorTick.bStartWithTickEnabled = false;
}

UStaticMeshComponent* ASuperWallsDoor::GetPart(int32 Index) const
{
    const TObjectPtr<UStaticMeshComponent> Parts[MaxParts] = { Part0, Part1, Part2, Part3, Part4, Part5, Part6, Part7 };
    return Index >= 0 && Index < MaxParts ? Parts[Index].Get() : nullptr;
}

FTransform ASuperWallsDoor::PoseAt(const TArray<FSuperWallsMotionStep>& Steps, float Alpha)
{
    // Come motion_matrix in Tools/superwalls_doors.py: M = S0 · S1 · ... (l'ultimo passo agisce per primo).
    // In FTransform A * B applica prima A e poi B, quindi ogni nuovo passo va a sinistra.
    FTransform Pose = FTransform::Identity;
    for (const FSuperWallsMotionStep& Step : Steps)
    {
        const float Span = FMath::Max(Step.End - Step.Start, KINDA_SMALL_NUMBER);
        const float X = FMath::Clamp((Alpha - Step.Start) / Span, 0.0f, 1.0f);
        const double Ease = X * X * (3.0f - 2.0f * X);
        FTransform StepTransform = FTransform::Identity;
        switch (Step.Kind)
        {
        case ESuperWallsStepKind::Move:
            StepTransform = FTransform(Step.Offset * Ease);
            break;
        case ESuperWallsStepKind::Rotate:
        {
            const FQuat Rotation(Step.Axis.GetSafeNormal(), FMath::DegreesToRadians(Step.Degrees * Ease));
            StepTransform = FTransform(Rotation, Step.Pivot - Rotation.RotateVector(Step.Pivot));
            break;
        }
        case ESuperWallsStepKind::Scale:
        {
            const FVector Scale = FVector::OneVector + Step.Offset * Ease;
            StepTransform = FTransform(FQuat::Identity, Step.Pivot - Scale * Step.Pivot, Scale);
            break;
        }
        }
        Pose = StepTransform * Pose;
    }
    return Pose;
}

void ASuperWallsDoor::BeginPlay()
{
    Super::BeginPlay();
    // Il blocco nasce qui e non nel costruttore, così l'ologramma non lo copia.
    Blocker = NewObject<UBoxComponent>(this, TEXT("SuperWallsBlocker"));
    Blocker->SetupAttachment(WallMesh);
    Blocker->SetRelativeLocation(PassageCenter);
    Blocker->SetBoxExtent(PassageExtent);
    Blocker->SetCollisionProfileName(BuildingProfile);
    Blocker->SetGenerateOverlapEvents(false);
    Blocker->SetHiddenInGame(true);
    Blocker->RegisterComponent();
    ApplyPose();
    if (UWorld* World = GetWorld())
    {
        World->GetTimerManager().SetTimer(VisitorTimer, this, &ASuperWallsDoor::CheckForVisitors,
            VisitorCheckSeconds, true, FMath::FRandRange(0.05f, VisitorCheckSeconds));
    }
}

void ASuperWallsDoor::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
    if (UWorld* World = GetWorld())
    {
        World->GetTimerManager().ClearTimer(VisitorTimer);
    }
    Super::EndPlay(EndPlayReason);
}

void ASuperWallsDoor::CheckForVisitors()
{
    UWorld* World = GetWorld();
    if (!World)
    {
        return;
    }
    const FTransform Frame = GetActorTransform();
    const FVector Center = Frame.TransformPosition(PassageCenter);
    bool bPlayerNearby = false;
    for (FConstPlayerControllerIterator It = World->GetPlayerControllerIterator(); It; ++It)
    {
        const APlayerController* Controller = It->Get();
        const APawn* Pawn = Controller ? Controller->GetPawn() : nullptr;
        if (Pawn && FVector::DistSquared(Pawn->GetActorLocation(), Center) < FMath::Square(NearbyPlayerDistance))
        {
            bPlayerNearby = true;
            break;
        }
    }
    bool bVisitor = false;
    if (bPlayerNearby)
    {
        FCollisionObjectQueryParams Objects;
        Objects.AddObjectTypesToQuery(ECC_Pawn);
        Objects.AddObjectTypesToQuery(ECC_Vehicle);
        Objects.AddObjectTypesToQuery(ECC_PhysicsBody);
        Objects.AddObjectTypesToQuery(ECC_WorldDynamic);
        FCollisionQueryParams Params(SCENE_QUERY_STAT(SuperWallsDoor), false, this);
        const FVector Extent(TriggerDistance, PassageExtent.Y + TriggerMargin, PassageExtent.Z + TriggerMargin);
        TArray<FOverlapResult> Overlaps;
        World->OverlapMultiByObjectType(Overlaps, Center, Frame.GetRotation(), Objects,
            FCollisionShape::MakeBox(Extent), Params);
        for (const FOverlapResult& Overlap : Overlaps)
        {
            const AActor* Actor = Overlap.GetActor();
            if (Actor && (Actor->IsA<AFGCharacterPlayer>() || Actor->IsA<AFGVehicle>()))
            {
                bVisitor = true;
                break;
            }
        }
    }
    SetOpen(bVisitor);
}

void ASuperWallsDoor::SetOpen(bool bNewOpen)
{
    if (bOpen == bNewOpen)
    {
        return;
    }
    bOpen = bNewOpen;
    ApplyPose();
    SetActorTickEnabled(true);
}

void ASuperWallsDoor::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    const float Target = bOpen ? 1.0f : 0.0f;
    Progress = FMath::FInterpConstantTo(Progress, Target, DeltaSeconds, 1.0f / FMath::Max(OpenSeconds, 0.05f));
    if (FMath::IsNearlyEqual(Progress, Target, 1.0e-4f))
    {
        Progress = Target;
        SetActorTickEnabled(false);
    }
    ApplyPose();
}

void ASuperWallsDoor::ApplyPose()
{
    if (GetNetMode() != NM_DedicatedServer)
    {
        for (int32 Index = 0; Index < MaxParts && Index < Motions.Num(); ++Index)
        {
            if (UStaticMeshComponent* Part = GetPart(Index))
            {
                Part->SetRelativeTransform(PoseAt(Motions[Index].Steps, Progress));
            }
        }
    }
    if (Blocker)
    {
        const ECollisionEnabled::Type Wanted = !bOpen && Progress <= 0.0f
            ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision;
        if (Blocker->GetCollisionEnabled() != Wanted)
        {
            Blocker->SetCollisionEnabled(Wanted);
        }
    }
}

USuperWallsSchematic::USuperWallsSchematic()
{
    mType = ESchematicType::EST_Milestone;
    mTechTier = 2;
    mTimeToComplete = 1.0f;
    WallUnlock = CreateDefaultSubobject<USuperWallsRecipeUnlock>(TEXT("WallUnlock"));
    mUnlocks.Add(WallUnlock);
}

void USuperWallsSchematic::InitializeUnlock()
{
    WallUnlock->SetRecipes(WallRecipes);
}

USuperWallsWorldModule::USuperWallsWorldModule()
{
    bRootModule = true;
}

void USuperWallsWorldModule::DispatchLifecycleEvent(ELifecyclePhase Phase)
{
    if (Phase == ELifecyclePhase::INITIALIZATION)
    {
        for (const TSubclassOf<UFGSchematic>& Schematic : mSchematics)
        {
            if (USuperWallsSchematic* Walls = Schematic ? Cast<USuperWallsSchematic>(Schematic->GetDefaultObject()) : nullptr)
            {
                Walls->InitializeUnlock();
            }
        }
    }
    Super::DispatchLifecycleEvent(Phase);
    // Partite già avviate: se la milestone è già comprata, le ricette (anche quelle aggiunte in una versione
    // successiva della mod) tornano disponibili.
    if (Phase == ELifecyclePhase::POST_INITIALIZATION && GetWorld()->GetNetMode() != NM_Client)
    {
        AFGSchematicManager* Schematics = AFGSchematicManager::Get(GetWorld());
        AFGRecipeManager* Recipes = AFGRecipeManager::Get(GetWorld());
        if (Schematics && Recipes)
        {
            for (const TSubclassOf<UFGSchematic>& Schematic : mSchematics)
            {
                const USuperWallsSchematic* Walls = Schematic
                    ? Cast<USuperWallsSchematic>(Schematic->GetDefaultObject()) : nullptr;
                if (Walls && Schematics->IsSchematicPurchased(Schematic))
                {
                    Recipes->AddAvailableRecipes(Walls->GetWallRecipes());
                }
            }
        }
    }
}
