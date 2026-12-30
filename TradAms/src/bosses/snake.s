;; ============================================================================
;; Module: bosses/snake.s
;; Description:
;;   AI state machine, trail ring-buffer, self-eat easter egg, and tail-inward
;;   damage routing for the Snake boss (Head = type 5 in slot 0, Body/Tail =
;;   type 6 in slots 1..5).
;;
;; Data Layouts:
;;   - snake_trail_x / snake_trail_y: 32-entry circular position ring buffer
;;     indexed by snake_trail_head (masked with 0x1F); body segment k samples
;;     head - 1 - k * 3.
;;   - snake_tail_slot: active farthest segment index (5 down to 0).
;;
;; Engine Integration:
;;   - Head moves on dynamic cooldown (faster as segments are destroyed).
;;   - snake_damage_tail_asm redirects body hits to snake_tail_slot and
;;     promotes the next segment to SNAKE_SPRITE_TAIL when one is destroyed.
;; ============================================================================
.area _DATA

.globl all_defined_enemies
.globl all_enemy_position
.globl get_enemy_position
.globl get_enemy_def_ptr_asm
.globl get_enemy_skills
.globl get_indexed_ptr_asm
.globl mark_enemy_c_dirty_asm
.globl clean_last_position_entity
.globl player_position
.globl enemy_hit_flash
.globl mark_enemy_c_timers_asm
.globl frame_redraw_dirty
.globl active_enemies_dirty
.globl sfx_play_id_asm
.globl SNAKE_SPRITE_TAIL
.globl hud_show_msg_asm
.globl actual_level

;;===============================================================================
;; SNAKE BOSS (Head = type 5, Body/Tail = type 6)
;; Head is permanently immune; player must destroy segments from tail inward.
;;===============================================================================
SNAKE_INIT_SEGMENTS = #5

SNAKE_X_MIN = #6
SNAKE_X_MAX = #66
SNAKE_Y_MIN = #44
SNAKE_Y_MAX = #160

SNAKE_DIR_DOWN  = #0
SNAKE_DIR_UP    = #1
SNAKE_DIR_RIGHT = #2
SNAKE_DIR_LEFT  = #3

snake_tail_slot::         .db #SNAKE_INIT_SEGMENTS
snake_total_hp::          .db #0
snake_dir::               .db #SNAKE_DIR_RIGHT
snake_turn_timer::        .db #14
snake_turn_base::         .db #12
snake_move_cd::           .db #1
snake_self_eat_triggered:: .db #0
snake_prev_x:             .db #0
snake_prev_y:             .db #0
snake_cand_p1:            .db #0
snake_cand_p2:            .db #0
snake_trail_head::        .db #16
snake_trail_x::           .ds 32
snake_trail_y::           .ds 32

MSG_SNAKE_SELF_EAT:: .db #19, #14, #1, #11, #5, #0, #19, #5, #12, #6, #0, #5, #1, #20, #99 ;; "SNAKE SELF EAT"

.area _CODE

;; ============================================================================
;; snake_reset_asm
;;   Resets Snake segment count, direction, timers, and seeds indices 0..15
;;   of the 32-entry position trail buffer along Y=92, X=6..36.
;; Inputs: None (reads snake_turn_base).
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, B, DE, HL).
;; ============================================================================
snake_reset_asm::
	ld a  , #SNAKE_INIT_SEGMENTS
	ld (snake_tail_slot) , a
	ld a  , #SNAKE_DIR_RIGHT
	ld (snake_dir) , a
	ld a  , (snake_turn_base)
	add #2
	ld (snake_turn_timer) , a
	ld a  , #1
	ld (snake_move_cd) , a
	xor a
	ld (snake_self_eat_triggered) , a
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

;; ============================================================================
;; snake_head_state_machine
;;   Advances the Snake head (slot 0) using segment-count dynamic cooldown,
;;   steers toward the player while avoiding walls and body segments, appends
;;   unique positions to the trail ring buffer, drags slots 1..snake_tail_slot,
;;   and checks for self-collision instant kill.
;; Inputs: None (reads slot 0 position and player_position).
;; Outputs: Updates head and body segment coordinates.
;; Preserves: None (clobbers A, BC, DE, HL, IY).
;; ============================================================================
snake_head_state_machine::
	;; Space-Invaders dynamic speed-up: fewer segments -> faster ticks
	ld hl , #snake_move_cd
	dec (hl)
	ret nz
	ld a  , (snake_tail_slot)
	or a
	jr nz , _shs_cd_nz
	ld a  , #1
_shs_cd_nz:
	ld b  , a
	ld a  , (actual_level)
	cp #9
	ld a  , b
	jr c  , _shs_cd_store
	cp #2
	jr c  , _shs_cd_store
	dec a
_shs_cd_store:
	ld (hl) , a

	ld iy , #all_enemy_position     ;; IY = head position (slot 0)

	ld a  , (snake_turn_timer)
	or a
	jr z  , _shs_choose_dir
	dec a
	ld (snake_turn_timer) , a
	jr nz , _shs_chk_wall_pre
_shs_choose_dir:
	call _snake_pick_direction
	jr _shs_move
_shs_chk_wall_pre:
	ld a  , (snake_dir)
	call _is_dir_wall_blocked
	call z , _snake_pick_direction
_shs_move:
	ld a  , 0(iy)
	ld (snake_prev_x) , a
	ld a  , 3(iy)
	ld (snake_prev_y) , a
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
	jr z  , _shs_chk_moved
	call _snake_pick_direction
_shs_chk_moved:
	;; Never push duplicate (X, Y) into trail if cornered
	ld a  , (snake_prev_x)
	cp 0(iy)
	jr nz , _shs_record_trail
	ld a  , (snake_prev_y)
	cp 3(iy)
	ret z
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

	;; Drag body segments 1..snake_tail_slot (clean_moved_enemies_asm handles draw/dirty)
	ld a  , (snake_tail_slot)
	or a
	ret z
	ld b  , a                       ;; B = remaining segments (1..tail)
	ld a  , (snake_trail_head)
	dec a
	ld c  , a                       ;; C = running trail index base (head - 1)
	ld de , #all_enemy_position + 6 ;; DE = &all_enemy_position[1] (slot 1)
_shs_body_loop:
	ld a  , c
	sub #3
	and #0x1F
	ld c  , a                       ;; C = (trail_head - 1 - k * 3) & 0x1F
	ld hl , #snake_trail_x
	add l
	ld l  , a
	jr nc , _shs_tx_ok
	inc h
_shs_tx_ok:
	ld a  , (hl)                    ;; A = trail X
	ld (de) , a                     ;; segment.x = trail X
	ld a  , l
	add #32                         ;; snake_trail_y is 32 bytes after snake_trail_x
	ld l  , a
	jr nc , _shs_ty_ok
	inc h
_shs_ty_ok:
	ld a  , (hl)                    ;; A = trail Y
	inc de
	inc de
	inc de                          ;; DE = &segment.y (+3)
	ld (de) , a                     ;; segment.y = trail Y
	inc de
	inc de
	inc de                          ;; DE = &next_segment.x (+6)
	djnz _shs_body_loop
	jp _snake_check_self_eat

;; Picks a new direction toward player_position without 180-degree reversal
;; or wall-blocked directions, preferring paths free of body segments.
;; Preserves IY (head position).
_snake_pick_direction:
	ld hl , #snake_turn_base
	ld a  , (snake_tail_slot)
	add (hl)
	cp #4
	jr nc , _spd_tmr_ok
	ld a  , #4
_spd_tmr_ok:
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
	srl a                           ;; scale Y delta (1 byte ~ 1 px vs X 1 byte = 4 px)
	cp d
	jr nc , _spd_vert_first
	ld a  , b                       ;; horizontal first: swap B and C
	ld b  , c
	ld c  , a
_spd_vert_first:
	ld hl , #snake_cand_p1
	ld (hl) , b
	inc hl
	ld (hl) , c

_spd_search_safe:
	;; Pass 1: valid (non-opposite, non-wall) AND body-free
	ld a  , (snake_cand_p1)
	call _is_dir_safe_and_free
	jr nz , _spd_commit
	ld a  , (snake_cand_p2)
	call _is_dir_safe_and_free
	jr nz , _spd_commit
	ld b  , #4
	ld c  , #0
_spd_safe_loop:
	ld hl , #snake_cand_p1
	ld a  , c
	cp (hl)
	jr z  , _spd_safe_next
	inc hl
	cp (hl)
	jr z  , _spd_safe_next
	call _is_dir_safe_and_free
	jr nz , _spd_commit
_spd_safe_next:
	inc c
	djnz _spd_safe_loop

	;; Pass 2: valid (non-opposite, non-wall) even if body is ahead
	ld a  , (snake_cand_p1)
	call _is_dir_valid
	jr nz , _spd_commit
	ld a  , (snake_cand_p2)
	call _is_dir_valid
	jr nz , _spd_commit
	ld b  , #4
	ld c  , #0
_spd_valid_loop:
	ld hl , #snake_cand_p1
	ld a  , c
	cp (hl)
	jr z  , _spd_valid_next
	inc hl
	cp (hl)
	jr z  , _spd_valid_next
	call _is_dir_valid
	jr nz , _spd_commit
_spd_valid_next:
	inc c
	djnz _spd_valid_loop

	ld a  , (snake_dir)
	xor #2
	and #3
_spd_commit:
	ld (snake_dir) , a
ret

;; ============================================================================
;; is_dir_wall_blocked_asm
;;   Public wrapper checking whether moving one step in candidate direction A
;;   would exceed the Snake arena bounds (SNAKE_X_MIN..MAX, SNAKE_Y_MIN..MAX).
;; Inputs: A = direction (0=DOWN, 1=UP, 2=RIGHT, 3=LEFT), IY = TEntity ptr.
;; Outputs: Z flag set if blocked by wall, NZ if clear.
;; Preserves: BC, DE, HL, IX, IY (clobbers A).
;; ============================================================================
is_dir_wall_blocked_asm::
	push de
	ld e  , a
	call _is_dir_wall_blocked
	pop de
ret

;; Input: A = candidate dir (E = candidate dir) | Output: Z if blocked by wall, NZ if clear
_is_dir_wall_blocked:
	cp #SNAKE_DIR_UP
	jr z  , _idwb_up
	cp #SNAKE_DIR_RIGHT
	jr z  , _idwb_right
	cp #SNAKE_DIR_LEFT
	jr z  , _idwb_left
_idwb_down:
	ld a  , 3(iy)
	cp #SNAKE_Y_MAX
	jr c  , _idwb_ok
	xor a
ret
_idwb_up:
	ld a  , 3(iy)
	cp #SNAKE_Y_MIN + 1
	jr nc , _idwb_ok
	xor a
ret
_idwb_right:
	ld a  , 0(iy)
	cp #SNAKE_X_MAX
	jr c  , _idwb_ok
	xor a
ret
_idwb_left:
	ld a  , 0(iy)
	cp #SNAKE_X_MIN + 1
	jr nc , _idwb_ok
	xor a
ret
_idwb_ok:
	ld d  , #1
	inc d                           ;; NZ without clobbering candidate dir
	ld a  , e                       ;; restore candidate dir (flags unchanged)
ret

;; Input: A = candidate dir | Output: Z if opposite or wall-blocked, NZ if valid (A preserved)
_is_dir_valid:
	ld e  , a
	call _is_opposite_dir
	ret z
	ld a  , e
	jr _is_dir_wall_blocked

;; Input: A = candidate dir | Output: NZ if valid AND next step does not hit body (A preserved)
_is_dir_safe_and_free:
	ld e  , a
	call _is_dir_valid
	ret z
	push bc
	push de
	ld a  , e
	call _is_next_step_body_free
	pop de
	pop bc
	ret z
	ld d  , #1
	inc d                           ;; NZ without clobbering candidate dir
	ld a  , e
ret

;; Input: A = dir, IY = head pos | Output: Z if next step hits body (2..tail), NZ if free
_is_next_step_body_free:
	ld d  , 0(iy)
	ld e  , 3(iy)
	cp #SNAKE_DIR_UP
	jr z  , _ins_up
	cp #SNAKE_DIR_RIGHT
	jr z  , _ins_right
	cp #SNAKE_DIR_LEFT
	jr z  , _ins_left
	ld a  , e
	add #4
	ld e  , a
	jr _ins_chk
_ins_up:
	ld a  , e
	sub #4
	ld e  , a
	jr _ins_chk
_ins_right:
	ld a  , d
	add #2
	ld d  , a
	jr _ins_chk
_ins_left:
	ld a  , d
	sub #2
	ld d  , a
_ins_chk:
	ld a  , (snake_tail_slot)
	cp #2
	jr c  , _ins_free
	dec a                           ;; count = tail - 1 (slots 2..tail)
	ld b  , a
	ld hl , #all_enemy_position + 12 ;; HL = &all_enemy_position[2] (slot 2)
_ins_loop:
	ld a  , (hl)
	sub d
	jr nc , _ins_dx_ok
	neg
_ins_dx_ok:
	cp #4
	jr nc , _ins_next_x
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	sub e
	jr nc , _ins_dy_ok
	neg
_ins_dy_ok:
	cp #12
	jr nc , _ins_next_y
	xor a                           ;; Z = hits body
ret
_ins_next_x:
	inc hl
	inc hl
	inc hl
_ins_next_y:
	inc hl
	inc hl
	inc hl
	djnz _ins_loop
_ins_free:
	ld a  , #1
	or a                            ;; NZ = free
ret

;; Input: A = candidate dir | Output: Z if opposite to snake_dir, NZ if allowed
_is_opposite_dir:
	ld hl , #snake_dir
	xor (hl)
	cp #1
ret

;;===============================================================================
;; _SNAKE_CHECK_SELF_EAT
;; Easter egg: if the player baits Snake into colliding with its own body
;; (slots 2..snake_tail_slot), trigger instant kill.
;;===============================================================================
_snake_check_self_eat:
	ld a  , (snake_tail_slot)
	cp #2
	ret c
	dec a                           ;; count = tail - 1 (slots 2..tail)
	ld b  , a
	ld d  , 0(iy)                   ;; D = head X
	ld e  , 3(iy)                   ;; E = head Y
	ld hl , #all_enemy_position + 12 ;; HL = &all_enemy_position[2] (slot 2)
_scse_loop:
	ld a  , (hl)
	sub d
	jr nc , _scse_dx_ok
	neg
_scse_dx_ok:
	cp #4
	jr nc , _scse_next_x
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	sub e
	jr nc , _scse_dy_ok
	neg
_scse_dy_ok:
	cp #12
	jr nc , _scse_next_y
	jr _snake_self_eat_instakill
_scse_next_x:
	inc hl
	inc hl
	inc hl
_scse_next_y:
	inc hl
	inc hl
	inc hl
	djnz _scse_loop
ret

_snake_self_eat_instakill:
	ld a  , #1
	ld (snake_self_eat_triggered) , a
	ld a  , (snake_tail_slot)
	or a
	jr z  , _sse_kill_head
	ld b  , a
	ld c  , #1
_sse_seg_loop:
	push bc
	call get_enemy_def_ptr_asm
	ld (hl) , #0
	call get_enemy_skills
	inc hl
	inc hl
	ld (hl) , #0
	call get_enemy_position
	call clean_last_position_entity
	pop bc
	inc c
	djnz _sse_seg_loop
	xor a
	ld (snake_tail_slot) , a
_sse_kill_head:
	ld hl , #MSG_SNAKE_SELF_EAT
	call hud_show_msg_asm
	jp _sdt_kill_head

;; ============================================================================
;; snake_body_state_machine
;;   No-op AI entry point for Snake body segments (slots 1..5); their
;;   positions are updated directly by snake_head_state_machine.
;; Inputs: None.
;; Outputs: None.
;; Preserves: All registers.
;; ============================================================================
snake_body_state_machine::
ret

;; ============================================================================
;; snake_damage_tail_asm
;;   Routes damage dealt to any Snake body segment to the current tail slot
;;   (snake_tail_slot). Deactivates killed segments, promotes the new tail
;;   sprite, and destroys the head when no segments remain.
;; Inputs: A = damage amount.
;; Outputs: Marks active_enemies_dirty on death and plays hit/kill SFX.
;; Preserves: None (clobbers A, BC, DE, HL, IX).
;; ============================================================================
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
	ld hl , #snake_total_hp
	ld a  , (hl)
	sub d
	jr nc , _sdt_hp_ok
	xor a
_sdt_hp_ok:
	ld (hl) , a
	pop bc
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld (hl) , #10
	call mark_enemy_c_timers_asm
	call mark_enemy_c_dirty_asm
	ld a  , #5                      ;; SFX ID 5 (Enemy hit, priority 2)
	jp sfx_play_id_asm

_sdt_killed:
	ld d  , 2(ix)                   ;; D = killed segment's prior HP
	ld 2(ix) , #0
	ld hl , #snake_total_hp
	ld a  , (hl)
	sub d
	jr nc , _sdt_kill_hp_ok
	xor a
_sdt_kill_hp_ok:
	ld (hl) , a
	pop bc                          ;; C = killed tail slot
	call get_enemy_def_ptr_asm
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
	call get_enemy_def_ptr_asm
	inc hl
	ld de , #SNAKE_SPRITE_TAIL
	ld (hl) , d
	inc hl
	ld (hl) , e
	call mark_enemy_c_dirty_asm
	jr _sdt_dirty_kill_sfx

_sdt_kill_head:
	xor a
	ld (snake_total_hp) , a
	ld hl , #all_defined_enemies
	ld (hl) , #0
	ld c  , #0
	call get_enemy_skills
	inc hl
	inc hl
	ld (hl) , #0
	call get_enemy_position
	call clean_last_position_entity
_sdt_dirty_kill_sfx:
	ld a  , #1
	ld (frame_redraw_dirty) , a
	ld (active_enemies_dirty) , a
	ld a  , #2                      ;; SFX ID 2 (Explosion, priority 4)
	jp sfx_play_id_asm
