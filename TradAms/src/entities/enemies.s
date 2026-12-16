
.area _DATA

MINER_WIDTH = #2
MINER_HEIGHT = #8
ROBOT_WIDTH = #4
ROBOT_HEIGHT = #16
TURRET_WIDTH = #3
TURRET_HEIGHT = #12
CHARGER_WIDTH = #4
CHARGER_HEIGHT = #12
SENTINEL_WIDTH = #4
SENTINEL_HEIGHT = #12
HOPPER_WIDTH = #3
HOPPER_HEIGHT = #12
MOLE_WIDTH = #3
MOLE_HEIGHT = #12

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================
;;Tile id_Tradams_miner: 8x8 pixels, 2x8 bytes.

.globl ENEMY_BOMBER_SPRITE
.globl ENEMY_ROBOT_SPRITE
.globl ENEMY_TURRET_SPRITE
.globl ENEMY_CHARGER_SPRITE
.globl ENEMY_SENTINEL_SPRITE
.globl ALL_ENEMY_SIZE
.globl ALL_ENEMY_SPRITES
.globl Tradams_Robot_0
.globl Tradams_Robot_1
.globl Tradams_Robot_2
.globl Tradams_Robot_3
.globl Tradams_Turret_0
.globl Tradams_Turret_1
.globl Tradams_Turret_2
.globl Tradams_Turret_3
.globl Tradams_Charger_0
.globl Tradams_Charger_1
.globl Tradams_Sentinel_0
.globl Tradams_Sentinel_1
.globl ENEMY_HOPPER_SPRITE
.globl ENEMY_MOLE_SPRITE
.globl Tradams_Hopper_0
.globl Tradams_Hopper_1
.globl Tradams_Mole_0
.globl Tradams_Mole_1
.globl Tradams_Mole_2
.globl enemy_hidden_mask
.globl enemy_phase
.globl enemy_subcount
.globl ai_check_stun_asm
.globl ai_axis_step_asm
.globl ai_clamp_target_to_room_asm
.globl ai_burst_exhaust_advance_asm
.globl ai_set_hidden_slot_asm
.globl ai_clear_hidden_slot_asm
.globl ai_is_slot_hidden_asm
.globl ai_step_snake_patrol_asm
.globl init_enemy_sprites_asm
.globl Tradams_miner_0
.globl Tradams_miner_1
.globl max_attack_into_screen_asm
.globl entity_attack_param_asm
.globl spawn_enemy_bullet_asm
.globl spawn_enemy_mine_asm
.globl is_dir_wall_blocked_asm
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
.globl overlord_state_machine
.globl overlord_on_death_asm
.globl OVERLORD_SPRITE_SHIELD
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
ENEMY_OVERLORD   = #7
ENEMY_CHARGER    = #8
ENEMY_SENTINEL   = #9
ENEMY_HOPPER     = #10
ENEMY_MOLE       = #11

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
_dae_draw_count::    .db #0
_ai_stagger_mask:    .db #1
room_combat_locked:: .db #0
enemy_hit_flash::  .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_ai_timer::   .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_stun_timer:: .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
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

	.db #12 , #48
	.dw overlord_state_machine
	.db #0x0D , #0
	.dw OVERLORD_SPRITE_SHIELD

	.db #CHARGER_WIDTH , #CHARGER_HEIGHT
	.dw charger_state_machine
	.db #EFLAG_CONTACT_DMG , #0
	.dw ENEMY_CHARGER_SPRITE

	.db #SENTINEL_WIDTH , #SENTINEL_HEIGHT
	.dw sentinel_state_machine
	.db #EFLAG_CONTACT_DMG , #1
	.dw ENEMY_SENTINEL_SPRITE

	.db #HOPPER_WIDTH , #HOPPER_HEIGHT
	.dw hopper_state_machine
	.db #EFLAG_CONTACT_DMG , #0
	.dw ENEMY_HOPPER_SPRITE

	.db #MOLE_WIDTH , #MOLE_HEIGHT
	.dw mole_state_machine
	.db #EFLAG_CONTACT_DMG , #0
	.dw ENEMY_MOLE_SPRITE

COMMON_ENEMY_POOL:
	.db #ENEMY_BOMBER , #ENEMY_ROBOT , #ENEMY_ROBOT , #ENEMY_TURRET
	.db #ENEMY_CHARGER , #ENEMY_CHARGER , #ENEMY_SENTINEL , #ENEMY_SENTINEL
	.db #ENEMY_HOPPER , #ENEMY_HOPPER , #ENEMY_HOPPER , #ENEMY_MOLE
	.db #ENEMY_MOLE , #ENEMY_MOLE , #ENEMY_ROBOT , #ENEMY_TURRET

;; Default skills for Bloque C+ common enemy types 8..11 (8 bytes each: spX, spY, life, maxLife, dmg, spd, rng, fr)
enemy_skills_ext:
	.db #1 , #2 , #10 , #10 , #1 , #0 , #0  , #0   ;; 8:  ENEMY_CHARGER
	.db #1 , #2 , #8  , #8  , #1 , #1 , #10 , #6   ;; 9:  ENEMY_SENTINEL
	.db #1 , #2 , #8  , #8  , #1 , #0 , #0  , #0   ;; 10: ENEMY_HOPPER
	.db #1 , #2 , #6  , #6  , #1 , #0 , #0  , #0   ;; 11: ENEMY_MOLE

room_env_variant::   .db #0
enemy_variant_mask:: .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0

ENEMY_SPAWN_SLOTS:
	.db #12 , #54
	.db #60 , #54
	.db #12 , #150
	.db #60 , #150
	.db #24 , #72
	.db #50 , #72
	.db #24 , #134
	.db #50 , #134
_ser_spawn_idx: .db #0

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
	call cpct_getRandom_lcg_u8_asm
	and #7
	ld (_ser_spawn_idx) , a
	ld hl , #all_defined_enemies		;; HL = ALL DEFINED ENEMIES POINTER
	ld  c , #0							;;  C = Array Pos
_loop_enemies_room:
	push bc 							;; Save BC Values -------------------(0)
	push hl 							;; Save HL Values -------------------(1)
	call cpct_getRandom_lcg_u8_asm
	and #15
	ld hl , #COMMON_ENEMY_POOL
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld d  , a							;; D = Enemy Type (0,1,2,8,9)
	add a
	add a
	add a								;; A = Type * 8
	ld hl , #ENEMY_ARCHETYPES + 6
	call get_indexed_ptr_asm
	ld e  , (hl)
	inc hl
	ld b  , (hl)
	ld c  , e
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
	pop ix 								;; Recover HL into IX Values --------(1)
	ld a , 3(ix)						;; A = Enemy Type
	add a
	add a
	add a								;; A = Type * 8
	ld hl , #ENEMY_ARCHETYPES
	push ix 							;; Save IX Values -------------------(3)
	call get_indexed_ptr_asm
	ld a , (hl)							;; A = Enemy Width
	inc hl 								;; Next Enemy Size Value
	ld 1(iy) , a 						;; Enemy Width = A
	ld a , (hl)							;; A = Enemy Height
	ld 4(iy) , a 						;; Enemy Height = A
	pop ix 								;; Recover HL Values INTO IX --------(3)
	push ix
	call _pick_precalc_spawn_slot
	call nz , _ensure_enemy_clear_of_map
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

;; Input: IY = enemy position, C = slot index | Output: Z if slot placed, NZ if all 8 busy
_pick_precalc_spawn_slot:
	ld a  , (_ser_spawn_idx)
	ld d  , a						;; D = current candidate slot (0..7)
	ld b  , #8						;; try all 8 precalculated slots
_ppss_loop:
	ld a  , d
	add a							;; A = slot * 2
	ld hl , #ENEMY_SPAWN_SLOTS
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld 0(iy) , a
	ld 2(iy) , a
	inc hl
	ld a  , (hl)
	ld 3(iy) , a
	ld 5(iy) , a
	dec 5(iy)
	push bc
	push de
	push iy
	call _check_enemy_spawn_conflict
	pop iy
	pop de
	pop bc
	or a
	jr z  , _ppss_found
	ld a  , d
	inc a
	and #7
	ld d  , a
	djnz _ppss_loop
	ld a  , #1
	or a
ret
_ppss_found:
	ld a  , d
	inc a
	and #7
	ld (_ser_spawn_idx) , a
	xor a
ret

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
	;; Never spawn an enemy on top of or adjacent to the player's entry door
	ld a  , 0(iy)
	ld hl , #player_position
	sub (hl)
	jr nc , _cesc_px_ok
	neg
_cesc_px_ok:
	cp #16
	jr nc , _cesc_player_ok
	ld a  , 3(iy)
	ld hl , #player_position + 3
	sub (hl)
	jr nc , _cesc_py_ok
	neg
_cesc_py_ok:
	cp #36
	jr nc , _cesc_player_ok
	ld a  , #1
	or a
	ret
_cesc_player_ok:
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
	ld a  , c
	cp #8
	jr nc , _geds_ext
	add a
	add a
	add a
	ld hl , #enemy_skills
	jp get_indexed_ptr_asm
_geds_ext:
	sub #8
	add a
	add a
	add a
	ld hl , #enemy_skills_ext
	jp get_indexed_ptr_asm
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
	call ai_is_slot_hidden_asm
	jr  nz , _rpo_next
	call get_enemy_position
	push hl
	pop iy
	ld  ix , #player_position
	call collision_entities_asm
	or  a
	jr  z , _rpo_next
	call _mark_enemy_c_dirty
	ld  a , #1
	ld  (player_dirty_after) , a
_rpo_next:
	pop bc
	inc c
	djnz _rpo_loop
	ld  a , (player_dirty_after)
	or  a
	jr  nz , _rpo_force_draw
	xor a
	ld  (frame_redraw_dirty) , a
ret
_rpo_force_draw:
	xor a
	ld  (player_dirty_after) , a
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
	jp z , _next_clean_moved_e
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
	;; If Burrower or Mole is hidden underground, do not draw or mark dirty
	call ai_is_slot_hidden_asm
	jr nz , _next_clean_moved_e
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
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_HEAD
	jr z  , _cme_fast_draw
	cp #ENEMY_SNAKE_BODY
	jr z  , _cme_fast_draw
	call check_other_enemy_collision_asm
	or a
	jr z  , _cme_fast_draw
	call _dirty_overlapped_enemies_asm
	jr _cme_defer_dirty
_cme_fast_draw:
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
	dec b
	jp nz , _loop_clean_moved_e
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
	ld a  , (enemy_hidden_mask)
	and (hl)
	jr nz , _dae_col_next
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
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_HEAD
	jr nc , _dse_fast_draw
	call check_other_enemy_collision_asm
	or a
	jr nz , _use_masked_e
_dse_fast_draw:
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
	ld d  , a
	ld a  , (active_enemy_count)
	or a
	ret z
	push ix
	push iy
	ld b  , a
	ld hl , #active_enemy_list
_loop_mine_front:
	ld c  , (hl)
	push bc
	push de
	push hl
	call get_enemy_position
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	add #8
	cp d
	jr c , _mine_is_front
	pop hl
	inc hl
	pop de
	pop bc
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
	call ai_clear_hidden_slot_asm
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	ld (hl) , #0						;; active = 0
	inc hl
	inc hl
	inc hl
	ld a  , (hl)						;; A = enemy type
	cp #ENEMY_OVERLORD
	jr nz , _de_not_overlord
	push bc
	call overlord_on_death_asm
	pop bc
_de_not_overlord:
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
	call ai_check_stun_asm
	ret nz
	push bc 					;; Save C ----------------------(S1)
	call ai_step_snake_patrol_asm
	pop bc
	or a
	jr nz , _robot_check_stuck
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
	jp update_sprite_value
_ai_unstuck_dir:
	ld a , c
	ld hl , #enemy_stun_timer
	call get_indexed_ptr_asm
	ld (hl) , #6				;; brief pause so colliding robots separate cleanly
	ld a , c
	ld hl , #enemy_ai_timer
	call get_indexed_ptr_asm
	push bc
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #15
	add #20
	pop hl
	ld (hl) , a
	call cpct_getRandom_lcg_u8_asm
	pop bc
	and #1
	inc a						;; +1 or +2 (guaranteed different dir)
	add 4(ix)
	and #states_filter
	ld 4(ix) , a
	jp update_sprite_value
_ai_choose_dir:
	ld a , c
	ld hl , #enemy_ai_timer
	call get_indexed_ptr_asm
_ai_choose_dir_hl:
	push bc
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #31
	add #25
	pop hl
	ld (hl) , a
	call cpct_getRandom_lcg_u8_asm
	pop bc
	and #7
	cp #3
	jr c , _ai_flank_random
_ai_smart_chase:
	push bc
	call get_enemy_position
	push hl
	pop iy
	call _robot_pick_snake_dir
	pop bc
	jr update_sprite_value
_ai_flank_random:
	push bc
	call cpct_getRandom_lcg_u8_asm
	pop bc
	and #states_filter
	ld 4(ix) , a
	jr update_sprite_value

;; Input: A = robot state | Output: A = dir (0=DOWN, 1=UP, 2=RIGHT, 3=LEFT)
_robot_state_to_dir::
	push hl
	push bc
	ld hl , #DIR_TO_ROBOT_STATE
	ld b  , #4
	ld c  , #0
_rstd_loop:
	cp (hl)
	jr z  , _rstd_found
	inc hl
	inc c
	djnz _rstd_loop
	ld c  , #0
_rstd_found:
	ld a  , c
	pop bc
	pop hl
ret

;; Snake-style wall-safe steering toward player_position.
;; Input: IY = enemy position, IX = all_defined_enemies[c]
_robot_pick_snake_dir::
	ld a  , (player_position)
	sub 0(iy)
	jr c  , _rpsd_left
	ld c  , #2						;; RIGHT
	jr _rpsd_y
_rpsd_left:
	ld c  , #3						;; LEFT
	neg
_rpsd_y:
	ld d  , a						;; D = |dx|
	ld a  , (player_position + 3)
	sub 3(iy)
	jr c  , _rpsd_up
	ld b  , #0						;; DOWN
	jr _rpsd_cmp
_rpsd_up:
	ld b  , #1						;; UP
	neg
_rpsd_cmp:
	srl a							;; scale dy/2 vs dx
	cp d
	jr c  , _rpsd_horiz
	ld a  , b
	ld e  , c
	jr _rpsd_try
_rpsd_horiz:
	ld a  , c
	ld e  , b
_rpsd_try:
	call is_dir_wall_blocked_asm
	jr nz , _rpsd_commit
	ld a  , e
	call is_dir_wall_blocked_asm
	jr nz , _rpsd_commit
	ld b  , #4
	ld c  , #0
_rpsd_any:
	ld a  , c
	call is_dir_wall_blocked_asm
	jr nz , _rpsd_commit
	inc c
	djnz _rpsd_any
	xor a
_rpsd_commit:
	ld hl , #DIR_TO_ROBOT_STATE
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld 4(ix) , a
ret
update_sprite_value:
	ld a  , (enemy_ai_tick)
	and #4
	ld hl , #Tradams_Robot_0
	jr z  , _assign_new_sprite
	ld hl , #Tradams_Robot_1
_assign_new_sprite:
	jr _set_enemy_sprite_cleanly

;; Input: HL = new sprite, IX = all_defined_enemies[c], C = enemy slot.
;; Cleans VRAM if stationary so transparent pixels leave zero ghosting.
set_enemy_sprite_cleanly_asm::
_set_enemy_sprite_cleanly:
	ld a  , 1(ix)
	cp h
	jr nz , _sesc_changed
	ld a  , 2(ix)
	cp l
	ret z
_sesc_changed:
	ld 1(ix) , h
	ld 2(ix) , l
	push bc
	push ix
	call get_enemy_position
	push hl
	call check_sprite_draw
	pop hl
	jr nz , _sesc_moved
	call clean_last_position_entity
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
_sesc_moved:
	pop ix
	pop bc
	jp _mark_enemy_c_dirty
;;===============================================================================
;; FUNCTION RESET_ENEMIES_ROOM
;;===============================================================================
reset_enemies_room_asm::
	call init_enemy_sprites_asm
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
	ld b  , #32
_loop_reset_flash:
	ld (hl) , #0
	inc hl
	djnz _loop_reset_flash
	ld hl , #enemy_variant_mask
	ld b  , #8
_loop_reset_var:
	ld (hl) , #0
	inc hl
	djnz _loop_reset_var
	ld hl , #enemy_phase
	ld b  , #16
_loop_reset_ai_mod:
	ld (hl) , #0
	inc hl
	djnz _loop_reset_ai_mod
	xor a
	ld (enemy_hidden_mask) , a
	ld (enemy_dirty_mask) , a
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
	and #15
	ld hl , #COMMON_ENEMY_POOL
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld d  , a					;; D = enemy type
	add a
	add a
	add a
	ld hl , #ENEMY_ARCHETYPES + 6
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
	add a
	add a
	ld hl , #ENEMY_ARCHETYPES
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
	call _set_enemy_sprite_cleanly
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
turret_state_machine::
	call ai_check_stun_asm
	ret nz
	push bc
	call get_enemy_position
	push hl
	pop iy
	call aim_at_player_asm			;; A = dir toward player (0..3)
	pop bc
	cp 4(ix)
	jr z , _t_dir_ok
	ld 4(ix) , a
	add a
	ld hl , #ENEMY_TURRET_SPRITE
	call get_indexed_ptr_asm
	ld e  , (hl)
	inc hl
	ld h  , (hl)
	ld l  , e
	push bc
	call _set_enemy_sprite_cleanly
	pop bc
_t_dir_ok:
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
;; FUNCTION CHARGER_STATE_MACHINE (Bloque C - ENEMY_CHARGER = 8)
;;===============================================================================
;; Phase timer in enemy_attack_timer[c]:
;;   > 20: idle / telegraph (at 20, aims at player & locks 4(ix))
;;   1..20: fast cardinal dash; resets to 65 on wall/obstacle or timeout
charger_state_machine::
	call ai_check_stun_asm
	ret nz
	push bc
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z , _csm_reset_timer
	dec (hl)
	ld a  , (hl)
	cp #20
	jr z , _csm_lock_aim
	jr c , _csm_do_dash
	;; Telegraph / cooldown (> 20): pulse sprite when <= 30
	cp #31
	ld hl , #Tradams_Charger_0
	jr nc , _csm_set_idle_spr
	and #2
	jr z , _csm_set_idle_spr
	ld hl , #Tradams_Charger_1
_csm_set_idle_spr:
	pop bc
	jp _set_enemy_sprite_cleanly
_csm_reset_timer:
	ld (hl) , #65
	ld hl , #Tradams_Charger_0
	pop bc
	jp _set_enemy_sprite_cleanly
_csm_lock_aim:
	pop bc
	push bc
	call get_enemy_position
	push hl
	pop iy
	call aim_at_player_asm
	ld 4(ix) , a
	ld hl , #Tradams_Charger_1
	pop bc
	jp _set_enemy_sprite_cleanly
_csm_do_dash:
	pop bc
	push bc
	call get_enemy_position
	push hl
	pop iy
	ld a  , 4(ix)					;; 0=D, 1=U, 2=R, 3=L
	call is_dir_wall_blocked_asm
	jr z , _csm_hit_wall
	ld bc , #0
	ld a  , 4(ix)
	or a
	jr nz , _csm_not_d
	ld c  , #4
	jr _csm_move
_csm_not_d:
	dec a
	jr nz , _csm_not_u
	ld c  , #-4
	jr _csm_move
_csm_not_u:
	dec a
	jr nz , _csm_left
	ld b  , #2
	jr _csm_move
_csm_left:
	ld b  , #-2
_csm_move:
	call move_entity_safe_asm
	or a
	jr nz , _csm_hit_wall
	ld hl , #Tradams_Charger_1
	pop bc
	jp _set_enemy_sprite_cleanly
_csm_hit_wall:
	pop bc
	push bc
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld (hl) , #65
	ld hl , #Tradams_Charger_0
	pop bc
	jp _set_enemy_sprite_cleanly

;;===============================================================================
;; FUNCTION SENTINEL_STATE_MACHINE (Bloque C - ENEMY_SENTINEL = 9)
;;===============================================================================
;; Reuses Snake wall-safe patrol steering + periodic aimed bullet fire
sentinel_state_machine::
	call ai_check_stun_asm
	ret nz
	push bc
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr nz , _ssm_tick_move
	ld (hl) , #85
	pop bc
	push bc
	call get_enemy_position
	push hl
	pop iy
	call aim_at_player_asm
	call spawn_enemy_bullet_asm
	jr _ssm_after_fire
_ssm_tick_move:
	dec (hl)
_ssm_after_fire:
	pop bc
	call ai_step_snake_patrol_asm
	ld a  , 0(iy)
	cp 2(iy)
	jr nz , _ssm_anim
	ld a  , 3(iy)
	cp 5(iy)
	jr nz , _ssm_anim
	;; Unstuck on obstacle
	push bc
	call _robot_pick_snake_dir
	pop bc
_ssm_anim:
	ld a  , (enemy_ai_tick)
	and #4
	ld hl , #Tradams_Sentinel_0
	jr z  , _ssm_spr
	ld hl , #Tradams_Sentinel_1
_ssm_spr:
	jp _set_enemy_sprite_cleanly

;;===============================================================================
;; FUNCTION HOPPER_STATE_MACHINE (ENEMY_HOPPER = 10 — Modular Jumper Pattern)
;;===============================================================================
;; Reuses ai_check_stun_asm, ai_axis_step_asm, ai_burst_exhaust_advance_asm
;; Phases in enemy_phase[c]: 0=CROUCH, 1=LEAP (3x), 2=TIRED (vulnerable)
hopper_state_machine::
	call ai_check_stun_asm
	ret nz
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld a  , (hl)
	cp #1
	jr z  , _hsm_leap
	cp #2
	jp z  , _hsm_tired
_hsm_crouch:
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _hsm_start_leap
	dec (hl)
	ret
_hsm_start_leap:
	ld (hl) , #6					;; leap duration = 6 ticks
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #1
	ret
_hsm_leap:
	push bc
	call get_enemy_position
	push hl
	pop iy
	ld a  , (player_position)
	ld d  , 0(iy)
	ld e  , #2
	call ai_axis_step_asm
	ld b  , a
	ld a  , (player_position + 3)
	ld d  , 3(iy)
	ld e  , #6
	call ai_axis_step_asm
	ld c  , a
	or b
	jr z  , _hsm_leap_end
	push iy
	pop hl
	call move_entity_safe_asm
	pop bc
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _hsm_leap_end_noc
	dec (hl)
	ret
_hsm_leap_end:
	pop bc
_hsm_leap_end_noc:
	ld a  , c
	ld hl , #enemy_subcount
	call get_indexed_ptr_asm
	ld b  , #3
	call ai_burst_exhaust_advance_asm
	jr z  , _hsm_enter_tired
	;; Back to crouch for next leap
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #0
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld (hl) , #10
	ret
_hsm_enter_tired:
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #2
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld (hl) , #35
	ld hl , #Tradams_Hopper_1
	jp _set_enemy_sprite_cleanly
_hsm_tired:
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _hsm_recover
	dec (hl)
	ret
_hsm_recover:
	ld (hl) , #10
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #0
	ld hl , #Tradams_Hopper_0
	jp _set_enemy_sprite_cleanly

;;===============================================================================
;; FUNCTION MOLE_STATE_MACHINE (ENEMY_MOLE = 11 — Modular Burrower Pattern)
;;===============================================================================
;; Reuses ai_check_stun_asm, ai_clamp_target_to_room_asm, ai_set/clear_hidden_slot_asm
;; Phases in enemy_phase[c]: 0=EMERGED, 1=UNDERGROUND (hidden), 2=TELEGRAPH
mole_state_machine::
	call ai_check_stun_asm
	ret nz
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld a  , (hl)
	cp #1
	jr z  , _msm_under
	cp #2
	jp z  , _msm_telegraph
_msm_emerged:
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _msm_dive
	dec (hl)
	ld a  , (hl)
	cp #7
	jr c  , _msm_dive_windup
	ld a  , (enemy_ai_tick)
	and #4
	ld hl , #Tradams_Mole_0
	jr z  , _msm_emerged_spr
	ld hl , #Tradams_Mole_2
_msm_emerged_spr:
	jp _set_enemy_sprite_cleanly
_msm_dive_windup:
	ld hl , #Tradams_Mole_1
	jp _set_enemy_sprite_cleanly
_msm_dive:
	ld (hl) , #20					;; underground ticks
	push bc
	call get_enemy_position
	call clean_last_position_entity
	pop bc
	call ai_set_hidden_slot_asm
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #1
	ret
_msm_under:
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _msm_surface_telegraph
	dec (hl)
	ret
_msm_surface_telegraph:
	ld (hl) , #18					;; telegraph ticks
	push bc
	ld b  , #0
	ld c  , #2
	ld d  , #72
	ld e  , #170
	call ai_clamp_target_to_room_asm	;; D = X, E = Y
	pop bc
	push bc
	push de
	call get_enemy_position
	push hl
	pop iy
	pop de
	ld 0(iy) , d
	ld 2(iy) , d
	ld 3(iy) , e
	ld 5(iy) , e
	push ix
	call check_obstacle_collision_asm
	or a
	call nz , _mole_avoid_obstacle
	pop ix
	pop bc
	call ai_clear_hidden_slot_asm
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #2
	ld hl , #Tradams_Mole_1
	ld 1(ix) , h
	ld 2(ix) , l
	jp _mark_enemy_c_dirty
_msm_telegraph:
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _msm_emerge
	dec (hl)
	ld a  , (hl)
	cp #5
	ret nc
	and #2
	ld hl , #Tradams_Mole_1
	jr z  , _msm_tele_spr
	ld hl , #Tradams_Mole_2
_msm_tele_spr:
	jp _set_enemy_sprite_cleanly
_msm_emerge:
	ld (hl) , #30					;; emerged vulnerable ticks
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #0
	ld hl , #Tradams_Mole_0
	jp _set_enemy_sprite_cleanly

;; Input: IY = Mole TEntity. Nudges out of solid obstacles without player-proximity rejection.
_mole_avoid_obstacle:
	ld c  , 0(iy)
	ld b  , 3(iy)
	ld hl , #_ENEMY_NUDGE_OFFSETS
	ld e  , #8
_mao_loop:
	push bc
	push de
	ld a  , c
	add (hl)
	inc hl
	ld d  , a
	cp #4
	jr c  , _mao_next
	cp #73
	jr nc , _mao_next
	ld a  , b
	add (hl)
	cp #40
	jr c  , _mao_next
	cp #171
	jr nc , _mao_next
	ld 0(iy) , d
	ld 2(iy) , d
	ld 3(iy) , a
	ld 5(iy) , a
	push hl
	call check_obstacle_collision_asm
	pop hl
	or a
	jr z  , _mao_found
_mao_next:
	inc hl
	pop de
	pop bc
	dec e
	jr nz , _mao_loop
	ld 0(iy) , c
	ld 2(iy) , c
	ld 3(iy) , b
	ld 5(iy) , b
	ret
_mao_found:
	pop de
	pop bc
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
check_other_enemy_collision_asm::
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

;; Input: C = moved slot, IY = moved enemy TEntity.
;; Marks every overlapping active enemy slot dirty so stationary enemies repaint same-frame.
_dirty_overlapped_enemies_asm:
	push bc
	push de
	push hl
	push ix
	push iy
	ld d  , c
	ld e  , #0
	ld b  , #max_enemies_by_room
	ld hl , #all_defined_enemies
_loop_doe:
	ld a  , e
	cp d
	jr z  , _next_doe
	ld a  , (hl)
	or a
	jr z  , _next_doe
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
	jr z  , _next_doe
	push bc
	ld c  , e
	call _mark_enemy_c_dirty
	pop bc
_next_doe:
	push bc
	ld bc , #defined_enemy_params
	add hl , bc
	pop bc
	inc e
	djnz _loop_doe
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
	ret


;;===============================================================================
;; FUNCTION MINE_CHECK_ENEMY_CONTACT_ASM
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

;;===============================================================================
;; MARK_ENEMIES_DIRTY_FOR_FLOOR_MASK_ASM
;; Input: A = floor_heal_cur bitmask of repainted floor decorations.
;; Preserves: AF, BC, DE, HL, IX, IY.
;;===============================================================================
mark_enemies_dirty_for_floor_mask_asm::
	or a
	ret z
	push af
	ld a  , (active_enemy_count)
	or a
	jr z  , _medf_ret_af
	push bc
	push de
	push hl
	ld b  , a
	ld hl , #active_enemy_list
	;; Recover floor_mask from saved AF on stack: [HL_tmp][HL][DE][BC][AF]
	push hl
	ld hl , #9
	add hl , sp
	ld d  , (hl)					;; D = floor_mask (high byte of pushed AF)
	pop hl
_medf_loop:
	ld c  , (hl)					;; C = active slot index (0..7)
	push hl
	push bc
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld e  , (hl)					;; E = slot bitmask
	ld a  , (enemy_dirty_mask)
	and e
	jr nz , _medf_next				;; already dirty (e.g. moving Snake segments)
	ld a  , (enemy_hidden_mask)
	and e
	jr nz , _medf_next				;; hidden underground (Mole)
	call get_enemy_position
	call check_floor_decor_overlap_asm
	and d
	jr z  , _medf_next
	call _mark_enemy_c_dirty
_medf_next:
	pop bc
	pop hl
	inc hl
	djnz _medf_loop
	pop hl
	pop de
	pop bc
_medf_ret_af:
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

