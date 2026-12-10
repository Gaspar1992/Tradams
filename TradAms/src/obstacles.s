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

MAX_ROOM_OBSTACLES = 4
room_obstacles_count:: .db #0
room_obstacles:: .ds 24

SAFE_OBSTACLE_SLOTS:
	.db 18 , 58
	.db 58 , 58
	.db 18 , 138
	.db 58 , 138
	.db 22 , 98
	.db 54 , 98
	.db 38 , 64
	.db 38 , 132

PAT_CORNERS:  .db 4 , 0 , 1 , 2 , 3
PAT_SIDES:    .db 2 , 4 , 5
PAT_DIAG_A:   .db 2 , 0 , 3
PAT_VERTICAL: .db 2 , 6 , 7
PAT_DIAG_B:   .db 2 , 1 , 2
OBSTACLE_PATTERNS:
	.dw PAT_CORNERS , PAT_SIDES , PAT_DIAG_A , PAT_VERTICAL , PAT_DIAG_B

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
;; Input: A = slot index (0..7), IY = destination TEntity in room_obstacles
add_obstacle_slot:
	and #7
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
	ld hl , #room_obstacles_count
	ld (hl) , #0
	ld hl , #actual_room
	inc hl
	inc hl
	ld a  , (hl)
	cp #CONNECTOR_ROOM
	jr z , _obs_room_allowed
	cp #SURVIVE_ROOM
	jr z , _obs_room_allowed
	cp #BOSSES_ROOM
	ret nz
_obs_room_allowed:
	ld hl , #actual_room
	ld a  , (hl)
	ld hl , #actual_level
	add (hl)
	and #7
	or a
	ret z
	cp #6
	jr nc , _obs_random_mix
	dec a
	add a
	ld hl , #OBSTACLE_PATTERNS
	call simple_loop_inc_hl
	ld e , (hl)
	inc hl
	ld d , (hl)
	ex de , hl
	ld b  , (hl)
	inc hl
	ld de , #room_obstacles_count
	ld a  , b
	ld (de) , a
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
ret

_obs_random_mix:
	ld hl , #actual_room
	ld a  , (hl)
	ld hl , #actual_level
	add (hl)
	ld c  , a
	ld b  , #3
	ld de , #room_obstacles_count
	ld a  , b
	ld (de) , a
	ld iy , #room_obstacles
_obs_rand_loop:
	push bc
	ld a  , c
	add b
	add b
	add b
	call add_obstacle_slot
	ld de , #6
	add iy , de
	pop bc
	djnz _obs_rand_loop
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

