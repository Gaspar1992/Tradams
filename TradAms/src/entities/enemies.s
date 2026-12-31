;; ============================================================================
;; enemies.s - Enemy Definitions, Pools & Room Spawning
;;
;; Responsibilities:
;;   - Stores enemy archetype definitions (ENEMY_ARCHETYPES), common room
;;     spawn pools (COMMON_ENEMY_POOL), variant skill tables (enemy_skills_ext),
;;     and door-safe spawn coordinates (ENEMY_SPAWN_SLOTS).
;;   - Handles room initialization and wave management:
;;       * set_enemies_room_asm / reset_enemies_room_asm
;;       * rebuild_active_enemies_asm
;;       * spawn_puzzle_wave_asm
;;   - Provides archetype/variant lookup helpers (get_enemy_archetype_asm,
;;     get_enemy_def_ptr_asm, apply_enemy_variant_asm).
;;
;; Split Architecture:
;;   - enemies.s      : static tables, room spawn setup, archetype lookup.
;;   - enemy_render.s : clean erase/redraw, sprite updates, floor-mask dirtying.
;;   - enemy_ai.s     : per-archetype state machines and player aiming.
;; ============================================================================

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
.globl ENEMY_HOPPER_SPRITE
.globl ENEMY_MOLE_SPRITE
.globl enemy_hidden_mask
.globl enemy_drawn_mask
.globl enemy_phase
.globl init_enemy_sprites_asm
.globl miner_state_machine
.globl robot_state_machine
.globl turret_state_machine
.globl charger_state_machine
.globl sentinel_state_machine
.globl hopper_state_machine
.globl mole_state_machine
.globl check_obstacle_collision_asm
.globl get_indexed_ptr_asm

.globl cpct_getRandom_lcg_u8_asm
.globl player_position
.globl all_enemy_position
.globl all_enemy_skills
.globl enemy_skills
.globl simple_loop_inc_hl
.globl clean_last_position_entity
.globl collision_entities_asm
.globl number_of_skill_parameters
.globl actual_level
.globl jumper_state_machine
.globl burrower_state_machine
.globl burrower_hidden
.globl burrower_stunned
.globl dirty_groups
.globl JUMPER_SPRITE_NORMAL
.globl BURROWER_SPRITE_NORMAL
.globl snake_head_state_machine
.globl snake_body_state_machine
.globl SNAKE_SPRITE_HEAD
.globl SNAKE_SPRITE_BODY
.globl overlord_state_machine
.globl OVERLORD_SPRITE_SHIELD
;;===============================================================================
;; ENEMIES VALUES
;;===============================================================================
.include "src/entities/enemy_constants.inc"

ENEMY_TURRET     = #2
ENEMY_CHARGER    = #8
ENEMY_HOPPER     = #10

X_ENEMIES_POS = #0x3C
X_MIN_ENEMY_POS = #4

Y_MIN_ENEMY_POS = #40
Y_MAX_ENEMY_POS = #88

;; 					Vision ( 0 = DOWN , 1 = UP , 2 = RIGHT , 3 = LEFT)****
.macro defineEnemy name
    name'_enemy::
	name'_active: .db #0		;;(1)
    name'_sprite: .dw #0x0000	;;(2-3)
	name'_type:	  .db #0     	;;(4)
	name'_state:  .db #0		;;(5)
.endm

all_defined_enemies::
defineEnemy a
defineEnemy b
defineEnemy c
defineEnemy d
defineEnemy e
defineEnemy f
defineEnemy g
defineEnemy h

active_enemy_count:: .db #0
active_enemy_list::  .ds 8
active_enemy_mask::  .db #0
solid_enemy_mask::   .db #0
burrower_or_mole_mask:: .db #0
active_enemies_dirty:: .db #1

enemy_ai_tick::       .db #0
miner_ai_tick::       .db #0
enemy_draw_order::    .db #0 , #1 , #2 , #3 , #4 , #5 , #6 , #7
_dae_draw_count::    .db #0
_ai_stagger_mask::    .db #1
room_combat_locked:: .db #0
enemy_hit_flash::  .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_ai_timer::   .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_stun_timer:: .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_attack_timer::.db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_spawn_grace::.db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
enemy_dirty_mask:: .db #0xFF
enemy_clean_mask:: .db #0
enemy_masked_draw_mask:: .db #0
enemy_timers_mask::.db #0
enemy_stun_mask::  .db #0
ENEMY_BIT_MASKS::  .db #0x01 , #0x02 , #0x04 , #0x08 , #0x10 , #0x20 , #0x40 , #0x80
_dae_draw_mask::    .db #0
DIR_TO_ROBOT_STATE::.db #ROBOT_DOWN_STATE , #ROBOT_UP_STATE , #ROBOT_RIGHT_STATE , #ROBOT_LEFT_STATE
ROBOT_STATE_TO_DIR::.db #0 , #3 , #1 , #2

EFLAG_CONTACT_DMG   = #0x01
EFLAG_SOLID         = #0x02

EVAR_BREACHED  = #0x06

;; Flyweight enemy archetype contract (8 bytes per type: 0..11)
;; [0] width, [1] height, [2..3] ai_fn_ptr, [4] flags, [5] stagger_kind, [6..7] sprite_ptr
;; Note: enemy_ai.s inlines the stagger_kind == 1 check for ENEMY_BOMBER and ENEMY_SENTINEL.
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

;; 5 tier-indexed 8-byte common enemy pools (40 bytes total):
;; Tier 0 (lv 1-2):  basic Robots, Bombers, Turrets
;; Tier 1 (lv 3-4):  introduces Chargers and Hoppers
;; Tier 2 (lv 5-8):  full 7-archetype mix
;; Tier 3 (lv 9-12): heavy Charger, Sentinel, Hopper, Mole mix
;; Tier 4 (lv 13-16): elite Charger, Sentinel, Hopper, Mole mix
COMMON_ENEMY_POOLS::
	.db #ENEMY_BOMBER , #ENEMY_BOMBER , #ENEMY_ROBOT  , #ENEMY_ROBOT , #ENEMY_ROBOT  , #ENEMY_TURRET , #ENEMY_TURRET , #ENEMY_ROBOT
	.db #ENEMY_BOMBER , #ENEMY_ROBOT  , #ENEMY_ROBOT  , #ENEMY_TURRET , #ENEMY_CHARGER , #ENEMY_CHARGER , #ENEMY_HOPPER , #ENEMY_HOPPER
	.db #ENEMY_BOMBER , #ENEMY_ROBOT  , #ENEMY_TURRET , #ENEMY_CHARGER , #ENEMY_CHARGER , #ENEMY_SENTINEL , #ENEMY_HOPPER , #ENEMY_MOLE
	.db #ENEMY_TURRET , #ENEMY_CHARGER , #ENEMY_CHARGER , #ENEMY_SENTINEL , #ENEMY_SENTINEL , #ENEMY_HOPPER , #ENEMY_MOLE , #ENEMY_MOLE
	.db #ENEMY_CHARGER , #ENEMY_CHARGER , #ENEMY_SENTINEL , #ENEMY_SENTINEL , #ENEMY_HOPPER , #ENEMY_HOPPER , #ENEMY_MOLE , #ENEMY_MOLE

;; Tier scaling bonuses for common enemies (tiers 0..4)
TIER_ENEMY_HP_BONUS:  .db #0 , #2 , #4 , #6 , #10
TIER_ENEMY_SPD_BONUS: .db #0 , #0 , #0 , #1 , #1

;; Default skills for Bloque C+ common enemy types 8..11 (8 bytes each: spX, spY, life, maxLife, dmg, spd, rng, fr)
enemy_skills_ext:
	.db #1 , #2 , #10 , #10 , #1 , #0 , #0  , #0   ;; 8:  ENEMY_CHARGER
	.db #1 , #2 , #8  , #8  , #1 , #1 , #10 , #6   ;; 9:  ENEMY_SENTINEL
	.db #1 , #2 , #8  , #8  , #1 , #0 , #0  , #0   ;; 10: ENEMY_HOPPER
	.db #1 , #2 , #6  , #6  , #1 , #0 , #0  , #0   ;; 11: ENEMY_MOLE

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

.globl frame_redraw_dirty
.globl draw_connection_room
.globl cpct_waitVSYNC_asm
.globl breached_room_hard
.globl active_room_enemy_cap

.area _CODE 

;;===============================================================================
;; DEFINED FUNCTIONS
;;===============================================================================
;; Vision ( 0 = DOWN , 1 = UP , 2 = RIGHT , 3 = LEFT)****
;;===============================================================================
;; FUNCTION SET_ENEMIES_ROOM_ASM
;; Populates the current room with common enemies (up to min(actual_level,
;; active_room_enemy_cap, max_enemies_by_room), or 4 in breached_room_hard),
;; assigns door-safe positions and skills, and applies room variant modifiers.
;; Input:  None
;; Output: None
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
	call _init_tier_enemy_header		;; Init header & advance HL to state (preserves BC, IX, IY)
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
	call _apply_enemy_archetype_size	;; Set 1(iy)=width, 4(iy)=height (preserves BC, DE, IX, IY)
	push ix
	call _pick_precalc_spawn_slot
	call nz , _ensure_enemy_clear_of_map
	pop ix
	jr z  , _ser_placed_ok
	ld 0(ix) , #0
	pop bc
	push bc
	push ix
	jr _no_breach_buff
_ser_placed_ok:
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
	ld a  , #0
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

_ENEMY_NUDGE_OFFSETS::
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
	;; All 8 nudges failed: fall back to a conflict-free precalc slot or fail (NZ)
	call _pick_precalc_spawn_slot
	ret nz
	ld a  , 3(iy)
	ld 5(iy) , a
	xor a
ret
_e_nudge_found:
	pop de
	pop bc
	xor a
	ret


;; Input: IY = candidate enemy TEntity. Output: A != 0 (NZ) if obstacle or active enemy overlap.
check_enemy_spawn_conflict_asm::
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
;; Returns a pointer to the 8-byte skill block for enemy slot C.
;; Input:  C = enemy slot index (0..7)
;; Output: HL = &all_enemy_skills[C * 8]
;; Preserves: BC, DE, IX, IY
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
;; _GET_ENEMY_TIER
;; Maps actual_level to progression tier 0..4:
;;   1-2 -> 0, 3-4 -> 1, 5-8 -> 2, 9-12 -> 3, 13+ -> 4
;; Output: A = tier (0..4). Preserves: BC, DE, HL, IX, IY
;;===============================================================================
_get_enemy_tier:
	ld a  , (actual_level)
	cp #3
	jr c  , _get_t0
	cp #5
	jr c  , _get_t1
	cp #9
	jr c  , _get_t2
	cp #13
	jr c  , _get_t3
	ld a  , #4
	ret
_get_t0:
	xor a
	ret
_get_t1:
	ld a  , #1
	ret
_get_t2:
	ld a  , #2
	ret
_get_t3:
	ld a  , #3
	ret

;;===============================================================================
;; _PICK_TIER_COMMON_ENEMY
;; Selects a random common enemy archetype from the active tier's 8-byte pool.
;; Output: A = enemy type ID. Preserves: BC, DE, IX, IY
;;===============================================================================
_pick_tier_common_enemy:
	push bc
	call _get_enemy_tier
	add a
	add a
	add a								;; A = tier * 8 (0..32)
	ld b  , a
	ld l  , #0
	call cpct_getRandom_lcg_u8_asm
	and #7
	add b								;; A = tier * 8 + (0..7)
	ld hl , #COMMON_ENEMY_POOLS
	call get_indexed_ptr_asm
	ld a  , (hl)
	pop bc
ret

;;===============================================================================
;; FUNCTION SET_ENEMY_SKILLS
;; Copies default skill parameters from enemy_skills / enemy_skills_ext for the
;; enemy type at 3(IX) into all_enemy_skills[C], then applies deterministic
;; tier-based HP and speed scaling for common enemies (IDs 0..2, 8..11).
;; Input:  C = enemy slot index (0..7), IX = &all_defined_enemies[C]
;; Output: None (preserves BC)
;;===============================================================================
set_enemy_skills::
	push bc 							;; SAVE BC Values -------------------(0)
	ld a , 3(ix)						;; A = Type Enemy
	ld d , a							;; D = Type Enemy
	ld c , a							;; C = Type Enemy
	call get_enemy_default_skills		;; HL = Enemy Default Skills Pointer
	push hl 							;; Save HL Values -------------------(1)
	pop ix 								;; Recover IX Values ----------------(1)
	pop bc 								;; Recover BC Values ----------------(0)
	push bc								;; Re-save BC for caller ------------(0b)
	push de								;; Save D = Type Enemy --------------(1b)
	call get_enemy_skills				;; HL = Enemy Skills Pointer
	push hl								;; Save base Enemy Skills Ptr -------(2)
	push hl 							;; Save HL Values -------------------(3)
	pop iy 								;; Recover HL Values ----------------(3)
	ld hl , #number_of_skill_parameters ;; HL = Pointer to Nº Skill Parameters
	ld b , (hl) 						;; B  = Number Skills Parameters
_setting_enemy_skills:
	ld a , (ix)							;; A = Skill Value
	ld (iy) , a 						;; IY = A
	inc ix 								;; Next Default Skills Position
	inc iy 								;; Next Enemy Skills Position
	djnz _setting_enemy_skills
	pop iy								;; IY = base Enemy Skills Ptr -------(2)
	pop de								;; D = Type Enemy -------------------(1b)
	;; Gate tier scaling to common enemy IDs: 0..2 and 8..11 (skip bosses 3..7)
	ld a  , d
	cp #3
	jr c  , _ses_common
	cp #8
	jr c  , _ses_done
	cp #12
	jr nc , _ses_done
_ses_common:
	call _get_enemy_tier				;; A = tier (0..4)
	or a
	jr z  , _ses_done					;; Tier 0 keeps base stats
	ld e  , a							;; E = tier (1..4)
	ld hl , #TIER_ENEMY_HP_BONUS
	call get_indexed_ptr_asm
	ld a  , 2(iy)						;; A = base life
	add (hl)
	jr c  , _ses_hp_cap
	cp #125
	jr c  , _ses_hp_ok
_ses_hp_cap:
	ld a  , #125
_ses_hp_ok:
	ld 2(iy) , a						;; life
	ld 3(iy) , a						;; max_life
	ld a  , e
	ld hl , #TIER_ENEMY_SPD_BONUS
	call get_indexed_ptr_asm
	ld b  , (hl)						;; B = speed bonus
	ld a  , b
	or a
	jr z  , _ses_done
	;; Scale spX only for mobile enemies (spX > 0), clamped to <= 3
	ld a  , 0(iy)
	or a
	jr z  , _ses_chk_spy
	add b
	cp #3
	jr c  , _ses_spx_ok
	ld a  , #3
_ses_spx_ok:
	ld 0(iy) , a
_ses_chk_spy:
	;; Scale spY only for mobile enemies (spY > 0), clamped to <= 4
	ld a  , 1(iy)
	or a
	jr z  , _ses_done
	add b
	cp #4
	jr c  , _ses_spy_ok
	ld a  , #4
_ses_spy_ok:
	ld 1(iy) , a
_ses_done:
	pop bc								;; Recover BC -----------------------(0b)
ret
;;===============================================================================
;; FUNCTION GET_ENEMY_POSITION
;; Returns a pointer to the 6-byte position block for enemy slot C.
;; Input:  C = enemy slot index (0..7)
;; Output: HL = &all_enemy_position[C * 6]
;; Preserves: BC, DE, IX, IY
;;===============================================================================
get_enemy_position::
	ld a  , c
	add a
	add c
	add a
	ld hl , #all_enemy_position
	jp get_indexed_ptr_asm
;;===============================================================================
;; FUNCTION RESET_ENEMIES_ROOM_ASM
;; Deactivates and erases all active enemies, ensures common enemy sprites are
;; decompressed, and clears combat lock, flash/stun/AI/phase/variant/dirty state.
;; Input:  None
;; Output: None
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
	ld b  , #45						;; Clear enemy_hit_flash..enemy_stun_mask (40 + 5 contiguous bytes)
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
	ld (enemy_drawn_mask) , a
	ld (active_enemy_count) , a
	ld hl , #active_enemy_mask
	ld (hl) , a
	inc hl
	ld (hl) , a						;; solid_enemy_mask
	inc hl
	ld (hl) , a						;; burrower_or_mole_mask
	inc hl
	ld (hl) , #1					;; active_enemies_dirty
ret

;;===============================================================================
;; FUNCTION ENSURE_ACTIVE_ENEMIES_ASM
;; Rebuilds active_enemy_list only when active_enemies_dirty is non-zero.
;; Output: A = active_enemy_count (Z flag set if 0). Preserves BC, DE, HL, IX, IY.
;;===============================================================================
ensure_active_enemies_asm::
	ld a  , (active_enemies_dirty)
	or a
	jr nz , rebuild_active_enemies_asm
	ld a  , (active_enemy_count)
	or a
ret

;;===============================================================================
;; FUNCTION REBUILD_ACTIVE_ENEMIES_ASM
;; Scans all_defined_enemies once and populates active_enemy_list,
;; active_enemy_count, active_enemy_mask, solid_enemy_mask,
;; burrower_or_mole_mask, and enemy_timers_mask (active slots only).
;; Output: A = active_enemy_count (Z flag set if 0). Preserves BC, DE, HL, IX, IY.
;;===============================================================================
rebuild_active_enemies_asm::
	xor a
	ld (active_enemies_dirty) , a
	ld (solid_enemy_mask) , a
	ld (burrower_or_mole_mask) , a
	push bc
	push de
	push hl
	ld hl , #all_defined_enemies
	ld de , #active_enemy_list
	ld b  , #max_enemies_by_room
	ld c  , #0							;; C = active bitmask (shifted right each slot)
_loop_rae:
	ld a  , (hl)
	or a								;; clears Carry
	jr z  , _next_rae
	ld a  , #max_enemies_by_room
	sub b								;; A = slot index (0..7)
	ld (de) , a
	inc de
	;; Set matching bit in burrower_or_mole_mask or solid_enemy_mask
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)						;; A = enemy type
	cp #ENEMY_BURROWER
	jr z  , _rae_bm
	cp #ENEMY_MOLE
	jr z  , _rae_bm
	add a
	add a
	add a								;; A = type * 8
	ld hl , #ENEMY_ARCHETYPES + 4
	call get_indexed_ptr_asm			;; HL = &ENEMY_ARCHETYPES[type].flags (preserves BC, DE)
	bit 1 , (hl)						;; EFLAG_SOLID
	jr z  , _rae_not_solid
	ld hl , #solid_enemy_mask
	jr _rae_set_bit
_rae_bm:
	ld hl , #burrower_or_mole_mask
_rae_set_bit:
	push hl
	ld a  , #max_enemies_by_room
	sub b								;; A = slot index (0..7)
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm			;; HL = &ENEMY_BIT_MASKS[slot]
	ld a  , (hl)
	pop hl
	or (hl)
	ld (hl) , a
_rae_not_solid:
	pop hl
	scf									;; Carry = 1 for active slot
_next_rae:
	rr c								;; shift Carry into bit 7 -> slot i ends at bit i
	inc hl
	inc hl
	inc hl
	inc hl
	inc hl
	djnz _loop_rae
	ld a  , c
	ld (active_enemy_mask) , a
	ld a  , e
	sub #<active_enemy_list
	ld (active_enemy_count) , a
	ld hl , #enemy_hit_flash
	ld de , #enemy_spawn_grace
	ld b  , #max_enemies_by_room
	ld c  , #0
_loop_rae_timers:
	ld a  , (de)
	or (hl)
	cp #1								;; Carry = 1 iff both timers == 0
	ccf									;; Carry = 1 iff either timer != 0
	rr c								;; shift Carry into bit 7 -> slot i ends at bit i
	inc hl
	inc de
	djnz _loop_rae_timers
	ld a  , (active_enemy_mask)
	and c
	ld (enemy_timers_mask) , a
	ld hl , #enemy_stun_timer
	ld b  , #max_enemies_by_room
_loop_rae_stun:
	ld a  , (hl)
	cp #1								;; Carry = 1 iff stun timer == 0
	ccf									;; Carry = 1 iff stun timer != 0
	rr c								;; shift Carry into bit 7 -> slot i ends at bit i
	inc hl
	djnz _loop_rae_stun
	ld a  , c
	ld (enemy_stun_mask) , a
	ld a  , (active_enemy_count)
	or a
	pop hl
	pop de
	pop bc
ret

;;===============================================================================
;; FUNCTION REFRESH_ACTIVE_ENEMY_MASK_ASM
;; Recomputes active_enemy_mask from all_defined_enemies without mutating
;; active_enemy_list, active_enemy_count, or active_enemies_dirty.
;; Safe to call mid-iteration while enemies_update_asm walks active_enemy_list.
;; Output: A = active_enemy_mask. Clobbers: AF, BC, HL (preserves DE, IX, IY).
;;===============================================================================
refresh_active_enemy_mask_asm::
	push de
	ld hl , #all_defined_enemies
	ld de , #defined_enemy_params
	ld b  , #max_enemies_by_room
_loop_raem:
	ld a  , (hl)
	cp #1								;; Carry = 1 iff active == 0
	ccf									;; Carry = 1 iff active != 0
	rr c								;; shift Carry into bit 7 -> slot i ends at bit i
	add hl , de
	djnz _loop_raem
	ld a  , c
	ld (active_enemy_mask) , a
	pop de
ret

;;===============================================================================
;; FUNCTION COUNT_ACTIVE_ENEMIES_ASM
;; Counts how many slots in all_defined_enemies have active != 0.
;; Input:  None
;; Output: A = number of active enemies (Z flag set if 0)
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
	ld a  , #4
	ld (_ser_spawn_idx) , a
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
	call _init_tier_enemy_header		;; Init header & advance HL to state (preserves BC, IX, IY)
	ld (hl) , #0						;; state = 0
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
	call _apply_enemy_archetype_size	;; Set 1(iy)=width, 4(iy)=height (preserves BC, DE, IX, IY)
	call _ensure_enemy_clear_of_map
	pop ix
	pop de
	pop bc
	push bc
	push de
	push ix
	jr z  , _spw_placed_ok
	ld 0(ix) , #0
	jr _spw_next
_spw_placed_ok:
	call set_enemy_skills
	ld a  , c
	ld hl , #enemy_spawn_grace
	call get_indexed_ptr_asm
	ld (hl) , #18
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld (hl) , #18
	call mark_enemy_c_timers_asm
_spw_next:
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
;; FUNCTION GET_ENEMY_ARCHETYPE_ASM
;; Returns a pointer to the 8-byte archetype descriptor in ENEMY_ARCHETYPES.
;; Input:  A = enemy type ID
;; Output: HL = &ENEMY_ARCHETYPES[A * 8]
;; Preserves: BC, DE, IX, IY
;;===============================================================================
get_enemy_archetype_asm::
	add a
	add a
	add a
	ld hl , #ENEMY_ARCHETYPES
	jp get_indexed_ptr_asm

;;===============================================================================
;; _INIT_TIER_ENEMY_HEADER
;; Picks a tier common enemy, resolves its sprite pointer from ENEMY_ARCHETYPES,
;; and writes [active=1, sprite_hi, sprite_lo, type] into the record at HL.
;; Input:  HL = &all_defined_enemies[c]
;; Output: HL = &all_defined_enemies[c] + 4 (state byte)
;; Preserves: BC, IX, IY (clobbers A, DE)
;;===============================================================================
_init_tier_enemy_header:
	push hl								;; Save record pointer
	call _pick_tier_common_enemy		;; A = enemy type (preserves BC, DE, IX, IY)
	ld d  , a							;; D = enemy type
	add a
	add a
	add a								;; A = type * 8
	ld hl , #ENEMY_ARCHETYPES + 6
	call get_indexed_ptr_asm			;; HL = &ENEMY_ARCHETYPES[type].sprite_tbl_ptr
	ld e  , (hl)
	inc hl
	ld h  , (hl)
	ld l  , e							;; HL = ENEMY_*_SPRITE table
	ld e  , (hl)						;; E = sprite lo
	inc hl
	ld a  , (hl)						;; A = sprite hi
	pop hl								;; HL = &all_defined_enemies[c]
	ld (hl) , #1						;; active = 1
	inc hl
	ld (hl) , a							;; sprite hi
	inc hl
	ld (hl) , e							;; sprite lo
	inc hl
	ld (hl) , d							;; type
	inc hl								;; HL = &state
	ret

;;===============================================================================
;; _APPLY_ENEMY_ARCHETYPE_SIZE
;; Copies width and height from ENEMY_ARCHETYPES[3(IX)] into 1(IY) and 4(IY).
;; Input:  IX = &all_defined_enemies[c], IY = &all_enemies_position[c]
;; Output: None
;; Preserves: BC, DE, IX, IY (clobbers A, HL)
;;===============================================================================
_apply_enemy_archetype_size:
	ld a  , 3(ix)						;; A = enemy type
	call get_enemy_archetype_asm		;; HL = &ENEMY_ARCHETYPES[A * 8] (preserves BC, DE, IX, IY)
	ld a  , (hl)						;; A = enemy width
	ld 1(iy) , a						;; Enemy Width = A
	inc hl
	ld a  , (hl)						;; A = enemy height
	ld 4(iy) , a						;; Enemy Height = A
	ret

;;===============================================================================
;; GET_ENEMY_DEF_PTR_ASM
;; Input: C = slot index (0..7) | Output: HL = &all_defined_enemies[c]
;; Preserves: BC, DE, IX, IY
;;===============================================================================
get_enemy_def_ptr_asm::
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	jp get_indexed_ptr_asm

;;===============================================================================
;; MARK_ENEMY_C_TIMERS_ASM
;; Sets enemy slot C's bit in enemy_timers_mask.
;; Input: C = slot index (0..7) | Preserves: BC, DE, IX, IY (clobbers AF, HL)
;;===============================================================================
mark_enemy_c_timers_asm::
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld hl , #enemy_timers_mask
	or (hl)
	ld (hl) , a
ret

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
	bit 0 , a                   ;; EVAR_OVERCLOCK: +1 X/Y speed (clamped spX<=3, spY<=4)
	jr z  , _aev_armor
	push af
	ld a  , 0(iy)
	or a
	jr z  , _aev_oc_y
	cp #3
	jr nc , _aev_oc_y
	inc a
	ld 0(iy) , a
_aev_oc_y:
	ld a  , 1(iy)
	or a
	jr z  , _aev_oc_done
	cp #4
	jr nc , _aev_oc_done
	inc a
	ld 1(iy) , a
_aev_oc_done:
	pop af
_aev_armor:
	bit 1 , a                   ;; EVAR_ARMORED: +4 HP / MaxHP (clamped <= 125)
	jr z  , _aev_dmg
	push af
	ld a  , 2(iy)
	add #4
	jr c  , _aev_hp_cap
	cp #125
	jr c  , _aev_hp_ok
_aev_hp_cap:
	ld a  , #125
_aev_hp_ok:
	ld 2(iy) , a
	ld 3(iy) , a
	pop af
_aev_dmg:
	bit 2 , a                   ;; EVAR_OVERDRIVE: +1 contact damage (clamped <= 10)
	jr z  , _aev_done
	push af
	ld a  , 4(iy)
	cp #10
	jr nc , _aev_dmg_done
	inc a
	ld 4(iy) , a
_aev_dmg_done:
	pop af
_aev_done:
	pop bc
	ret

