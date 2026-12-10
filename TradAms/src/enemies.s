
.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================
;;Tile id_Tradams_miner: 8x8 pixels, 2x8 bytes.

MINER_WIDTH = #2
MINER_HEIGHT = #8

Tradams_miner_0::
	.db #0x11, #0x88
	.db #0x33, #0xcc
	.db #0x67, #0x6e
	.db #0xfd, #0xfb
	.db #0x77, #0xee
	.db #0x22, #0x44
	.db #0x55, #0xaa
	.db #0x88, #0x11


Tradams_miner_1::
	.db #0x11, #0x88
	.db #0x33, #0xcc
	.db #0x67, #0x6e
	.db #0xfd, #0xfb
	.db #0x77, #0xee
	.db #0x32, #0xc4
	.db #0x11, #0x88
	.db #0x00, #0x00

;; Tile id_Tradams_Robot_0: 16x16 pixels, 4x16 bytes.

ROBOT_WIDTH = #4
ROBOT_HEIGHT = #16

Tradams_Robot_0::
	.db #0x11, #0x00, #0x00, #0x88
	.db #0x00, #0x88, #0x11, #0x00
	.db #0x00, #0x44, #0x22, #0x00
	.db #0x11, #0xff, #0xff, #0x88
	.db #0x22, #0x77, #0xee, #0x44
	.db #0x44, #0xff, #0xff, #0x22
	.db #0x55, #0xe2, #0x74, #0xaa
	.db #0x76, #0xf1, #0xf8, #0xe6
	.db #0x55, #0xf2, #0xf4, #0xaa
	.db #0x44, #0xef, #0x7f, #0x22
	.db #0x55, #0xdd, #0xbb, #0xaa
	.db #0x55, #0xee, #0x77, #0xaa
	.db #0x55, #0x33, #0xcc, #0xaa
	.db #0x00, #0x88, #0x11, #0x00
	.db #0x00, #0x66, #0x66, #0x00
	.db #0x00, #0x77, #0xee, #0x00

Tradams_Robot_1::
	.db #0x11,#0x00,#0x00,#0x88
	.db #0x00,#0x88,#0x11,#0x00
	.db #0x00,#0x44,#0x22,#0x00
	.db #0x11,#0xff,#0xff,#0x88
	.db #0x22,#0x77,#0xee,#0x44
	.db #0x44,#0xcc,#0x33,#0x22
	.db #0x55,#0xee,#0x77,#0xaa
	.db #0x77,#0xff,#0xff,#0xee
	.db #0x55,#0xee,#0x77,#0xaa
	.db #0x44,#0xdd,#0xbb,#0x22
	.db #0x55,#0x22,#0x44,#0xaa
	.db #0x55,#0xdd,#0xbb,#0xaa
	.db #0x00,#0xbb,#0xdd,#0x00
	.db #0x00,#0x44,#0x22,#0x00
	.db #0x00,#0x66,#0x66,#0x00
	.db #0x00,#0x77,#0xee,#0x00


Tradams_Robot_2::
	.db #0x00,#0x44,#0x00,#0x00
	.db #0x00,#0x22,#0x00,#0x00
	.db #0x00,#0x11,#0x00,#0x00
	.db #0x00,#0xff,#0xcc,#0x00
	.db #0x11,#0x22,#0xaa,#0x00
	.db #0x30,#0xcc,#0x33,#0xcc
	.db #0x30,#0x99,#0xbb,#0x22
	.db #0x30,#0x99,#0xbb,#0xaa
	.db #0x10,#0x99,#0xbb,#0x66
	.db #0x01,#0x99,#0xbb,#0xaa
	.db #0x77,#0x99,#0x99,#0x22
	.db #0x77,#0x44,#0x11,#0xcc
	.db #0x77,#0xaa,#0x66,#0x00
	.db #0x33,#0x66,#0xcc,#0x00
	.db #0x00,#0x22,#0x88,#0x00
	.db #0x00,#0x33,#0x88,#0x00

Tradams_Robot_3::
	.db #0x00,#0x00,#0x22,#0x00
	.db #0x00,#0x00,#0x44,#0x00
	.db #0x00,#0x00,#0x88,#0x00
	.db #0x00,#0x33,#0xff,#0x00
	.db #0x00,#0x55,#0x44,#0x88
	.db #0x33,#0xcc,#0x33,#0xc0
	.db #0x44,#0xdd,#0x99,#0xc0
	.db #0x55,#0xdd,#0x99,#0xc0
	.db #0x66,#0xdd,#0x99,#0x80
	.db #0x55,#0xdd,#0x99,#0x08
	.db #0x44,#0x99,#0x99,#0xee
	.db #0x33,#0x88,#0x22,#0xee
	.db #0x00,#0x66,#0x55,#0xee
	.db #0x00,#0x33,#0x66,#0xcc
	.db #0x00,#0x11,#0x44,#0x00
	.db #0x00,#0x11,#0xcc,#0x00

.globl player_position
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
.globl player_position

.globl set_object_screen_asm
.globl cpct_getRandom_xsp40_u8_asm


TURRET_WIDTH = #4
TURRET_HEIGHT = #16

Tradams_Turret_0::
	.db #0x00, #0x66, #0x66, #0x00
	.db #0x00, #0xff, #0xff, #0x00
	.db #0x33, #0xff, #0xff, #0xcc
	.db #0x77, #0xe2, #0x47, #0xee
	.db #0xff, #0xc0, #0x03, #0xff
	.db #0xff, #0x88, #0x11, #0xff
	.db #0xee, #0xff, #0xff, #0x77
	.db #0xff, #0xff, #0xff, #0xff
	.db #0xff, #0xff, #0xff, #0xff
	.db #0xee, #0xff, #0xff, #0x77
	.db #0xff, #0x88, #0x11, #0xff
	.db #0xff, #0xc0, #0x03, #0xff
	.db #0x77, #0xe2, #0x47, #0xee
	.db #0x33, #0xff, #0xff, #0xcc
	.db #0x00, #0xff, #0xff, #0x00
	.db #0x00, #0x66, #0x66, #0x00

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
;;===============================================================================
;; ENEMIES VALUES
;;===============================================================================
ENEMY_BOMBER = #0
ENEMY_ROBOT  = #1
ENEMY_TURRET = #2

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
ENEMY_BOMBER_SPRITE: 
	.dw Tradams_miner_0 , Tradams_miner_1 , Tradams_miner_1 , Tradams_miner_0
ENEMY_ROBOT_SPRITE: 
	.dw Tradams_Robot_0 , Tradams_Robot_1 , Tradams_Robot_3 , Tradams_Robot_2

ENEMY_TURRET_SPRITE:
	.dw Tradams_Turret_0 , Tradams_Turret_0 , Tradams_Turret_0 , Tradams_Turret_0

ALL_ENEMY_SIZE:: .db #MINER_WIDTH , MINER_HEIGHT , ROBOT_WIDTH , ROBOT_HEIGHT , TURRET_WIDTH , TURRET_HEIGHT

ALL_ENEMY_SPRITES::
	.dw ENEMY_BOMBER_SPRITE , ENEMY_ROBOT_SPRITE , ENEMY_TURRET_SPRITE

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

max_enemies_by_room = #3

enemy_movement_turn: .db #0
enemy_ai_tick:       .db #0
miner_ai_tick:       .db #0
enemy_draw_order:    .db #0 , #1 , #2
room_combat_locked:: .db #0
enemy_hit_flash:   .db #0 , #0 , #0 , #0
enemy_ai_timer:    .db #0 , #0 , #0 , #0
enemy_stun_timer:  .db #0 , #0 , #0 , #0
enemy_attack_timer:.db #0 , #0 , #0 , #0
ENEMY_DROP_TABLE:  .db #0 , #1 , #2 , #3 , #4 , #4 , #5 , #1
DIR_TO_ROBOT_STATE:.db #ROBOT_DOWN_STATE , #ROBOT_UP_STATE , #ROBOT_RIGHT_STATE , #ROBOT_LEFT_STATE

.globl draw_sprite_masked_at_asm
.globl update_entity_position
.globl frame_redraw_dirty
.globl draw_connection_room
.globl cpct_waitVSYNC_asm

.area _CODE 

;;===============================================================================
;; DEFINED FUNCTIONS
;;===============================================================================
;; Vision ( 0 = DOWN , 1 = UP , 2 = RIGHT , 3 = LEFT)****
;;===============================================================================
;; FUNCTION SET_ENEMIES_ROOM @TODO
;;===============================================================================
set_enemies_room_asm::
	ld hl , #actual_level
	ld a , (hl)
	cp #max_enemies_by_room
	jp p , _max_enemies_by_p
_enemies_by_level:
	ld b , (hl)							;; B = Actual Level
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
	call check_obstacle_collision_asm
	or a
	jr z , _enemy_spawn_obs_ok
	ld 0(iy) , #38
	ld 2(iy) , #38
	ld 3(iy) , #96
	ld 5(iy) , #95
_enemy_spawn_obs_ok:
	pop ix
	pop bc 								;; Recover BC Values ----------------(0)
	push bc 							;; Save BC Values -------------------(4)
	push ix 							;; Save HL Values -------------------(5)
	call set_enemy_skills
	pop hl 								;; Recover HL Values ----------------(5)
	ld a,  #defined_enemy_params		;; A = Defined Enemy Params
	call simple_loop_inc_hl	
	pop bc 								;; Recover BC Values ----------------(4)
	inc c								;; Increment Array Pos
	dec b
	jp nz , _loop_enemies_room
	ld hl , #room_combat_locked
	ld (hl) , #1
ret

;;===============================================================================
;;===============================================================================
;; FUNCTION GET_ENEMY_SKILLS
;; Input Parameters : C = Array Pos
;; Output Parameters: HL = Array Pointer Position
;;===============================================================================
get_enemy_skills:
	ld hl , #number_of_skill_parameters
	ld  b , (hl)
	ld hl , #all_enemy_skills
	xor a
_loop_get_enemy_skills:
	add c
	ret z
	djnz _loop_get_enemy_skills
	call simple_loop_inc_hl
ret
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
get_enemy_position:
	ld a  , c
	add a
	add c
	add a
	ld hl , #all_enemy_position
	jp get_indexed_ptr_asm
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
	ld hl , #frame_redraw_dirty
	ld a  , (hl)
	or a
	jr nz , _dae_do_draw
	ld hl , #enemy_hit_flash
	ld b  , #max_enemies_by_room
_dae_chk_flash:
	ld a  , (hl)
	or a
	jr nz , _dae_do_draw
	inc hl
	djnz _dae_chk_flash
	ret
_dae_do_draw:
	ld hl , #enemy_draw_order
	ld (hl) , #0
	inc hl
	ld (hl) , #1
	inc hl
	ld (hl) , #2
	ld hl , #enemy_draw_order
	ld de , #enemy_draw_order + 1
	call _cmp_swap_enemies
	ld hl , #enemy_draw_order + 1
	ld de , #enemy_draw_order + 2
	call _cmp_swap_enemies
	ld hl , #enemy_draw_order
	ld de , #enemy_draw_order + 1
	call _cmp_swap_enemies
	ld b  , #max_enemies_by_room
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
	ld a  , 0(ix)
	or a
	jr z , _next_sorted_draw_e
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
	djnz _draw_sorted_enemies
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
	ld hl , #all_defined_enemies		;; HL = Pointer to All defined enemies
	ld  b , #max_enemies_by_room		;;  B = Max enemies by room Pointer
	ld  c , #0							;;  C = Array Position
_loop_enemies_bullet_collision:
	push bc 							;; Save BC Values -------------------(0)
	push hl 							;; Save HL Values -------------------(1)
	ld a , (hl)							;; A = Active Enemy
	or a 								;; Active Flags
	jp z , _next_enemy_to_evaluate
	call bullet_enemy_check_collision   ;; A = Collision && IY = Bullet Pointer
	jp z , _next_enemy_to_evaluate
	pop hl 								;; Recover HL -----------------------(1A)
	pop bc 								;; Recover BC Values ----------------(0A)
	push bc 							;; Save BC Values -------------------(2)
	push hl 							;; Save HL Values -------------------(3)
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
	ld a , #defined_enemy_params		;; Defined enemy params
	pop hl 								;; Recover HL Values ----------------(1B - 3)
	call simple_loop_inc_hl				;; Next HL Value
	pop bc 								;; Recover BC Values ----------------(0B - 2)
	inc c 								;; Increment C Value
	djnz _loop_enemies_bullet_collision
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
	ld hl , #enemy_ai_tick
	inc (hl)
	ld hl , #miner_ai_tick
	inc (hl)
	ld a  , (hl)
	cp #3
	jr c , _ticks_ready
	ld (hl) , #0
_ticks_ready:
	ld hl , #all_defined_enemies		;; HL = Pointer to All defined enemies
	ld  b , #max_enemies_by_room		;;  B = Max enemies by room Pointer
	ld  c , #0							;;  C = Array Position
_loop_enemies_update:
	push bc 							;; Save BC Values -------------------(0)
	push hl 							;; Save HL Values -------------------(1)
	ld a , (hl)							;; A = Enemy Active
	or a 								;; Active Flags
	jr z , _check_next_enemy
	push bc
	ld a  , c
	ld hl , #enemy_hit_flash
	call simple_loop_inc_hl
	ld a  , (hl)
	or a
	jr z , _no_flash_dec
	dec (hl)
_no_flash_dec:
	pop bc
	call get_enemy_skills
	push hl 							;; Save HL Values -------------------(2)
	pop ix 								;; Recover HL Values into IX --------(2)
	ld a , 2(ix)						;; A = Enemy Life
	or a 								;; Active Flags
	jr z , disable_enemy
	jp m , disable_enemy
_check_next_enemy_state:
	pop ix 								;; Recover IX Values ----------------(1)
	pop  bc 							;; Recover BC Values ----------------(0)
	push bc 							;; Save BC Values -------------------(A)
	push ix 							;; Save HL Values -------------------(3)
	ld a , 3(ix)
	cp #ENEMY_BOMBER
	jr z , _call_miner_sm
	ld hl , #enemy_ai_tick
	bit 0 , (hl)
	jr nz , _check_next_enemy
	cp #ENEMY_TURRET
	jr z , _call_turret_sm
	call robot_state_machine
	jr _check_next_enemy
_call_miner_sm:
	ld hl , #miner_ai_tick
	ld a  , (hl)
	or a
	jr nz , _check_next_enemy
	call miner_state_machine
	jr _check_next_enemy
_call_turret_sm:
	call turret_state_machine
_check_next_enemy:
	ld a , #defined_enemy_params		;; Defined enemy params
	pop  hl 							;; Recover HL Values ----------------(B - 3)
	call simple_loop_inc_hl
	pop bc 								;; Recover BC Values ----------------(4)
	inc c 								;; Incremente Array Position
	djnz _loop_enemies_update
ret
;;===============================================================================
;; FUNCTION DISABLE_ENEMY
;; Input Parameters: 	HL = Defined Enemy Pointer
;; 						 C = Array Pointer
;;===============================================================================
disable_enemy:
	pop  hl 							;; Recover HL Values ----------------(1A)
	pop bc 								;; Recover BC Values ----------------(0A)
	push bc 							;; Save BC Values -------------------(3)
	push hl 							;; Save HL Values -------------------(4)
	ld (hl) , #0						;; HL = 0
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	call get_enemy_position				;; HL = Get Enemy Position
	push hl 							;; Save HL Position
	pop ix 								;; Recover HL into IX
	call clean_last_position_entity

	call cpct_getRandom_xsp40_u8_asm	;; A = Random Number
	and #7
	ld hl , #ENEMY_DROP_TABLE
	call simple_loop_inc_hl
	ld a , (hl)
	or a
	jr z , _check_next_enemy
	ld d , a							;; D = Random ID Object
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
ret

;;===============================================================================
;; FUNCTION COUNT_ACTIVE_ENEMIES_ASM
;; Output Parameters: A = Number of active enemies (Z flag set if 0)
;;===============================================================================
count_active_enemies_asm::
	ld hl , #all_defined_enemies
	ld b  , #max_enemies_by_room
	ld c  , #0
_loop_count_active_enemies:
	ld a  , (hl)
	or a
	jr z , _next_count_active_enemy
	inc c
_next_count_active_enemy:
	push bc
	ld a  , #defined_enemy_params
	call simple_loop_inc_hl
	pop bc
	djnz _loop_count_active_enemies
	ld a  , c
	or a
ret

;;===============================================================================
;; FUNCTION SET_BOSS_ROOM_ASM
;;===============================================================================
set_boss_room_asm::
	ld hl , #all_defined_enemies
	ld (hl) , #1						;; Active Boss
	inc hl
	ld ix , #ENEMY_ROBOT_SPRITE
	ld a , 1(ix)
	ld (hl) , a
	inc hl
	ld a , 0(ix)
	ld (hl) , a
	inc hl
	ld (hl) , #ENEMY_ROBOT
	inc hl
	push hl
	call cpct_getRandom_lcg_u8_asm
	pop hl
	and #states_filter
	ld (hl) , a

	ld c , #0
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , #38						;; X Pos
	ld 1(iy) , #ROBOT_WIDTH				;; Width
	ld 2(iy) , #38						;; Last X
	ld 3(iy) , #84						;; Y Pos
	ld 4(iy) , #ROBOT_HEIGHT			;; Height
	ld 5(iy) , #83						;; Last Y

	ld c , #0
	call get_enemy_skills
	push hl
	pop iy
	ld 0(iy) , #2						;; X Speed
	ld 1(iy) , #3						;; Y Speed
	ld hl , #actual_level
	ld b  , (hl)
	ld a  , #12
	inc b
	dec b
	jr z , _boss_hp_ready
_boss_hp_loop:
	add #4
	cp #100
	jr c , _boss_hp_next
	ld a , #100
	jr _boss_hp_ready
_boss_hp_next:
	djnz _boss_hp_loop
_boss_hp_ready:
	ld 2(iy) , a						;; Life
	ld 3(iy) , a						;; Max Life
	ld 4(iy) , #2						;; Damage
	ld 5(iy) , #0						;; Fire Rate
	ld 6(iy) , #0						;; Bullet Speed
	ld 7(iy) , #0						;; Bullet Range

	ld hl , #room_combat_locked
	ld (hl) , #1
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
	ld hl , #actual_level
	ld a  , (hl)
	or a
	jr nz , _spw_lvl_nz
	ld a  , #1
_spw_lvl_nz:
	cp #max_enemies_by_room
	jr c  , _spw_cnt_ok
	ld a  , #max_enemies_by_room
_spw_cnt_ok:
	pop de						;; D = base_y, E = base_x
	ld b  , a					;; B = wave count (1..3)
	ld c  , #0					;; C = slot index
	ld hl , #all_defined_enemies
_loop_spw:
	push bc
	push de
	push hl
	call cpct_getRandom_lcg_u8_asm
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
ret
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
	push hl
	inc hl
	inc hl
	inc hl
	ld a , (hl)
	pop hl
	cp #ENEMY_ROBOT
	jp nz , _next_PE_collision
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
	cp #ENEMY_ROBOT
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
	call get_enemy_position
	ld a  , (hl)
	sub 0(iy)
	jr nc , _mx_pos
	neg
_mx_pos:
	cp #11
	jr nc , _next_mine_dmg
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	sub 3(iy)
	jr nc , _my_pos
	neg
_my_pos:
	cp #29
	jr nc , _next_mine_dmg
	pop hl
	pop bc
	push bc
	push hl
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