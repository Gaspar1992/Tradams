.area _DATA

CONNECTOR_ROOM = #1
SURVIVE_ROOM   = #4
BOSSES_ROOM    = #9

.globl actual_room
.globl actual_level
.globl simple_loop_inc_hl
.globl clean_last_position_entity
.globl collision_entities_asm
.globl draw_room_tile
.globl frame_redraw_dirty

MAX_ROOM_OBSTACLES = 4
room_obstacles_count:: .db #0
room_obstacles:: .ds 24
active_room_tier::      .db #0
active_room_template::  .db #0
active_room_enemy_cap:: .db #0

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

;; 16 precalculated tactical room templates x 6 bytes:
;; [obs_count, slot0, slot1, slot2, slot3, enemy_cap]
TACTICAL_ROOM_TEMPLATES::
	;; Tier 0 (levels 1-2): 2 obstacles, 2 enemies
	.db 2 , 4 , 5 , 0 , 0 , 2
	.db 2 , 6 , 7 , 0 , 0 , 2
	.db 2 , 0 , 3 , 0 , 0 , 2
	.db 2 , 1 , 2 , 0 , 0 , 2
	;; Tier 1 (levels 3-4): 3 obstacles, 3 enemies
	.db 3 , 0 , 1 , 7 , 0 , 3
	.db 3 , 2 , 3 , 6 , 0 , 3
	.db 3 , 4 , 6 , 11 , 0 , 3
	.db 3 , 5 , 7 , 8 , 0 , 3
	;; Tier 2 (levels 5-8): 4 obstacles, 3 enemies
	.db 4 , 0 , 1 , 2 , 3 , 3
	.db 4 , 4 , 5 , 6 , 7 , 3
	.db 4 , 8 , 9 , 10 , 11 , 3
	.db 4 , 0 , 3 , 9 , 10 , 3
	;; Tier 3 (levels 9-16): 4 obstacles, 4 enemies
	.db 4 , 0 , 1 , 10 , 11 , 4
	.db 4 , 2 , 3 , 8 , 9 , 4
	.db 4 , 4 , 5 , 8 , 11 , 4
	.db 4 , 4 , 5 , 9 , 10 , 4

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
;; Input: A = slot index (0..11), IY = destination TEntity in room_obstacles
add_obstacle_slot:
_aos_mod:
	cp #12
	jr c , _aos_ok
	sub #12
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

setup_room_obstacles::
	xor a
	ld (room_obstacles_count) , a
	ld (active_room_enemy_cap) , a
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
	ld b  , #3
	jr _obs_tier_ok
_obs_t0:
	ld b  , #0
	jr _obs_tier_ok
_obs_t1:
	ld b  , #1
	jr _obs_tier_ok
_obs_t2:
	ld b  , #2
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
	ld (active_room_template) , a
	ld b  , a
	add a
	add b
	add a                           ;; A = template_idx * 6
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
	ld de , #5
	add hl , de
	ld a  , (hl)
	ld (active_room_enemy_cap) , a
ret

clear_room_obstacles_asm::
	push bc
	push de
	push hl
	push ix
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

draw_room_obstacles_asm::
	push bc
	push de
	push hl
	push ix
	push iy
	ld hl , #room_obstacles_count
	ld a  , (hl)
	or a
	jr z , _done_draw_obs
	ld b  , a
	ld ix , #room_obstacles
_loop_draw_obs:
	push bc
	push ix
	ld c  , 0(ix)
	ld b  , 3(ix)
	pop af
	push af
	bit 0 , a
	ld hl , #Tradams_Obstacle_Tile
	jr z  , _draw_obs_spr
	ld hl , #Tradams_Obstacle_Chip
_draw_obs_spr:
	call draw_room_tile
	pop ix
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

;; Input: IY = entity TEntity | Output: A = 1 if collision, 0 otherwise (preserves BC, DE, HL, IX, IY)
check_obstacle_collision_asm::
	push bc
	push de
	push hl
	push ix
	push iy
	ld hl , #room_obstacles_count
	ld a  , (hl)
	or a
	jr z , _obs_no_collision
	ld b  , a
	ld ix , #room_obstacles
_loop_chk_obs:
	push bc
	push ix
	push iy
	call collision_entities_asm
	pop iy
	pop ix
	pop bc
	or a
	jr nz , _obs_collided
	ld de , #6
	add ix , de
	djnz _loop_chk_obs
_obs_no_collision:
	xor a
	jr _obs_ret
_obs_collided:
	ld a , #1
	or a
_obs_ret:
	pop iy
	pop ix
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
	;; Within blast radius: erase from VRAM & compact room_obstacles
	push bc
	push ix
	pop hl
	call clean_last_position_entity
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
	pop bc
	inc c
	ld a  , #1
	ld (frame_redraw_dirty) , a
	djnz _don_loop
	jr _don_done
_don_next:
	ld de , #6
	add ix , de
	djnz _don_loop
_don_done:
	ld a  , c
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
ret

