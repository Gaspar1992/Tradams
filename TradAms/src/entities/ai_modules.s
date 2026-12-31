;; ============================================================================
;; ai_modules.s - Shared Enemy AI Utility Modules
;;
;; Responsibilities:
;;   - Manages per-slot AI timers/state (enemy_phase, enemy_subcount) and
;;     the bitmask of underground/intangible enemy slots (enemy_hidden_mask).
;;   - Provides shared movement, clamping, stun-check, burst-counter, and
;;     Snake-style wall-safe patrol helpers consumed by enemy_ai.s and
;;     archetype modules.
;; ============================================================================

.area _DATA

.globl player_position
.globl enemy_stun_timer
.globl enemy_stun_mask
.globl ENEMY_BIT_MASKS
.globl get_indexed_ptr_asm
.globl get_enemy_position
.globl get_enemy_skills
.globl move_entity_safe_asm
.globl is_dir_wall_blocked_asm
.globl _robot_state_to_dir
.globl _robot_pick_snake_dir

.include "src/entities/enemy_constants.inc"

enemy_hidden_mask:: .db #0
enemy_phase::       .ds 8
enemy_subcount::    .ds 8

.area _CODE

;;===============================================================================
;; AI_CHECK_STUN_ASM
;; Input: C = enemy slot (0..7)
;; Output: Z if ready (not stunned), NZ if stunned (and decremented)
;; Preserves: BC, IX
;;===============================================================================
ai_check_stun_asm::
	ld a  , (enemy_stun_mask)
	or a
	ret z
	push bc
	ld b  , a
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (hl)
	and b
	jr z  , _acs_ready
	ld b  , a							;; B = slot C bitmask (set in enemy_stun_mask)
	ld a  , c
	ld hl , #enemy_stun_timer
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _acs_clear_ready
	dec a
	ld (hl) , a
	jr nz , _acs_stunned
	call _acs_clear_bit_b
_acs_stunned:
	pop bc
	or #1
	ret
_acs_clear_ready:
	call _acs_clear_bit_b
_acs_ready:
	pop bc
	xor a
	ret
_acs_clear_bit_b:
	ld hl , #enemy_stun_mask
	ld a  , (hl)
	xor b
	ld (hl) , a
	ret

;;===============================================================================
;; AI_CLEAR_STUN_SLOT_ASM / AI_SET_STUN_ASM
;; Writes enemy_stun_timer[C] = A (0 for clear entry) and updates bit C in
;; enemy_stun_mask accordingly.
;; Input:  C = enemy slot (0..7), A = stun duration (ai_set_stun_asm only)
;; Output: None
;; Preserves: BC, DE, IX, IY (clobbers AF, HL)
;;===============================================================================
ai_clear_stun_slot_asm::
	xor a
ai_set_stun_asm::
	push af
	ld a  , c
	ld hl , #enemy_stun_timer
	call get_indexed_ptr_asm
	pop af
	ld (hl) , a
	or a
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	push af								;; Preserve Z flag (A == 0) across pointer add
	call get_indexed_ptr_asm
	pop af
	ld a  , (hl)
	ld hl , #enemy_stun_mask
	jr z  , _ass_clear
	or (hl)
	ld (hl) , a
	ret
_ass_clear:
	cpl
	and (hl)
	ld (hl) , a
	ret

;;===============================================================================
;; AI_AXIS_STEP_ASM
;; Input: A = target, D = current, E = max step
;; Output: A = signed clamped step (0 = reached)
;;===============================================================================
ai_axis_step_asm::
	sub d
	ret z
	jr c  , _aas_neg
	cp e
	ret c
	ld a  , e
	ret
_aas_neg:
	neg
	cp e
	jr c  , _aas_neg_ok
	ld a  , e
_aas_neg_ok:
	neg
	ret

;;===============================================================================
;; AI_CLAMP_TARGET_TO_ROOM_ASM
;; Input:  B = center_offset_x, C = center_offset_y, D = max_x, E = max_y
;; Output: D = clamped target X in [4..max_x], E = clamped target Y in [40..max_y]
;;===============================================================================
ai_clamp_target_to_room_asm::
	ld a  , (player_position)
	sub b
	jr nc , _act_x_min
	ld a  , #4
_act_x_min:
	cp #4
	jr nc , _act_x_max
	ld a  , #4
_act_x_max:
	cp d
	jr c  , _act_x_ok
	ld a  , d
_act_x_ok:
	ld d  , a
	ld a  , (player_position + 3)
	sub c
	jr nc , _act_y_min
	ld a  , #40
_act_y_min:
	cp #40
	jr nc , _act_y_max
	ld a  , #40
_act_y_max:
	cp e
	jr c  , _act_y_ok
	ld a  , e
_act_y_ok:
	ld e  , a
	ret

;;===============================================================================
;; AI_BURST_EXHAUST_ADVANCE_ASM
;; Input:  HL = ptr to attack count byte, B = max_attacks
;; Output: Z if burst exhausted (count reset to 0), NZ if more attacks remain
;;===============================================================================
ai_burst_exhaust_advance_asm::
	inc (hl)
	ld a  , (hl)
	cp b
	jr c  , _abe_more
	ld (hl) , #0
	xor a
	ret
_abe_more:
	ld a  , #1
	or a
	ret

;;===============================================================================
;; HIDDEN SLOT HELPERS (underground / intangible state for slots 0..7)
;;===============================================================================

;;===============================================================================
;; AI_SET_HIDDEN_SLOT_ASM
;; Marks an enemy slot as hidden/intangible in enemy_hidden_mask.
;; Input:  C = enemy slot index (0..7)
;; Output: None (updates enemy_hidden_mask)
;; Preserves: BC, DE, IX, IY
;;===============================================================================
ai_set_hidden_slot_asm::
	push hl
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (enemy_hidden_mask)
	or (hl)
	ld (enemy_hidden_mask) , a
	pop hl
	ret

;;===============================================================================
;; AI_CLEAR_HIDDEN_SLOT_ASM
;; Clears an enemy slot's hidden/intangible bit in enemy_hidden_mask.
;; Input:  C = enemy slot index (0..7)
;; Output: None (updates enemy_hidden_mask)
;; Preserves: BC, DE, IX, IY
;;===============================================================================
ai_clear_hidden_slot_asm::
	push hl
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (hl)
	cpl
	ld hl , #enemy_hidden_mask
	and (hl)
	ld (hl) , a
	pop hl
	ret

;; Input: C = slot (0..7) | Output: Z = visible, NZ = hidden
;; Preserves: BC, DE, HL, IX, IY
ai_is_slot_hidden_asm::
	push hl
	push de
	ld d  , #0
	ld e  , c
	ld hl , #ENEMY_BIT_MASKS
	add hl , de
	ld a  , (enemy_hidden_mask)
	and (hl)
	pop de
	pop hl
	ret

;;===============================================================================
;; AI_STEP_SNAKE_PATROL_ASM
;; Input:  IX = all_defined_enemies[c], C = slot index
;; Output: IY = enemy_position (moved with Snake wall-safe steering),
;;         A = 1 (NZ) if reverted on obstacle, 0 (Z) if clear
;; Preserves: BC, IX
;;===============================================================================
ai_step_snake_patrol_asm::
	call get_enemy_position				;; HL = &all_enemy_position[c] (preserves BC, IX)
	push hl
	pop iy								;; IY = &all_enemy_position[c]
	ld a  , 4(ix)
	call _robot_state_to_dir
	call is_dir_wall_blocked_asm
	jr nz , _ai_move_4way_dir_iy
	push bc
	call _robot_pick_snake_dir
	pop bc
	jr _ai_move_4way_dir_iy
;;===============================================================================
;; AI_MOVE_4WAY_DIR_ASM
;; Moves an enemy one step along its 4-way direction in 4(IX) using speed from
;; get_enemy_skills and move_entity_safe_asm (direct entry; Snake patrol jumps
;; directly to _ai_move_4way_dir_iy with IY already loaded).
;; Input:  IX = all_defined_enemies[c], C = slot index
;; Output: IY = enemy_position, A = 1 (NZ) if reverted on obstacle, 0 (Z) if clear
;; Preserves: BC, IX
;;===============================================================================
ai_move_4way_dir_asm::
	call get_enemy_position				;; HL = &all_enemy_position[c] (preserves BC, IX)
	push hl
	pop iy								;; IY = &all_enemy_position[c]
_ai_move_4way_dir_iy:
	call get_enemy_skills				;; HL = &all_enemy_skills[c] (preserves BC, IX, IY)
	push bc
	ld d  , (hl)						;; D = speed_x
	inc hl
	ld e  , (hl)						;; E = speed_y
	push iy
	pop hl								;; HL = &all_enemy_position[c]
	ld a  , 4(ix)
	ld bc , #0
	cp #ROBOT_RIGHT_STATE
	jr z  , _assp_r
	cp #ROBOT_UP_STATE
	jr z  , _assp_u
	cp #ROBOT_LEFT_STATE
	jr z  , _assp_l
	ld c  , e
	jr _assp_move
_assp_r:
	ld b  , d
	jr _assp_move
_assp_u:
	ld a  , e
	neg
	ld c  , a
	jr _assp_move
_assp_l:
	ld a  , d
	neg
	ld b  , a
_assp_move:
	call move_entity_safe_asm
	pop bc
	ret
