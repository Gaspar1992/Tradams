.area _DATA

.globl all_defined_enemies
.globl get_enemy_position
.globl get_enemy_skills
.globl get_indexed_ptr_asm
.globl clean_last_position_entity
.globl player_position
.globl enemy_hit_flash
.globl enemy_dirty_mask
.globl dirty_groups
.globl frame_redraw_dirty
.globl ENEMY_BIT_MASKS
.globl rebuild_active_enemies_asm
.globl SNAKE_SPRITE_HEAD
.globl SNAKE_SPRITE_BODY
.globl SNAKE_SPRITE_TAIL

;;===============================================================================
;; SNAKE BOSS (Head = type 5, Body/Tail = type 6)
;; Head is permanently immune; player must destroy segments from tail inward.
;;===============================================================================
SNAKE_INIT_SEGMENTS = #5
SNAKE_TRAIL_LEN     = #32
SNAKE_TRAIL_STEP    = #3

SNAKE_X_MIN = #6
SNAKE_X_MAX = #66
SNAKE_Y_MIN = #44
SNAKE_Y_MAX = #160

SNAKE_DIR_DOWN  = #0
SNAKE_DIR_UP    = #1
SNAKE_DIR_RIGHT = #2
SNAKE_DIR_LEFT  = #3

snake_tail_slot::  .db #SNAKE_INIT_SEGMENTS
snake_dir::        .db #SNAKE_DIR_RIGHT
snake_turn_timer:: .db #14
snake_trail_head:: .db #16
snake_trail_x::    .ds 32
snake_trail_y::    .ds 32

.area _CODE

;;===============================================================================
;; SNAKE_RESET_ASM
;;===============================================================================
snake_reset_asm::
	ld a  , #SNAKE_INIT_SEGMENTS
	ld (snake_tail_slot) , a
	ld a  , #SNAKE_DIR_RIGHT
	ld (snake_dir) , a
	ld a  , #14
	ld (snake_turn_timer) , a
	ld a  , #16
	ld (snake_trail_head) , a

	;; Seed trail indices 0..15 along Y=92, X=6..36 (step +2)
	ld hl , #snake_trail_x
	ld de , #snake_trail_y
	ld b  , #16
	ld a  , #6
_sr_seed_loop:
	ld (hl) , a
	inc hl
	ex de , hl
	ld (hl) , #92
	inc hl
	ex de , hl
	add #2
	djnz _sr_seed_loop
ret

;;===============================================================================
;; SNAKE_HEAD_STATE_MACHINE
;; Moves Head (slot 0), records trail, and drags active body slots 1..tail_slot.
;;===============================================================================
snake_head_state_machine::
	ld c  , #0
	call get_enemy_position
	push hl
	pop iy                          ;; IY = head position

	ld a  , (snake_turn_timer)
	or a
	jr z  , _shs_choose_dir
	dec a
	ld (snake_turn_timer) , a
	jr nz , _shs_move
_shs_choose_dir:
	call _snake_pick_direction
_shs_move:
	ld d  , #0                      ;; D = 1 if clamped at wall
	ld a  , (snake_dir)
	cp #SNAKE_DIR_UP
	jr z  , _shs_up
	cp #SNAKE_DIR_RIGHT
	jr z  , _shs_right
	cp #SNAKE_DIR_LEFT
	jr z  , _shs_left
_shs_down:
	ld a  , 3(iy)
	add #4
	cp #SNAKE_Y_MAX + 1
	jr c  , _shs_set_y
	ld a  , #SNAKE_Y_MAX
	ld d  , #1
	jr _shs_set_y
_shs_up:
	ld a  , 3(iy)
	sub #4
	cp #SNAKE_Y_MIN
	jr nc , _shs_set_y
	ld a  , #SNAKE_Y_MIN
	ld d  , #1
_shs_set_y:
	ld 3(iy) , a
	jr _shs_after_move
_shs_right:
	ld a  , 0(iy)
	add #2
	cp #SNAKE_X_MAX + 1
	jr c  , _shs_set_x
	ld a  , #SNAKE_X_MAX
	ld d  , #1
	jr _shs_set_x
_shs_left:
	ld a  , 0(iy)
	sub #2
	cp #SNAKE_X_MIN
	jr nc , _shs_set_x
	ld a  , #SNAKE_X_MIN
	ld d  , #1
_shs_set_x:
	ld 0(iy) , a
_shs_after_move:
	ld a  , d
	or a
	jr z  , _shs_record_trail
	call _snake_pick_direction
_shs_record_trail:
	ld a  , (snake_trail_head)
	ld e  , a
	ld d  , #0
	ld hl , #snake_trail_x
	add hl , de
	ld a  , 0(iy)
	ld (hl) , a
	ld hl , #snake_trail_y
	add hl , de
	ld a  , 3(iy)
	ld (hl) , a
	ld a  , e
	inc a
	and #0x1F
	ld (snake_trail_head) , a

	;; Mark slot 0 dirty
	ld hl , #enemy_dirty_mask
	set 0 , (hl)
	ld hl , #dirty_groups
	set 2 , (hl)

	;; Update body segments 1..snake_tail_slot
	ld a  , (snake_tail_slot)
	or a
	ret z
	ld b  , a                       ;; B = remaining segments
	ld c  , #1                      ;; C = slot index (1..tail)
_shs_body_loop:
	push bc
	ld a  , c
	add a
	add c                           ;; A = k * 3
	ld e  , a
	ld a  , (snake_trail_head)
	dec a
	sub e
	and #0x1F
	ld e  , a
	ld d  , #0
	ld hl , #snake_trail_x
	add hl , de
	ld b  , (hl)                    ;; B = trail X
	ld hl , #snake_trail_y
	add hl , de
	ld d  , (hl)                    ;; D = trail Y
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , b
	ld 3(iy) , d
	;; Mark slot C dirty
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld hl , #enemy_dirty_mask
	or (hl)
	ld (hl) , a
	pop bc
	inc c
	djnz _shs_body_loop
ret

;; Picks a new direction toward player_position without 180-degree reversal.
;; Preserves IY (head position).
_snake_pick_direction:
	ld a  , (snake_tail_slot)
	add #8
	ld (snake_turn_timer) , a

	;; Compute preferred horizontal (C) and vertical (B) directions
	ld a  , (player_position)
	sub 0(iy)
	jr c  , _spd_go_left
	ld c  , #SNAKE_DIR_RIGHT
	jr _spd_chk_y
_spd_go_left:
	ld c  , #SNAKE_DIR_LEFT
	neg
_spd_chk_y:
	ld d  , a                       ;; D = |dx|
	ld a  , (player_position + 3)
	sub 3(iy)
	jr c  , _spd_go_up
	ld b  , #SNAKE_DIR_DOWN
	jr _spd_compare
_spd_go_up:
	ld b  , #SNAKE_DIR_UP
	neg
_spd_compare:
	;; Choose axis with larger delta, unless it is the exact opposite of snake_dir
	srl a                           ;; scale Y delta (1 byte ~ 1 px vs X 1 byte = 4 px)
	cp d
	jr c  , _spd_try_horiz
	ld a  , b
	call _is_opposite_dir
	jr nz , _spd_commit
	ld a  , c
	call _is_opposite_dir
	jr nz , _spd_commit
	jr _spd_fallback_perp
_spd_try_horiz:
	ld a  , c
	call _is_opposite_dir
	jr nz , _spd_commit
	ld a  , b
	call _is_opposite_dir
	jr nz , _spd_commit
_spd_fallback_perp:
	ld a  , (snake_dir)
	xor #2                          ;; switch horiz<->vert without reversing
	and #3
_spd_commit:
	ld (snake_dir) , a
ret

;; Input: A = candidate dir | Output: Z if opposite to snake_dir, NZ if allowed
_is_opposite_dir:
	ld hl , #snake_dir
	xor (hl)
	cp #1
ret

;;===============================================================================
;; SNAKE_BODY_STATE_MACHINE (driven by snake_head_state_machine)
;;===============================================================================
snake_body_state_machine::
ret

;;===============================================================================
;; SNAKE_DAMAGE_TAIL_ASM
;; Redirects any hit on a body segment to the farthest active tail segment.
;; Input: A = damage amount
;;===============================================================================
snake_damage_tail_asm::
	ld d  , a                       ;; D = damage
	ld a  , (snake_tail_slot)
	or a
	ret z
	ld c  , a                       ;; C = tail slot index
	push bc
	push de
	call get_enemy_skills
	push hl
	pop ix
	pop de
	ld a  , 2(ix)                   ;; A = tail life
	sub d
	jr c  , _sdt_killed
	jr z  , _sdt_killed
	ld 2(ix) , a
	pop bc
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld (hl) , #10
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld hl , #enemy_dirty_mask
	or (hl)
	ld (hl) , a
	ld hl , #dirty_groups
	set 2 , (hl)
ret

_sdt_killed:
	ld 2(ix) , #0
	pop bc                          ;; C = killed tail slot
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	ld (hl) , #0                    ;; deactivate tail slot
	call get_enemy_position
	call clean_last_position_entity
	ld a  , #1
	ld (frame_redraw_dirty) , a

	ld hl , #snake_tail_slot
	dec (hl)
	ld a  , (hl)
	or a
	jr z  , _sdt_kill_head

	;; Promote new farthest segment to SNAKE_SPRITE_TAIL
	ld c  , a
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	inc hl
	ld de , #SNAKE_SPRITE_TAIL
	ld (hl) , d
	inc hl
	ld (hl) , e
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld hl , #enemy_dirty_mask
	or (hl)
	ld (hl) , a
	ld hl , #dirty_groups
	set 2 , (hl)
	jp rebuild_active_enemies_asm

_sdt_kill_head:
	ld hl , #all_defined_enemies
	ld (hl) , #0
	ld c  , #0
	call get_enemy_skills
	inc hl
	inc hl
	ld (hl) , #0
	call get_enemy_position
	call clean_last_position_entity
	ld a  , #1
	ld (frame_redraw_dirty) , a
	jp rebuild_active_enemies_asm
