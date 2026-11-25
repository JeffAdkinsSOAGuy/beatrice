# FenwickOffice review inventory

Level: `/Game/FenwickOffice` (UE 5.8). Generated 2026-11-24 from the live editor via unreal-mcp. Units: centimetres and degrees, Z up, floor at Z 0.

Location is the actor origin. Rotation is pitch / yaw / roll. Bounds size is the world-space bounding box (X x Y x Z); for lights, volumes and the camera it is the editor sprite or frustum, not geometry.

## CAM_Wide

| Property | Value |
|---|---|
| Location | 246.9, -102.8, 113.1 |
| Rotation | pitch -4, yaw 116.2, roll 0 |
| Focal length | 18 mm (lens range 4 to 1000 mm) |
| Aperture | f/4 |
| Filmback | 23.76 x 13.365 mm sensor, aspect 1.78 (16:9). CLAUDE.md asks for 2.39:1 |
| Horizontal FOV | 66.85 degrees |
| Focus | Manual, 1000 m (effectively infinite) |
| Frustum drawing | colour RGB (1, 0, 1) magenta, drawn from 10 cm to 1010 cm in front of the lens |

## The magenta wireframe box

It is the view frustum of CAM_Wide, drawn by the camera's DrawFrustum component. Unreal draws every camera actor's frustum in magenta as a truncated pyramid from 10 cm to 1010 cm in front of the lens. Seen from the Top viewport that pyramid reads as a box, and the north-west corner of the room (where the ghosts stood before the regroup) sat inside it. It is not a volume and it has no effect on the scene. The only real volume in the level is `PPV_Office_Exposure`, a 2 m cube at the room centre, which is unbound (infinite extent).

## Screenshots

All four were captured with the unreal-mcp viewport capture at the editor viewport's size, 1526 x 862 (the server has no HighResShot tool, so 1920 x 1080 was not available).

- `01_CAM_Wide.png`: the viewport piloting CAM_Wide, so this is the true 18 mm view through the camera.
- `02_Top.png`: perspective top-down from 13 m above the floor, straight down, Lit, with the ceiling hidden for the shot only (restored afterwards). Not a true orthographic view: the viewport was piloting the camera, which blocks the Top ortho mode.
- `03_Desk.png`: from the couch at (0, 350, 150) looking south-west at the desk, window and west wall.
- `04_Door.png`: from the window at (-320, -100, 160) looking north-east at the door wall, mirror and cloth bolts.

Editor sprites (light bulbs, PlayerStart, post-process icon) and the red broken-window remnants are visible in editor captures; the broken window is hidden in game only.

## Actors (107)

| Label | Class | Folder | Location (X, Y, Z) | Rotation (P, Y, R) | Bounds size (X x Y x Z) | Tags |
|---|---|---|---|---|---|---|
| AbstractNavData-Default | AbstractNavData | (root) | 0, 0, 0 | 0, 0, 0 | 0 x 0 x 0 |  |
| Actor | Actor | (root) | 0, 0, 0 | 0, 0, 0 | 0 x 0 x 0 |  |
| BuoyancyManager0 | BuoyancyManager | (root) | 0, 0, 0 | 0, 0, 0 | 0 x 0 x 0 |  |
| DefaultPhysicsVolume0 | DefaultPhysicsVolume | (root) | 0, 0, 0 | 0, 0, 0 | 0 x 0 x 0 |  |
| GameplayDebuggerPlayerManager0 | GameplayDebuggerPlayerManager | (root) | 0, 0, 0 | 0, 0, 0 | 0 x 0 x 0 |  |
| WorldSettings1 | WorldSettings | (root) | 0, 0, 0 | 0, 0, 0 | 0 x 0 x 0 |  |
| SM_Ceiling | StaticMeshActor | Architecture | 0, 0, 410 | 0, 0, 0 | 740 x 940 x 20 |  |
| SM_Door | StaticMeshActor | Architecture | 360, 250, 110 | 0, 0, 0 | 6 x 100 x 220 |  |
| SM_Floor | StaticMeshActor | Architecture | 0, 0, -10 | 0, 0, 0 | 740 x 940 x 20 |  |
| SM_Wall_East_A | StaticMeshActor | Architecture | 360, -135, 200 | 0, 0, 0 | 20 x 670 x 400 |  |
| SM_Wall_East_B | StaticMeshActor | Architecture | 360, 385, 200 | 0, 0, 0 | 20 x 170 x 400 |  |
| SM_Wall_East_DoorHead | StaticMeshActor | Architecture | 360, 250, 310 | 0, 0, 0 | 20 x 100 x 180 |  |
| SM_Wall_North | StaticMeshActor | Architecture | 0, 460, 200 | 0, 0, 0 | 740 x 20 x 400 |  |
| SM_Wall_South | StaticMeshActor | Architecture | 0, -460, 200 | 0, 0, 0 | 740 x 20 x 400 |  |
| SM_Wall_West_A | StaticMeshActor | Architecture | -360, -315, 200 | 0, 0, 0 | 20 x 310 x 400 |  |
| SM_Wall_West_B | StaticMeshActor | Architecture | -360, 215, 200 | 0, 0, 0 | 20 x 510 x 400 |  |
| SM_Wall_West_WindowHead | StaticMeshActor | Architecture | -360, -100, 370 | 0, 0, 0 | 20 x 120 x 60 |  |
| SM_Wall_West_WindowSill | StaticMeshActor | Architecture | -360, -100, 30 | 0, 0, 0 | 20 x 120 x 60 |  |
| SM_Panel_East_01 | StaticMeshActor | Architecture/Panelling | 348.5, -400, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_East_02 | StaticMeshActor | Architecture/Panelling | 348.5, -300, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_East_03 | StaticMeshActor | Architecture/Panelling | 348.5, -200, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_East_04 | StaticMeshActor | Architecture/Panelling | 348.5, 0, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_East_05 | StaticMeshActor | Architecture/Panelling | 348.5, 100, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_East_06 | StaticMeshActor | Architecture/Panelling | 348.5, 375, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_GHOST_ENTRY | StaticMeshActor | Architecture/Panelling | -348.5, 60, 150 | 0, 0, 0 | 3 x 90 x 300 | GHOST_ENTRY |
| SM_Panel_North_01 | StaticMeshActor | Architecture/Panelling | -300, 448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_North_02 | StaticMeshActor | Architecture/Panelling | -200, 448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_North_03 | StaticMeshActor | Architecture/Panelling | -100, 448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_North_04 | StaticMeshActor | Architecture/Panelling | 0, 448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_North_05 | StaticMeshActor | Architecture/Panelling | 100, 448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_North_06 | StaticMeshActor | Architecture/Panelling | 200, 448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_North_07 | StaticMeshActor | Architecture/Panelling | 300, 448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_South_01 | StaticMeshActor | Architecture/Panelling | -300, -448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_South_02 | StaticMeshActor | Architecture/Panelling | -200, -448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_South_03 | StaticMeshActor | Architecture/Panelling | -100, -448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_South_04 | StaticMeshActor | Architecture/Panelling | 0, -448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_South_05 | StaticMeshActor | Architecture/Panelling | 100, -448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_South_06 | StaticMeshActor | Architecture/Panelling | 200, -448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_South_07 | StaticMeshActor | Architecture/Panelling | 300, -448.5, 150 | 0, 0, 0 | 90 x 3 x 300 |  |
| SM_Panel_West_01 | StaticMeshActor | Architecture/Panelling | -348.5, -400, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_West_02 | StaticMeshActor | Architecture/Panelling | -348.5, -300, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_West_03 | StaticMeshActor | Architecture/Panelling | -348.5, -205, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_West_04 | StaticMeshActor | Architecture/Panelling | -348.5, 160, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_West_05 | StaticMeshActor | Architecture/Panelling | -348.5, 260, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Panel_West_06 | StaticMeshActor | Architecture/Panelling | -348.5, 360, 150 | 0, 0, 0 | 3 x 90 x 300 |  |
| SM_Window_Glass | StaticMeshActor | Architecture/Window | -360, -100, 200 | 0, 0, 0 | 4 x 120 x 280 |  |
| SM_Window_Mullion | StaticMeshActor | Architecture/Window | -360, -100, 200 | 0, 0, 0 | 6 x 6 x 280 | STORY_BEAT |
| SM_Window_Transom | StaticMeshActor | Architecture/Window | -360, -100, 260 | 0, 0, 0 | 6 x 120 x 6 | STORY_BEAT |
| SM_Window_Glass_Broken | StaticMeshActor | Architecture/Window_Broken | -357, -100, 200 | 0, 0, 0 | 121.8 x 120.7 x 339.5 | STORY_BEAT, SCENE_B |
| CAM_Wide | CineCameraActor | Cameras | 246.9, -102.8, 113.1 | -4, 116.2, 0 | 2020 x 2020 x 2020 |  |
| SI_Arthur | SkeletalMeshActor | Characters | 240, 310, 17.6 | 0, -146.3, 0 | 93 x 100.5 x 174 |  |
| SI_Beatrice | SkeletalMeshActor | Characters | 280, 250, 16.9 | 0, 90, 0 | 79.9 x 54.1 x 167 |  |
| SI_Durand | SkeletalMeshActor | Characters | 40, 338, 27 | 0, -104, -15 | 140.2 x 88.6 x 197.2 |  |
| SI_ProdManager | SkeletalMeshActor | Characters | -130, 360, 17.6 | 0, -97.4, 0 | 89.8 x 66.6 x 174 |  |
| SI_Felicity | SkeletalMeshActor | Characters/Ghosts | -310, 10, 16.6 | 0, -125.7, 0 | 94.7 x 88.9 x 163.9 |  |
| SI_Patsy | SkeletalMeshActor | Characters/Ghosts | -325, 95, 16.6 | 0, -56.3, 0 | 94.7 x 87.7 x 163.9 |  |
| SI_Percella | SkeletalMeshActor | Characters/Ghosts | -275, 150, 16.6 | 0, -79.8, 0 | 86.6 x 66.1 x 163.9 |  |
| Env_HeightFog | ExponentialHeightFog | Environment | -5600, -50, -6850 | 0, 0, 0 | 256 x 256 x 256 |  |
| Env_SkyAtmosphere | SkyAtmosphere | Environment | 0, 0, -6000 | 0, 0, 0 | 368 x 256 x 256 |  |
| Env_VolumetricCloud | VolumetricCloud | Environment | 0, 0, 700 | 0, 0, 0 | 256 x 256 x 256 |  |
| SM_SkySphere_Exterior | StaticMeshActor | Environment | 0, 0, 0 | 0, 0, 0 | 3.2768e+06 x 3.2768e+06 x 3.2768e+06 |  |
| SM_Couch_Arm_L | StaticMeshActor | Furniture/Couch | -90, 405, 57.5 | 0, 0, 0 | 20 x 90 x 25 |  |
| SM_Couch_Arm_R | StaticMeshActor | Furniture/Couch | 90, 405, 57.5 | 0, 0, 0 | 20 x 90 x 25 |  |
| SM_Couch_Back | StaticMeshActor | Furniture/Couch | 0, 440, 67.5 | 0, 0, 0 | 200 x 20 x 45 |  |
| SM_Couch_Seat | StaticMeshActor | Furniture/Couch | 0, 405, 22.5 | 0, 0, 0 | 200 x 90 x 45 |  |
| SM_Desk_ModestyPanel | StaticMeshActor | Furniture/Desk | -158, -100, 40 | 0, 0, 0 | 3 x 80 x 65 |  |
| SM_Desk_Pedestal_L | StaticMeshActor | Furniture/Desk | -200, -162.5, 36.5 | 0, 0, 0 | 85 x 45 x 73 |  |
| SM_Desk_Pedestal_R | StaticMeshActor | Furniture/Desk | -200, -37.5, 36.5 | 0, 0, 0 | 85 x 45 x 73 |  |
| SM_Desk_Top | StaticMeshActor | Furniture/Desk | -200, -100, 76 | 0, 0, 0 | 95 x 190 x 5 |  |
| SM_Chair_Back | StaticMeshActor | Furniture/DeskChair | -312, -100, 73 | 0, 0, 0 | 5 x 45 x 50 |  |
| SM_Chair_Base | StaticMeshActor | Furniture/DeskChair | -290, -100, 21 | 0, 0, 0 | 12 x 12 x 42 |  |
| SM_Chair_Desk | StaticMeshActor | Furniture/DeskChair | -290, -100, 45 | 0, 0, 0 | 45 x 45 x 6 |  |
| SM_SideTable_Foot | StaticMeshActor | Furniture/SideTable | -120, 40, 1.5 | 0, 0, 0 | 30 x 30 x 3 |  |
| SM_SideTable_Leg | StaticMeshActor | Furniture/SideTable | -120, 40, 33 | 0, 0, 0 | 8 x 8 x 66 |  |
| SM_SideTable_Top | StaticMeshActor | Furniture/SideTable | -120, 40, 69 | 0, 0, 0 | 50 x 50 x 4 |  |
| PlayerStart_Door | PlayerStart | Gameplay | 240, 250, 95 | 0, 180, 0 | 368 x 256 x 256 |  |
| Light_GasSconce_1 | PointLight | Lighting | 328, -230, 232 | 0, 0, 0 | 256 x 256 x 256 |  |
| Light_GasSconce_2 | PointLight | Lighting | 328, 30, 232 | 0, 0, 0 | 256 x 256 x 256 |  |
| Light_Sky_Overcast | SkyLight | Lighting | 0, 0, 600 | 0, 0, 0 | 512 x 512 x 857 |  |
| Light_Sun_WinterMorning | DirectionalLight | Lighting | 0, 0, 600 | -12, 15, 0 | 391.5 x 270.3 x 256.2 |  |
| Light_Window_Daylight | RectLight | Lighting | -340, -100, 200 | 0, 0, 0 | 256 x 256 x 256 |  |
| PPV_Office_Exposure | PostProcessVolume | Lighting | 0, 0, 200 | 0, 0, 0 | 200 x 200 x 200 |  |
| SM_Sconce_1_Bracket | StaticMeshActor | Lighting/Sconces | 343, -230, 205 | 0, 0, 0 | 8 x 8 x 30 |  |
| SM_Sconce_1_Globe | StaticMeshActor | Lighting/Sconces | 338, -230, 228 | 0, 0, 0 | 18 x 18 x 18 |  |
| SM_Sconce_2_Bracket | StaticMeshActor | Lighting/Sconces | 343, 30, 205 | 0, 0, 0 | 8 x 8 x 30 |  |
| SM_Sconce_2_Globe | StaticMeshActor | Lighting/Sconces | 338, 30, 228 | 0, 0, 0 | 18 x 18 x 18 |  |
| SM_Rug_Persian | StaticMeshActor | Props | 0, 0, 0.5 | 0, 0, 0 | 300 x 400 x 0 |  |
| Light_Candle | PointLight | Props/Candle | -225, -165, 108 | 0, 0, 0 | 256 x 256 x 256 |  |
| SM_Candle | StaticMeshActor | Props/Candle | -225, -165, 94 | 0, 0, 0 | 4 x 4 x 20 |  |
| SM_Candle_Flame | StaticMeshActor | Props/Candle | -225, -165, 105.5 | 0, 0, 0 | 3 x 3 x 10 |  |
| SM_Candle_Holder | StaticMeshActor | Props/Candle | -225, -165, 83.5 | 0, 0, 0 | 10 x 10 x 5 |  |
| SM_ClothBolt_01 | StaticMeshActor | Props/ClothBolts | -300, -425, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_02 | StaticMeshActor | Props/ClothBolts | -225, -425, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_03 | StaticMeshActor | Props/ClothBolts | -150, -425, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_04 | StaticMeshActor | Props/ClothBolts | -75, -425, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_05 | StaticMeshActor | Props/ClothBolts | 0, -425, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_06 | StaticMeshActor | Props/ClothBolts | 75, -425, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_07 | StaticMeshActor | Props/ClothBolts | 325, -30, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_08 | StaticMeshActor | Props/ClothBolts | 325, 10, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_09 | StaticMeshActor | Props/ClothBolts | 325, 50, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_10 | StaticMeshActor | Props/ClothBolts | 325, 90, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_11 | StaticMeshActor | Props/ClothBolts | 325, 130, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_ClothBolt_12 | StaticMeshActor | Props/ClothBolts | 325, 170, 75 | 0, 0, 0 | 18 x 18 x 150 |  |
| SM_Desk_LowerDrawer | StaticMeshActor | Props/LockedDrawer | -244, -37.5, 16 | 0, 0, 0 | 3 x 40 x 22 | STORY_BEAT |
| SM_Desk_LowerDrawer_Knob | StaticMeshActor | Props/LockedDrawer | -247, -37.5, 16 | 0, 0, 0 | 3 x 3 x 3 |  |
| SM_Mirror | StaticMeshActor | Props/Mirror | 347.5, -100, 170 | 0, 0, 0 | 2 x 80 x 150 |  |
| SM_Mirror_Frame | StaticMeshActor | Props/Mirror | 349.5, -100, 170 | 0, 0, 0 | 1 x 90 x 160 | STORY_BEAT |

## Notes

- `SM_Window_Glass_Broken` is Actor Hidden In Game (scene B only). It holds 13 static mesh components: three intact panes, six red remnants of the lower-south pane, four red floor shards.
- `SM_Desk_LowerDrawer_Knob` is attached to `SM_Desk_LowerDrawer`; `SM_Chair_Back` and `SM_Chair_Base` are attached to `SM_Chair_Desk`.
- Stand-ins carry a cone `FacingMarker` component at head height pointing the way the character faces. Mannequin forward is local +Y, so facing yaw = actor yaw + 90.
- The six root-level actors (nav data, physics volume, world settings, debug managers) are engine defaults, not set dressing.
