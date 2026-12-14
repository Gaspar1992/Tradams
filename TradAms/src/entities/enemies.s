
.area _DATA

MINER_WIDTH = #2
MINER_HEIGHT = #8
ROBOT_WIDTH = #4
ROBOT_HEIGHT = #16
TURRET_WIDTH = #4
TURRET_HEIGHT = #16

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================
;;Tile id_Tradams_miner: 8x8 pixels, 2x8 bytes.

.globl ENEMY_BOMBER_SPRITE
.globl ENEMY_ROBOT_SPRITE
.globl ENEMY_TURRET_SPRITE
.globl ALL_ENEMY_SIZE
.globl ALL_ENEMY_SPRITES
.globl Tradams_Robot_0
.globl Tradams_Robot_1
.globl Tradams_Robot_2
.globl Tradams_Robot_3
.globl Tradams_miner_0
.globl Tradams_miner_1
.globl max_attack_into_screen_asm
.globl entity_attack_param_asm
.globl spawn_enemy_bullet_asm
.globl spawn_enemy_mine_asm
.globl check_obstacle_collision_asm
.globl get_indexed_ptr_asm
.globl move_entity_safe_asm
.globl check_mine_collision_asm
.globl check_spike_collision_asm

.globl cpct_getRandom_lcg_u8_asm
.globl player_position
.globl draw_player_asm
.globl player_dirty_after
.globl player_add_skills_values_asm
.globl all_enemy_position
.globl all_enemy_vision
.globl all_enemy_skills
.globl enemy_skills
.globl simple_loop_inc_hl
.globl draw_entity_asm
.globl clean_last_position_entity
.globl collision_entities_asm
.globl move_entity_asm
.globl number_of_position_parameters
.globl number_of_skill_parameters
.globl all_attacks
.globl all_attack_position
.globl get_attack_position
.globl actual_level
.globl check_sprite_draw
.globl set_damage_cooldown
.globl player_damage_cooldown
.globl set_object_screen_asm
.globl cpct_getRandom_xsp40_u8_asm
.globl jumper_state_machine
.globl jumper_tired
.globl burrower_state_machine
.globl burrower_phase
.globl burrower_hidden
.globl burrower_stunned
.globl dirty_groups
.globl JUMPER_SPRITE_NORMAL
.globl BURROWER_SPRITE_NORMAL
.globl snake_head_state_machine
.globl snake_body_state_machine
.globl snake_damage_tail_asm
.globl SNAKE_SPRITE_HEAD
.globl SNAKE_SPRITE_BODY
.globl player_shot_flags
.globl attack_pierce_cd
;;===============================================================================
;; ENEMIES VALUES
;;===============================================================================
ENEMY_BOMBER     = #0
ENEMY_ROBOT      = #1
ENEMY_TURRET     = #2
ENEMY_JUMPER     = #3
ENEMY_BURROWER   = #4
ENEMY_SNAKE_HEAD = #5
ENEMY_SNAKE_BODY = #6

ROBOT_DOWN_STATE = #0
ROBOT_LEFT_STATE = #1
ROBOT_UP_STATE = #2
ROBOT_RIGHT_STATE = #3

ROBOT_STATES = #4

X_ENEMIES_POS = #0x3C
X_MIN_ENEMY_POS = #4

Y_MIN_ENEMY_POS = #40
Y_MAX_ENEMY_POS = #88

ACTUAL_DEFINED_ENEMY = #2

;; 					Vision ( 0 = DOWN , 1 = UP , 2 = RIGHT , 3 = LEFT)****
.macro defineEnemy name
    name'_enemy::
	name'_active: .db #0		;;(1)
    name'_sprite: .dw #0x0000	;;(2-3)
	name'_type:	  .db #0     	;;(4)
	name'_state:  .db #0		;;(5)
.endm

states_filter = #0x03

defined_enemy_params = #5

all_defined_enemies::
defineEnemy a
defineEnemy b
defineEnemy c
defineEnemy d
defineEnemy e
defineEnemy f
defineEnemy g
defineEnemy h

max_enemies_by_room = #8

active_enemy_count:: .db #0
active_enemy_list::  .ds 8

enemy_movement_turn: .db #0
enemy_ai_tick:       .db #0
miner_ai_tick:       .db #0
enemy_draw_order:    .db #0 , #1 , #2 , #3 , #4 , #5 , #6 , #7
_dae_draw_count:     .db #0
_ai_stagger_mask:    .db #1
room_combat_locked:: .db #0
enemy_hit_flash::  .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_ai_timer:    .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_stun_timer:  .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_attack_timer:.db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_dirty_mask:: .db #0xFF
ENEMY_BIT_MASKS::  .db #0x01 , #0x02 , #0x04 , #0x08 , #0x10 , #0x20 , #0x40 , #0x80
_dae_draw_mask:    .db #0
ENEMY_DROP_TABLE:  .db #0 , #1 , #2 , #3 , #4 , #4 , #5 , #1
DIR_TO_ROBOT_STATE:.db #ROBOT_DOWN_STATE , #ROBOT_UP_STATE , #ROBOT_RIGHT_STATE , #ROBOT_LEFT_STATE

EFLAG_CONTACT_DMG   = #0x01
EFLAG_SOLID         = #0x02
EFLAG_NO_KNOCKBACK  = #0x04
EFLAG_ARMORED_TIRED = #0x08

EVAR_OVERCLOCK = #0x01
EVAR_ARMORED   = #0x02
EVAR_OVERDRIVE = #0x04
EVAR_BREACHED  = #0x06

;; Flyweight enemy archetype contract (8 bytes per type: 0..3)
;; [0] width, [1] height, [2..3] ai_fn_ptr, [4] flags, [5] stagger_kind, [6..7] sprite_ptr
ENEMY_ARCHETYPES::
	.db #MINER_WIDTH  , #MINER_HEIGHT
	.dw miner_state_machine
	.db #EFLAG_SOLID , #1
	.dw ENEMY_BOMBER_SPRITE

	.db #ROBOT_WIDTH  , #ROBOT_HEIGHT
	.dw robot_state_machine
	.db #EFLAG_CONTACT_DMG , #0
	.dw ENEMY_ROBOT_SPRITE

	.db #TURRET_WIDTH , #TURRET_HEIGHT
	.dw turret_state_machine
	.db #EFLAG_SOLID , #0
	.dw ENEMY_TURRET_SPRITE

	.db #12 , #48
	.dw jumper_state_machine
	.db #0x0D , #0
	.dw JUMPER_SPRITE_NORMAL

	.db #12 , #48
	.dw burrower_state_machine
	.db #0x0D , #0
	.dw BURROWER_SPRITE_NORMAL

	.db #6 , #16
	.dw snake_head_state_machine
	.db #0x0D , #0
	.dw SNAKE_SPRITE_HEAD

	.db #4 , #16
	.dw snake_body_state_machine
	.db #0x05 , #0
	.dw SNAKE_SPRITE_BODY

room_env_variant::   .db #0
enemy_variant_mask:: .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0

.globl draw_sprite_masked_at_asm
.globl draw_sprite_at_asm
.globl check_floor_decor_overlap_asm
.globl sr_mode
.globl update_entity_position
.globl frame_redraw_dirty
.globl draw_connection_room
.globl cpct_waitVSYNC_asm
.globl actual_room
.globl breached_room_hard
.globl active_room_enemy_cap

.area _CODE 

;;===============================================================================
;; DEFINED FUNCTIONS
;;===============================================================================
;; Vision ( 0 = DOWN , 1 = UP , 2 = RIGHT , 3 = LEFT)****
;;===============================================================================
;; FUNCTION SET_ENEMIES_ROOM @TODO
;;===============================================================================
set_enemies_room_asm::
	ld a  , #0xFF
	ld (enemy_dirty_mask) , a
	ld hl , #dirty_groups
	set 2 , (hl)
	ld hl , #breached_room_hard
	ld a  , (hl)
	or a
	jr z  , _ser_lvl_check
	ld b  , #4
	jr _set_enemies_init
_ser_lvl_check:
	ld hl , #actual_level
	ld a , (hl)
	or a
	jr nz , _ser_lvl_nz
	ld a , #1
_ser_lvl_nz:
	ld hl , #active_room_enemy_cap
	ld b  , (hl)
	inc b
	dec b
	jr z  , _ser_no_cap
	cp b
	jr c  , _ser_no_cap
	ld a  , b
_ser_no_cap:
	cp #max_enemies_by_room
	jp p , _max_enemies_by_p
_enemies_by_level:
	ld b , a							;; B = Actual Level
	jr _set_enemies_init
_max_enemies_by_p:
	ld  b , #max_enemies_by_room		;;  B = Number of enemies
_set_enemies_init:
	ld hl , #all_defined_enemies		;; HL = ALL DEFINED ENEMIES POINTER
	ld  c , #0							;;  C = Array Pos
_loop_enemies_room:
	push bc 							;; Save BC Values -------------------(0)
	push hl 							;; Save HL Values -------------------(1)
	call cpct_getRandom_lcg_u8_asm
	and #3
	cp #3
	jr nz , _enemy_type_ok
	ld a , #ENEMY_ROBOT
_enemy_type_ok:
	ld d , a							;; D = Enemy Type (0..2)
	add a								;; A = Type * 2
	ld hl , #ALL_ENEMY_SPRITES
	call simple_loop_inc_hl
	ld e , (hl)
	inc hl
	ld b , (hl)
	ld c , e
	push bc
	pop ix								;; IX = ENEMY_*_SPRITE table
	pop hl								;; HL = Defined Enemy Pointer
	push hl								;; Re-save HL -----------------------(1)
	inc(hl)								;; Active Enemy
	inc hl 								;; Next Pointer Position (SpriteA)
	ld a , 1(ix)						;; A = First Part of Sprite Pointer
	ld (hl) , a							;; HL = A
	inc hl 								;; Next Pointer Position (SpriteB)
	ld a , 0(ix)						;; A = Second Part of Sprite Pointer
	ld (hl) , a							;; HL = A
	inc hl 								;; Next pointer Position (Type Enemy)
	ld (hl) , d							;; HL = Enemy Type
	inc hl  							;; Next Pointer Position (State Enemy)
	pop ix								;; IX = Defined Enemy Pointer
	pop bc								;; BC = Loop + Array Pos
	push bc								;; Re-save BC -----------------------(0)
	push ix								;; Re-save HL -----------------------(1)
	push bc 							;; Save BC Values -------------------(A)
	push hl 							;; Save HL Values -------------------(B)
	call cpct_getRandom_lcg_u8_asm 		;; A = Random Number
	pop hl 								;; Recover HL Values ----------------(B)
	and #states_filter 					;; A = A and states filter
	ld (hl) , a 						;; HL = New Enemy State
	call cpct_getRandom_lcg_u8_asm
	and #31
	add #40
	pop bc 								;; Recover BC Values ----------------(A)
	push bc
	push af
	ld a , c
	ld hl , #enemy_attack_timer
	call simple_loop_inc_hl
	pop af
	ld (hl) , a
	pop bc
	call get_enemy_position				;; HL = Enemy Position
	push hl 							;; Save HL Values -------------------(2)
	pop iy 								;; Recover HL into IY ---------------(2)
	call cpct_getRandom_lcg_u8_asm		;; A = Random Number
	and #X_ENEMIES_POS					;; A = A and X_ENEMY_POS
	add #X_MIN_ENEMY_POS				;; A = A + X_MIN
	ld 0(iy) , a 						;; Enemy X Pos = A
	ld 2(iy) , a 						;; Enemy X Last Pos = A 
	call cpct_getRandom_lcg_u8_asm		;; A = Random Number
	or a 								;; Active Flags
	jp m , _max_y_pos					;; IF A > 127
	add #Y_MIN_ENEMY_POS				;; A = A + Y_MIN
	jr _next_enemy_setting
_max_y_pos:
	sub #Y_MAX_ENEMY_POS				;; A = A - Y_MAX
_next_enemy_setting:
	ld 3(iy) , a 						;; Enemy Y Pos = A
	ld 5(iy) , a 						;; Enemy Y Last Pos = A 
	dec 5(iy)							;; Enemy Y Last Pos--
	ld hl , #ALL_ENEMY_SIZE				;; HL = All Enemy Size
	pop ix 								;; Recover HL into IX Values --------(1)
	ld a , 3(ix)						;; A = Enemy Type
	add a 								;; A = A*2
	push ix 							;; Save IX Values -------------------(3)
	call simple_loop_inc_hl 			;; HL Loop
	ld a , (hl)							;; A = Enemy Width 
	inc hl 								;; Next Enemy Size Value
	ld 1(iy) , a 						;; Enemy Width = A
	ld a , (hl)							;; A = Enemy Height
	ld 4(iy) , a 						;; Enemy Height = A
	pop ix 								;; Recover HL Values INTO IX --------(3)
	push ix
	call _ensure_enemy_clear_of_map
	pop ix
	pop bc 								;; Recover BC Values ----------------(0)
	push bc 							;; Save BC Values -------------------(4)
	push ix 							;; Save HL Values -------------------(5)
	call set_enemy_skills
	ld hl , #enemy_variant_mask
	ld b  , #0
	add hl , bc
	ld (hl) , #0
	ld a  , (breached_room_hard)
	or a
	ld a  , (room_env_variant)
	jr z  , _ser_var_chk
	or #EVAR_BREACHED
_ser_var_chk:
	or a
	call nz , apply_enemy_variant_asm
_no_breach_buff:
	pop hl 								;; Recover HL Values ----------------(5)
	ld a,  #defined_enemy_params		;; A = Defined Enemy Params
	call simple_loop_inc_hl	
	pop bc 								;; Recover BC Values ----------------(4)
	inc c								;; Increment Array Pos
	dec b
	jp nz , _loop_enemies_room
	ld hl , #breached_room_hard
	ld (hl) , #0
	ld hl , #room_combat_locked
	ld (hl) , #1
	jp rebuild_active_enemies_asm
;;(ret via rebuild_active_enemies_asm)

_ENEMY_NUDGE_OFFSETS:
	.db #0, #20, #0, #-20, #10, #0, #-10, #0
	.db #10, #20, #-10, #20, #10, #-20, #-10, #-20

_ensure_enemy_clear_of_map:
	call _check_enemy_spawn_conflict
	or a
	ret z
	ld c  , 0(iy)
	ld b  , 3(iy)
	ld hl , #_ENEMY_NUDGE_OFFSETS
	ld e  , #8
_loop_e_nudge:
	push bc
	push de
	ld a  , c
	add (hl)
	inc hl
	ld d  , a
	cp #6
	jr c  , _e_nudge_next
	ld a  , d
	add 1(iy)
	jr c  , _e_nudge_next
	cp #75
	jr nc , _e_nudge_next
	ld a  , b
	add (hl)
	ld e  , a
	cp #42
	jr c  , _e_nudge_next
	ld a  , e
	add 4(iy)
	jr c  , _e_nudge_next
	cp #181
	jr nc , _e_nudge_next
	ld 0(iy) , d
	ld 2(iy) , d
	ld 3(iy) , e
	ld 5(iy) , e
	push hl
	call _check_enemy_spawn_conflict
	pop hl
	or a
	jr z  , _e_nudge_found
_e_nudge_next:
	inc hl
	pop de
	pop bc
	dec e
	jr nz , _loop_e_nudge
	ld 0(iy) , c
	ld 2(iy) , c
	ld 3(iy) , b
	ld 5(iy) , b
ret
_e_nudge_found:
	pop de
	pop bc
	ret


;; Input: IY = candidate enemy TEntity. Output: A != 0 (NZ) if obstacle or active enemy overlap.
_check_enemy_spawn_conflict:
	call check_obstacle_collision_asm
	or a
	ret nz
	push hl
	push bc
	push de
	ld hl , #all_defined_enemies
	ld b  , #max_enemies_by_room
	ld c  , #0
_loop_spawn_ovl:
	push bc
	push hl
	ld a  , (hl)
	or a
	jr z  , _spawn_ovl_next
	call get_enemy_position
	push iy
	pop de
	ld a  , l
	cp e
	jr nz , _spawn_ovl_diff
	ld a  , h
	cp d
	jr z  , _spawn_ovl_next
_spawn_ovl_diff:
	push hl
	pop ix
	push iy
	call collision_entities_asm
	pop iy
	or a
	jr nz , _spawn_ovl_hit
_spawn_ovl_next:
	pop hl
	ld a  , #defined_enemy_params
	call simple_loop_inc_hl
	pop bc
	inc c
	djnz _loop_spawn_ovl
	pop de
	pop bc
	pop hl
	xor a
ret
_spawn_ovl_hit:
	pop hl
	pop bc
	pop de
	pop bc
	pop hl
	ld a  , #1
	or a
ret

;;===============================================================================
;;===============================================================================
;; FUNCTION GET_ENEMY_SKILLS
;; Input Parameters : C = Array Pos
;; Output Parameters: HL = Array Pointer Position
;;===============================================================================
get_enemy_skills::
	ld a  , c
	add a
	add a
	add a
	ld hl , #all_enemy_skills
	jp get_indexed_ptr_asm
;;===============================================================================
;; FUNCTION GET_ENEMY_DEFAULT_SKILLS
;; Input Parameters : C = Array Pos
;; Output Parameters: HL = Array Pointer Position
;;===============================================================================
get_enemy_default_skills:
	ld hl , #number_of_skill_parameters
	ld  b , (hl)
	ld hl , #enemy_skills
	xor a
_loop_get_enemy_default_skills:
	add c
	ret z
	djnz _loop_get_enemy_default_skills
	call simple_loop_inc_hl
ret
;;===============================================================================
;; FUNCTION SET_ENEMY_SKILLS
;; Input Parameters : C = Array Pos
;; 					  IX = Enemy Defined Pointer
;;===============================================================================
set_enemy_skills::
	push bc 							;; SAVE BC Values -------------------(0)
	ld c , 3(ix)						;; C = Type Enemy
	call get_enemy_default_skills		;; HL = Enemy Default Skills Pointer
	push hl 							;; Save HL Values -------------------(1)
	pop ix 								;; Recover IX Values ----------------(1)
	pop bc 								;; Recover BC Values ----------------(0)
	call get_enemy_skills				;; HL = Enemy Skills Pointer
	push hl 							;; Save HL Values -------------------(2)
	pop iy 								;; Recover HL Values ----------------(2)
	ld hl , #number_of_skill_parameters ;; HL = Pointer to Nº Skill Parameters
	ld b , (hl) 						;; B  = Number Skills Parameters
_setting_enemy_skills:
	ld a , (ix)							;; A = Skill Value
	ld (iy) , a 						;; IY = A
	inc ix 								;; Next Default Skills Position
	inc iy 								;; Next Enemy Skills Position
	djnz _setting_enemy_skills
ret
;;===============================================================================
;; FUNCTION GET_ENEMY_POSITION
;; Input Parameters : C = Array Pos
;; Output Parameters: HL = Array Pointer Position
;;===============================================================================
get_enemy_position::
	ld a  , c
	add a
	add c
	add a
	ld hl , #all_enemy_position
	jp get_indexed_ptr_asm
;;===============================================================================
;; FUNCTION REDRAW_PLAYER_IF_ENEMY_OVERLAP_ASM
;; The player is drawn early (tight clean->draw gap to avoid beam flicker). Enemies are
;; drawn afterwards, so repaint the player on top only if one of them overlaps it.
;;===============================================================================
redraw_player_if_enemy_overlap_asm::
	ld  b , #max_enemies_by_room
	ld  c , #0
_rpo_loop:
	push bc
	ld  hl , #all_defined_enemies
	ld  a , c
	add a
	add a
	add c
	call get_indexed_ptr_asm
	ld  a , (hl)
	or  a
	jr  z , _rpo_next
	call get_enemy_position
	push hl
	pop iy
	ld  ix , #player_position
	call collision_entities_asm
	or  a
	jr  nz , _rpo_found
_rpo_next:
	pop bc
	inc c
	djnz _rpo_loop
	ld  a , (player_dirty_after)
	ld  (frame_redraw_dirty) , a
ret
_rpo_found:
	pop bc
	ld  a , #1
	ld  (frame_redraw_dirty) , a
	jp  draw_player_asm

;;===============================================================================
;; FUNCTION CLEAN_MOVED_ENEMIES_ASM
;;===============================================================================
clean_moved_enemies_asm::
	ld ix , #all_defined_enemies
	ld  b , #max_enemies_by_room
	ld  c , #0
_loop_clean_moved_e:
	push bc
	ld  a , 0(ix)
	or a
	jr z , _next_clean_moved_e
	call get_enemy_position
	push hl
	call check_sprite_draw
	pop hl
	jr z , _next_clean_moved_e
	push hl
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	pop hl
	push hl
	call clean_last_position_entity
	pop hl
	call update_entity_position
	;; If Burrower is hidden underground, do not draw or mark dirty
	ld  a , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _cme_chk_flash
	ld  a , (burrower_hidden)
	or a
	jr nz , _next_clean_moved_e
_cme_chk_flash:
	ld  a , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld  a , (hl)
	or a
	jr nz , _cme_defer_dirty
	call get_enemy_position
	push hl
	pop iy
	call check_floor_decor_overlap_asm
	jr nz , _cme_defer_dirty
	push ix
	push iy
	ld ix , #player_position
	call collision_entities_asm
	pop iy
	pop ix
	or a
	jr nz , _cme_defer_dirty
	call check_other_enemy_collision_asm
	or a
	jr nz , _cme_defer_dirty
	;; Fast path: immediate erase->draw with zero overlap, skip Y-sort pass
	ld c  , 0(iy)
	ld b  , 3(iy)
	ld e  , 1(iy)
	ld d  , 4(iy)
	ld h  , 1(ix)
	ld l  , 2(ix)
	call draw_sprite_at_asm
	jr _next_clean_moved_e
_cme_defer_dirty:
	call _mark_enemy_c_dirty
_next_clean_moved_e:
	ld de , #defined_enemy_params
	add ix , de
	pop bc
	inc c
	djnz _loop_clean_moved_e
ret

;;===============================================================================
;; FUNCTION DRAW_ALL_ENEMIES_ASM (Y-SORTED BACK-TO-FRONT + TRANSPARENT MASK)
;;===============================================================================
draw_all_enemies_asm::
	ld hl , #dirty_groups
	bit 2 , (hl)
	ret z
	res 2 , (hl)
	ld hl , #enemy_dirty_mask
	ld a  , (hl)
	ld (hl) , #0
	ld (_dae_draw_mask) , a
_dae_do_draw:
	ld ix , #all_defined_enemies
	ld de , #enemy_draw_order
	ld hl , #ENEMY_BIT_MASKS
	ld b  , #max_enemies_by_room
	ld c  , #0
	xor a
	ld (_dae_draw_count) , a
_dae_collect:
	ld a  , 0(ix)
	or a
	jr z  , _dae_col_next
	ld a  , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _dae_vis
	ld a  , (burrower_hidden)
	or a
	jr nz , _dae_col_next
_dae_vis:
	ld a  , (_dae_draw_mask)
	and (hl)
	jr z  , _dae_col_next
	ld a  , c
	ld (de) , a
	inc de
	ld a  , (_dae_draw_count)
	inc a
	ld (_dae_draw_count) , a
_dae_col_next:
	inc hl
	push bc
	ld bc , #defined_enemy_params
	add ix , bc
	pop bc
	inc c
	djnz _dae_collect
	ld a  , (_dae_draw_count)
	or a
	ret z
	cp #2
	jr c  , _dae_sort_done
	dec a
	ld b  , a
_dae_sort_outer:
	push bc
	ld hl , #enemy_draw_order
	ld de , #enemy_draw_order + 1
_dae_sort_inner:
	push bc
	call _cmp_swap_enemies
	pop bc
	inc hl
	inc de
	djnz _dae_sort_inner
	pop bc
	djnz _dae_sort_outer
_dae_sort_done:
	ld a  , (_dae_draw_count)
	ld b  , a
	ld hl , #enemy_draw_order
_draw_sorted_enemies:
	push bc
	push hl
	ld c  , (hl)
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	push hl
	pop ix
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z , _draw_sorted_sprite_e
	and #2
	jr z , _draw_sorted_sprite_e
	call get_enemy_position
	call clean_last_position_entity
	jr _next_sorted_draw_e
_draw_sorted_sprite_e:
	call get_enemy_position
	push hl
	pop iy
	call check_floor_decor_overlap_asm
	jr nz , _use_masked_e
	push ix
	push iy
	ld ix , #player_position
	call collision_entities_asm
	pop iy
	pop ix
	or a
	jr nz , _use_masked_e
	call check_other_enemy_collision_asm
	or a
	jr nz , _use_masked_e
	ld c  , 0(iy)
	ld b  , 3(iy)
	ld e  , 1(iy)
	ld d  , 4(iy)
	ld h  , 1(ix)
	ld l  , 2(ix)
	call draw_sprite_at_asm
	jr _next_sorted_draw_e
_use_masked_e:
	ld c  , 0(iy)
	ld b  , 3(iy)
	ld e  , 1(iy)
	ld d  , 4(iy)
	ld h  , 1(ix)
	ld l  , 2(ix)
	call draw_sprite_masked_at_asm
_next_sorted_draw_e:
	pop hl
	inc hl
	pop bc
	dec b
	jp nz , _draw_sorted_enemies
ret

_cmp_swap_enemies:
	push hl
	push de
	ld c  , (hl)
	call _get_enemy_draw_y
	ld b  , a
	pop de
	push de
	ld a  , (de)
	ld c  , a
	call _get_enemy_draw_y
	cp b
	jr nc , _no_swap_e
	pop de
	pop hl
	ld b  , (hl)
	ld a  , (de)
	ld (hl) , a
	ld a  , b
	ld (de) , a
	ret
_no_swap_e:
	pop de
	pop hl
ret

_get_enemy_draw_y:
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	ret z
	call get_enemy_position
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
ret

;;===============================================================================
;; FUNCTION IS_MINE_IN_FRONT_OF_ENEMY_ASM
;; Input: A = mine_y | Output: A = 1 (NZ) if mine_y > enemy_y + 8, 0 (Z) else
;; Preserves: IX, IY
;;===============================================================================
is_mine_in_front_of_enemy_asm::
	push ix
	push iy
	ld d  , a
	ld b  , #max_enemies_by_room
	ld c  , #0
	ld hl , #all_defined_enemies
_loop_mine_front:
	push bc
	push de
	push hl
	ld a  , (hl)
	or a
	jr z , _next_mine_front
	call get_enemy_position
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	add #8
	cp d
	jr c , _mine_is_front
_next_mine_front:
	pop hl
	ld de , #defined_enemy_params
	add hl , de
	pop de
	pop bc
	inc c
	djnz _loop_mine_front
	xor a
	jr _mine_front_done
_mine_is_front:
	pop hl
	pop de
	pop bc
	ld a  , #1
	or a
_mine_front_done:
	pop iy
	pop ix
ret
;;===============================================================================
;; FUNCTION ENEMIES_BULLET_COLLISION_ASM
;;===============================================================================
enemies_bullet_collision_asm::
	call rebuild_active_enemies_asm
	ret z
	ld hl , #all_defined_enemies		;; HL = Pointer to All defined enemies
	ld  b , #max_enemies_by_room		;;  B = Max enemies by room Pointer
	ld  c , #0							;;  C = Array Position
_loop_enemies_bullet_collision:
	push bc 							;; Save BC Values -------------------(0)
	push hl 							;; Save HL Values -------------------(1)
	ld a , (hl)							;; A = Active Enemy
	or a 								;; Active Flags
	jp z , _next_enemy_to_evaluate
	call _is_burrower_intangible
	jp nz , _next_enemy_to_evaluate
	call bullet_enemy_check_collision   ;; A = Collision && IY = Bullet Pointer
	jp z , _next_enemy_to_evaluate
	pop hl 								;; Recover HL -----------------------(1A)
	pop bc 								;; Recover BC Values ----------------(0A)
	push bc 							;; Save BC Values -------------------(2)
	push hl 							;; Save HL Values -------------------(3)
	call _is_boss_armored
	jr nz , _next_enemy_to_evaluate		;; Armored boss absorbs bullet
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	pop hl
	cp #ENEMY_SNAKE_BODY
	jr nz , _bec_damage
	ld a  , 4(iy)
	call snake_damage_tail_asm
	jr _next_enemy_to_evaluate
_bec_damage:
	call get_enemy_skills
	push hl 							;; Save HL Values -------------------(4)
	pop ix 								;; Recover HL Values into IX --------(4)
	ld a , 2(ix)						;; A = Enemy Life Points
	sub 4(iy)							;; A = A - IY
	ld 2(ix) , a						;; Decrement Life Points
	pop hl
	pop bc
	push bc
	push hl
	ld a , c
	ld hl , #enemy_hit_flash
	call simple_loop_inc_hl
	ld (hl) , #10
_next_enemy_to_evaluate:
	ld de , #defined_enemy_params		;; Defined enemy params
	pop hl 								;; Recover HL Values ----------------(1B - 3)
	add hl , de							;; Next HL Value
	pop bc 								;; Recover BC Values ----------------(0B - 2)
	inc c 								;; Increment C Value
	dec b
	jp nz , _loop_enemies_bullet_collision
ret
;;===============================================================================
;; FUNCTION BULLET_ENEMY_CHECK_COLLISION
;; Input Parameters:	HL = Define Enemy Pointer
;; 						 C = Array Position
;; OutPut Parameters: A = (0 No Collision || != 0 Collision)
;; 					 IY = Bullet 
;;===============================================================================
bullet_enemy_check_collision:
	call get_enemy_position				;; HL = Enemy Position
	push hl 							;; Save HL Value ----------------------(0)
	pop ix 								;; Recover HL Value into IX -----------(0)
	ld hl , #max_attack_into_screen_asm
	ld  b , (hl)						;; B = Max Attacks into screen
	ld  c , #0							;; C = Array Position
	ld hl , #all_attacks				;; HL = Pointer to All Attacks
_loop_bullet_enemy_collision:
	push bc 							;; Save BC Values ---------------------(1)
	push hl 							;; Save HL Values ---------------------(2)
	ld a , (hl)							;; A = Active Bullet Value
	or a 								;; Active Flags
	jr z , _next_bullet_to_evaluate     
	call get_attack_position			;; HL = Attack Position
	push hl 							;; Save HL Values ---------------------(3)
	pop iy 								;; Recover HL Values into  IY ---------(3)
	call collision_entities_asm
	or a  								;; Active Flags
	jr z , _next_bullet_to_evaluate		;; JUMP If no exist Collision
	pop iy 								;; Recover IY Values ------------------(2A)
	pop bc 								;; Recover BC Values ------------------(1A)
	ld a  , (player_shot_flags)
	bit 0 , a							;; SHOT_PIERCE
	jr z  , _bec_kill_bullet
	ld a  , c
	ld hl , #attack_pierce_cd
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _bec_pierce_hit
	push bc
	push iy
	jr _next_bullet_to_evaluate
_bec_pierce_hit:
	ld (hl) , #4
	ld a  , #1
	or a
ret
_bec_kill_bullet:
	ld 2(iy) , #0						;; Bullet Life = 0
	ld a , #1 							;; A = 1
	or a 								;; Active Flags
ret
_next_bullet_to_evaluate:
	ld hl , #entity_attack_param_asm	;; Pointer of N Params Attack
	ld  a , (hl) 						;; A = N Params
	pop hl 								;; Recover HL Values ------------------(2B)
	call simple_loop_inc_hl
	pop bc 								;; Recover BC Values ------------------(1B)
	inc c 								;; Increment C Values
	djnz _loop_bullet_enemy_collision
	xor a 								;; A = 0
ret
;;===============================================================================
;; FUNCTION ENEMIES_UPDATE_ASM
;;===============================================================================
enemies_update_asm::
	call rebuild_active_enemies_asm
	ret z
	ld hl , #enemy_ai_tick
	inc (hl)
	ld hl , #miner_ai_tick
	inc (hl)
	ld a  , (hl)
	cp #3
	jr c , _ticks_ready
	ld (hl) , #0
_ticks_ready:
	ld a  , (active_enemy_count)
	cp #5
	ld a  , #1
	jr c  , _eu_mask_ok
	ld a  , #3
_eu_mask_ok:
	ld (_ai_stagger_mask) , a
	ld hl , #active_enemy_list
	ld a  , (active_enemy_count)
	ld b  , a
_loop_enemies_update:
	ld c  , (hl)						;; C = active slot index
	push bc 							;; Save (B=rem, C=slot) -----------(0)
	push hl 							;; Save active_enemy_list ptr ------(1)
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z , _no_flash_dec
	dec (hl)
	call _mark_enemy_c_dirty
_no_flash_dec:
	call get_enemy_skills
	push hl
	pop ix
	ld a , 2(ix)						;; A = Enemy Life
	or a
	jr z , disable_enemy
	jp m , disable_enemy
_check_next_enemy_state:
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	push hl
	pop ix								;; IX = all_defined_enemies[c]
	ld a , 3(ix)
	call get_enemy_archetype_asm
	push hl
	pop iy								;; IY = archetype descriptor
	ld a , 5(iy)						;; stagger_kind: 1 = miner, 0 = normal
	or a
	jr nz , _call_miner_sm
	ld  a , (enemy_ai_tick)
	add c
	ld hl , #_ai_stagger_mask
	and (hl)
	jr nz , _check_next_enemy
	jr _call_archetype_ai
_call_miner_sm:
	ld hl , #miner_ai_tick
	ld a  , (hl)
	or a
	jr nz , _check_next_enemy
_call_archetype_ai:
	ld e , 2(iy)
	ld d , 3(iy)
	call _call_de
_check_next_enemy:
	pop hl								;; Recover active_enemy_list ptr ---(1)
	inc hl
	pop bc								;; Recover (B=rem, C=slot) ---------(0)
	dec b
	jp nz , _loop_enemies_update
	jp rebuild_active_enemies_asm
;;===============================================================================
;; FUNCTION DISABLE_ENEMY
;; Input Parameters: C = slot index (stack has list_ptr, BC)
;;===============================================================================
disable_enemy:
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	ld (hl) , #0						;; active = 0
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	call get_enemy_position				;; HL = Get Enemy Position
	push hl 							;; Save HL Position
	pop ix 								;; Recover HL into IX
	call clean_last_position_entity

	ld hl , #actual_room + 2
	ld a  , (hl)
	cp #2						;; PUZZLE_ROOM: no enemy drops
	jr z , _check_next_enemy

	call cpct_getRandom_xsp40_u8_asm	;; A = Random Number
	and #7
	jr nz , _check_next_enemy		;; Low chance (1/8) to drop a Bit
	ld d , #3							;; D = Bit ID
	ld b , 3(ix)						;; B = Enemy Y Position
	ld c , 0(ix)						;; C = Enemy X Position
	call set_object_screen_asm			;; Set Object

	jr _check_next_enemy
;;===============================================================================
;; FUNCTION ROBOT_STATE_MACHINE
;; Input Parameters: 	IX = Defined Enemy Pointer
;; 						 C = Array Pointer
;;===============================================================================
ROBOT_DOWN_STATE  = #0
ROBOT_LEFT_STATE  = #1
ROBOT_UP_STATE    = #2
ROBOT_RIGHT_STATE = #3
ROBOT_STATES      = #4

robot_state_machine:
	push bc 					;; Save enemy index C ----------(S1)
	ld a  , c
	ld hl , #enemy_stun_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z , _ai_not_stunned
	dec (hl)
	pop bc
	ret
_ai_not_stunned:
	pop bc						;; Recover C
	push bc 					;; Save C ----------------------(S1)
	call get_enemy_skills		;; HL = Enemy Skills
	pop bc 						;; Recover C
	push bc 					;; Save C ----------------------(S1)
	push hl 					;; Save Enemy Skills -----------(S2)
	call get_enemy_position     ;; HL = Enemy Position
	pop iy 						;; IY = Enemy Skills -----------(S1)
	ld a , 4(ix) 				;; A = Enemy State
	ld bc,#0					;; BC = 0
	cp #ROBOT_RIGHT_STATE		;; COMPARE WITH STATES
	jr z , _right_state			;; IF CP == 0
	cp #ROBOT_UP_STATE			;; COMPARE WITH STATES
	jr z , _up_state			;; IF CP == 0
	cp #ROBOT_LEFT_STATE		;; COMPARE WITH STATES
	jr z , _left_state			;; IF CP == 0
_down_state:
	ld c , 1(iy)				;; C = Enemy Y Speed
	jr _check_last_movement
_right_state:
	ld b , 0(iy)				;; B = Enemy X Speed
	jr _check_last_movement
_up_state:
	ld a , 1(iy)				;; A = Enemy Y Speed
	neg							;; A = -A
	ld c , a 					;; C = A
	jr _check_last_movement
_left_state:
	ld a , 0(iy)				;; A = Enemy X Speed
	neg							;; A = -A
	ld b , a 					;; B = A
_check_last_movement::
	call move_entity_safe_asm	;; Move & revert if obstacle hit (sets IY=pos)
	pop  bc 					;; Recover C (enemy index)
	or a
	jr nz , _robot_check_stuck
	call check_other_enemy_collision_asm
	or a
	jr nz , _robot_revert_pos
	call check_mine_collision_asm
	or a
	jr nz , _robot_revert_pos
	call check_spike_collision_asm
	or a
	jr z , _robot_check_stuck
_robot_revert_pos:
	ld a , 2(iy)
	ld 0(iy) , a
	ld a , 5(iy)
	ld 3(iy) , a
_robot_check_stuck:
	ld a , 0(iy) 				;; Check if stuck on wall/obstacle/mine
	cp 2(iy)
	jr nz , _ai_check_timer
	ld a , 3(iy)
	cp 5(iy)
	jr z , _ai_unstuck_dir
_ai_check_timer:
	ld a , c
	ld hl , #enemy_ai_timer
	call get_indexed_ptr_asm
	ld a , (hl)
	or a
	jr z , _ai_choose_dir_hl
	dec (hl)
	jr update_sprite_value
_ai_unstuck_dir:
	ld a , c
	ld hl , #enemy_ai_timer
	call get_indexed_ptr_asm
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #15
	add #20
	pop hl
	ld (hl) , a
	call cpct_getRandom_lcg_u8_asm
	and #1
	inc a						;; +1 or +2 (guaranteed different dir)
	add 4(ix)
	and #states_filter
	ld 4(ix) , a
	jr update_sprite_value
_ai_choose_dir:
	ld a , c
	ld hl , #enemy_ai_timer
	call get_indexed_ptr_asm
_ai_choose_dir_hl:
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #31
	add #25
	pop hl
	ld (hl) , a
	call cpct_getRandom_lcg_u8_asm
	and #7
	cp #3
	jr c , _ai_flank_random
_ai_smart_chase:
	call aim_at_player_asm
	ld hl , #DIR_TO_ROBOT_STATE
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld 4(ix) , a
	jr update_sprite_value
_ai_flank_random:
	call cpct_getRandom_lcg_u8_asm
	and #states_filter
	ld 4(ix) , a
update_sprite_value:
	ld a , 4(ix)				;; A = Enemy State
	cp #ROBOT_RIGHT_STATE		;; COMPARE WITH STATES
	jr z , _right_state_sprite	;; IF CP == 0
	cp #ROBOT_UP_STATE			;; COMPARE WITH STATES
	jr z , _up_state_sprite		;; IF CP == 0
	cp #ROBOT_LEFT_STATE		;; COMPARE WITH STATES
	jr z , _left_state_sprite	;; IF CP == 0
	ld hl , #Tradams_Robot_0
	jr _assign_new_sprite
_right_state_sprite:
	ld hl , #Tradams_Robot_3
	jr _assign_new_sprite
_up_state_sprite:
	ld hl , #Tradams_Robot_1
	jr _assign_new_sprite
_left_state_sprite:
	ld hl , #Tradams_Robot_2
_assign_new_sprite:
	ld 1(ix) , h
	ld 2(ix) , l
ret
;;===============================================================================
;; FUNCTION RESET_ENEMIES_ROOM
;;===============================================================================
reset_enemies_room_asm::
	xor a
	ld (burrower_hidden) , a
	ld (burrower_stunned) , a
	ld hl , #all_defined_enemies		;; HL = Pointer to All defined enemies
	ld  b , #max_enemies_by_room		;;  B = Max enemies by room Pointer
	ld  c , #0							;;  C = Array Position
_loop_reset_enemies:
	push bc 							;; Save BC Values ---------------------(1)
	push hl 							;; Save HL Values ---------------------(2)
	ld a , (hl)							;; A = Active
	or a 								;; Active Flags
	jr z , _next_reset_enemies_iteration
	ld (hl) , #0 						;; HL = 0
	call get_enemy_position
	call clean_last_position_entity
_next_reset_enemies_iteration:
	ld a , #defined_enemy_params		;; Defined enemy params
	pop  hl 							;; Recover HL Values ------------------(2)
	call simple_loop_inc_hl
	pop bc 								;; Recover BC Values ------------------(1)
	inc c 								;; Incremente Array Position
	djnz _loop_reset_enemies
	ld hl , #room_combat_locked
	ld (hl) , #0
	ld hl , #enemy_hit_flash
	ld b  , #16
_loop_reset_flash:
	ld (hl) , #0
	inc hl
	djnz _loop_reset_flash
	xor a
	ld (active_enemy_count) , a
ret

;;===============================================================================
;; FUNCTION REBUILD_ACTIVE_ENEMIES_ASM
;; Scans all_defined_enemies once and populates active_enemy_list & active_enemy_count.
;; Output: A = active_enemy_count (Z flag set if 0). Preserves IX, IY.
;;===============================================================================
rebuild_active_enemies_asm::
	push bc
	push de
	push hl
	ld hl , #all_defined_enemies
	ld de , #active_enemy_list
	ld b  , #max_enemies_by_room
	ld c  , #0							;; C = active count
_loop_rae:
	ld a  , (hl)
	or a
	jr z  , _next_rae
	ld a  , #max_enemies_by_room
	sub b								;; A = slot index (0..7)
	ld (de) , a
	inc de
	inc c
_next_rae:
	push de
	ld de , #defined_enemy_params
	add hl , de
	pop de
	djnz _loop_rae
	ld a  , c
	ld (active_enemy_count) , a
	or a
	pop hl
	pop de
	pop bc
ret

;;===============================================================================
;; FUNCTION COUNT_ACTIVE_ENEMIES_ASM
;; Output Parameters: A = Number of active enemies (Z flag set if 0)
;;===============================================================================
count_active_enemies_asm::
	ld hl , #all_defined_enemies
	ld de , #defined_enemy_params
	ld b  , #max_enemies_by_room
	ld c  , #0
_loop_count_active_enemies:
	ld a  , (hl)
	or a
	jr z , _next_count_active_enemy
	inc c
_next_count_active_enemy:
	add hl , de
	djnz _loop_count_active_enemies
	ld a  , c
	or a
ret

;;===============================================================================
;; FUNCTION SPAWN_PUZZLE_WAVE_ASM
;; Input: C = base_x, B = base_y
;; Spawns min(actual_level, max_enemies_by_room) enemies & locks room doors
;;===============================================================================
_PUZ_WAVE_OFFSETS:
	.db #0, #0, #-8, #0, #0, #-16

spawn_puzzle_wave_asm::
	push bc						;; Save (B=base_y, C=base_x)
	call reset_enemies_room_asm
	ld a  , #0xFF
	ld (enemy_dirty_mask) , a
	ld hl , #dirty_groups
	set 2 , (hl)
	ld hl , #actual_level
	ld a  , (hl)
	or a
	jr nz , _spw_lvl_nz
	ld a  , #1
_spw_lvl_nz:
	cp #3
	jr c  , _spw_cnt_ok
	ld a  , #3
_spw_cnt_ok:
	pop de						;; D = base_y, E = base_x
	ld b  , a					;; B = wave count (1..3)
	ld c  , #0					;; C = slot index
	ld hl , #all_defined_enemies
_loop_spw:
	push bc
	push de
	push hl
	push bc
	call cpct_getRandom_lcg_u8_asm
	pop bc
	and #3
	cp #3
	jr nz , _spw_type_ok
	ld a  , #ENEMY_ROBOT
_spw_type_ok:
	ld d  , a					;; D = enemy type
	add a
	ld hl , #ALL_ENEMY_SPRITES
	call get_indexed_ptr_asm
	ld e  , (hl)
	inc hl
	ld h  , (hl)
	ld l  , e
	ld e  , (hl)
	inc hl
	ld a  , (hl)
	pop hl						;; HL = all_defined_enemies[c]
	push hl
	ld (hl) , #1				;; active = 1
	inc hl
	ld (hl) , a					;; sprite hi
	inc hl
	ld (hl) , e					;; sprite lo
	inc hl
	ld (hl) , d					;; type
	inc hl
	ld (hl) , #0				;; state = 0
	;; Position from base + _PUZ_WAVE_OFFSETS[c]
	ld a  , c
	add a
	ld hl , #_PUZ_WAVE_OFFSETS
	call get_indexed_ptr_asm
	ld a  , (hl)
	inc hl
	ld b  , (hl)				;; A = dx, B = dy
	pop ix						;; IX = all_defined_enemies[c]
	pop de						;; D = base_y, E = base_x
	push de
	push ix
	add e
	cp #8
	jr nc , _spw_x_min_ok
	ld a  , #8
_spw_x_min_ok:
	cp #68
	jr c  , _spw_x_ok
	ld a  , #68
_spw_x_ok:
	ld e  , a
	ld a  , d
	add b
	cp #44
	jr nc , _spw_y_min_ok
	ld a  , #44
_spw_y_min_ok:
	cp #164
	jr c  , _spw_y_ok
	ld a  , #164
_spw_y_ok:
	ld d  , a
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , e
	ld 2(iy) , e
	ld 3(iy) , d
	ld 5(iy) , d
	ld a  , 3(ix)
	add a
	ld hl , #ALL_ENEMY_SIZE
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld 1(iy) , a
	inc hl
	ld a  , (hl)
	ld 4(iy) , a
	call _ensure_enemy_clear_of_map
	pop ix
	pop de
	pop bc
	push bc
	push de
	push ix
	call set_enemy_skills
	pop hl
	ld de , #defined_enemy_params
	add hl , de
	pop de
	pop bc
	inc c
	dec b
	jp nz , _loop_spw
	ld hl , #room_combat_locked
	ld (hl) , #1
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	call cpct_waitVSYNC_asm
	call draw_connection_room
	jp rebuild_active_enemies_asm
;;===============================================================================
;; FUNCTION PLAYER_ENEMIES_COLLISION_ASM
;;===============================================================================
player_enemies_collision_asm::
	ld hl , #player_damage_cooldown		;; HL = Player Damage Cooldown
	ld a , (hl)							;;  A = Value
	or a 								;; Active Flags
	ret nz 								;; Return if Cooldown != 0
	ld hl , #all_defined_enemies		;; HL = Pointer to All defined enemies
	ld  b , #max_enemies_by_room		;;  B = Max enemies by room Pointer
	ld  c , #0							;;  C = Array Position
_loop_player_enemies_collision:
	push bc 							;; Save BC Values
	push hl 							;; Save HL Values
	ld a , (hl) 						;; A = Active Enemy
	or a 								;; Active Flags
	jp z , _next_PE_collision
	call _is_burrower_intangible
	jp nz , _next_PE_collision
	push hl
	inc hl
	inc hl
	inc hl
	ld a , (hl)
	pop hl
	call get_enemy_archetype_asm
	inc hl
	inc hl
	inc hl
	inc hl
	bit 0 , (hl)						;; EFLAG_CONTACT_DMG
	jp z , _next_PE_collision
_pe_type_ok:
	call get_enemy_position 			;; HL = Position Enemy Pointer
	push hl 							;; Save HL Values
	pop  ix 							;; Recover HL Values into IX
	ld iy , #player_position			;; IY = Player Position
	call collision_entities_asm 		;; Check Collision
	or a 								;; Active Flags
	jp z , _next_PE_collision 			;; Jump if no collision
	pop hl 								;; Recover HL Values
	pop bc 								;; Recover BC Values
	push bc 							;; Save BC Values
	push hl 							;; Save HL Values
	call get_enemy_skills
	push hl 							;; Save HL Values
	pop  ix 							;; Recover HL Values into IX
	ld a , 4(ix)						;; E = Enemy Player
	neg 								;; A = -A
	ld e , a  							;; E = A
	ld a , #2 						    ;; A = Skills Position
	call player_add_skills_values_asm
	call set_damage_cooldown
	pop hl
	pop bc
	push bc
	push hl
	push hl
	inc hl
	inc hl
	inc hl
	ld a , (hl)
	pop hl
	call get_enemy_archetype_asm
	inc hl
	inc hl
	inc hl
	inc hl
	bit 2 , (hl)						;; EFLAG_NO_KNOCKBACK
	jp nz , _next_PE_collision
	call get_enemy_position
	push hl
	pop ix
	ld iy , #player_position
	ld b  , #6
	ld a  , 0(ix)
	cp 0(iy)
	jr nc , _kb_x_ok
	ld b  , #-6
_kb_x_ok:
	ld c  , #16
	ld a  , 3(ix)
	cp 3(iy)
	jr nc , _kb_y_ok
	ld c  , #-16
_kb_y_ok:
	push ix
	pop hl
	call move_entity_safe_asm
	pop hl
	pop bc
	push bc
	push hl
	or a
	jr nz , _kb_other_done
	call check_other_enemy_collision_asm
	or a
	jr z , _kb_other_done
	ld a , 2(iy)
	ld 0(iy) , a
	ld a , 5(iy)
	ld 3(iy) , a
_kb_other_done:
	push bc
	push hl
	ld a  , c
	ld hl , #enemy_stun_timer
	call simple_loop_inc_hl
	ld (hl) , #25
	pop hl
	pop bc
	push hl
	ld a  , c
	ld hl , #enemy_ai_timer
	call simple_loop_inc_hl
	ld (hl) , #35
	call cpct_getRandom_lcg_u8_asm
	and #states_filter
	pop ix
	ld 4(ix) , a
_next_PE_collision:
	ld a , #defined_enemy_params
	pop hl 								;; Recover HL Values
	call simple_loop_inc_hl
	pop bc 								;; Recover BC Values
	inc c
	dec b
	jp nz , _loop_player_enemies_collision
ret

;;===============================================================================
;; FUNCTION MINER_STATE_MACHINE
;; Input Parameters: 	IX = Defined Enemy Pointer, C = Array Index
;;===============================================================================
miner_state_machine:
	push bc
	ld a  , c
	ld hl , #enemy_stun_timer
	call simple_loop_inc_hl
	ld a  , (hl)
	or a
	jr z , _miner_not_stunned
	dec (hl)
	pop bc
	ret
_miner_not_stunned:
	pop bc
	push bc
	call get_enemy_skills
	pop bc
	push bc
	push hl
	call get_enemy_position
	pop iy
	ld a , 4(ix)
	ld bc , #0
	cp #ROBOT_RIGHT_STATE
	jr z , _m_right
	cp #ROBOT_UP_STATE
	jr z , _m_up
	cp #ROBOT_LEFT_STATE
	jr z , _m_left
_m_down:
	ld c , 1(iy)
	jr _m_move
_m_right:
	ld b , 0(iy)
	jr _m_move
_m_up:
	ld a , 1(iy)
	neg
	ld c , a
	jr _m_move
_m_left:
	ld a , 0(iy)
	neg
	ld b , a
_m_move:
	call move_entity_safe_asm
	pop bc
	or a
	jr nz , _m_check_stuck
	call check_other_enemy_collision_asm
	or a
	jr nz , _m_revert_pos
	push bc
	push ix
	push iy
	ld ix , #player_position
	call collision_entities_asm
	pop iy
	pop ix
	pop bc
	or a
	jr nz , _m_revert_pos
	call check_spike_collision_asm
	or a
	jr nz , _m_revert_pos
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	cp #65
	jr nc , _m_check_stuck		;; Grace period right after dropping own mine
	call check_mine_collision_asm
	or a
	jr z , _m_check_stuck
_m_revert_pos:
	ld a , 2(iy)
	ld 0(iy) , a
	ld a , 5(iy)
	ld 3(iy) , a
_m_check_stuck:
	ld a , 0(iy)
	cp 2(iy)
	jr nz , _m_check_timer
	ld a , 3(iy)
	cp 5(iy)
	jr z , _m_unstuck_dir
_m_check_timer:
	push bc
	ld a , c
	ld hl , #enemy_ai_timer
	call simple_loop_inc_hl
	ld a , (hl)
	or a
	jr z , _m_new_dir_hl
	dec (hl)
	pop bc
	jr _m_sprite_anim
_m_unstuck_dir:
	push bc
	ld a , c
	ld hl , #enemy_ai_timer
	call simple_loop_inc_hl
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #15
	add #20
	pop hl
	ld (hl) , a
	call cpct_getRandom_lcg_u8_asm
	and #1
	inc a						;; +1 or +2 (guaranteed different dir)
	add 4(ix)
	and #states_filter
	ld 4(ix) , a
	pop bc
	jr _m_sprite_anim
_m_new_dir:
	push bc
	ld a , c
	ld hl , #enemy_ai_timer
	call simple_loop_inc_hl
_m_new_dir_hl:
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #31
	add #20
	pop hl
	ld (hl) , a
	call cpct_getRandom_lcg_u8_asm
	and #states_filter
	ld 4(ix) , a
	pop bc
_m_sprite_anim:
	push bc
	ld a , c
	ld hl , #enemy_ai_timer
	call simple_loop_inc_hl
	ld a , (hl)
	and #4
	jr nz , _m_spr1
	ld hl , #Tradams_miner_0
	jr _m_spr_set
_m_spr1:
	ld hl , #Tradams_miner_1
_m_spr_set:
	ld 1(ix) , h
	ld 2(ix) , l
	pop bc
	ld a , c
	ld hl , #enemy_attack_timer
	call simple_loop_inc_hl
	ld a , (hl)
	or a
	jr z , _m_drop_mine
	dec (hl)
	ret
_m_drop_mine:
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #31
	add #75
	pop hl
	ld (hl) , a
	call spawn_enemy_mine_asm
ret

;;===============================================================================
;; FUNCTION TURRET_STATE_MACHINE
;; Input Parameters: 	IX = Defined Enemy Pointer, C = Array Index
;;===============================================================================
turret_state_machine:
	push bc
	ld a  , c
	ld hl , #enemy_stun_timer
	call simple_loop_inc_hl
	ld a  , (hl)
	or a
	jr z , _t_not_stunned
	dec (hl)
	pop bc
	ret
_t_not_stunned:
	pop bc
	push bc
	ld a  , c
	ld hl , #enemy_attack_timer
	call simple_loop_inc_hl
	ld a  , (hl)
	or a
	jr z , _t_fire
	dec (hl)
	pop bc
	ret
_t_fire:
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #31
	add #55
	pop hl
	ld (hl) , a
	pop bc
	call get_enemy_position
	push hl
	pop iy
	call aim_at_player_asm
	call spawn_enemy_bullet_asm
ret

;;===============================================================================
;; FUNCTION AIM_AT_PLAYER_ASM
;; Input: IY = enemy TEntity | Output: A = direction (0=D, 1=U, 2=R, 3=L)
;;===============================================================================
aim_at_player_asm:
	ld hl , #player_position
	ld a  , (hl)
	sub 0(iy)
	jr nc , _aim_dx_pos
	neg
_aim_dx_pos:
	ld d , a
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	sub 3(iy)
	jr nc , _aim_dy_pos
	neg
_aim_dy_pos:
	srl a
	srl a
	ld e , a
	ld a , d
	cp e
	jr c , _aim_y
_aim_x:
	ld hl , #player_position
	ld a  , (hl)
	cp 0(iy)
	jr c , _aim_left
	ld a , #2
	ret
_aim_left:
	ld a , #3
	ret
_aim_y:
	ld hl , #player_position
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	cp 3(iy)
	jr c , _aim_up
	ld a , #0
	ret
_aim_up:
	ld a , #1
ret

;;===============================================================================
;; FUNCTION CHECK_OTHER_ENEMY_COLLISION_ASM
;; Input: C = self index, IY = self TEntity
;; Output: A = 1 (NZ) if colliding with another active enemy, 0 (Z) otherwise
;; Preserves: BC, DE, HL, IX, IY
;;===============================================================================
check_other_enemy_collision_asm:
	push bc
	push de
	push hl
	push ix
	push iy
	ld d  , c
	ld e  , #0
	ld b  , #max_enemies_by_room
	ld hl , #all_defined_enemies
_loop_chk_other_enemy:
	ld a  , e
	cp d
	jr z , _next_chk_other_enemy
	ld a  , (hl)
	or a
	jr z , _next_chk_other_enemy
	push bc
	push de
	push hl
	ld c  , e
	call get_enemy_position
	push hl
	pop ix
	push iy
	call collision_entities_asm
	pop iy
	pop hl
	pop de
	pop bc
	or a
	jr nz , _other_enemy_hit
_next_chk_other_enemy:
	push bc
	ld bc , #defined_enemy_params
	add hl , bc
	pop bc
	inc e
	djnz _loop_chk_other_enemy
	xor a
	jr _other_enemy_done
_other_enemy_hit:
	ld a , #1
	or a
_other_enemy_done:
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
	ret


;;===============================================================================
;; FUNCTION MINE_CHECK_ENEMY_CONTACT_ASM
;; Input: IY = Mine TEntity | Output: A = 1 if contact, 0 otherwise
;;===============================================================================
mine_check_enemy_contact_asm::
	ld hl , #all_defined_enemies
	ld b  , #max_enemies_by_room
	ld c  , #0
_loop_mine_contact:
	push bc
	push hl
	ld a  , (hl)
	or a
	jr z , _next_mine_contact
	call get_enemy_position
	push hl
	pop ix
	call collision_entities_asm
	or a
	jr z , _next_mine_contact
	pop hl
	pop bc
	ld a  , #1
	ret
_next_mine_contact:
	ld a  , #defined_enemy_params
	pop hl
	call simple_loop_inc_hl
	pop bc
	inc c
	djnz _loop_mine_contact
	xor a
ret

;;===============================================================================
;; FUNCTION CHECK_SOLID_ENEMY_COLLISION_ASM
;; Input: IY = TEntity | Output: A = 1 (NZ) if colliding with Turret/Minelayer, 0 (Z)
;; Preserves: IY
;;===============================================================================
check_solid_enemy_collision_asm::
	ld hl , #all_defined_enemies
	ld b  , #max_enemies_by_room
	ld c  , #0
_loop_solid_chk:
	push bc
	push hl
	ld a  , (hl)
	or a
	jr z , _next_solid_chk
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	pop hl
	call get_enemy_archetype_asm
	inc hl
	inc hl
	inc hl
	inc hl
	bit 1 , (hl)						;; EFLAG_SOLID
	jr z , _next_solid_chk
	call get_enemy_position
	push hl
	pop ix
	push iy
	call collision_entities_asm
	pop iy
	or a
	jr z , _next_solid_chk
	pop hl
	pop bc
	ld a  , #1
	or a
	ret
_next_solid_chk:
	ld a  , #defined_enemy_params
	pop hl
	call simple_loop_inc_hl
	pop bc
	inc c
	djnz _loop_solid_chk
	xor a
ret

;;===============================================================================
;; FUNCTION MINE_EXPLODE_DAMAGE_ASM
;; Input: IY = Mine TEntity
;;===============================================================================
mine_explode_damage_asm::
	ld hl , #all_defined_enemies
	ld b  , #max_enemies_by_room
	ld c  , #0
_loop_mine_dmg:
	push bc
	push hl
	ld a  , (hl)
	or a
	jr z , _next_mine_dmg
	call _is_burrower_intangible
	jr nz , _next_mine_dmg
	call _is_boss_armored
	jr nz , _next_mine_dmg
_mine_chk_dist:
	call get_enemy_position
	ld a  , (hl)            ;; X
	inc hl
	ld e  , (hl)            ;; W
	srl e                   ;; W/2
	add e                   ;; center X
	sub 0(iy)
	jr nc , _mx_pos
	neg
_mx_pos:
	sub e
	jr c  , _mx_hit
	cp #9
	jr nc , _next_mine_dmg
_mx_hit:
	inc hl                  ;; lastX
	inc hl                  ;; Y
	ld a  , (hl)
	inc hl                  ;; H
	ld e  , (hl)
	srl e                   ;; H/2
	add e                   ;; center Y
	sub 3(iy)
	jr nc , _my_pos
	neg
_my_pos:
	sub e
	jr c  , _my_hit
	cp #21
	jr nc , _next_mine_dmg
_my_hit:
	pop hl
	pop bc
	push bc
	push hl
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	pop hl
	cp #ENEMY_SNAKE_BODY
	jr nz , _mine_normal_dmg
	ld a  , #8
	call snake_damage_tail_asm
	jr _next_mine_dmg
_mine_normal_dmg:
	call get_enemy_skills
	push hl
	pop ix
	ld a  , 2(ix)
	sub #8
	ld 2(ix) , a
	pop hl
	pop bc
	push bc
	push hl
	ld a  , c
	ld hl , #enemy_hit_flash
	call simple_loop_inc_hl
	ld (hl) , #10
_next_mine_dmg:
	ld a  , #defined_enemy_params
	pop hl
	call simple_loop_inc_hl
	pop bc
	inc c
	dec b
	jp nz , _loop_mine_dmg
ret

;;===============================================================================
;; _MARK_ENEMY_C_DIRTY
;; Input: C = enemy index (0..3). Preserves AF, BC, DE, HL, IX, IY.
;;===============================================================================
_mark_enemy_c_dirty:
	push af
	push bc
	push hl
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	ld hl , #enemy_dirty_mask
	or (hl)
	ld (hl) , a
	ld hl , #dirty_groups
	set 2 , (hl)
	pop hl
	pop bc
	pop af
ret

;;===============================================================================
;; MARK_ENEMIES_DIRTY_IF_OVERLAP_ASM
;; Input: HL = cleaned TEntity (x, w, lx, y, h, ly). Preserves AF, BC, DE, HL, IX, IY.
;;===============================================================================
mark_enemies_dirty_if_overlap_asm::
	push af
	push bc
	push de
	push hl
	push ix
	push iy
	push hl
	pop ix                      ;; IX = cleaned TEntity
	ld hl , #all_defined_enemies
	ld b  , #max_enemies_by_room
	ld c  , #0
_med_loop:
	push bc
	push hl
	ld a  , (hl)
	or a
	jr z  , _med_next
	call get_enemy_position
	push hl
	pop iy                      ;; IY = enemy TEntity
	;; X overlap: lx < ex+ew && ex < lx+w
	ld a  , 0(iy)
	add 1(iy)
	dec a
	cp 2(ix)
	jr c  , _med_next
	ld a  , 2(ix)
	add 1(ix)
	dec a
	cp 0(iy)
	jr c  , _med_next
	;; Y overlap: ly < ey+eh && ey < ly+h
	ld a  , 3(iy)
	add 4(iy)
	dec a
	cp 5(ix)
	jr c  , _med_next
	ld a  , 5(ix)
	add 4(ix)
	dec a
	cp 3(iy)
	jr c  , _med_next
	call _mark_enemy_c_dirty
_med_next:
	pop hl
	ld de , #defined_enemy_params
	add hl , de
	pop bc
	inc c
	djnz _med_loop
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
	pop af
ret

_call_de:
	push de
ret

;;===============================================================================
;; GET_ENEMY_ARCHETYPE_ASM
;; Input: A = enemy type (0..3). Output: HL = &ENEMY_ARCHETYPES[A].
;; Preserves: BC, DE, IX, IY
;;===============================================================================
get_enemy_archetype_asm::
	add a
	add a
	add a
	ld hl , #ENEMY_ARCHETYPES
	jp get_indexed_ptr_asm

;;===============================================================================
;; APPLY_ENEMY_VARIANT_ASM
;; Input: C = enemy slot (0..7), A = variant bitmask. Preserves: BC, IX
;;===============================================================================
apply_enemy_variant_asm::
	push bc
	ld b  , #0
	ld hl , #enemy_variant_mask
	add hl , bc
	ld (hl) , a
	push af
	call get_enemy_skills
	push hl
	pop iy
	pop af
	bit 0 , a                   ;; EVAR_OVERCLOCK: +1 X/Y speed
	jr z  , _aev_armor
	inc 0(iy)
	inc 1(iy)
_aev_armor:
	bit 1 , a                   ;; EVAR_ARMORED: +4 HP / MaxHP
	jr z  , _aev_dmg
	push af
	ld a  , 2(iy)
	add #4
	ld 2(iy) , a
	ld 3(iy) , a
	pop af
_aev_dmg:
	bit 2 , a                   ;; EVAR_OVERDRIVE: +1 contact damage
	jr z  , _aev_done
	inc 4(iy)
_aev_done:
	pop bc
	ret

_is_enemy_hidden:
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	pop hl
	cp #ENEMY_BURROWER
	jr z  , _ieh_chk
	xor a
ret
_ieh_chk:
	ld a  , (burrower_hidden)
	or a
ret

;; Returns A != 0 (NZ) when Burrower is underground (hidden), diving (1), or telegraphing (3).
_is_burrower_intangible:
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	pop hl
	cp #ENEMY_BURROWER
	jr z  , _ibi_chk
	xor a
ret
_ibi_chk:
	ld a  , (burrower_hidden)
	or a
	ret nz
	ld a  , (burrower_phase)
	cp #1
	jr z  , _ibi_yes
	cp #3
	jr z  , _ibi_yes
	xor a
ret
_ibi_yes:
	ld a  , #1
	or a
ret

_is_boss_armored:
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	pop hl
	cp #ENEMY_JUMPER
	jr z  , _iba_jumper
	cp #ENEMY_BURROWER
	jr z  , _iba_burrower
	cp #ENEMY_SNAKE_HEAD
	jr z  , _iba_always
	xor a
ret
_iba_always:
	ld a  , #1
	or a
ret
_iba_jumper:
	ld a  , (jumper_tired)
	xor #1
ret
_iba_burrower:
	ld a  , (burrower_stunned)
	xor #1
ret
