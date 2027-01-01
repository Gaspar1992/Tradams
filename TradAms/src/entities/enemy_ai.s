;; ============================================================================
;; enemy_ai.s - Enemy AI State Machines & Targeting
;;
;; Responsibilities:
;;   - Drives the main per-frame enemy update loop (enemies_update_asm) and
;;     cleanly deactivates defeated enemies (disable_enemy).
;;   - Implements per-archetype state machines:
;;       * robot_state_machine    (4-way patrol + chase)
;;       * miner_state_machine    (mine-laying patrol)
;;       * turret_state_machine   (stationary aimed fire)
;;       * charger_state_machine  (telegraphed dash)
;;       * sentinel_state_machine (ranged perimeter guard)
;;       * hopper_state_machine   (periodic leap + landing)
;;       * mole_state_machine     (burrow/surface cycle + _mole_avoid_obstacle)
;;   - Provides shared player-targeting math (aim_at_player_asm).
;; ============================================================================

.area _DATA

.include "src/entities/enemy_constants.inc"

.globl all_defined_enemies
.globl all_enemy_skills
.globl active_enemy_count
.globl active_enemy_list
.globl active_enemies_dirty
.globl ensure_active_enemies_asm
.globl enemy_ai_tick
.globl miner_ai_tick
.globl _ai_stagger_mask
.globl enemy_hit_flash
.globl enemy_timers_mask
.globl ENEMY_BIT_MASKS
.globl enemy_ai_timer
.globl enemy_attack_timer
.globl enemy_spawn_grace
.globl enemy_phase
.globl enemy_subcount
.globl DIR_TO_ROBOT_STATE
.globl ROBOT_STATE_TO_DIR
.globl _ENEMY_NUDGE_OFFSETS
.globl frame_redraw_dirty
.globl actual_room
.globl player_position
.globl Tradams_miner_0
.globl Tradams_miner_1
.globl Tradams_Robot_0
.globl Tradams_Robot_1
.globl ENEMY_TURRET_SPRITE
.globl Tradams_Charger_0
.globl Tradams_Charger_1
.globl Tradams_Sentinel_0
.globl Tradams_Sentinel_1
.globl Tradams_Hopper_0
.globl Tradams_Hopper_1
.globl Tradams_Mole_0
.globl Tradams_Mole_1
.globl Tradams_Mole_2
.globl get_indexed_ptr_asm
.globl simple_loop_inc_hl
.globl get_enemy_position
.globl get_enemy_archetype_asm
.globl clean_last_position_entity
.globl revert_entity_pos_asm
.globl move_entity_safe_asm
.globl check_obstacle_collision_asm
.globl check_mine_collision_asm
.globl check_spike_collision_asm
.globl is_dir_wall_blocked_asm
.globl spawn_enemy_bullet_asm
.globl spawn_enemy_mine_asm
.globl set_object_screen_asm
.globl overlord_on_death_asm
.globl ai_check_stun_asm
.globl ai_set_stun_asm
.globl ai_clear_stun_slot_asm
.globl ai_axis_step_asm
.globl ai_clamp_target_to_room_asm
.globl ai_burst_exhaust_advance_asm
.globl ai_set_hidden_slot_asm
.globl ai_clear_hidden_slot_asm
.globl ai_step_snake_patrol_asm
.globl ai_move_4way_dir_asm
.globl set_enemy_sprite_cleanly_asm
.globl mark_enemy_c_dirty_asm
.globl cpct_getRandom_lcg_u8_asm
.globl cpct_getRandom_xsp40_u8_asm

;; Stagger phases (0..2) per enemy slot (0..7) so adjacent and stride-3 bomber slots
;; run on distinct frames while slot 0 keeps phase 0.
MINER_SLOT_PHASE:
	.db #0 , #1 , #2 , #1 , #0 , #1 , #2 , #0

.area _CODE
;;===============================================================================
;; FUNCTION ENEMIES_UPDATE_ASM
;; Main per-frame enemy AI dispatcher: rebuilds active_enemy_list, ticks global
;; stagger counters and hit-flash timers, deactivates dead enemies (HP <= 0),
;; and invokes each active enemy's archetype state machine.
;; Input:  None
;; Output: None (rebuilds active_enemy_list on exit)
;;===============================================================================
enemies_update_asm::
	call ensure_active_enemies_asm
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
	add a
	add a
	add c								;; A = c * 5
	ld hl , #all_defined_enemies
	add l
	ld l  , a
	jr nc , _eu_def_ok
	inc h
_eu_def_ok:
	ld a  , (hl)						;; A = active flag
	or a
	jr z  , _check_next_enemy			;; Skip slot deactivated earlier this frame
	ex de , hl							;; DE = &all_defined_enemies[c] (preserved across calls)
	ld a  , (enemy_timers_mask)
	or a
	call nz , _eu_tick_slot_timers		;; Preserves C, DE
	ld a  , c
	add a
	add a
	add a								;; A = c * 8
	ld hl , #all_enemy_skills + 2
	add l
	ld l  , a
	jr nc , _eu_hp_ok
	inc h
_eu_hp_ok:
	ld a  , (hl)						;; A = Enemy Life
	or a
	jr z  , disable_enemy
	jp m  , disable_enemy
_check_next_enemy_state:
	ld hl , #3
	add hl , de							;; HL = &all_defined_enemies[c].type (DE preserved)
	ld a  , (hl)						;; A = enemy type
	cp #ENEMY_BOMBER
	jr z  , _call_miner_sm
	cp #ENEMY_SENTINEL
	jr z  , _call_miner_sm
	ld b  , a							;; B = enemy type (saved across stagger check)
	ld a  , (enemy_ai_tick)
	add c
	ld hl , #_ai_stagger_mask
	and (hl)
	jr nz , _check_next_enemy
	ld a  , b							;; A = enemy type
	jr _call_archetype_ai
_call_miner_sm:
	ld b  , a							;; B = enemy type (saved across phase check)
	ld hl , #MINER_SLOT_PHASE
	ld a  , c
	add l
	ld l  , a
	jr nc , _cms_ptr_ok
	inc h
_cms_ptr_ok:
	ld a  , (miner_ai_tick)
	cp (hl)
	jr nz , _check_next_enemy
	ld a  , b							;; A = enemy type
_call_archetype_ai:
	push de
	pop ix								;; IX = &all_defined_enemies[c]
	call get_enemy_archetype_asm		;; HL = &ENEMY_ARCHETYPES[type * 8]
	inc hl
	inc hl
	ld e  , (hl)						;; E = lo(ai_fn_ptr)
	inc hl
	ld d  , (hl)						;; D = hi(ai_fn_ptr)
	call _call_de
_check_next_enemy:
	pop hl								;; Recover active_enemy_list ptr ---(1)
	inc hl
	pop bc								;; Recover (B=rem, C=slot) ---------(0)
	dec b
	jp nz , _loop_enemies_update
	jp ensure_active_enemies_asm
;;===============================================================================
;; FUNCTION DISABLE_ENEMY
;; Input Parameters: C = slot index, DE = &all_defined_enemies[c] (stack has list_ptr, BC)
;;===============================================================================
disable_enemy:
	call ai_clear_hidden_slot_asm		;; Preserves C, DE
	call ai_clear_stun_slot_asm			;; Preserves BC, DE
	ex de , hl							;; HL = &all_defined_enemies[c]
	ld (hl) , #0						;; active = 0
	ld a  , #1
	ld (active_enemies_dirty) , a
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
;; _EU_TICK_SLOT_TIMERS
;; Decrements enemy_hit_flash[C] (marking dirty) and enemy_spawn_grace[C] when
;; slot C's bit is set in enemy_timers_mask, clearing the bit once both reach 0.
;; Input:  A = enemy_timers_mask (non-zero), C = slot index (0..7)
;; Output: None. Preserves: C, DE, IX, IY (clobbers AF, B, HL)
;;===============================================================================
_eu_tick_slot_timers:
	ld b  , a							;; B = enemy_timers_mask
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm			;; HL = &ENEMY_BIT_MASKS[c] (preserves BC, DE)
	ld a  , (hl)
	and b
	ret z								;; This slot has no active timers
	ld b  , #0							;; B = OR of remaining flash/grace for slot C
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _no_flash_dec
	dec a
	ld (hl) , a
	or b
	ld b  , a
	bit 0 , a
	call nz , mark_enemy_c_dirty_asm
_no_flash_dec:
	ld a  , c
	ld hl , #enemy_spawn_grace
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _no_grace_dec
	dec a
	ld (hl) , a
	or b
	ld b  , a
_no_grace_dec:
	ld a  , b
	or a
	ret nz
	;; Both timers reached zero for slot C: clear bit C in enemy_timers_mask
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (hl)
	cpl
	ld hl , #enemy_timers_mask
	and (hl)
	ld (hl) , a
ret
;;===============================================================================
;; FUNCTION ROBOT_STATE_MACHINE
;;===============================================================================
;; FUNCTION ROBOT_STATE_MACHINE
;; 4-way patrol and Snake-steered chase AI for ENEMY_ROBOT, with wall/mine/spike
;; avoidance, unstuck direction randomization, and 2-frame walk animation.
;; Input:  IX = Defined Enemy Pointer (&all_defined_enemies[c]), C = slot index (0..7)
;; Output: None
;;===============================================================================
robot_state_machine::
	call ai_check_stun_asm
	ret nz
	push bc 					;; Save C ----------------------(S1)
	call ai_step_snake_patrol_asm
	pop bc
	call _ai_post_move_hazard_and_stuck_check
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
	ld a , #6
	call ai_set_stun_asm		;; brief pause so colliding robots separate cleanly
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

;;===============================================================================
;; FUNCTION _ROBOT_STATE_TO_DIR
;; Maps a robot state value (DIR_TO_ROBOT_STATE) to a cardinal direction index.
;; Input:  A = robot state
;; Output: A = direction (0=DOWN, 1=UP, 2=RIGHT, 3=LEFT)
;; Preserves: BC, HL
;;===============================================================================
_robot_state_to_dir::
	push hl
	and #states_filter
	ld hl , #ROBOT_STATE_TO_DIR
	add l
	ld l  , a
	jr nc , _rstd_ok
	inc h
_rstd_ok:
	ld a  , (hl)
	pop hl
ret

;;===============================================================================
;; FUNCTION _ROBOT_PICK_SNAKE_DIR
;; Chooses a wall-safe cardinal direction toward player_position and stores the
;; corresponding state into 4(IX).
;; Input:  IY = enemy position pointer, IX = all_defined_enemies[c]
;; Output: Updates 4(IX) with chosen robot state
;;===============================================================================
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
	ld a  , 2(ix)
	cp l
	ret z
	jp set_enemy_sprite_cleanly_asm


;;===============================================================================
;; FUNCTION MINER_STATE_MACHINE
;; Patrol and periodic mine-laying AI for ENEMY_BOMBER (minelayer).
;; Input:  IX = Defined Enemy Pointer (&all_defined_enemies[c]), C = slot index (0..7)
;; Output: None
;;===============================================================================
miner_state_machine::
	call ai_check_stun_asm
	ret nz
	call ai_move_4way_dir_asm
	ld d  , a						;; D = move status (0 = clear, NZ = blocked)
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm		;; HL = &enemy_attack_timer[c] (preserves BC, DE, IX, IY)
	push hl							;; Save &enemy_attack_timer[c] across tick ----(S1)
	ld a  , d
	or a
	jr nz , _m_check_stuck
	;; Inline player AABB overlap test (strict unsigned bounds matching collision_entities_asm)
	ld hl , #player_position
	ld d  , (hl)					;; D = px
	inc hl
	ld a  , d
	add (hl)						;; A = px + pw
	cp 0(iy)
	jr c  , _m_no_player_hit
	jr z  , _m_no_player_hit
	ld a  , 0(iy)
	add 1(iy)						;; A = ex + ew
	cp d
	jr c  , _m_no_player_hit
	jr z  , _m_no_player_hit
	inc hl
	inc hl
	ld d  , (hl)					;; D = py
	inc hl
	ld a  , d
	add (hl)						;; A = py + ph
	cp 3(iy)
	jr c  , _m_no_player_hit
	jr z  , _m_no_player_hit
	ld a  , 3(iy)
	add 4(iy)						;; A = ey + eh
	cp d
	jr c  , _m_no_player_hit
	jr nz , _m_revert_pos
_m_no_player_hit:
	call check_spike_collision_asm
	or a
	jr nz , _m_revert_pos
	pop hl
	push hl							;; Peek &enemy_attack_timer[c]
	ld a  , (hl)
	cp #65
	jr nc , _m_check_stuck			;; Grace period right after dropping own mine
	call check_mine_collision_asm
	or a
	jr z , _m_check_stuck
_m_revert_pos:
	call revert_entity_pos_asm
_m_check_stuck:
	ld a  , c
	ld hl , #enemy_ai_timer
	call get_indexed_ptr_asm		;; HL = &enemy_ai_timer[c] (single lookup per tick)
	ld a  , 0(iy)
	cp 2(iy)
	jr nz , _m_check_timer
	ld a  , 3(iy)
	cp 5(iy)
	jr z  , _m_unstuck_dir
_m_check_timer:
	ld a  , (hl)
	or a
	jr z  , _m_new_dir_hl
	dec a
	ld (hl) , a
	jr _m_sprite_anim
_m_unstuck_dir:
	push bc
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #15
	add #20
	pop hl
	ld (hl) , a
	push hl
	call cpct_getRandom_lcg_u8_asm
	pop hl
	and #1
	inc a						;; +1 or +2 (guaranteed different dir)
	add 4(ix)
	jr _m_store_dir
_m_new_dir_hl:
	push bc
	push hl
	call cpct_getRandom_lcg_u8_asm
	and #31
	add #20
	pop hl
	ld (hl) , a
	push hl
	call cpct_getRandom_lcg_u8_asm
	pop hl
_m_store_dir:
	and #states_filter
	ld 4(ix) , a
	pop bc
	ld a  , (hl)
_m_sprite_anim:
	and #4
	ld hl , #Tradams_miner_0
	jr z  , _m_spr_chk
	ld hl , #Tradams_miner_1
_m_spr_chk:
	ld a  , 2(ix)
	cp l
	jr z  , _m_spr_done
	call set_enemy_sprite_cleanly_asm
_m_spr_done:
	pop hl							;; Recover &enemy_attack_timer[c] -------------(S1)
	ld a  , (hl)
	or a
	jr z  , _m_drop_mine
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
	call set_enemy_sprite_cleanly_asm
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
	ld a  , 2(ix)
	cp l
	ret z
	jp set_enemy_sprite_cleanly_asm
_csm_reset_timer:
	ld (hl) , #65
	ld hl , #Tradams_Charger_0
	jr _csm_set_idle_spr
_csm_lock_aim:
	pop bc
	push bc
	call get_enemy_position
	push hl
	pop iy
	call aim_at_player_asm
	ld 4(ix) , a
	ld hl , #Tradams_Charger_1
	jr _csm_set_idle_spr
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
	jr _csm_set_idle_spr
_csm_hit_wall:
	pop bc
	push bc
	ld a  , c
	ld hl , #enemy_attack_timer
	call get_indexed_ptr_asm
	ld (hl) , #65
	ld hl , #Tradams_Charger_0
	jr _csm_set_idle_spr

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
	call _ai_post_move_hazard_and_stuck_check
	jr nz , _ssm_anim
	;; Unstuck on obstacle
	push bc
	ld a  , 4(ix)
	push af
	call _robot_pick_snake_dir
	pop af
	cp 4(ix)
	jr nz , _ssm_unstuck_ok
	call cpct_getRandom_lcg_u8_asm
	and #1
	inc a						;; +1 or +2 (guaranteed different dir)
	add 4(ix)
	and #states_filter
	ld 4(ix) , a
_ssm_unstuck_ok:
	pop bc
_ssm_anim:
	ld a  , (enemy_ai_tick)
	and #4
	ld hl , #Tradams_Sentinel_0
	jr z  , _ssm_spr
	ld hl , #Tradams_Sentinel_1
_ssm_spr:
	ld a  , 2(ix)
	cp l
	ret z
	jp set_enemy_sprite_cleanly_asm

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
	or a
	jr nz , _hsm_leap_end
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
	jp set_enemy_sprite_cleanly_asm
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
	jp set_enemy_sprite_cleanly_asm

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
	ld a  , 2(ix)
	cp l
	ret z
	jp set_enemy_sprite_cleanly_asm
_msm_dive_windup:
	ld hl , #Tradams_Mole_1
	jr _msm_emerged_spr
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
	jp mark_enemy_c_dirty_asm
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
	jp set_enemy_sprite_cleanly_asm
_msm_emerge:
	ld (hl) , #30					;; emerged vulnerable ticks
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld (hl) , #0
	ld hl , #Tradams_Mole_0
	jp set_enemy_sprite_cleanly_asm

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

;;===============================================================================
;; FUNCTION _AI_POST_MOVE_HAZARD_AND_STUCK_CHECK
;; Checks mine and spike collisions (reverting position on hit) when movement
;; succeeded, then compares current position against previous position.
;; Input:  A = move_entity_safe_asm status (0 = clear, NZ = obstacle hit),
;;         IY = enemy TEntity pointer
;; Output: Z if stuck (x == last_x && y == last_y), NZ if moved
;; Preserves: BC, DE, HL, IX, IY
;;===============================================================================
_ai_post_move_hazard_and_stuck_check:
	or a
	jr nz , _apmh_check_stuck
	call check_mine_collision_asm
	or a
	jr nz , _apmh_revert
	call check_spike_collision_asm
	or a
	jr z  , _apmh_check_stuck
_apmh_revert:
	call revert_entity_pos_asm
_apmh_check_stuck:
	ld a  , 0(iy)
	cp 2(iy)
	ret nz
	ld a  , 3(iy)
	cp 5(iy)
	ret

_call_de:
	push de
ret
