# Crash Bandicoot (Crash 3: Warped) — Pacote Completo de Skatista para Tony Hawk's Pro Skater 2

Pacote cirúrgico e autocontido preparado para cópia direta no projeto do **Tony Hawk's Pro Skater 2**.

## Estrutura de Pastas

1. **`01_rigged_skater_unified/`** — Modelo completo com esqueleto (18 ossos compatíveis com THPS2) e skinning suave (`JOINTS_0` + `WEIGHTS_0`):
   - `crash_thps2_skater_apose_170cm.glb` / `.gltf` — Altura padrão de skatista THPS2 (1,70 m, Y-up, +Z frente, +X lado esquerdo do Crash).
   - `crash_thps2_skater_tpose_170cm.glb` / `.gltf` — **T-Pose calibrada** (braços horizontais em ±X) para retargeting automático em Blender, THPS2/THUG, Mixamo, Unity e Unreal.
   - `crash_thps2_skater_apose_original_115cm.glb` — Altura canônica original (~1,15 m).
   - `crash_thps2_skater_thps2_psx_units.glb` — Escala em unidades nativas THPS2 (~70 polegadas).
   - `crash_thps2_skater_rigged.dae` e `crash_thps2_skater_rigged_tpose.dae` — COLLADA 1.4.1 com `<skin>` e hierarquia de ossos completa (A-Pose e T-Pose).
   - `crash_thps2_skater_unified.obj` + `.mtl` — OBJ soldado (305 `v`, 1.722 `vt`, 574 `f`) com grupos `g <parte>` nomeados exatamente pelos 16 ossos.

2. **`02_thps2_rigid_16_body_parts/`** — Divisão rígida exata para engine Neversoft (`.PSX` / `.DDM` / `.SKN`):
   - `local_pivot_parts/<parte>.obj` + `.glb`: As **16 partes anatômicas** (`pelvis`, `stomach`, `torso`, `head`, `bicep_l`, `forearm_l`, `hand_l`, `bicep_r`, `forearm_r`, `hand_r`, `thigh_l`, `shin_l`, `foot_l`, `thigh_r`, `shin_r`, `foot_r`), cada uma soldada (máximo `138` vértices na cabeça, dentro do limite `255` do PS1) com origem `(0, 0, 0)` no seu pivô articular exato!
   - `world_assembled_parts/<parte>.obj`: Partes soldadas montadas em posição mundial.
   - `seam_stitch_table.json`: Tabela exata de vértices de costura e pares soldados (`welded_part_stitch_pairs`) nas fronteiras pai ↔ filho.
   - `thps2_hierarchy.json`: Árvore pai-filho, offsets locais em A-Pose/T-Pose/115cm/70in/Blender Z-up e contagens de vértices/triângulos (305 vértices únicos / 574 triângulos).

3. **`03_textures_psx_and_modern/`** — Texturas para ferramentas modernas e PSX/PC clássico:
   - `crash_albedo_baked_512.png`, `256.png`, `128.png` (UVs e cores PSX `POLY_GT3`/`POLY_G3` fielmente assadas; sem dupla multiplicação `COLOR_0`).
   - `crash_psx_pure_texture_256.png` (textura pura sem modulação de vertex color).
   - `crash_256color_indexed.bmp` e `.tga` (quantizadas em 256 cores para conversores THPS2 PC/PSX).
   - `crash_256color_8bpp.tim` e `crash_16color_4bpp.tim` (formato nativo PlayStation TIM).
   - `Cr10T_raw_64kb.tpag` + folhas paletizadas originais.

4. **`04_thps2_trick_pose_tests_and_blender/`**:
   - `crash_thps2_trick_demo_animated.glb`: Demonstração animada no rig THPS2 (Skater Stance, Ollie Crouch, Indy Grab, Christ Air, Manual, Kickflip).
   - `build_crash_thps2_in_blender.py`: Script `bpy` (Blender 3.x/4.x) com conversão Y-up → Z-up para reconstrução e exportação `.fbx`.
   - `bone_retargeting_map.json`: Tabela de mapeamento 1-para-1 entre THPS2, THUG/THUGPro, Mixamo, Unity e Unreal.

5. **`05_crash_all_original_animations_and_variants/`**:
   - Todas as **89 animações originais `SVTX` do `Cr10G`** em `.glb` animado (+ sequências `.obj` soldadas das animações principais).
   - Todas as **35 variantes de modelo do Crash** do jogo (Moto/Biker, Scuba, Baby-T, Bazooka, Angel, Special Idles, etc.).

6. **`06_crash_sfx_for_thps2/`**:
   - **79 efeitos sonoros `.wav` originais do Crash** (giro, pulo, passos, wumpa, quedas).

7. **`07_visual_verification_renders/`**:
   - Renders de verificação de textura, segmentação das 16 partes, T-Pose, 6 manobras de skate e cenário Toad Village.
