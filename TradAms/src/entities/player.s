;; ============================================================================
;; player.s - Player State, Movement, Dash, Shooting & Rendering
;;
;; Responsibilities:
;;   - Stores the 4 directional player sprites (4x16 bytes) and player
;;     cooldown, invulnerability, dash, and shot-modifier flags.
;;   - Initializes and resets player stats/bag/position (initialize_player_asm,
;;     reset_player_position_asm, init_run_boss_pool_asm).
;;   - Processes per-frame input bitmasks (actual_action), movement with
;;     obstacle/solid-enemy collision, dash (player_try_dash_asm), shooting
;;     (player_attack), and mine placement (player_place_mine).
;;   - Handles flicker-free early draw and invulnerability blink rendering
;;     (clean_moved_player_asm, draw_player_early_asm, draw_player_asm).
;; ============================================================================

.area _DATA

player_dash_timer::  .db #0
player_dash_cd::     .db #0
player_dash_dir::    .db #0
player_clean_dirty:: .db #0

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

sprite_player_1:
    .db #0x00, #0x77, #0xee, #0x00
	.db #0x00, #0xaa, #0x55, #0x00
	.db #0x11, #0x55, #0xaa, #0x88
	.db #0x33, #0xff, #0xff, #0xcc
	.db #0x32, #0xf0, #0xf0, #0xc4
	.db #0x32, #0xb4, #0xd2, #0xc4
	.db #0x32, #0x5a, #0xa5, #0xc4
	.db #0x32, #0xf0, #0xf0, #0xc4
	.db #0x32, #0xf0, #0xf0, #0xc4
	.db #0x33, #0xff, #0xff, #0xcc
	.db #0x00, #0xfc, #0xf3, #0x00
	.db #0x00, #0x77, #0xee, #0x00
	.db #0x00, #0x23, #0xc4, #0x00
	.db #0x00, #0x22, #0xc4, #0x00
	.db #0x00, #0x23, #0xc4, #0x00
	.db #0x00, #0x11, #0x88, #0x00

sprite_player_2:
    .db #0x11, #0xff, #0xff, #0x88
	.db #0x33, #0x55, #0xaa, #0xcc
	.db #0x22, #0xaa, #0x55, #0x44
	.db #0x22, #0x44, #0x22, #0x44
	.db #0x22, #0x33, #0xcc, #0x44
	.db #0x22, #0x22, #0x44, #0x44
	.db #0x22, #0x77, #0xee, #0x44
	.db #0x22, #0x88, #0x11, #0x44
	.db #0x33, #0x00, #0x00, #0xcc
	.db #0x11, #0xff, #0xff, #0x88
	.db #0x00, #0xff, #0xff, #0x00
	.db #0x00, #0x77, #0xee, #0x00
	.db #0x00, #0x32, #0x4c, #0x00
	.db #0x00, #0x32, #0x44, #0x00
	.db #0x00, #0x32, #0x4c, #0x00
	.db #0x00, #0x11, #0x88, #0x00

sprite_player_3:
    .db #0x00, #0x00, #0xff, #0xcc
	.db #0x00, #0x11, #0x22, #0xcc
	.db #0x00, #0x22, #0x55, #0xc4
	.db #0x00, #0x77, #0xfe, #0xc4
	.db #0x00, #0x88, #0x76, #0x4c
	.db #0x11, #0x11, #0xab, #0x4c
	.db #0x22, #0xee, #0x23, #0xc4
	.db #0x33, #0x11, #0xfe, #0xc4
	.db #0x22, #0xee, #0x32, #0xc4
	.db #0x11, #0x11, #0xba, #0x88
	.db #0x00, #0xcc, #0x77, #0x00
	.db #0x00, #0x77, #0xee, #0x00
	.db #0x00, #0x23, #0xe6, #0x00
	.db #0x00, #0x22, #0xe6, #0x00
	.db #0x00, #0x23, #0xc4, #0x00
	.db #0x00, #0x11, #0x88, #0x00

sprite_player_4:
	.db #0x33, #0xff, #0x00, #0x00
	.db #0x33, #0x44, #0x88, #0x00
	.db #0x32, #0xaa, #0x44, #0x00
	.db #0x32, #0xf7, #0xee, #0x00
	.db #0x23, #0xe6, #0x11, #0x00
	.db #0x23, #0x5d, #0x88, #0x88
	.db #0x32, #0x4c, #0x77, #0x44
	.db #0x32, #0xf7, #0x88, #0xcc
	.db #0x32, #0xc4, #0x77, #0x44
	.db #0x11, #0xd5, #0x88, #0x88
	.db #0x00, #0xee, #0x33, #0x00
	.db #0x00, #0x77, #0xee, #0x00
	.db #0x00, #0x76, #0x4c, #0x00
	.db #0x00, #0x76, #0x44, #0x00
	.db #0x00, #0x32, #0x4c, #0x00
	.db #0x00, #0x11, #0x88, #0x00


;;===============================================================================
;;      Vision       B1 Actual Vision           B2 Last Vision
;;===============================================================================
player_sprites:
    .dw sprite_player_1 , sprite_player_2 , sprite_player_3 , sprite_player_4
actual_sprite: .dw sprite_player_1

player_cooldown:: .db #0
player_mine_cooldown:: .db #0
player_damage_cooldown:: .db #0
player_shot_flags:: .db #0
;; Last fatal/non-fatal damage source ID (0=none, 1..12=enemy_type+1, 13=BULLET, 14=MINE, 15=SPIKES)
last_damage_source:: .db #0

SHOT_PIERCE    = #0x01
SHOT_PARABOLIC = #0x02
SHOT_BOUNCE    = #0x04


;; ENTITIES
.globl player_position
.globl sfx_play_id_asm
.globl player_ini_position
.globl player_skills
.globl player_ini_skills
.globl player_bag
.globl player_ini_bag
.globl player_limit_skills
.globl player_limit_bag
.globl player_vision

;; TOOLS
.globl move_entity_asm
.globl check_sprite_draw
.globl simple_loop_inc_hl
.globl clean_last_position_entity
.globl draw_sprite_at_asm
.globl draw_sprite_masked_at_asm
.globl check_floor_decor_overlap_asm
.globl check_player_enemy_overlap_asm
.globl _test_entity_aabb_overlap
.globl _ovl_ly
.globl _ovl_ent_lx2
.globl update_entity_position
.globl frame_redraw_dirty
.globl player_dirty_after
.globl init_run_boss_pool_asm

;; OTHERS
.globl hud_changes
.globl hud_dirty_mask
.globl set_attack_into_screen
.globl spawn_player_mine_asm
.globl check_obstacle_collision_asm
.globl init_mask_lut_asm
.globl check_solid_enemy_collision_asm
.globl actual_action
.globl aim_action
.globl shop_hover_slot
.globl trigger_border_flash_asm
.globl sr_mode
.globl room_spikes_count
.globl blast_fx_timer
.globl set_stairs
.globl exit_position
.globl active_objects_count
.globl all_objects
.globl all_position_objects
.globl enemy_hazards_active
.globl enemy_hazards
.globl player_mines_active
.globl player_mines
.globl active_attack_count
.globl all_attacks
.globl all_attack_position

.area _CODE 

;;===============================================================================
;; FUNCTION INITIALIZE_PLAYER_ASM
;; Initializes mask LUT, copies initial skills/position/bag defaults, resets
;; cooldown/shot/dash state, and shuffles the run boss relic pool.
;; Input:  None
;; Output: None
;;===============================================================================
initialize_player_asm::
	call init_mask_lut_asm
	ld hl , #player_ini_skills
	ld de , #player_skills
	ld bc , #8
	ldir
	call reset_player_position_asm
	ld hl , #player_ini_bag
	ld de , #player_bag
	ld bc , #3
	ldir
	xor a
	ld (player_cooldown) , a
	ld (player_mine_cooldown) , a
	ld (player_damage_cooldown) , a
	ld (player_shot_flags) , a
	ld (last_damage_source) , a
	ld (player_dash_timer) , a
	ld (player_dash_cd) , a
	ld (player_dash_dir) , a
	ld (actual_action) , a
	ld (aim_action) , a
	ld (player_clean_dirty) , a
	jp init_run_boss_pool_asm

;;===============================================================================
;; FUNCTION PLAYER_ADD_SHOT_FLAG_ASM
;; Input: A = shot flag bitmask (SHOT_PIERCE / SHOT_PARABOLIC / SHOT_BOUNCE)
;;===============================================================================
player_add_shot_flag_asm::
	ld hl , #player_shot_flags
	or (hl)
	ld (hl) , a
ret

;;===============================================================================
;; FUNCTION RESET_PLAYER_POSITION_ASM
;; Copies player_ini_position into player_position.
;; Input:  None
;; Output: None
;;===============================================================================
reset_player_position_asm::
	ld hl , #player_ini_position
	ld de , #player_position
	ld bc , #6
	ldir
ret
;;===============================================================================
;; FUNCTION PLAYER_ADD_SKILLS_VALUES_ASM
;; Adds signed delta E to player_skills[A], clamping life (index 2) to
;; max_life (player_skills[3]), flooring negative deltas at 2, and clamping
;; positive deltas to player_limit_skills[A]; marks hud_changes dirty.
;; Input:  A = skill index, E = signed delta
;; Output: None
;;===============================================================================
player_add_skills_values_asm::
	ld d  , a 							;; D = A 
	ld hl , #player_skills				;; Pointer to Player Skills
	call simple_loop_inc_hl				;; Loop HL
	push hl 							;; Save HL
	pop  ix 							;; Recover HL into IX
	ld a  , d 							;; A = D
	ld hl , #player_limit_skills		;; Pointer to Player Limit Skills
	call simple_loop_inc_hl				;; Simple Loop
	push hl 							;; Save HL
	pop iy 								;; Recover HL into IY
	ld a , d
	cp #2
	jr nz , _non_life_skill
	ld a , e
	or a
	jp m , _life_damage
_life_heal:
	ld a , (ix)
	or a
	ret z
	add e
	jr c , _life_clamp_max
	cp 1(ix)
	jr c , _life_store
_life_clamp_max:
	ld a , 1(ix)
_life_store:
	ld (ix) , a
	ld hl , #hud_changes
	inc (hl)
	ld a  , #1
	ld (hud_dirty_mask) , a
	ret
_life_damage:
	ld a , (ix)
	add e
	jr c , _life_store
	xor a
	jr _life_store
_non_life_skill:
	bit 7 , e							;; Negative delta (e.g. fire_rate reduction)?
	jr z  , _nls_pos
	ld a  , (ix)
	add e
	jr nc , _nls_neg_floor				;; Carry=0 means unsigned borrow (underflow)
	cp #2
	jr nc , _nls_store
_nls_neg_floor:
	ld a  , #2
	jr _nls_store
_nls_pos:
	ld a , (ix)							;; A = IX
	add e 								;; A = A + E
	jr c  , _limit_skill_exceeded
	cp (iy)								;; Compare With Limit Skills
	jr c  , _nls_store
_limit_skill_exceeded:
	ld a , (iy)							;; A = Limit Skill
_nls_store:
	ld (ix) , a 						;; IX = New Skill Value
	ld hl , #hud_changes + 4
	inc (hl)
	ld a  , #1
	ld (hud_dirty_mask) , a
	ld a , d 							;; A = Position
_extend_life_skill:
	cp #3								;; Check Max Life
	ret nz								;; Return if Not Change Mx Life
	ld hl , #hud_changes				;; Hud Changes
	inc (hl)							;; Increment HL
ret
;;===============================================================================
;; FUNCTION PLAYER_ADD_CONSUMABLES_VALUES_ASM
;; Adds signed delta E to player_bag[A], clamping to player_limit_bag[A], and
;; marks the corresponding hud_changes flag dirty.
;; Input:  A = bag index (0=coins, 1=keys, 2=mines), E = signed delta
;; Output: None
;;===============================================================================
player_add_consumables_values_asm::
	ld d  , a 							;; D = A 
	ld hl , #player_bag					;; Pointer to Player Bag
	call simple_loop_inc_hl				;; Loop HL
	push hl 							;; Save HL
	pop  ix 							;; Recover HL into IX
	ld a  , d 							;; A = D
	ld hl , #player_limit_bag			;; Pointer to Player Limit Bag
	call simple_loop_inc_hl				;; Simple Loop
	push hl 							;; Save HL
	pop iy 								;; Recover HL into IY
	ld hl , #hud_changes				;; HL = Hud Changes
	ld a , d 							;; A = D
	inc a 								;; Increment A
	call simple_loop_inc_hl				;; Simple Loop
	inc (hl)							;; Increment HL
	ld a  , #1
	ld (hud_dirty_mask) , a
	bit 7 , e							;; Negative delta?
	jr z  , _consumable_pos
	ld a  , (ix)						;; A = IX
	add e								;; A = A + E
	jr nc , _consumable_floor			;; Carry=0 means unsigned borrow (underflow)
	jr _consumable_store
_consumable_floor:
	xor a								;; Clamp to 0
	jr _consumable_store
_consumable_pos:
	ld a , (ix)							;; A = IX
	add e 								;; A = A + E
	jr c  , _consumable_clamp_max		;; Unsigned overflow (>255)
	cp (iy)								;; Compare With Limit Bag
	jr c  , _consumable_store
_consumable_clamp_max:
	ld a , (iy)							;; A = Limit Bag
_consumable_store:
	ld (ix) , a 						;; IX = New Consumable Value
	ret
;;===============================================================================
;; FUNCTION PLAYER_UPDATE_ASM
;; Per-frame player update: ticks attack/damage/dash cooldowns and dispatches
;; movement, attack (bit 4), mine (bit 6), and dash (bit 7) from actual_action.
;; Input:  None
;; Output: None
;;===============================================================================
player_update_asm::
	call cooldown_control
	call damage_cooldown_control
	ld hl , #player_dash_cd
	ld a  , (hl)
	or a
	jr z  , _pu_chk_dash_btn
	dec (hl)
_pu_chk_dash_btn:
	ld a  , (actual_action)
	or a
	jr z  , _pu_dash_ctrl
	call update_player_vision
	ld a  , (actual_action)
	bit 7 , a
	call nz , player_try_dash_asm
_pu_dash_ctrl:
	call dash_control_asm
	ld a  , (actual_action)		;; Action Bitmask (preserves CF)
	jr c  , _pu_chk_attack		;; Skip walk pass when dash step ran
	ld b  , a
	ld a  , (aim_action)
	or b
	ret z						;; Return if both actual_action and aim_action == 0
	ld a  , b
	or a
	call nz , move_player_bitmask
_pu_chk_attack:
	ld a  , (aim_action)
	or a
	jr z  , _pu_chk_fire
	call apply_aim_direction
	call player_attack
	jr _pu_chk_mine
_pu_chk_fire:
	ld a  , (shop_hover_slot)
	inc a
	jr nz , _pu_chk_mine
	ld a  , (actual_action)
	bit 4 , a
	call nz , player_attack
_pu_chk_mine:
	ld a  , (actual_action)
	bit 6 , a
	call nz , player_place_mine
ret

;;===============================================================================
;; FUNCTION APPLY_AIM_DIRECTION
;; Resolves non-zero aim_action (bit0=Down, bit1=Up, bit2=Right, bit3=Left) into
;; player_vision and refreshes select_player_sprite (and dirty flags) on change.
;; Input:  A = aim_action (non-zero)
;; Output: None
;;===============================================================================
apply_aim_direction:
	ld b  , #0					;; 0 = Down
	bit 0 , a
	jr nz , _aad_apply
	inc b						;; 1 = Up
	bit 1 , a
	jr nz , _aad_apply
	inc b						;; 2 = Right
	bit 2 , a
	jr nz , _aad_apply
	inc b						;; 3 = Left
_aad_apply:
	ld hl , #player_vision
	ld (hl) , b
	jp select_player_sprite

;;===============================================================================
;; FUNCTION PLAYER_TRY_DASH_ASM
;; Latches player_dash_dir from held movement bits (falling back to player_vision)
;; and initiates a 4-tick dash with 35-tick cooldown and at least 8 i-frames if
;; player_dash_cd == 0.
;; Input:  None
;; Output: None
;;===============================================================================
player_try_dash_asm::
	ld a  , (player_dash_cd)
	or a
	ret nz
	ld a  , (actual_action)
	call resolve_move_direction
	ld (player_dash_dir) , a
	ld a  , #4
	ld (player_dash_timer) , a
	ld a  , #35
	ld (player_dash_cd) , a
	ld a  , (player_damage_cooldown)
	cp #8
	jr nc , _ptd_ifr_ok
	ld a  , #8
	ld (player_damage_cooldown) , a
_ptd_ifr_ok:
	ld a  , #1
	ld (frame_redraw_dirty) , a
	ld a  , #4
	jp sfx_play_id_asm

;;===============================================================================
;; FUNCTION DASH_CONTROL_ASM
;; While player_dash_timer > 0, moves the player along player_dash_dir at boosted
;; dash velocity (2x walking speed, X capped at 6 bytes and Y capped at 12 pixels
;; to prevent obstacle tunneling) while preserving obstacle and solid-enemy
;; collision reversion in _do_move_axes.
;; Input:  None
;; Output: A = 1, CF = 1 if a dash step ran; A = 0, CF = 0 otherwise
;;===============================================================================
dash_control_asm::
	ld hl , #player_dash_timer
	ld a  , (hl)
	or a
	ret z
	dec (hl)
	ld bc , #0
	ld hl , #player_skills
	ld a  , (player_dash_dir)
	cp #2
	jr nc , _dc_horiz
	inc hl
	ld e  , a
	ld a  , (hl)
	add a
	cp #13
	jr c  , _dc_v_ok
	ld a  , #12
_dc_v_ok:
	dec e
	jr nz , _dc_v_store
	neg
_dc_v_store:
	ld c  , a
	jr _dc_move
_dc_horiz:
	ld e  , a
	ld a  , (hl)
	add a
	cp #7
	jr c  , _dc_h_ok
	ld a  , #6
_dc_h_ok:
	bit 0 , e
	jr z  , _dc_h_store
	neg
_dc_h_store:
	ld b  , a
_dc_move:
	call _do_move_axes
	ld a  , #1
	scf
	ret
;;===============================================================================
;; FUNCTION COOLDOWN_CONTROL
;; Decrements player_cooldown and player_mine_cooldown by 1 if non-zero.
;; Input:  None
;; Output: None
;;===============================================================================
cooldown_control::
	ld hl , #player_cooldown		;; HL = Pointer to CoolDown
	ld a , (hl)						;; A = CoolDown Value
	or a 							;; Active Flags
	jr z , _cc_mine					;; Skip if shot cooldown == 0
	dec (hl)						;; Decrement shot CoolDown Value
_cc_mine:
	ld hl , #player_mine_cooldown	;; HL = Pointer to Mine CoolDown
	ld a , (hl)						;; A = Mine CoolDown Value
	or a 							;; Active Flags
	ret z 							;; Return if mine cooldown == 0
	dec (hl)						;; Decrement mine CoolDown Value
ret
;;===============================================================================
;; FUNCTION DAMAGE_COOLDOWN_CONTROL
;; Decrements player_damage_cooldown by 1 if non-zero.
;; Input:  None
;; Output: None
;;===============================================================================
damage_cooldown_control::
	ld hl , #player_damage_cooldown	;; HL = Pointer to CoolDown
	ld a , (hl)						;; A = CoolDown Value
	or a 							;; Active Flags
	ret z 							;; Return if cooldown == 0
	dec (hl)						;; Decrement CoolDown Value
ret
;;===============================================================================
;; FUNCTION SELECT_PLAYER_SPRITE
;;===============================================================================
select_player_sprite:
	ld hl , #player_vision	;; Pointer to Player Vision
	ld  a , (hl)			;; A = Player Vision
	ld  b , a  				;; B = A
	inc hl					;; Next Position (last_vision)
	sub (hl)				;; A = A - (HL)
	ret z 					;; If A = 0 Return
	ld (hl) , b				;; (HL)last vision = B(New vision)
	ld    a , b 			;; A = B
	add   a 				;; A = A + A
	ld  hl , #player_sprites;; Pointer to Player Sprites
	call simple_loop_inc_hl ;; HL = Player Sprite Position
	ld   e , (hl)			;; First Part of Sprite
	inc hl 					;; Next Position
	ld   d , (hl)			;; Second Part of Pointer
	ld  (actual_sprite) , de
	ld   a , #1
	ld  (player_clean_dirty) , a
	ld  (frame_redraw_dirty) , a
ret
;;===============================================================================
;; FUNCTION CLEAN_MOVED_PLAYER_ASM
;; Erases the player's previous VRAM position if moved or facing changed, and
;; updates last coords.
;; Input:  None
;; Output: None
;;===============================================================================
clean_moved_player_asm::
	ld hl , #player_position
	call check_sprite_draw
	jr nz , _cmp_do_clean
	ld a  , (player_clean_dirty)
	or a
	ret z
_cmp_do_clean:
	xor a
	ld (player_clean_dirty) , a
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	ld hl , #player_position
	call clean_last_position_entity
	ld hl , #player_position
	call update_entity_position
ret

;;===============================================================================
;; FUNCTION DRAW_PLAYER_EARLY_ASM
;; Draws the player early in the frame (OR-preserving frame_redraw_dirty so
;; PASS 2 heals blink-off erasures, and clearing player_dirty_after) to minimize
;; beam-chase flicker.
;; Input:  None
;; Output: None
;;===============================================================================
draw_player_early_asm::
	ld  a , (frame_redraw_dirty)
	push af
	ld  e , #0						;; E = 0: allow unmasked draw when open floor
	call _draw_player_common
	ld  hl , #frame_redraw_dirty
	pop af
	or  (hl)
	ld  (hl) , a
	xor a
	ld  (player_dirty_after) , a
ret

;;===============================================================================
;; FUNCTION DRAW_PLAYER_ASM
;; Renders the player sprite (with invulnerability blink when
;; player_damage_cooldown != 0) when frame_redraw_dirty is set. Always draws
;; masked so room entry, pause resume, and PASS 3 overlap redraws preserve
;; underlying pixels.
;; Input:  None
;; Output: None
;;===============================================================================
draw_player_asm::
	ld  e , #1						;; E = 1: always draw masked
_draw_player_common:
	ld a  , (player_dash_timer)
	or a
	jr nz , _draw_player_force
	ld a  , (player_damage_cooldown)
	or a
	jr z , _draw_player_chk_dirty
	and #2
	jr z , _draw_player_force
	ld hl , #player_position
	call clean_last_position_entity
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	ret
_draw_player_chk_dirty:
	ld a  , (frame_redraw_dirty)
	or a
	ret z
_draw_player_force:
	ld a  , e
	rra								;; Carry = 1 (forced masked) or 0 (PASS 1 early)
	call nc , _player_overlap_guard_asm
	ld hl , #player_position
	ld  c , (hl)
	inc hl
	ld  e , (hl)
	inc hl
	inc hl
	ld  b , (hl)
	inc hl
	ld  d , (hl)
	ld hl , (actual_sprite)
	jr c  , _dp_call_masked
	call draw_sprite_at_asm
	jr _dp_clear_dirty
_dp_call_masked:
	call draw_sprite_masked_at_asm
_dp_clear_dirty:
	xor a
	ld (frame_redraw_dirty) , a
ret

;;===============================================================================
;; _PLAYER_OVERLAP_GUARD_ASM (module-private helper)
;; Checks whether the player's current 4x16 AABB overlaps any floor decor,
;; special-room/spike/blast layer, active enemy, stairs, enemy hazard/mine,
;; player mine, player bullet, or active object.
;; Input:  None (reads player_position, room flags, entity pools)
;; Output: Carry set (C) if overlap (must draw masked), Carry clear (NC) if clear
;; Clobbers: AF, BC, DE, HL, IX (preserves IY)
;;===============================================================================
_player_overlap_guard_asm:
	;; 1. Static / rare room layers (O(1) flag check)
	ld a  , (sr_mode)
	ld hl , #room_spikes_count
	or (hl)
	ld hl , #blast_fx_timer
	or (hl)
	jr nz , _pog_hit
	;; 2. Floor decor overlap (last == current after clean_moved_player_asm)
	ld hl , #player_position
	call check_floor_decor_overlap_asm
	jr nz , _pog_hit
	;; 3. Active enemies (independent of player_damage_cooldown; leaves D=px, E=px+pw,
	;;    (_ovl_ly)=py, (_ovl_ly2)=py+ph)
	call check_player_enemy_overlap_asm
	jr nz , _pog_hit
	;; 4. O(1) combined zero-count early exit across stairs/objects/hazards/mines/bullets
	ld a  , (set_stairs)
	ld hl , #active_objects_count
	or (hl)
	ld hl , #enemy_hazards_active
	or (hl)
	ld hl , #player_mines_active
	or (hl)
	ld hl , #active_attack_count
	or (hl)
	ret z                           ;; All 5 pools empty -> Carry = 0
	;; 5. Bounded per-entity AABB pool scans with O(1) per-pool zero-count early exits
	ld (_ovl_ent_lx2) , de
	ld hl , #_POG_POOLS
_pog_pool_loop:
	ld a  , (hl)                    ;; A = max_count (0 = end of table)
	or a                            ;; Clears Carry
	ret z                           ;; All pools disjoint -> Carry = 0
	inc hl
	ld b  , a                       ;; B = max_count
	ld c  , (hl)                    ;; C = flag_stride
	inc hl
	ld e  , (hl)
	inc hl
	ld d  , (hl)                    ;; DE = counter_ptr
	inc hl
	ld a  , (de)                    ;; A = active count
	or a
	jr nz , _pog_scan_pool
	inc hl                          ;; Skip flag_ptr (2B) + tentity_ptr (2B)
	inc hl
	inc hl
	inc hl
	jr _pog_pool_loop
_pog_scan_pool:
	ld e  , (hl)
	inc hl
	ld d  , (hl)                    ;; DE = flag_ptr
	inc hl
	push de
	pop ix                          ;; IX = flag_ptr
	ld e  , (hl)
	inc hl
	ld d  , (hl)                    ;; DE = tentity_ptr
	inc hl
	push hl                         ;; Save next table entry pointer
	ex de , hl                      ;; HL = tentity_ptr
_pog_slot_loop:
	push af                         ;; Save remaining active count
	ld a  , 0(ix)
	or a
	jr z  , _pog_slot_next
	push bc
	push hl
	ld de , (_ovl_ent_lx2)          ;; D = px, E = px + pw
	ld bc , (_ovl_ly)               ;; C = py, B = py + ph
	call _test_entity_aabb_overlap
	pop hl
	pop bc
	jr c  , _pog_pool_hit
	pop af                          ;; A = remaining active count
	dec a
	jr z  , _pog_pool_done          ;; Early exit once all active slots visited
	push af
_pog_slot_next:
	ld d  , #0
	ld e  , c
	add ix , de                     ;; IX += flag_stride
	ld a  , c
	cp #6
	jr nc , _pog_adv_hl
	ld a  , #6
_pog_adv_hl:
	call simple_loop_inc_hl         ;; HL += max(6, flag_stride)
	pop af
	djnz _pog_slot_loop
_pog_pool_done:
	pop hl                          ;; Restore next table entry pointer
	jr _pog_pool_loop
_pog_pool_hit:
	pop af                          ;; Discard remaining active count
	pop hl                          ;; Discard next table entry pointer
_pog_hit:
	scf                             ;; Carry = 1 (overlap -> masked draw)
ret

;; Pool descriptor table (8 bytes/entry + 0 sentinel):
;;   .db max_count, flag_stride
;;   .dw counter_ptr, flag_ptr, tentity_ptr
_POG_POOLS:
	.db #1  , #0
	.dw set_stairs           , set_stairs    , exit_position
	.db #6  , #10
	.dw enemy_hazards_active , enemy_hazards , enemy_hazards + 4
	.db #3  , #8
	.dw player_mines_active  , player_mines  , player_mines + 2
	.db #10 , #5
	.dw active_attack_count  , all_attacks   , all_attack_position
	.db #10 , #1
	.dw active_objects_count , all_objects   , all_position_objects
	.db #0

;;===============================================================================
;; FUNCTION RESOLVE_MOVE_DIRECTION
;; Decodes directional bits (0..3: Down/Up/Right/Left) in A into a 0..3 facing
;; value with sticky diagonal preference against player_vision. Falls back to
;; player_vision when bits 0..3 are all zero.
;; Input:  A = action bitmask
;; Output: A = resolved direction (0=Down, 1=Up, 2=Right, 3=Left)
;;===============================================================================
resolve_move_direction:
	and #0x0F					;; Keep only directional bits (S,W,D,A)
	jr z , _rmd_fallback		;; No directional input -> fallback to player_vision
	ld d , a					;; D = directional bits
	ld e , #0xFF				;; E = active horizontal dir (2/3) or 0xFF if none
	bit 2 , d					;; D (Right)
	jr z , _rmd_chk_left
	ld e , #2
	jr _rmd_chk_vert
_rmd_chk_left:
	bit 3 , d					;; A (Left)
	jr z , _rmd_chk_vert
	ld e , #3
_rmd_chk_vert:
	bit 0 , d					;; S (Down)
	jr z , _rmd_chk_up
	ld d , #0					;; D = active vertical dir (0=Down)
	jr _rmd_apply_vert
_rmd_chk_up:
	bit 1 , d					;; W (Up)
	jr z , _rmd_horiz_only
	ld d , #1					;; D = active vertical dir (1=Up)
_rmd_apply_vert:
	ld a , e
	cp #0xFF
	jr z , _rmd_ret_vert		;; Vertical only -> return D
	ld a , (player_vision)		;; Both axes active: keep current vision if it matches either
	cp e
	ret z
	cp d
	ret z
_rmd_ret_vert:
	ld a , d
	ret
_rmd_horiz_only:
	ld a , e
	ret
_rmd_fallback:
	ld a , (player_vision)
	ret

;;===============================================================================
;; FUNCTION UPDATE_PLAYER_VISION
;; Updates player_vision from directional bits (0..3) in A while preserving
;; sticky diagonal facing when both axes are held and current vision matches
;; either active axis. Leaves player_vision unchanged if no direction is held.
;; Input:  A = actual_action bitmask
;; Output: None
;;===============================================================================
update_player_vision:
	bit 4 , a					;; SPACE / Joy0_Fire1 held?
	ret nz						;; Strafe-lock: keep player_vision
	ld b , a					;; Save actual_action
	ld a , (aim_action)
	or a						;; Any cursor aim key held?
	ret nz						;; Aim override: keep player_vision
	ld a , b
	call resolve_move_direction
	ld (player_vision) , a
	ret

;;===============================================================================
;; FUNCTION MOVE_PLAYER_GENERAL
;;===============================================================================
move_player_bitmask:
	ld d , a					;; D = action bitmask
	ld b , #0					;; B = dx
	ld c , #0					;; C = dy
	ld hl , #player_skills
	bit 2 , d					;; D (Right)
	jr z , _check_bit_left
	ld b , (hl)
	jr _check_bit_vert
_check_bit_left:
	bit 3 , d					;; A (Left)
	jr z , _check_bit_vert
	ld a , (hl)
	neg
	ld b , a
_check_bit_vert:
	inc hl						;; spY
	bit 0 , d					;; S (Down)
	jr z , _check_bit_up
	ld c , (hl)
	jr _do_move_axes
_check_bit_up:
	bit 1 , d					;; W (Up)
	jr z , _do_move_axes
	ld a , (hl)
	neg
	ld c , a
_do_move_axes:
	ld a , b
	or c
	ret z
	ld a , b
	or a
	jr z , _move_y_axis
	push bc
	ld c , #0
	ld hl , #player_position
	call move_entity_asm
	ld iy , #player_position
	call check_obstacle_collision_asm
	or a
	jr nz , _x_obs_revert
	call check_solid_enemy_collision_asm
	or a
	jr z , _x_obs_ok
_x_obs_revert:
	ld a , 2(iy)
	ld 0(iy) , a
_x_obs_ok:
	pop bc
_move_y_axis:
	ld a , c
	or a
	jr z , _after_move_axes
	ld b , #0
	ld hl , #player_position
	call move_entity_asm
	ld iy , #player_position
	call check_obstacle_collision_asm
	or a
	jr nz , _y_obs_revert
	call check_solid_enemy_collision_asm
	or a
	jr z , _after_move_axes
_y_obs_revert:
	ld a , 5(iy)
	ld 3(iy) , a
_after_move_axes:
	jp select_player_sprite
;;===============================================================================
;; FUNCTION PLAYER_ATTACK
;; Fires a player projectile along player_vision if player_cooldown == 0 and
;; sets player_cooldown to player_skills[5] (fire rate).
;; Input:  None
;; Output: None
;;===============================================================================
player_attack::
	ld a  , (player_cooldown)
	or a
	ret nz
	ld a  , (player_skills + 5)
	ld (player_cooldown) , a
	ld de , #player_position
	ld hl , #player_vision
	jp set_attack_into_screen
;;===============================================================================
;; FUNCTION PLAYER_PLACE_MINE
;; Places a player mine if player_mine_cooldown == 0 and player_bag[2] > 0; sets
;; player_mine_cooldown to 20 ticks and decrements mine count by 1.
;; Input:  None
;; Output: None
;;===============================================================================
player_place_mine::
	ld a  , (player_mine_cooldown)
	or a
	ret nz
	ld a  , (player_bag + 2)
	or a
	ret z
	call spawn_player_mine_asm
	or a
	ret z
	ld a  , #20
	ld (player_mine_cooldown) , a
	ld a  , #2
	ld e  , #-1
	jp player_add_consumables_values_asm
;;===============================================================================
;; FUNCTION SET_DAMAGE_COOLDOWN
;; Sets player_damage_cooldown to 150 ticks (3 seconds at 50Hz).
;; Input:  None
;; Output: None
;;===============================================================================
set_damage_cooldown::
	ld hl , #player_damage_cooldown
	ld (hl) , #150
	ld a  , #3
	call sfx_play_id_asm
	ld a  , #0x0C
	jp trigger_border_flash_asm
;;===============================================================================
;; FUNCTION CLEAR_PLAYER_ASM
;; Erases the player's last VRAM position.
;; Input:  None
;; Output: None
;;===============================================================================
clear_player_asm::
	ld hl , #player_position
	jp clean_last_position_entity