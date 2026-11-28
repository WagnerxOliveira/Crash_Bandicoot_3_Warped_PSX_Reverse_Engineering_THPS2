# 🦴 Mapa 06 — Pipeline Completo do Crash Skatista para *Tony Hawk's Pro Skater 2*

> **🎯 Finalidade — Para Quais Fins Este Documento Foi Criado:**
> Documentar todo o trabalho de preparação cirúrgica do personagem **Crash Bandicoot (`Cr10G` / `Cr10V`)** para atuar como **skatista jogável no THPS2**, executando todas as manobras nativas e especiais: segmentação matemática das **16 partes anatômicas rígidas**, calibração de **18 ossos + T-Pose**, **soldagem de OBJs dentro do limite `<= 255` vértices do PS1 (`máx. 138`)**, **145 pares de costura verificados (`1,41e-06 m`)**, script Blender Z-up, **89 animações originais**, **35 variantes** e **79 efeitos sonoros**.  
> **Público-alvo:** Desenvolvedores integrando Crash em THPS2 (PS1 `.PSX`/`.DDM` ou PC/Remake em Blender, Unity, Unreal e Godot).

---

![TurnTable 5 Ângulos Texturizado do Crash THPS2](../web/assets/images/01_crash_turntable_textured.png)

![Segmentação nas 16 Partes Anatômicas + Esqueleto de 18 Ossos](../web/assets/images/02_crash_bodyparts_segmentation.png)

---

## 1. Segmentação Anatômica Exata (`305` Vértices → `16` Partes Rígidas THPS2)

Na engine da Neversoft (THPS2), um skatista clássico é composto por uma árvore hierárquica de partes anatômicas conectadas nos pivôs articulares (`pelvis`, `stomach`, `torso`, `head`, `bicep_l/r`, `forearm_l/r`, `hand_l/r`, `thigh_l/r`, `shin_l/r`, `foot_l/r`). O `Cr10G` original de *Crash 3* é uma malha única deformável por `SVTX`.

Para segmentar `Cr10G` com precisão anatômica em [`Tools/build_crash_thps2_skater.py`](../Tools/build_crash_thps2_skater.py#L156-L305) (`classify_crash_vertices_thps2()`):

1. **Componentes Conectados via Union-Find:** Isolam perfeitamente os dois componentes separados dos tênis (`foot_l` em `+X` com `26v/46t` e `foot_r` em `-X` com `26v/46t`), mantendo-os planos e firmes na lixa do skate.
2. **Vetor de Deslocamento de Pulo (`CJU1V - Cr10V`):** Comparando a pose idle `Cr10V[0]` com o frame de salto `CJU1V[0]` + coordenadas espaciais + cor média de vértice (shorts azul vs. braços laranja), cada um dos **305 vértices** e **574 triângulos** é atribuído sem sobreposição ni partes vazias.
3. **Anéis de Costura & Pivôs (`compute_joint_positions()`):** Cada pivô de junta entre pai e filho é calculado diretamente da média geométrica do anel de vértices na fronteira de adjacência entre as duas partes, com **simetria bilateral estrita** entre os membros esquerdos (`+X`) e direitos (`-X`) e coluna centralizada em `X = 0`.

---

## 2. Esqueleto de `18` Ossos, Pesos LBS e Calibração `T-Pose`

![A-Pose Original vs T-Pose Calibrada e Esqueleto THPS2](../web/assets/images/03_crash_tpose_and_skeleton.png)

- **Eixos Y-up (glTF/OBJ/DAE):** `+Y` cima, `+Z` frente do Crash, `+X` lado esquerdo anatômico do Crash.
- **4 Escalas Exportadas Pronto-Uso (`01_rigged_skater_unified/`):**
  1. `crash_thps2_skater_apose_170cm.glb` / `.gltf` & `crash_thps2_skater_rigged.dae` (`1,70 m`, altura padrão de skatista THPS2)
  2. `crash_thps2_skater_tpose_170cm.glb` / `.gltf` & `crash_thps2_skater_rigged_tpose.dae` (`1,70 m`, **T-Pose calibrada** em `±X` para retargeting)
  3. `crash_thps2_skater_apose_original_115cm.glb` (`1,15 m`, altura canônica original)
  4. `crash_thps2_skater_thps2_psx_units.glb` (`70,0` unidades / polegadas nativas THPS2)
- **Skinning (`compute_smooth_skin_weights()`):** Peso máximo `1,0` garantido em todos os 1.722 cantos (`JOINTS_0` + `WEIGHTS_0`), mantendo `foot_l` e `foot_r` `100%` rígidos nos ossos do tornozelo para os tênis nunca entortarem dentro do shape do skate, e matrizes inversas verificadas matematicamente (`world_M @ IBM == I`, erro máx `< 1e-4` no teste `T06`).
- **Mapeamento 1-para-1 (`bone_retargeting_map.json`):** Mapeia todos os 18 ossos entre **THPS2 PSX/PC**, **THUG/THUGPro**, **Mixamo**, **Unity Humanoid** e **Unreal Mannequin**.

---

## 3. Teste em 6 Manobras Reais de Skate (`04_crash_thps2_tricks_preview.png`)

![6 Manobras Reais de Skate no Rig THPS2 — Stance, Ollie, Indy Grab, Christ Air, Manual e Kickflip](../web/assets/images/04_crash_thps2_tricks_preview.png)

O arquivo animado `04_thps2_trick_pose_tests_and_blender/crash_thps2_trick_demo_animated.glb` anima todo o esqueleto nas 6 poses canônicas: `01_Skater_Stance_Regular`, `02_Ollie_Pop_Crouch`, `03_Indy_Grab_Air` (braço direito estendido para frente e para baixo agarrando a borda do shape), `04_Christ_Air_Special`, `05_Nose_Manual_Balance` e `06_Kickflip_Tuck`.

---

## 4. As `16` Partes Rígidas Soldadas (`<= 138 <= 255`), `145` Costuras e Script Blender

![Vista Explodida das 16 Partes Rígidas Soldadas e Tabela PSX <= 255](../web/assets/images/11_crash_16_rigid_parts_exploded.png)

| Característica | Valor Verificado (`T08` / `T09` / `T14`) | Por Que Importa no THPS2 |
| :--- | :--- | :--- |
| **`crash_thps2_skater_unified.obj`** | Exatos **`305` `v`**, `1.722` `vt`, `574` `f`, `16` grupos `g` | Índice 1-based `k+1` corresponde 1-para-1 ao vértice `k` original do `Cr10G` |
| **16 Partes `local_pivot_parts/*.obj`** | Total **`574` tris**, máx **`138` verts (`head`) <= `255`** | Cada objeto cabe em pool `uint8` (`<= 255`) da engine Neversoft `.PSX` sem overflow! |
| **Precisão dos Pivôs** | `(local_v + world_pivot_m) == world_v` (`erro = 1,00e-06 m`) | Rotação limpa nas juntas sem deslocamento lateral |
| **Costura Pai ↔ Filho (`seam_stitch_table.json`)** | **`145` pares soldados** (`distancia_max = 1,41e-06 m`) | Elimina frestas entre membros ao deformar cotovelos, joelhos, tronco e pescoço |
| **Blender (`build_crash_thps2_in_blender.py`)** | Converte Y-up → Z-up **`(px, -pz, py)`** (Blender 3.x/4.x) | Importa a armature em T-Pose + coleção separada das 16 partes rígidas e exporta `.fbx` |

---

## 5. Animações, Variantes e Efeitos Sonoros Prontos

- **`89` Animações Originais `Cr10G` (`SVTX`):** Todos os ciclos originais (corrida `CrR0V`, caminhada `CrW0V`, giro `CrS1V`, pulo `CJU1V`, idle `Cr10V`, incl. colisão de case Windows resolvida entre `CdFmV_4c6d2b73.glb` e `CdfmV_4c69eb73.glb`) + sequências `.obj` quadro a quadro soldadas.
- **`35` Variantes do Personagem:** Moto/Biker (`CM1kG`), Scuba (`CS1eG`), Baby-T (`Cd1cG`), Tornado Spin (`Ch20G`), Coco + Pura (`St1aG`), etc.
- **`79` Efeitos Sonoros `.wav`:** Filtrados de todas as referências `Will*`/`CrAsC` do código `GOOL` (`22.050 Hz` mono 16-bit, zero silenciosos).

---

⬅️ [Anterior: Áudio e Demo Spyro](05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md) • ➡️ [Próximo: Radiografia Completa da Memória do PC vs. PS1](07_RADIOGRAFIA_MEMORIA_PC_VS_PS1.md)
