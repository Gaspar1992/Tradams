;; ============================================================================
;; Module: core/Tools.s
;; Description:
;;   Shared entity movement, AABB collision, screen clearing, integer-to-string
;;   formatting, high-RAM VRAM/mask LUT initialization, and Mode 1 masked/merged
;;   sprite blitters.
;;
;; Data Layouts:
;;   - TEntity (6 bytes): +0 x, +1 width, +2 last_x, +3 y, +4 height, +5 last_y.
;;   - High-RAM LUTs (initialized by init_mask_lut_asm):
;;       * 0x9700..0x97FF: 256-byte Mode-1 transparent-black pixel mask LUT.
;;       * 0x9800..0x98C7 / 0x9900..0x99C7: 200-entry VRAM row lo/hi LUTs.
;;
;; Engine Integration:
;;   - clean_last_position_entity triggers dirty-overlap notifications for
;;     floor decor, special rooms, objects, enemies, and player.
;;   - fast_get_screen_ptr_asm and draw_sprite_masked_at_asm accelerate Mode 1
;;     rendering once mask_lut_ready == 1.
;; ============================================================================
.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

.include "src/constants.inc"
.include "macros/cpct_undocumentedOpcodes.h.s"

frame_redraw_dirty:: .db #1
player_dirty_after:: .db #0
floor_heal_needed:: .db #1	;; set when a cleaned rect touches floor decor
dirty_groups:: .db #0xFF        ;; Bit 0: special rooms, Bit 1: objects, Bit 2: enemies, Bit 3: stairs
MODE1_MASK_LUT_HI = #0x97       ;; 256-byte aligned mask LUT at 0x9700..0x97FF
VRAM_ROW_LO_HI    = #0x98       ;; High-RAM VRAM row low bytes (0x9800..0x98C7)
mask_lut_ready:: .db #0
_dmb_fill:       .db #0
;; Shared precomputed AABB scratch for mark_overlap_dirty_entity_asm fast-paths.
;; Kept separate from enemy_render.s (_ovl_ly/_ovl_ly2) so non-erase enemy
;; overlap checks cannot collide with erase bookkeeping.
;; Layout (little-endian 16-bit pair order for ld (nn),de and ld (nn),bc):
;;   +0 _ovl_ent_lx2 : lx + w  (E)
;;   +1 _ovl_ent_lx  : lx      (D)
;;   +2 _ovl_ent_ly  : ly      (C / L)
;;   +3 _ovl_ent_ly2 : ly + h  (B / H)
_ovl_ent_lx2::   .db #0
_ovl_ent_lx::    .db #0
_ovl_ent_ly::    .db #0
_ovl_ent_ly2::   .db #0

.globl cpct_getScreenPtr_asm
.globl cpct_drawSprite_asm
.globl cpct_drawSolidBox_asm
.globl cpct_zx7b_decrunch_s_asm
.globl StringBuffer
.globl check_obstacle_collision_asm

.globl mark_special_dirty_if_overlap_aabb_asm
.globl mark_objects_dirty_if_overlap_aabb_asm
.globl mark_enemies_dirty_if_overlap_aabb_asm
.globl mark_mines_dirty_if_overlap_aabb_asm
.globl enemy_mines_active
.globl player_mines_active
.globl player_position
.globl all_enemy_position
.globl enemy_dirty_mask
.globl set_stairs
.globl exit_position
.globl actual_level

.area _CODE 

;;===============================================================================
;;      TEntity      B1 X Position                  B2 Width
;;                   B3 X Last Position             
;;                   B4 Y Position                  B5 Height
;;                   B6 Y Last Position
;;===============================================================================
;; ============================================================================
;; move_entity_asm
;;   Applies signed X (B) and Y (C) deltas to a TEntity, clamped to
;;   [Min_screen_W..Max_screen_W] and [Min_screen_H..Max_screen_H].
;; Inputs: HL = TEntity ptr, B = dx, C = dy.
;; Outputs: Updates TEntity x and y in place.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
move_entity_asm::
    ld d , #Max_screen_W    ;; D = MAX Screen Width
    ld e , #Min_screen_W    ;; E = MIN Screen Width
    call movement           ;; Calculate X Movement
    inc hl                  ;; Next Position HL (Width)
    inc hl                  ;; Next Position HL (X Last Position)
    inc hl                  ;; Next Position HL (Y Position)
    ld d , #Max_screen_H    ;; D = MAX Screen Height
    ld e , #Min_screen_H    ;; E = MIN Screen Height
    ld b , c                ;; B = C | TO PREPARE _Movement_ASM
    call movement           ;; Calculate Y Movement
ret
;;===============================================================================
;; FUNCTION MOVE_ENTITY_ASM
;;
;; Input parameters :  HL => Pointer to TEntity
;;                      B => Force Movement
;;                      D => Max Limit
;;                      E => Min Limit
;;===============================================================================
movement:
    ld a , b                ;; A = Mov(B)
    or a                    ;; Active Flags
    ret z                   ;; IF A = 0
    jp p , limit_max        ;; IF A > 0
    neg                     ;; A = |B| (requested steps)
    ld b , a                ;; B = requested steps
    ld a , (hl)             ;; A = Pos
    sub e                   ;; A = Pos - Min_Limit (margin)
    ret c                   ;; Already < Min_Limit
    ret z                   ;; Already == Min_Limit
    cp b                    ;; Compare margin with requested steps
    jr nc , _min_steps_ok
    ld b , a                ;; Clamp steps to available margin
_min_steps_ok:
    ld a , (hl)
    sub b
    ld (hl) , a
ret

limit_max:
    ld a , d                ;; A = Max_Limit
    inc hl                  ;; HL -> Width | Height
    sub (hl)                ;; A = Max_Limit - Size
    dec hl                  ;; HL -> Pos
    sub (hl)                ;; A = (Max_Limit - Size) - Pos (margin)
    ret c                   ;; Already past Max_Limit - Size
    ret z                   ;; Already at Max_Limit - Size
    cp b                    ;; Compare margin with requested steps
    jr nc , _max_steps_ok
    ld b , a                ;; Clamp steps to available margin
_max_steps_ok:
    ld a , (hl)
    add b
    ld (hl) , a
ret

;; ============================================================================
;; draw_entity_asm
;;   Erases the entity's previous bounding box, copies current (x,y) into
;;   (last_x,last_y), and draws its sprite at the new VRAM address.
;; Inputs: HL = TEntity ptr, DE = sprite memory ptr.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
draw_entity_asm::
    push de                             ;; Save Memory Sprite Pointer
    push hl                             ;; Save pointer to Entity
    call clean_last_position_entity
    pop  hl                             ;; Recover Pointer to Entity
    call update_entity_position
    call position_entity                ;; Calculate Video Memory Position
    inc hl                              ;; Next Position Width
    ld c , (hl)                         ;; C = Width (HL)
    inc hl                              ;; Next Position X Last Position
    inc hl                              ;; Next Position Y 
    inc hl                              ;; Next Position Height
    ld b , (hl)                         ;; B = Height (HL)
    pop hl                              ;; Recover Memory Sprite Pointer
    jp _dsa_dispatch                    ;; Width-specialized blit (fallback: cpct_drawSprite_asm)
;; ============================================================================
;; mark_overlap_dirty_entity_asm
;;   Marks overlapping floor decor, special rooms, objects, enemies, player,
;;   and mines dirty for a TEntity's (last_x, last_y, width, height) rect.
;; Inputs: HL = TEntity ptr.
;; Outputs: None.
;; Preserves: AF, BC, DE, HL, IX, IY.
;; ============================================================================
mark_overlap_dirty_entity_asm::
    push af
    push bc
    push de
    push hl
    push ix
    push iy
    ;; Extract last-position AABB once: D = lx, E = lx + w, C = ly, B = ly + h.
    ;; HL advances by +5 to (orig_TEntity + 5) for the player self-clean check.
    call _extract_last_aabb
    ;; Publish shared AABB scratch for object / enemy / mine fast-paths
    ld (_ovl_ent_lx2) , de
    ld (_ovl_ent_ly)  , bc
    ;; 1. Floor decor (reads D, E, B, C; preserves BC, DE, HL)
    call _mark_floor_heal_aabb
    ;; 2. Player overlap (reads HL=orig+5, D, E, B, C; preserves BC, DE)
    call _mark_player_dirty_aabb
    ;; 3-5. Stairs (bit 3), Special room (bit 0), Objects (bit 1)
    ld a  , (dirty_groups)
    and #0x0B
    cp #0x0B
    jr z  , _mode_skip_dgroups
    ;; 3. Stairs overlap (reads D, E, B, C; preserves BC, DE)
    ld a  , (set_stairs)
    or a
    call nz , _mark_stairs_dirty_aabb
    ;; 4. Special room / spikes overlap (reads C=ly, B=ly+h; preserves BC, DE)
    call mark_special_dirty_if_overlap_aabb_asm
    ;; 5. Objects overlap (reads _ovl_ent_lx2.._ovl_ent_ly2)
    call mark_objects_dirty_if_overlap_aabb_asm
_mode_skip_dgroups:
    ;; 6. Enemies overlap (reads _ovl_ent_lx2.._ovl_ent_ly2)
    call mark_enemies_dirty_if_overlap_aabb_asm
    ;; 7. Mines overlap (reads _ovl_ent_lx2.._ovl_ent_ly2)
    call mark_mines_dirty_if_overlap_aabb_asm
    pop iy
    pop ix
    pop hl
    pop de
    pop bc
    pop af
ret

;; ============================================================================
;; mark_snake_interior_overlap_asm
;;   Lightweight overlap dirty check for interior Snake body segments:
;;   marks floor decor, player_dirty_after, Snake Head (slot 0), and active
;;   mines dirty for a TEntity's (last_x, last_y, width, height) rect while
;;   skipping stairs, special rooms, objects, and full enemy-to-enemy scans.
;; Inputs: HL = TEntity ptr.
;; Outputs: None.
;; Preserves: HL, IX, IY (clobbers AF, BC, DE).
;; ============================================================================
mark_snake_interior_overlap_asm::
    push hl
    call _extract_last_aabb         ;; D=lx, E=lx+w, C=ly, B=ly+h, HL=orig+5
    call _mark_floor_heal_aabb      ;; preserves BC, DE, HL, IX, IY
    call _mark_player_dirty_aabb    ;; preserves BC, DE, IX, IY
    ld a  , (enemy_dirty_mask)
    rrca
    jr c  , _msio_chk_mines
    ld hl , #all_enemy_position
    call _test_entity_aabb_overlap  ;; preserves BC, DE, IX, IY
    jr nc , _msio_chk_mines
    ld hl , #enemy_dirty_mask
    set 0 , (hl)
    ld hl , #dirty_groups
    set 2 , (hl)
_msio_chk_mines:
    ld a  , (enemy_mines_active)
    ld hl , #player_mines_active
    or (hl)
    jr z  , _msio_done
    push ix
    ld (_ovl_ent_lx2) , de
    ld (_ovl_ent_ly)  , bc
    call mark_mines_dirty_if_overlap_aabb_asm
    pop ix
_msio_done:
    pop hl
ret

;; ============================================================================
;; mark_overlap_dirty_aabb_asm
;;   Lightweight overlap-dirtying fast-path for non-player rects whose AABB
;;   bounds are already in registers, skipping _extract_last_aabb, player
;;   self-clean pointer comparison, and full register saves.
;; Inputs: D = lx, E = lx + w, C = ly, B = ly + h.
;; Outputs: None.
;; Clobbers: AF, BC, DE, HL, IX, IY.
;; ============================================================================
mark_overlap_dirty_aabb_asm::
    ld (_ovl_ent_lx2) , de
    ld (_ovl_ent_ly)  , bc
    ;; 1. Floor decor (reads D, E, B, C; preserves BC, DE, HL)
    call _mark_floor_heal_aabb
    ;; 2. Player overlap (reads D, E, B, C; preserves BC, DE)
    ld a  , (player_dirty_after)
    or a
    call z , _mpd_aabb_test
    ;; 3. Stairs overlap (reads D, E, B, C; preserves BC, DE)
    ld a  , (set_stairs)
    or a
    call nz , _mark_stairs_dirty_aabb
    ;; 4. Special room / spikes overlap (reads C=ly, B=ly+h; preserves BC, DE)
    ld a  , (dirty_groups)
    bit 0 , a
    call z , mark_special_dirty_if_overlap_aabb_asm
    ;; 5. Objects overlap (reads _ovl_ent_lx2.._ovl_ent_ly2)
    call mark_objects_dirty_if_overlap_aabb_asm
    ;; 6. Enemies overlap (reads _ovl_ent_lx2.._ovl_ent_ly2)
    call mark_enemies_dirty_if_overlap_aabb_asm
    ;; 7. Mines overlap (reads _ovl_ent_lx2.._ovl_ent_ly2)
    jp mark_mines_dirty_if_overlap_aabb_asm

;; ============================================================================
;; clean_last_position_entity
;;   Marks overlapping floor decor, special rooms, objects, enemies, player,
;;   and mines dirty, then fills the entity's (last_x, last_y, width, height)
;;   box black.
;; Inputs: HL = TEntity ptr.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
clean_last_position_entity::
    call mark_overlap_dirty_entity_asm
;; ============================================================================
;; clean_last_position_vram_only_asm
;;   Fills the entity's (last_x, last_y, width, height) box black in VRAM
;;   without running overlap dirty scans.
;; Inputs: HL = TEntity ptr.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
clean_last_position_vram_only_asm::
    inc hl              ;; Next Position Width
    ld c , (hl)         ;; C = Entity Width
    inc hl              ;; Next Position Last X Pos
    push bc             ;; Save BC
    call position_entity
    pop bc              ;; Recover BC
    inc hl              ;; Next Position X Pos
    inc hl              ;; next Position height
    ld b , (hl)         ;; B = Height Value
    ld a , c
    cp #4
    jr z , _feb_4
    cp #3
    jr z , _feb_3
    cp #2
    jr z , _feb_2
    cp #12
    jr z , _feb_12
    cp #6
    jp z , _feb_6
    xor a               ;; A = Black Pixel
    jp cpct_drawSolidBox_asm
_feb_4:
    ex de , hl
    ld de , #0x07FD
    xor a
_feb4_loop:
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    dec b
    ret z
    add hl , de
    jr nc , _feb4_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jr _feb4_loop
_feb_3:
    ex de , hl
    ld de , #0x07FE
    xor a
_feb3_loop:
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    dec b
    ret z
    add hl , de
    jr nc , _feb3_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jr _feb3_loop
_feb_2:
    ex de , hl
    ld de , #0x07FF
    xor a
_feb2_loop:
    ld (hl) , a
    inc hl
    ld (hl) , a
    dec b
    ret z
    add hl , de
    jr nc , _feb2_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jr _feb2_loop
_feb_12:
    ex de , hl
    ld de , #0x07F5
    xor a
_feb12_loop:
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    dec b
    ret z
    add hl , de
    jr nc , _feb12_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jr _feb12_loop
_feb_6:
    ex de , hl
    ld de , #0x07FB
    xor a
_feb6_loop:
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    dec b
    ret z
    add hl , de
    jr nc , _feb6_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jr _feb6_loop

;; ============================================================================
;; _extract_last_aabb
;;   Extracts a TEntity's last-position AABB bounds from HL.
;; Inputs: HL = TEntity ptr (x, w, lx, y, h, ly).
;; Outputs: D = lx, E = lx + w, C = ly, B = ly + h, HL = orig_HL + 5.
;; Preserves: IX, IY (clobbers AF, BC, DE, HL).
;; ============================================================================
_extract_last_aabb:
    inc hl                          ;; +1 = w
    ld a  , (hl)                    ;; A = w
    inc hl                          ;; +2 = lx
    ld d  , (hl)                    ;; D = lx
    add d
    ld e  , a                       ;; E = lx + w
    inc hl                          ;; +3 = y
    inc hl                          ;; +4 = h
    ld a  , (hl)                    ;; A = h
    inc hl                          ;; +5 = ly
    ld c  , (hl)                    ;; C = ly
    add c
    ld b  , a                       ;; B = ly + h
ret

;; ============================================================================
;; _test_entity_aabb_overlap
;;   Tests strict 2D AABB overlap between target TEntity (HL) and
;;   (D = lx, E = lx + w, C = ly, B = ly + h).
;; Inputs: HL = target TEntity ptr, D = lx, E = lx + w, C = ly, B = ly + h.
;; Outputs: Carry set (C) on overlap, Carry clear (NC) when disjoint.
;; Preserves: BC, DE, IX, IY (clobbers AF, HL).
;; ============================================================================
_test_entity_aabb_overlap::
    ld a  , (hl)                    ;; tx
    cp e
    ret nc                          ;; tx >= lx + w => disjoint (C=0)
    inc hl
    add (hl)                        ;; tx + tw
    dec hl
    cp d
    jr c  , _teao_disjoint          ;; tx + tw < lx => disjoint (clear C)
    ret z                           ;; tx + tw == lx => disjoint (C=0)
    inc hl
    inc hl
    inc hl
    ld a  , (hl)                    ;; ty
    cp b
    ret nc                          ;; ty >= ly + h => disjoint (C=0)
    inc hl
    add (hl)                        ;; ty + th
    cp c
    jr c  , _teao_disjoint          ;; ty + th < ly => disjoint (clear C)
    ret z                           ;; ty + th == ly => disjoint (C=0)
    scf                             ;; overlap => C=1
ret
_teao_disjoint:
    or a                            ;; disjoint => C=0
ret

;; Fast-path: HL = cleaned TEntity + 5, D = lx, E = lx + w, C = ly, B = ly + h.
;; Preserves: BC, DE, IX, IY (clobbers AF, HL).
_mark_player_dirty_aabb:
    ld a  , (player_dirty_after)
    or a
    ret nz
    ld a  , h
    cp #>(player_position + 5)
    jr nz , _mpd_aabb_test
    ld a  , l
    cp #<(player_position + 5)
    ret z
_mpd_aabb_test:
    ld hl , #player_position
    call _test_entity_aabb_overlap
    ret nc
    ld a  , #1
    ld (player_dirty_after) , a
ret

;;===============================================================================
;; _MARK_STAIRS_DIRTY_AABB
;; Fast-path: D = lx, E = lx + w, C = ly, B = ly + h; caller guarantees
;; set_stairs != 0. Sets dirty_groups bit 3 if the cleaned rect overlaps
;; exit_position. Preserves: BC, DE, IX, IY (clobbers AF, HL).
;;===============================================================================
_mark_stairs_dirty_aabb:
    ld a  , (dirty_groups)
    bit 3 , a
    ret nz
    ld hl , #exit_position
    call _test_entity_aabb_overlap
    ret nc
    ld hl , #dirty_groups
    set 3 , (hl)
ret

;; ============================================================================
;; check_floor_decor_overlap_asm
;;   Tests whether a TEntity's last-position rect overlaps any room floor
;;   decoration piece without mutating floor_heal_needed.
;; Inputs: HL = TEntity ptr.
;; Outputs: A != 0 (NZ) if floor decor is overlapped, 0 (Z) otherwise.
;; Preserves: BC, DE, HL, IX, IY, floor_heal_needed.
;; ============================================================================
check_floor_decor_overlap_asm::
    push bc
    push de
    push hl
    ld a  , (floor_heal_needed)
    push af
    xor a
    ld (floor_heal_needed) , a
    call _extract_last_aabb
    call _mark_floor_heal_body
    ld hl , #floor_heal_needed
    ld c  , (hl)
    pop af
    ld (hl) , a
    ld a  , c
    pop hl
    pop de
    pop bc
    or a
ret

;; Fast-path: D = lx, E = lx + w, C = ly, B = ly + h.
;; Preserves: BC, DE, HL, IX, IY (clobbers only AF).
_mark_floor_heal_aabb:
    ld  a , (floor_heal_needed)
    cp  #0x7F
    ret z
_mark_floor_heal_body:
    ;; Band 1 (top): y in [44, 60) -> rects 0, 1, 6
    ld  a , c
    cp  #60
    jr  nc , _mfh_band2
    ld  a , #44
    cp  b
    jr  nc , _mfh_band2
    ;; Rect 0: x=[6,10), y=[44,52)
    ld  a , #6
    cp  e
    jr  nc , _mfh_n0
    ld  a , d
    cp  #10
    jr  nc , _mfh_n0
    ld  a , #44
    cp  b
    jr  nc , _mfh_n0
    ld  a , c
    cp  #52
    jr  nc , _mfh_n0
    ld  a , (floor_heal_needed)
    or  #1
    ld  (floor_heal_needed) , a
_mfh_n0:
    ;; Rect 1: x=[70,74), y=[44,52)
    ld  a , #70
    cp  e
    jr  nc , _mfh_n1
    ld  a , d
    cp  #74
    jr  nc , _mfh_n1
    ld  a , #44
    cp  b
    jr  nc , _mfh_n1
    ld  a , c
    cp  #52
    jr  nc , _mfh_n1
    ld  a , (floor_heal_needed)
    or  #2
    ld  (floor_heal_needed) , a
_mfh_n1:
    ;; Rect 6: x=[39,40), y=[46,60)
    ld  a , #39
    cp  e
    jr  nc , _mfh_band2
    ld  a , d
    cp  #40
    jr  nc , _mfh_band2
    ld  a , #46
    cp  b
    jr  nc , _mfh_band2
    ld  a , c
    cp  #60
    jr  nc , _mfh_band2
    ld  a , (floor_heal_needed)
    or  #32
    ld  (floor_heal_needed) , a
_mfh_band2:
    ;; Band 2 (middle): y in [86, 114) -> rects 4, 5, 8
    ld  a , c
    cp  #114
    jr  nc , _mfh_band3
    ld  a , #86
    cp  b
    jr  nc , _mfh_band3
    ;; Rect 4: x=[10,20), y=[108,109)
    ld  a , #10
    cp  e
    jr  nc , _mfh_n4
    ld  a , d
    cp  #20
    jr  nc , _mfh_n4
    ld  a , #108
    cp  b
    jr  nc , _mfh_n4
    ld  a , c
    cp  #109
    jr  nc , _mfh_n4
    ld  a , (floor_heal_needed)
    or  #16
    ld  (floor_heal_needed) , a
_mfh_n4:
    ;; Rect 5: x=[60,70), y=[108,109)
    ld  a , #60
    cp  e
    jr  nc , _mfh_n5
    ld  a , d
    cp  #70
    jr  nc , _mfh_n5
    ld  a , #108
    cp  b
    jr  nc , _mfh_n5
    ld  a , c
    cp  #109
    jr  nc , _mfh_n5
    ld  a , (floor_heal_needed)
    or  #16
    ld  (floor_heal_needed) , a
_mfh_n5:
    ;; Rect 8: x=[35,45), y=[86,114)
    ld  a , #35
    cp  e
    jr  nc , _mfh_band3
    ld  a , d
    cp  #45
    jr  nc , _mfh_band3
    ld  a , #86
    cp  b
    jr  nc , _mfh_band3
    ld  a , c
    cp  #114
    jr  nc , _mfh_band3
    ld  a , (floor_heal_needed)
    or  #64
    ld  (floor_heal_needed) , a
_mfh_band3:
    ;; Band 3 (bottom): y in [154, 178) -> rects 2, 3, 7
    ld  a , #154
    cp  b
    ret nc
    ld  a , c
    cp  #178
    ret nc
    ;; Rect 2: x=[6,10), y=[170,178)
    ld  a , #6
    cp  e
    jr  nc , _mfh_n2
    ld  a , d
    cp  #10
    jr  nc , _mfh_n2
    ld  a , #170
    cp  b
    jr  nc , _mfh_n2
    ld  a , c
    cp  #178
    jr  nc , _mfh_n2
    ld  a , (floor_heal_needed)
    or  #4
    ld  (floor_heal_needed) , a
_mfh_n2:
    ;; Rect 3: x=[70,74), y=[170,178)
    ld  a , #70
    cp  e
    jr  nc , _mfh_n3
    ld  a , d
    cp  #74
    jr  nc , _mfh_n3
    ld  a , #170
    cp  b
    jr  nc , _mfh_n3
    ld  a , c
    cp  #178
    jr  nc , _mfh_n3
    ld  a , (floor_heal_needed)
    or  #8
    ld  (floor_heal_needed) , a
_mfh_n3:
    ;; Rect 7: x=[39,40), y=[154,168)
    ld  a , #39
    cp  e
    ret nc
    ld  a , d
    cp  #40
    ret nc
    ld  a , #154
    cp  b
    ret nc
    ld  a , c
    cp  #168
    ret nc
    ld  a , (floor_heal_needed)
    or  #32
    ld  (floor_heal_needed) , a
ret
;;===============================================================================
;; FUNCTION POSITION_ENTITY
;;
;; Input parameters :  HL => Pointer to TEntity (Positions => X Pos OR X LPos)
;; Return Values: DE => Position Value (X , Y)   
;;===============================================================================
position_entity::
    push hl                         ;; Save Entity Pointer
    ld c , (hl)                     ;; C  = X Pos || X LPos

    inc hl                          ;; Next Position HL (Width || Y Pos)
    inc hl                          ;; Next Position HL (X LPos || Height)
    inc hl                          ;; Next Position HL (Y Pos || Y LPos)

    ld b , (hl)                     ;; B  = Y Pos || Y LPos
    call fast_get_screen_ptr_asm    ;; HL = Screen Pointer to (X, Y) byte
    ex  de , hl                     ;; Exchange Values DE <-> HL
    pop hl                          ;; Recover Entity Pointer

ret
;; ============================================================================
;; check_sprite_draw
;;   Compares a TEntity's current (x,y) against (last_x,last_y).
;; Inputs: HL = TEntity ptr.
;; Outputs: Z flag set if position is unchanged, NZ if moved.
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
check_sprite_draw::
	ld  a , (hl)				;; A = X Pos
	inc hl 						;; Next Position Width Value
	inc hl 						;; Next Position X Last Pos
	cp (hl)						;; Compare
	ret nz                      ;; Return IF A == 0
	inc hl 						;; Next Position Y Pos
	ld a , (hl)					;; A = Y Pos
	inc hl 						;; Next Position Height
	inc hl 						;; Next Position Y Last Pos
	cp (hl)						;; Compare
ret  						
;; ============================================================================
;; update_entity_position
;;   Copies a TEntity's current (x,y) into (last_x,last_y).
;; Inputs: HL = TEntity ptr.
;; Outputs: None.
;; Preserves: BC, DE, HL, IX, IY (clobbers A).
;; ============================================================================
update_entity_position::
    push hl                     ;; Save Entity Pointer
    ld a , (hl)                 ;; A = X Pos
    inc hl                      ;; Next Position HL (Width)
    inc hl                      ;; Next Position HL (X LPos)
    ld (hl) , a                 ;; HL(X LPos) = X Pos
    inc hl                      ;; Next Position HL (Y Pos)
    ld a , (hl)                 ;; A = Y Pos
    inc hl                      ;; Next Position HL (Height)
    inc hl                      ;; Next Position HL (Y LPos)
    ld (hl) , a                 ;; HL(Y LPos) = Y Pos
    pop hl                      ;; Recover Entity Pointer
ret
;;===============================================================================
;;      TEntity      B1 X Position                  B2 Width
;;                   B3 X Last Position             
;;                   B4 Y Position                  B5 Height
;;                   B6 Y Last Position
;;===============================================================================
;; ============================================================================
;; collision_entities_asm
;;   Performs 2D AABB overlap test between two TEntity structs.
;; Inputs: IX = first TEntity ptr, IY = second TEntity ptr.
;; Outputs: A = 1 if overlapping, 0 if disjoint.
;; Preserves: BC, DE, HL, IX, IY.
;; ============================================================================
collision_entities_asm::
    ;; X-axis overlap check: x1 + w1 > x2 && x2 + w2 > x1
    ld a , 0(ix)                ;; First Entity X Pos
    add 1(ix)                   ;; A = X1 + W1
    cp 0(iy)                    ;; Unsigned compare with Second Entity X Pos
    jr c , no_collision         ;; No collision
    jr z , no_collision         ;; No collision

    ld a , 0(iy)                ;; Second Entity X Pos
    add 1(iy)                   ;; A = X2 + W2
    cp 0(ix)                    ;; Unsigned compare with First Entity X Pos
    jr c , no_collision         ;; No collision
    jr z , no_collision         ;; No collision

    ;; Y-axis overlap check: y1 + h1 > y2 && y2 + h2 > y1
    ld a , 3(ix)                ;; First Entity Y Pos
    add 4(ix)                   ;; A = Y1 + H1
    cp 3(iy)                    ;; Unsigned compare with Second Entity Y Pos
    jr c , no_collision         ;; No collision
    jr z , no_collision         ;; No collision

    ld a , 3(iy)                ;; Second Entity Y Pos
    add 4(iy)                   ;; A = Y2 + H2
    cp 3(ix)                    ;; Unsigned compare with First Entity Y Pos
    jr c , no_collision         ;; No collision
    jr z , no_collision         ;; No collision

    ld a , #1
    ret

no_collision:
    xor a
    ret
;; ============================================================================
;; get_indexed_ptr_asm
;;   Adds an unsigned 8-bit offset A to 16-bit base pointer HL.
;; Inputs: HL = base address, A = unsigned 8-bit offset.
;; Outputs: HL = HL + A.
;; Preserves: BC, DE, IX, IY (clobbers A).
;; ============================================================================
get_indexed_ptr_asm::
    add l
    ld l , a
    ret nc
    inc h
ret

;; ============================================================================
;; get_indexed_word_asm
;;   Loads the 16-bit word at table[A] from word table HL (0 <= A <= 127).
;; Inputs: HL = word-table base address, A = 0-based index (0..127).
;; Outputs: HL = 16-bit word stored at HL + 2*A.
;; Preserves: BC, DE, IX, IY (clobbers A).
;; ============================================================================
get_indexed_word_asm::
    add a
    add l
    ld l , a
    jr nc , _giw_no_carry
    inc h
_giw_no_carry:
    ld a , (hl)
    inc hl
    ld h , (hl)
    ld l , a
ret

;; ============================================================================
;; get_level_tier_asm
;;   Maps actual_level to progression tier 0..4:
;;     0-2 -> 0, 3-4 -> 1, 5-8 -> 2, 9-12 -> 3, 13-255 -> 4
;; Inputs: None (reads actual_level).
;; Outputs: A = tier (0..4).
;; Preserves: BC, DE, HL, IX, IY.
;; ============================================================================
get_level_tier_asm::
    ld a  , (actual_level)
    cp #3
    jr c  , _glt_t0
    cp #5
    jr c  , _glt_t1
    cp #9
    jr c  , _glt_t2
    cp #13
    jr c  , _glt_t3
    ld a  , #4
    ret
_glt_t0:
    xor a
    ret
_glt_t1:
    ld a  , #1
    ret
_glt_t2:
    ld a  , #2
    ret
_glt_t3:
    ld a  , #3
    ret

;; ============================================================================
;; clear_solid_box_at_asm / draw_solid_box_at_asm
;;   Draws a solid color box at screen coordinates (C, B).
;;   clear_solid_box_at_asm clears with color 0x00 and falls through.
;; Inputs: C = X (bytes), B = Y (lines), E = width (bytes), D = height (lines),
;;         A = color (draw_solid_box_at_asm only).
;; Outputs: None.
;; Preserves: IX, IY (clobbers AF, BC, DE, HL).
;; ============================================================================
clear_solid_box_at_asm::
    xor a
draw_solid_box_at_asm::
    push af                     ;; save color
    push de                     ;; save D = height, E = width
    call fast_get_screen_ptr_asm ;; HL = VRAM ptr (fallback-safe)
    pop bc                      ;; B = height, C = width
    pop af                      ;; A = color
    ld e  , a                   ;; E = color
    ld a  , c                   ;; A = width
    cp #1
    jp z  , _dsb_w1
    cp #2
    jp z  , _dsb_w2
    cp #41
    jp nc , _dsb_wide
    ld a  , #80
    sub c
    sub c                       ;; A = (40 - width) * 2 (0..74)
    ld (_dsb_jr_off) , a
    ld c  , e                   ;; C = color
    ld d  , h                   ;; DE = HL (row start)
    ld e  , l
_dsb_row:
    .db #0x18                   ;; jr +rel8 (skips 40 - width pairs)
_dsb_jr_off:
    .db #0x00
    .rept 40
    ld (hl) , c
    inc hl
    .endm
    dec b
    ret z
    ld a  , d
    add #0x08
    ld d  , a
    ld h  , a
    ld l  , e
    jp nc , _dsb_row
    ld a  , e
    add #0x50
    ld e  , a
    ld l  , a
    ld a  , d
    adc #0xC0
    ld d  , a
    ld h  , a
    jp _dsb_row
_dsb_w1:
    ld (hl) , e
    dec b
    ret z
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsb_w1
    ld a  , l
    add #0x50
    ld l  , a
    ld a  , h
    adc #0xC0
    ld h  , a
    jr _dsb_w1
_dsb_w2:
    ld (hl) , e
    inc hl
    ld (hl) , e
    dec hl
    dec b
    ret z
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsb_w2
    ld a  , l
    add #0x50
    ld l  , a
    ld a  , h
    adc #0xC0
    ld h  , a
    jr _dsb_w2
_dsb_wide:
    push bc
    ld b  , c
    push hl
_dsbw_col:
    ld (hl) , e
    inc hl
    djnz _dsbw_col
    pop hl
    pop bc
    dec b
    ret z
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsb_wide
    ld a  , l
    add #0x50
    ld l  , a
    ld a  , h
    adc #0xC0
    ld h  , a
    jr _dsb_wide

;; ============================================================================
;; draw_sprite_at_asm
;;   Draws an unmasked sprite at screen coordinates (C, B).
;; Inputs: HL = sprite ptr, C = X (bytes), B = Y (lines), E = width, D = height.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
draw_sprite_at_asm::
    push de
    push hl
    call fast_get_screen_ptr_asm
    ex de , hl
    pop hl
    pop bc
_dsa_dispatch:
    ld a , c
    cp #4
    jr z , _dsa_4
    cp #3
    jr z , _dsa_3
    cp #2
    jr z , _dsa_2
    cp #6
    jp z , _dsa_6
    cp #12
    jp z , _dsa_12
    jp cpct_drawSprite_asm
;; ============================================================================
;; draw_sprite_4w_vram_asm
;;   Fast unrolled 4-byte-wide Mode 1 sprite blitter from precomputed VRAM ptr.
;; Inputs: DE = VRAM ptr, HL = sprite ptr, B = height (lines).
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
draw_sprite_4w_vram_asm::
_dsa_4:
    ld a , b
_dsa4_loop:
    ldi
    ldi
    ldi
    ldi
    dec a
    ret z
    ex de , hl
    ld bc , #0x07FC
    add hl , bc
    jr nc , _dsa4_nowrap
    ld bc , #0xC050
    add hl , bc
_dsa4_nowrap:
    ex de , hl
    jr _dsa4_loop
_dsa_3:
    ld a , b
_dsa3_loop:
    ldi
    ldi
    ldi
    dec a
    ret z
    ex de , hl
    ld bc , #0x07FD
    add hl , bc
    jr nc , _dsa3_nowrap
    ld bc , #0xC050
    add hl , bc
_dsa3_nowrap:
    ex de , hl
    jr _dsa3_loop
_dsa_2:
    ld a , b
_dsa2_loop:
    ldi
    ldi
    dec a
    ret z
    ex de , hl
    ld bc , #0x07FE
    add hl , bc
    jr nc , _dsa2_nowrap
    ld bc , #0xC050
    add hl , bc
_dsa2_nowrap:
    ex de , hl
    jr _dsa2_loop
_dsa_6:
    ld a , b
_dsa6_loop:
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    dec a
    ret z
    ex de , hl
    ld bc , #0x07FA
    add hl , bc
    jr nc , _dsa6_nowrap
    ld bc , #0xC050
    add hl , bc
_dsa6_nowrap:
    ex de , hl
    jr _dsa6_loop
_dsa_12:
    ld a , b
_dsa12_loop:
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    ldi
    dec a
    ret z
    ex de , hl
    ld bc , #0x07F4
    add hl , bc
    jr nc , _dsa12_nowrap
    ld bc , #0xC050
    add hl , bc
_dsa12_nowrap:
    ex de , hl
    jr _dsa12_loop

;; ============================================================================
;; move_entity_safe_asm
;;   Moves a TEntity by (B, C) and reverts to (last_x, last_y) if it collides
;;   with any room obstacle.
;; Inputs: HL = TEntity ptr, B = dx, C = dy.
;; Outputs: IY = TEntity ptr, A = 1 (NZ) if reverted on obstacle, 0 (Z) if clear.
;; Preserves: None.
;; ============================================================================
move_entity_safe_asm::
    push hl
    call move_entity_asm
    pop iy
    call check_obstacle_collision_asm
    or a
    ret z
    call revert_entity_pos_asm
    ld a , #1
    or a
ret

;; ============================================================================
;; revert_entity_pos_asm
;;   Restores a TEntity's (x, y) from (last_x, last_y).
;; Inputs: IY = TEntity ptr.
;; Outputs: None.
;; Preserves: BC, DE, HL, IX, IY (clobbers A).
;; ============================================================================
revert_entity_pos_asm::
    ld a , 2(iy)
    ld 0(iy) , a
    ld a , 5(iy)
    ld 3(iy) , a
ret
;; ============================================================================
;; int_to_string_asm
;;   Converts an unsigned 8-bit integer (0..99) to a 2-digit CharSet string
;;   in StringBuffer.
;; Inputs: HL = pointer to 8-bit integer.
;; Outputs: HL = pointer to StringBuffer.
;; Preserves: DE, IY (clobbers A, BC, HL, IX).
;; ============================================================================
first_number = #27

int_to_string_asm::
    ld a  , (hl)                    ;; A = unsigned 8-bit value
    ld b  , #first_number - 1       ;; B = tens tile index (pre-biased)
_its_div10:
    inc b
    sub #10
    jr nc , _its_div10
    add #10 + first_number          ;; A = ones tile index
    ld hl , #StringBuffer
    ld (hl) , b
    inc hl
    ld (hl) , a
    dec hl
ret
;; ============================================================================
;; clear_screen_asm
;;   Zeroes the entire 16 KiB Amstrad CPC VRAM (0xC000..0xFFFF) directly
;;   without invoking entity overlap scans or mutating dirty flags.
;; Inputs: None.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
clear_screen_asm::
    ld hl , #0xC000
    ld de , #0xC001
    ld bc , #0x3FFF
    ld (hl) , #0
    ldir
ret

;; ============================================================================
;; draw_merged_box_asm
;;   Fills a Mode 1 rectangle with fill_byte A only on black (ink 0) pixels,
;;   preserving non-black foreground/background pixels.
;; Inputs: DE = VRAM ptr, A = fill byte, C = width (bytes), B = height (lines).
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
draw_merged_box_asm::
    ex de , hl              ;; HL = screen ptr
    ld e  , a               ;; E = fill_byte (preserved by init_mask_lut_asm)
    ld a  , (mask_lut_ready)
    or a
    call z , init_mask_lut_asm
    ld d  , #MODE1_MASK_LUT_HI
    ld a  , c
    dec a
    jr z  , _dmb_w1
    dec a
    jr z  , _dmb_w2
    ld a  , e
    ld (_dmb_fill) , a      ;; save fill_byte for generic loop
_dmb_row_loop:
    push bc                 ;; Save B = height, C = width
    push hl                 ;; Save start-of-row video ptr
    ld b  , c               ;; B = width counter
    ld a  , (_dmb_fill)
    ld c  , a               ;; C = fill_byte
_dmb_col_loop:
    ld e  , (hl)            ;; E = screen byte S
    ld a  , (de)            ;; A = ~mask(S) from 0x9700 LUT
    and c                   ;; A = (~mask) & fill_byte
    or e                    ;; A = S | ((~mask) & fill_byte)
    ld (hl) , a
    inc hl
    djnz _dmb_col_loop
    pop hl                  ;; Restore start-of-row video ptr
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dmb_next_row
    ld de , #0xC050
    add hl , de
    ld d  , #MODE1_MASK_LUT_HI
_dmb_next_row:
    pop bc                  ;; Restore B = remaining height, C = width
    djnz _dmb_row_loop
ret

_dmb_w1:
    ld c  , e               ;; C = fill_byte
_dmb_w1_loop:
    ld e  , (hl)            ;; E = screen byte S
    ld a  , (de)            ;; A = ~mask(S) from 0x9700 LUT
    and c                   ;; A = (~mask) & fill_byte
    or e                    ;; A = S | ((~mask) & fill_byte)
    ld (hl) , a
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dmb_w1_next
    ld de , #0xC050
    add hl , de
    ld d  , #MODE1_MASK_LUT_HI
_dmb_w1_next:
    djnz _dmb_w1_loop
ret

_dmb_w2:
    ld c  , e               ;; C = fill_byte
_dmb_w2_loop:
    ld e  , (hl)            ;; Byte 0: E = screen byte S0
    ld a  , (de)            ;; A = ~mask(S0) from 0x9700 LUT
    and c
    or e
    ld (hl) , a
    inc hl                  ;; Safe across 256-byte VRAM page boundaries
    ld e  , (hl)            ;; Byte 1: E = screen byte S1
    ld a  , (de)            ;; A = ~mask(S1) from 0x9700 LUT
    and c
    or e
    ld (hl) , a
    dec hl                  ;; Restore start-of-row video ptr
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dmb_w2_next
    ld de , #0xC050
    add hl , de
    ld d  , #MODE1_MASK_LUT_HI
_dmb_w2_next:
    djnz _dmb_w2_loop
ret

;; ============================================================================
;; init_mask_lut_asm
;;   Populates the 256-byte Mode-1 transparent-black mask LUT at 0x9700..0x97FF
;;   and the 200-entry VRAM row address LUT at 0x9800/0x9900, then sets
;;   mask_lut_ready = 1.
;; Inputs: None.
;; Outputs: None.
;; Preserves: AF, BC, DE, HL, IX, IY.
;; ============================================================================
init_mask_lut_asm::
    push af
    push bc
    push de
    push hl
    ld hl , #0x9700
_iml_loop:
    ld a  , l
    ld c  , a
    rrca
    rrca
    rrca
    rrca
    or c
    cpl
    ld (hl) , a
    inc l
    jr nz , _iml_loop
    ;; Build 200-entry High-RAM VRAM row LUT at 0x9800..0x98C7 (lo) & 0x9900..0x99C7 (hi)
    ;; Direct CPC Mode-1 address stepping (~4,500T vs ~56,000T via cpct_getScreenPtr_asm)
    ld hl , #0xC000
    ld de , #VRAM_ROW_LO_HI * 256
    ld c  , #200
_ivl_loop:
    ld a  , l
    ld (de) , a
    inc d
    ld a  , h
    ld (de) , a
    dec d
    inc e
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ivl_next
    push de
    ld de , #0xC050
    add hl , de
    pop de
_ivl_next:
    dec c
    jr nz , _ivl_loop
    ld a  , #1
    ld (mask_lut_ready) , a
    pop hl
    pop de
    pop bc
    pop af
ret

;; ============================================================================
;; fast_get_screen_ptr_asm
;;   Computes the Mode 1 VRAM address for (C=X, B=Y) using the high-RAM row LUT
;;   when ready, falling back to cpct_getScreenPtr_asm otherwise.
;; Inputs: B = Y (0..199), C = X (0..79).
;; Outputs: HL = VRAM pointer.
;; Preserves: DE, IX, IY (clobbers A, HL).
;; ============================================================================
fast_get_screen_ptr_asm::
    ld a  , (mask_lut_ready)
    or a
    jr z  , _fgsp_fallback
    ld h  , #VRAM_ROW_LO_HI
    ld l  , b
    ld a  , (hl)
    inc h
    ld h  , (hl)
    add c
    ld l  , a
    ret nc
    inc h
ret
_fgsp_fallback:
    ld de , #0xC000
    jp cpct_getScreenPtr_asm

;; ============================================================================
;; draw_sprite_masked_at_asm
;;   Blits a Mode 1 sprite with transparent ink-0 pixels using the 0x9700 mask
;;   LUT, dispatching to specialized loops for width 2/3/4/6/12, width%4==0, or generic.
;; Inputs: C = X (bytes), B = Y (lines), E = width (bytes), D = height (lines),
;;         HL = sprite ptr.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
draw_sprite_masked_at_asm::
    ld a  , (mask_lut_ready)
    or a
    call z , init_mask_lut_asm
    push de
    push hl
    call fast_get_screen_ptr_asm
    pop de
    pop bc
    ld a  , c
    cp #4
    jr z  , _dsm_row_exact4
    cp #6
    jp z  , _dsm_row_exact6
    cp #3
    jp z  , _dsm_row_exact3
    cp #2
    jp z  , _dsm_row_exact2
    cp #12
    jp z  , _dsm_row_exact12
    and #3
    jp nz , _dsm_row_generic
    jp _dsm_row_4
_dsm_row_exact4:
    push ix
    ld__ixl_b
    ld b  , #MODE1_MASK_LUT_HI
_dsme4_loop:
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme4_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme4_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme4_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme4_1:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme4_2
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme4_2:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme4_3
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme4_3:
    dec__ixl
    jr z  , _dsme4_done
    dec hl
    dec hl
    dec hl
    ld a  , h
    add #0x08
    ld h  , a
    jp nc , _dsme4_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jp _dsme4_loop
_dsme4_done:
    pop ix
    ret

_dsm_row_exact6:
    push ix
    ld__ixl_b
    ld b  , #MODE1_MASK_LUT_HI
_dsme6_loop:
    push hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme6_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme6_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme6_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme6_1:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme6_2
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme6_2:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme6_3
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme6_3:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme6_4
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme6_4:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme6_5
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme6_5:
    pop hl
    dec__ixl
    jr z  , _dsme6_done
    ld a  , h
    add #0x08
    ld h  , a
    jp nc , _dsme6_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jp _dsme6_loop
_dsme6_done:
    pop ix
    ret

_dsm_row_exact3:
    push ix
    ld__ixl_b
    ld b  , #MODE1_MASK_LUT_HI
_dsme3_loop:
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme3_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme3_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme3_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme3_1:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme3_2
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme3_2:
    dec__ixl
    jr z  , _dsme2_done
    dec hl
    dec hl
    ld a  , h
    add #0x08
    ld h  , a
    jp nc , _dsme3_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jp _dsme3_loop

_dsm_row_exact2:
    push ix
    ld__ixl_b
    ld b  , #MODE1_MASK_LUT_HI
_dsme2_loop:
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme2_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme2_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme2_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme2_1:
    dec__ixl
    jr z  , _dsme2_done
    dec hl
    ld a  , h
    add #0x08
    ld h  , a
    jp nc , _dsme2_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jp _dsme2_loop
_dsme2_done:
    pop ix
    ret

_dsm_row_exact12:
    push ix
    ld__ixl_b
    ld b  , #MODE1_MASK_LUT_HI
_dsme12_loop:
    push hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_1:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_2
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_2:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_3
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_3:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_4
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_4:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_5
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_5:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_6
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_6:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_7
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_7:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_8
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_8:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_9
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_9:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_10
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_10:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme12_11
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme12_11:
    pop hl
    dec__ixl
    jr z  , _dsme12_done
    ld a  , h
    add #0x08
    ld h  , a
    jp nc , _dsme12_loop
    push de
    ld de , #0xC050
    add hl , de
    pop de
    jp _dsme12_loop
_dsme12_done:
    pop ix
    ret

_dsm_row_4:
    push bc
    push hl
    ld a  , c
    rrca
    rrca
    ld b  , #MODE1_MASK_LUT_HI
_dsm4_grp:
    push af
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_1:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_2
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_2:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_3
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_3:
    inc hl
    pop af
    dec a
    jr nz , _dsm4_grp
    pop hl
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsm4_next
    push de
    ld de , #0xC050
    add hl , de
    pop de
_dsm4_next:
    pop bc
    djnz _dsm_row_4
ret

_dsm_row_generic:
    push bc
    push hl
    ld a  , c
    ld b  , #MODE1_MASK_LUT_HI
_dsmg_col:
    push af
    ld a  , (de)
    inc de
    or a
    jr z  , _dsmg_skip
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsmg_skip:
    inc hl
    pop af
    dec a
    jr nz , _dsmg_col
    pop hl
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsmg_next
    push de
    ld de , #0xC050
    add hl , de
    pop de
_dsmg_next:
    pop bc
    djnz _dsm_row_generic
ret

;; ============================================================================
;; zx7b_decrunch_preserve_asm
;;   Shared cold-path tail helper for lazy ZX7B sprite pack decompression.
;;   Caller must have pushed AF, HL, DE (top-to-bottom: DE, HL, AF, ret_addr),
;;   loaded HL = compressed source end ptr and DE = High-RAM dest end addr,
;;   and tail-jumped here with `jp zx7b_decrunch_preserve_asm`.
;; Inputs: HL = ZX7B source end ptr, DE = destination end addr,
;;         stack = [DE, HL, AF, ret_addr].
;; Outputs: Decompresses pack to High-RAM and returns directly to caller.
;; Preserves: AF, BC, DE, HL, IX, IY.
;; ============================================================================
zx7b_decrunch_preserve_asm::
    push bc
    push ix
    push iy
    call cpct_zx7b_decrunch_s_asm
    pop iy
    pop ix
    pop bc
    pop de
    pop hl
    pop af
ret
