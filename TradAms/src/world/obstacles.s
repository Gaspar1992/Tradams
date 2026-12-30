;; ============================================================================
;; obstacles.s - Tactical Room Obstacles & Door-Safe Layout System
;;
;; Responsibilities:
;;   - Manages up to MAX_ROOM_OBSTACLES (8) solid/hazard obstacles per room.
;;   - Each obstacle entry occupies 6 bytes in room_obstacles (48 bytes total).
;;   - Selects from 16 deterministic 10-byte tactical templates
;;     (TACTICAL_ROOM_TEMPLATES) scaled by level/room type, mapping slot indices
;;     into 24 pre-validated SAFE_OBSTACLE_SLOTS.
;;
;; Safety & Gameplay Invariants:
;;   - All 24 SAFE_OBSTACLE_SLOTS keep clear margins around N/S/E/W doors and
;;     default player/enemy spawn zones so rooms never soft-lock movement.
;;   - Templates 0..15 form distinct restrictive arenas (corridors, pillars,
;;     chokepoints, crosses, and spike/block combinations).
;;   - check_obstacle_collision_asm provides AABB collision queries shared by
;;     player movement, projectiles, and enemy AI (e.g. Mole obstacle avoidance).
;; ============================================================================

.area _DATA

.include "src/world/room_constants.inc"

MAX_ROOM_OBSTACLES = 8

.globl actual_room
.globl actual_level
.globl simple_loop_inc_hl
.globl clean_last_position_entity
.globl draw_sprite_at_asm
.globl clean_last_position_vram_only_asm
.globl mark_overlap_dirty_entity_asm
.globl frame_redraw_dirty
.globl blast_fx_x
.globl blast_fx_y
.globl extract_entity_last_aabb_asm

room_obstacles_count:: .db #0
room_obstacles:: .ds 48
obstacle_dirty_mask::   .db #0
active_room_tier::      .db #0
active_room_enemy_cap:: .db #0
_obs_y1:      .db #0
_obs_y2:      .db #0
_obs_cur_idx: .db #0
_obs_bit_lut:
	.db #0x01, #0x02, #0x04, #0x08, #0x10, #0x20, #0x40, #0x80
_don_union_rect: .ds 6

SAFE_OBSTACLE_SLOTS:
	.db 18 , 58
	.db 58 , 58
	.db 18 , 138
	.db 58 , 138
	.db 22 , 98
	.db 54 , 98
	.db 38 , 64
	.db 38 , 132
	.db 28 , 72
	.db 48 , 72
	.db 28 , 124
	.db 48 , 124
	.db 28 , 88
	.db 48 , 88
	.db 28 , 108
	.db 48 , 108
	.db 34 , 64
	.db 42 , 64
	.db 34 , 132
	.db 42 , 132
	.db 22 , 82
	.db 54 , 82
	.db 22 , 114
	.db 54 , 114

;; 20 precalculated tactical room templates x 10 bytes (5 tiers x 4 templates):
;; [obs_count, s0, s1, s2, s3, s4, s5, s6, s7, enemy_cap]
TACTICAL_ROOM_TEMPLATES::
	;; Tier 0 (levels 1-2): 3-4 obstacles, 2 enemies
	.db 4 , 4 , 20 , 5 , 21 , 0 , 0 , 0 , 0 , 2
	.db 4 , 16 , 17 , 18 , 19 , 0 , 0 , 0 , 0 , 2
	.db 3 , 16 , 6 , 17 , 0 , 0 , 0 , 0 , 0 , 2
	.db 4 , 8 , 12 , 11 , 15 , 0 , 0 , 0 , 0 , 2
	;; Tier 1 (levels 3-4): 5-6 obstacles, 3 enemies
	.db 5 , 16 , 6 , 17 , 2 , 3 , 0 , 0 , 0 , 3
	.db 6 , 8 , 12 , 10 , 9 , 13 , 11 , 0 , 0 , 3
	.db 6 , 16 , 6 , 17 , 18 , 7 , 19 , 0 , 0 , 3
	.db 5 , 20 , 4 , 22 , 9 , 13 , 0 , 0 , 0 , 3
	;; Tier 2 (levels 5-8): 6-8 obstacles, 3 enemies
	.db 6 , 20 , 4 , 22 , 21 , 5 , 23 , 0 , 0 , 3
	.db 8 , 8 , 12 , 14 , 10 , 9 , 13 , 15 , 11 , 3
	.db 8 , 16 , 6 , 17 , 18 , 7 , 19 , 4 , 5 , 3
	.db 7 , 16 , 6 , 17 , 12 , 14 , 18 , 7 , 0 , 3
	;; Tier 3 (levels 9-12): 7-8 obstacles, 4 enemies
	.db 8 , 16 , 6 , 17 , 9 , 13 , 15 , 2 , 18 , 4
	.db 8 , 20 , 4 , 22 , 18 , 7 , 19 , 1 , 9 , 4
	.db 8 , 20 , 4 , 22 , 21 , 5 , 23 , 6 , 7 , 4
	.db 7 , 16 , 6 , 17 , 20 , 22 , 21 , 23 , 0 , 4
	;; Tier 4 (levels 13-16): 8 obstacles, 4 enemies
	.db 8 , 0 , 1 , 2 , 3 , 12 , 14 , 13 , 15 , 4
	.db 8 , 16 , 6 , 17 , 8 , 12 , 15 , 11 , 7 , 4
	.db 8 , 20 , 4 , 22 , 9 , 13 , 15 , 11 , 6 , 4
	.db 8 , 18 , 7 , 19 , 8 , 12 , 14 , 10 , 1 , 4

Tradams_Obstacle_Tile:
	.db #0xFF, #0xFF, #0xFF, #0xFF
	.db #0xFF, #0xFF, #0xFF, #0xFF
	.db #0xFF, #0x00, #0x00, #0xFC
	.db #0xF0, #0x0F, #0x0F, #0xF0
	.db #0xF0, #0xF6, #0x6F, #0xF0
	.db #0xF0, #0xFF, #0xFF, #0xF0
	.db #0xF0, #0xF9, #0x9F, #0xF0
	.db #0xF0, #0x0F, #0x0F, #0xF0
	.db #0xF0, #0x0F, #0x0F, #0xF0
	.db #0xF0, #0xF9, #0x9F, #0xF0
	.db #0xF0, #0xFF, #0xFF, #0xF0
	.db #0xF0, #0xF6, #0x6F, #0xF0
	.db #0xF0, #0x0F, #0x0F, #0xF0
	.db #0xF0, #0x00, #0x00, #0xF0
	.db #0xF0, #0xF0, #0xF0, #0xF0
	.db #0xF0, #0xF0, #0xF0, #0xF0

;; 16x16 RAM/IC Microchip obstacle (metallic pins, dark-blue silicon, accent LED)
Tradams_Obstacle_Chip:
	.db #0x00, #0xF6, #0x9F, #0x00
	.db #0x88, #0xFF, #0xFF, #0x11
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x88, #0xF0, #0xF0, #0x11
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x88, #0xF3, #0xCF, #0x11
	.db #0x00, #0xF3, #0xCF, #0x00
	.db #0x88, #0xF0, #0xF0, #0x11
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x88, #0xF0, #0xF0, #0x11
	.db #0x00, #0xF8, #0x1F, #0x00
	.db #0x88, #0xF0, #0xF0, #0x11
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x88, #0xFF, #0xFF, #0x11
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x00, #0xF0, #0xF0, #0x00


.area _CODE

;;===============================================================================
;; ROOM OBSTACLES (PATTERNS + DETERMINISTIC SAFE MIX)
;;===============================================================================
;; Input: A = slot index (0..23), IY = destination TEntity in room_obstacles
add_obstacle_slot:
_aos_mod:
	cp #24
	jr c , _aos_ok
	sub #24
	jr _aos_mod
_aos_ok:
	add a
	ld hl , #SAFE_OBSTACLE_SLOTS
	call simple_loop_inc_hl
	ld a  , (hl)
	ld 0(iy) , a
	ld 1(iy) , #4
	ld 2(iy) , a
	inc hl
	ld a  , (hl)
	ld 3(iy) , a
	ld 4(iy) , #16
	ld 5(iy) , a
ret

;;===============================================================================
;; SETUP_ROOM_OBSTACLES
;; Populates room_obstacles and active_room_enemy_cap for CONNECTOR_ROOM (1)
;; and SURVIVE_ROOM (4) rooms; clears count to 0 for all other room types.
;; Selects tier 0..3 from actual_level and template (0..15) deterministically
;; from (actual_room[0] + actual_level) & 3.
;;===============================================================================
setup_room_obstacles::
	xor a
	ld (room_obstacles_count) , a
	ld (active_room_enemy_cap) , a
	ld (obstacle_dirty_mask) , a
	ld hl , #actual_room
	inc hl
	inc hl
	ld a  , (hl)
	cp #CONNECTOR_ROOM
	jr z , _obs_room_allowed
	cp #SURVIVE_ROOM
	ret nz
_obs_room_allowed:
	ld a  , (actual_level)
	cp #3
	jr c  , _obs_t0
	cp #5
	jr c  , _obs_t1
	cp #9
	jr c  , _obs_t2
	cp #13
	jr c  , _obs_t3
	ld b  , #4
	jr _obs_tier_ok
_obs_t0:
	ld b  , #0
	jr _obs_tier_ok
_obs_t1:
	ld b  , #1
	jr _obs_tier_ok
_obs_t2:
	ld b  , #2
	jr _obs_tier_ok
_obs_t3:
	ld b  , #3
_obs_tier_ok:
	ld a  , b
	ld (active_room_tier) , a
	add a
	add a
	ld b  , a                       ;; B = tier * 4
	ld hl , #actual_room
	ld a  , (hl)
	ld hl , #actual_level
	add (hl)
	and #3
	or b                            ;; A = template_idx (0..15)
	add a                           ;; A = template_idx * 2
	ld b  , a
	add a                           ;; * 4
	add a                           ;; * 8
	add b                           ;; * 10
	ld hl , #TACTICAL_ROOM_TEMPLATES
	call simple_loop_inc_hl
	push hl                         ;; Save template base ptr
	ld b  , (hl)                    ;; B = obs_count
	inc hl
	ld a  , b
	ld (room_obstacles_count) , a
	or a
	jr z , _obs_cap_only
	ld iy , #room_obstacles
_obs_pat_loop:
	push bc
	push hl
	ld a , (hl)
	call add_obstacle_slot
	ld de , #6
	add iy , de
	pop hl
	inc hl
	pop bc
	djnz _obs_pat_loop
_obs_cap_only:
	pop hl
	ld de , #9
	add hl , de
	ld a  , (hl)
	ld (active_room_enemy_cap) , a
ret

;;===============================================================================
;; CLEAR_ROOM_OBSTACLES_ASM
;; Erases all active obstacles from VRAM via clean_last_position_entity and
;; resets room_obstacles_count to 0. Preserves BC, DE, HL, IX.
;;===============================================================================
clear_room_obstacles_asm::
	push bc
	push de
	push hl
	push ix
	xor a
	ld (obstacle_dirty_mask) , a
	ld hl , #room_obstacles_count
	ld a  , (hl)
	or a
	jr z , _done_clear_obs
	ld b  , a
	ld (hl) , #0
	ld hl , #room_obstacles
_loop_clear_obs:
	push bc
	push hl
	call clean_last_position_entity
	pop hl
	ld de , #6
	add hl , de
	pop bc
	djnz _loop_clear_obs
_done_clear_obs:
	pop ix
	pop hl
	pop de
	pop bc
ret

;;===============================================================================
;; _DRAW_ONE_OBSTACLE_IX (internal helper)
;; Draws the 4x16 obstacle at IX via draw_sprite_at_asm, preserving the exact
;; Tradams_Obstacle_Tile / Tradams_Obstacle_Chip selection by bit 1 of IXL.
;; Input: IX = obstacle TEntity pointer | Preserves: IX, IY
;;===============================================================================
_draw_one_obstacle_ix:
	ld c  , 0(ix)
	ld b  , 3(ix)
	push ix
	pop hl
	bit 1 , l
	ld hl , #Tradams_Obstacle_Tile
	jr z  , _doix_spr
	ld hl , #Tradams_Obstacle_Chip
_doix_spr:
	ld de , #0x1004                 ;; D = 16 (height), E = 4 (width)
	jp draw_sprite_at_asm

;;===============================================================================
;; DRAW_ROOM_OBSTACLES_ASM
;; Draws all active room_obstacles via draw_sprite_at_asm, alternating between
;; Tradams_Obstacle_Tile and Tradams_Obstacle_Chip by IXL bit 1, and clears
;; obstacle_dirty_mask. Preserves BC, DE, HL, IX, IY.
;;===============================================================================
draw_room_obstacles_asm::
	push bc
	push de
	push hl
	push ix
	push iy
	xor a
	ld (obstacle_dirty_mask) , a
	ld hl , #room_obstacles_count
	ld a  , (hl)
	or a
	jr z , _done_draw_obs
	ld b  , a
	ld ix , #room_obstacles
_loop_draw_obs:
	push bc
	call _draw_one_obstacle_ix
	ld de , #6
	add ix , de
	pop bc
	djnz _loop_draw_obs
_done_draw_obs:
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
ret

;;===============================================================================
;; DRAW_DIRTY_OBSTACLES_ASM
;; Returns immediately (28 T) if obstacle_dirty_mask == 0; otherwise clears the
;; mask and redraws only flagged active obstacles via draw_sprite_at_asm.
;; Preserves BC, DE, HL, IX, IY.
;;===============================================================================
draw_dirty_obstacles_asm::
	ld a  , (obstacle_dirty_mask)   ;; 13 T
	or a                            ;;  4 T
	ret z                           ;; 11 T (28 T total when clean)
	push bc
	push de
	push hl
	push ix
	push iy
	ld c  , a                       ;; C = dirty bitmask
	xor a
	ld (obstacle_dirty_mask) , a
	ld a  , (room_obstacles_count)
	or a
	jr z  , _ddo_done
	ld b  , a                       ;; B = active obstacle count
	ld ix , #room_obstacles
_ddo_loop:
	srl c                           ;; Bit 0 -> Carry
	jr nc , _ddo_next
	push bc
	call _draw_one_obstacle_ix
	pop bc
_ddo_next:
	ld a  , c
	or a
	jr z  , _ddo_done               ;; Early exit when no dirty bits left
	ld de , #6
	add ix , de
	djnz _ddo_loop
_ddo_done:
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
ret

;;===============================================================================
;; MARK_OBSTACLE_DIRTY_ASM
;; Sets the dirty bit in obstacle_dirty_mask for a 1-based obstacle index (1..8).
;; Input: A = 1-based obstacle index (1..8) | Preserves: BC, DE, HL, IX, IY
;;===============================================================================
mark_obstacle_dirty_asm::
	or a
	ret z
	cp #MAX_ROOM_OBSTACLES + 1
	ret nc
	push hl
	push de
	dec a
	ld hl , #_obs_bit_lut
	ld e  , a
	ld d  , #0
	add hl , de
	ld a  , (obstacle_dirty_mask)
	or (hl)
	ld (obstacle_dirty_mask) , a
	pop de
	pop hl
ret

;;===============================================================================
;; MARK_OBSTACLES_DIRTY_IF_OVERLAP_ASM
;; Sets bits in obstacle_dirty_mask for active obstacles whose AABB overlaps
;; a TEntity's (last_x, last_y, width, height) rectangle.
;; Input:  HL = TEntity ptr | Preserves: BC, DE, HL, IX, IY
;;===============================================================================
mark_obstacles_dirty_if_overlap_asm::
	ld a  , (room_obstacles_count)
	or a
	ret z
	push bc
	push de
	push hl
	push ix
	push iy
	ld c  , a                       ;; C = active obstacle count
	call extract_entity_last_aabb_asm
	ld a  , l
	ld (_obs_y1) , a
	ld a  , h
	ld (_obs_y2) , a
	ld b  , c                       ;; B = active obstacle count
	jr _mbd_scan

;;===============================================================================
;; MARK_OBSTACLES_IN_BLAST_DIRTY_ASM
;; Sets bits in obstacle_dirty_mask only for active obstacles whose AABB
;; overlaps the expiring blast octagon bounding box at (blast_fx_x, blast_fx_y).
;; Preserves: BC, DE, HL, IX, IY
;;===============================================================================
mark_obstacles_in_blast_dirty_asm::
	ld a  , (room_obstacles_count)
	or a
	ret z
	push bc
	push de
	push hl
	push ix
	push iy
	ld b  , a                       ;; B = active obstacle count
	;; Blast octagon X range: [max(0, bx - 9), min(255, bx + 11))
	ld a  , (blast_fx_x)
	sub #9
	jr nc , _mbd_x1_ok
	xor a
_mbd_x1_ok:
	ld d  , a                       ;; D = x1
	ld a  , (blast_fx_x)
	add #11
	jr nc , _mbd_x2_ok
	ld a  , #255
_mbd_x2_ok:
	ld e  , a                       ;; E = x2
	;; Blast octagon Y range: [max(0, by - 22), min(255, by + 30))
	ld a  , (blast_fx_y)
	sub #22
	jr nc , _mbd_y1_ok
	xor a
_mbd_y1_ok:
	ld (_obs_y1) , a
	ld a  , (blast_fx_y)
	add #30
	jr nc , _mbd_y2_ok
	ld a  , #255
_mbd_y2_ok:
	ld (_obs_y2) , a
_mbd_scan:
	ld c  , #0x01                   ;; C = slot bitmask
	ld hl , #room_obstacles
_mbd_loop:
	;; X overlap: ox < x2 && ox+ow > x1
	ld a  , (hl)
	cp e
	jr nc , _mbd_skip_0
	inc hl
	add (hl)
	cp d
	jr c  , _mbd_skip_1
	jr z  , _mbd_skip_1
	;; Y overlap: y2 > oy && oy+oh > y1
	inc hl
	inc hl
	ld a  , (_obs_y2)
	cp (hl)
	jr c  , _mbd_skip_3
	jr z  , _mbd_skip_3
	ld a  , (hl)
	inc hl
	add (hl)
	push hl
	ld hl , #_obs_y1
	cp (hl)
	pop hl
	jr c  , _mbd_skip_4
	jr z  , _mbd_skip_4
	;; Overlapping obstacle: mark dirty bit C
	ld a  , (obstacle_dirty_mask)
	or c
	ld (obstacle_dirty_mask) , a
	jr _mbd_skip_4
_mbd_skip_0:
	inc hl
_mbd_skip_1:
	inc hl
	inc hl
_mbd_skip_3:
	inc hl
_mbd_skip_4:
	inc hl
	inc hl
	sla c
	djnz _mbd_loop
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
ret

;; Input: IY = entity TEntity | Output: A = 1..8 (1-based colliding obstacle index) if collision, 0 otherwise (preserves BC, DE, HL, IX, IY)
check_obstacle_collision_asm::
	ld a  , (room_obstacles_count)
	or a
	ret z
	push bc
	push de
	push hl
	ld b  , a
	;; Precompute entity AABB: [D=x, E=x+w, _obs_y1=y, C=y+h]
	ld d  , 0(iy)
	ld a  , d
	add 1(iy)
	ld e  , a
	ld a  , 3(iy)
	ld (_obs_y1) , a
	add 4(iy)
	ld c  , a
	ld hl , #room_obstacles
_loop_chk_obs:
	;; X overlap: ox < x+w && ox+ow > x
	ld a  , (hl)
	cp e
	jr nc , _obs_skip_0
	inc hl
	add (hl)
	cp d
	jr c  , _obs_skip_1
	jr z  , _obs_skip_1
	;; Y overlap: C (y+h) > oy && oy+oh > _obs_y1
	inc hl
	inc hl
	ld a  , c
	cp (hl)
	jr c  , _obs_skip_3
	jr z  , _obs_skip_3
	ld a  , (_obs_y1)
	sub (hl)							;; Carry iff y1 < oy => oy + oh > y1
	inc hl								;; HL -> oh (+4), preserves Carry
	jr c  , _obs_collided
	cp (hl)								;; Carry iff (y1 - oy) < oh => oy + oh > y1
	jr nc , _obs_skip_4
	jr _obs_collided
_obs_skip_0:
	ld a  , l
	add #6
	ld l  , a
	jr nc , _obs_next
	inc h
_obs_next:
	djnz _loop_chk_obs
	jr _obs_no_collision
_obs_skip_1:
	inc hl
	inc hl
_obs_skip_3:
	inc hl
_obs_skip_4:
	inc hl
	inc hl
	djnz _loop_chk_obs
_obs_no_collision:
	xor a
	jr _obs_ret
_obs_collided:
	ld a  , (room_obstacles_count)
	sub b
	inc a
	or a
_obs_ret:
	pop hl
	pop de
	pop bc
ret

;;===============================================================================
;; DESTROY_OBSTACLES_NEAR_ASM
;; Input: IY = mine TEntity [0:X, 1:W, 2:LastX, 3:Y, 4:H, 5:LastY]
;; Output: A = destroyed count | Preserves: BC, DE, IX, IY
;;===============================================================================
destroy_obstacles_near_asm::
	push bc
	push de
	push hl
	push ix
	push iy
	ld c  , #0                      ;; C = destroyed count
	xor a
	ld (_obs_cur_idx) , a
	ld a  , (room_obstacles_count)
	or a
	jr z  , _don_done
	ld b  , a
	ld ix , #room_obstacles
_don_loop:
	;; Check |obs.X - mine.X| <= 10
	ld a  , 0(ix)
	sub 0(iy)
	jr nc , _don_dx_pos
	neg
_don_dx_pos:
	cp #11
	jr nc , _don_next
	;; Check |obs.Y - mine.Y| <= 28
	ld a  , 3(ix)
	sub 3(iy)
	jr nc , _don_dy_pos
	neg
_don_dy_pos:
	cp #29
	jr nc , _don_next
	;; Within blast radius: accumulate union rect, erase from VRAM & compact room_obstacles
	push bc
	call _don_accum_union
	push ix
	pop hl
	call clean_last_position_vram_only_asm
	ld hl , #room_obstacles_count
	dec (hl)
	ld a  , (hl)
	add a
	ld e  , a
	add a
	add e                           ;; A = new_count * 6 = offset of last slot
	ld e  , a
	ld d  , #0
	ld hl , #room_obstacles
	add hl , de                     ;; HL = last slot ptr
	push ix
	pop de                          ;; DE = current slot ptr
	ld a  , h
	cp d
	jr nz , _don_copy
	ld a  , l
	cp e
	jr z  , _don_compacted
_don_copy:
	ld bc , #6
	ldir
_don_compacted:
	call _don_remap_dirty_mask
	pop bc
	inc c
	ld a  , #1
	ld (frame_redraw_dirty) , a
	djnz _don_loop
	jr _don_done
_don_next:
	ld hl , #_obs_cur_idx
	inc (hl)
	ld de , #6
	add ix , de
	djnz _don_loop
_don_done:
	ld a  , c
	or a
	jr z  , _don_ret
	;; Convert [min_x, max_x, _, min_y, max_y, _] -> TEntity [x, w, lx, y, h, ly]
	ld hl , #_don_union_rect
	ld d  , (hl)                    ;; D = min_x
	inc hl
	ld a  , (hl)                    ;; A = max_x
	sub d                           ;; A = max_x - min_x = w
	ld (hl) , a                     ;; +1 = w
	inc hl
	ld (hl) , d                     ;; +2 = lx
	inc hl
	ld d  , (hl)                    ;; D = min_y
	inc hl
	ld a  , (hl)                    ;; A = max_y
	sub d                           ;; A = max_y - min_y = h
	ld (hl) , a                     ;; +4 = h
	inc hl
	ld (hl) , d                     ;; +5 = ly
	ld hl , #_don_union_rect
	call mark_overlap_dirty_entity_asm
	ld a  , c
_don_ret:
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
ret

;; Remap obstacle_dirty_mask after compacting slot (room_obstacles_count) into (_obs_cur_idx)
;; Clobbers: AF, BC, DE, HL | Preserves: IX, IY
_don_remap_dirty_mask:
	ld a  , (room_obstacles_count)  ;; A = last (0..7)
	ld b  , a                       ;; B = last
	ld hl , #_obs_bit_lut
	ld e  , a
	ld d  , #0
	add hl , de
	ld d  , (hl)                    ;; D = bitmask(last)
	ld a  , (obstacle_dirty_mask)
	ld e  , a                       ;; E = old mask
	and d
	ld c  , a                       ;; C = old_mask & bitmask(last)
	ld a  , d
	cpl
	and e
	ld e  , a                       ;; E = mask with bit[last] cleared
	ld a  , (_obs_cur_idx)
	cp b                            ;; cur_idx == last?
	jr z  , _don_mask_store
	ld b  , e                       ;; B = mask with bit[last] cleared
	ld hl , #_obs_bit_lut
	ld e  , a
	ld d  , #0
	add hl , de
	ld d  , (hl)                    ;; D = bitmask(cur_idx)
	ld a  , d
	cpl
	and b
	ld b  , a                       ;; B = mask with bit[cur_idx] cleared
	ld a  , c
	or a
	jr z  , _don_mask_from_b
	ld a  , b
	or d                            ;; Set bit[cur_idx] from old bit[last]
	jr _don_mask_save
_don_mask_from_b:
	ld a  , b
	jr _don_mask_save
_don_mask_store:
	ld a  , e
_don_mask_save:
	ld (obstacle_dirty_mask) , a
ret

;; Local helper: accumulate IX obstacle's (lx, w, ly, h) into _don_union_rect
;; Input: IX = obstacle TEntity, C = destroyed count so far (0 => initialize)
;; Clobbers: AF, HL | Preserves: BC, DE, IX, IY
_don_accum_union:
	ld a  , c
	or a
	jr nz , _don_union_expand
	;; First destroyed obstacle: initialize [min_x, max_x, _, min_y, max_y, _]
	ld a  , 2(ix)                   ;; lx
	ld (_don_union_rect + 0) , a    ;; min_x
	add 1(ix)                       ;; lx + w
	jr nc , _don_init_xmax
	ld a  , #0xFF
_don_init_xmax:
	ld (_don_union_rect + 1) , a    ;; max_x
	ld a  , 5(ix)                   ;; ly
	ld (_don_union_rect + 3) , a    ;; min_y
	add 4(ix)                       ;; ly + h
	jr nc , _don_init_ymax
	ld a  , #0xFF
_don_init_ymax:
	ld (_don_union_rect + 4) , a    ;; max_y
	ret
_don_union_expand:
	;; min_x = min(min_x, lx)
	ld hl , #_don_union_rect
	ld a  , 2(ix)                   ;; lx
	cp (hl)
	jr nc , _don_chk_xmax
	ld (hl) , a
_don_chk_xmax:
	;; max_x = max(max_x, lx + w)
	inc hl
	add 1(ix)
	jr nc , _don_cmp_xmax
	ld a  , #0xFF
_don_cmp_xmax:
	cp (hl)
	jr c  , _don_chk_ymin
	ld (hl) , a
_don_chk_ymin:
	;; min_y = min(min_y, ly)
	inc hl
	inc hl
	ld a  , 5(ix)                   ;; ly
	cp (hl)
	jr nc , _don_chk_ymax
	ld (hl) , a
_don_chk_ymax:
	;; max_y = max(max_y, ly + h)
	inc hl
	add 4(ix)
	jr nc , _don_cmp_ymax
	ld a  , #0xFF
_don_cmp_ymax:
	cp (hl)
	ret c
	ld (hl) , a
ret

