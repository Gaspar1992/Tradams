;; ============================================================================
;; enemy_combat.s - Enemy Collision Detection, Damage & Knockback
;;
;; Responsibilities:
;;   - Resolves player projectile hits against active enemies
;;     (enemies_bullet_collision_asm), supporting piercing cooldowns,
;;     boss armor/intangibility, and Snake tail damage routing.
;;   - Handles enemy contact damage and knockback against the player
;;     (player_enemies_collision_asm).
;;   - Provides mine contact checks (mine_check_enemy_contact_asm), solid
;;     enemy obstacle checks (check_solid_enemy_collision_asm), and AoE
;;     mine explosion damage (mine_explode_damage_asm).
;; ============================================================================

.area _DATA

.include "src/entities/enemy_constants.inc"

.globl all_defined_enemies
.globl all_enemy_position
.globl ensure_active_enemies_asm
.globl active_enemy_count
.globl active_enemy_list
.globl get_enemy_position
.globl get_enemy_def_ptr_asm
.globl get_enemy_skills
.globl get_enemy_archetype_asm
.globl get_indexed_ptr_asm
.globl revert_entity_pos_asm

_pec_y1: .db #0
_pec_y2: .db #0
.globl simple_loop_inc_hl
.globl collision_entities_asm
.globl move_entity_safe_asm
.globl check_other_enemy_collision_asm
.globl all_attacks
.globl active_attack_count
.globl disabled_actual_attack
.globl get_attack_position
.globl max_attack_into_screen_asm
.globl player_position
.globl player_damage_cooldown
.globl player_add_skills_values_asm
.globl set_damage_cooldown
.globl player_shot_flags
.globl attack_pierce_cd
.globl ai_is_slot_hidden_asm
.globl enemy_phase

.globl enemy_hit_flash
.globl enemy_stun_timer
.globl enemy_ai_timer
.globl enemy_spawn_grace
.globl cpct_getRandom_lcg_u8_asm
.globl jumper_tired
.globl burrower_hidden
.globl burrower_phase
.globl burrower_stunned
.globl snake_damage_tail_asm
.globl overlord_vulnerable
.globl sfx_play_id_asm
.globl trigger_border_flash_asm

active_attack_list:  .ds 10
_bec_list_len:       .db #0

.area _CODE

;;===============================================================================
;; FUNCTION ENEMIES_BULLET_COLLISION_ASM
;; Builds a compact active bullet list and tests collisions against all
;; tangible active enemies, applying damage and hit-flash (10 ticks) or
;; routing Snake body hits to snake_damage_tail_asm.
;; Input:  None
;; Output: None
;;===============================================================================
enemies_bullet_collision_asm::
	ld a  , (active_attack_count)
	or a
	ret z
	call ensure_active_enemies_asm
	ret z
	;; Build compact active_attack_list; early-out if 0 bullets active
	ld a  , (max_attack_into_screen_asm)
	ld b  , a
	ld c  , #0
	ld hl , #all_attacks
	ld de , #active_attack_list
	xor a
	ld (active_attack_count) , a
_bec_scan_atk:
	ld a  , (hl)
	or a
	jr z  , _bec_scan_next
	ld a  , c
	ld (de) , a
	inc de
	ld a  , (active_attack_count)
	inc a
	ld (active_attack_count) , a
_bec_scan_next:
	push de
	ld de , #5
	add hl , de
	pop de
	inc c
	djnz _bec_scan_atk
	ld a  , (active_attack_count)
	ld (_bec_list_len) , a
	or a
	ret z

	ld hl , #active_enemy_list
	ld  b , #0
	ld  a , (active_enemy_count)
	ld  b , a
_loop_enemies_bullet_collision:
	ld  c , (hl)						;; C = active enemy slot index
	push bc 							;; Save BC (B=rem, C=slot) ----------(0)
	push hl 							;; Save active_enemy_list ptr --------(1)
	call get_enemy_def_ptr_asm
	push hl								;; Save defined enemy ptr ------------(2)
	ld  a , (hl)						;; A = active flag
	or  a
	jr  z , _next_enemy_to_evaluate		;; Skip slot deactivated earlier this pass
	call _is_burrower_intangible
	jr nz , _next_enemy_to_evaluate
	call bullet_enemy_check_collision   ;; A = Collision && IY = Bullet Pointer
	jr z  , _next_enemy_to_evaluate
	pop hl 								;; Recover defined enemy ptr ---------(2A)
	pop de 								;; Discard list ptr ------------------(1A)
	pop bc 								;; Recover BC ------------------------(0A)
	push bc 							;; Save BC ---------------------------(0)
	push de 							;; Save list ptr ---------------------(1)
	push hl 							;; Save defined enemy ptr ------------(2)
	call _is_boss_armored
	jr z  , _bec_not_armored
	ld a  , #9							;; SFX_CLINK
	call sfx_play_id_asm
	ld a  , #0x0B						;; Bright white border flash
	call trigger_border_flash_asm
	jr _next_enemy_to_evaluate			;; Armored boss absorbs bullet
_bec_not_armored:
	call _get_enemy_type_from_def
	cp #ENEMY_SNAKE_BODY
	jr nz , _bec_damage
	ld a  , 4(iy)
	call snake_damage_tail_asm
	jr _next_enemy_to_evaluate
_bec_damage:
	call get_enemy_skills
	push hl 							;; Save HL Values -------------------(3)
	pop ix 								;; Recover HL Values into IX --------(3)
	ld a , 2(ix)						;; A = Enemy Life Points
	sub 4(iy)							;; A = A - IY
	jr nc , _bec_hp_ok
	xor a
_bec_hp_ok:
	ld 2(ix) , a						;; Decrement Life Points
	pop hl
	pop de
	pop bc
	push bc
	push de
	push hl
	ld a , c
	ld hl , #enemy_hit_flash
	call simple_loop_inc_hl
	ld (hl) , #10
	ld a  , #5
	call sfx_play_id_asm
_next_enemy_to_evaluate:
	pop hl 								;; Discard defined enemy ptr --------(2B)
	pop hl 								;; Recover active_enemy_list ptr ----(1B)
	inc hl								;; Next active slot in list
	pop bc 								;; Recover BC -----------------------(0B)
	djnz _loop_enemies_bullet_collision
	jp ensure_active_enemies_asm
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
	ld a  , (active_attack_count)
	or a
	ret z
	ld a  , (_bec_list_len)
	ld  b , a							;; B = Scanned bullet list length
	ld hl , #active_attack_list
_loop_bullet_enemy_collision:
	ld  c , (hl)						;; C = active attack slot index
	push bc 							;; Save BC (B=rem, C=slot) -----------(1)
	push hl 							;; Save active_attack_list ptr -------(2)
	ld a  , c
	add a
	add a
	add c								;; A = slot * 5
	ld e  , a
	ld d  , #0
	ld hl , #all_attacks
	add hl , de							;; HL = attack struct ptr
	ld a , (hl)							;; A = Active Bullet Value
	or a 								;; Active Flags
	jr z , _next_bullet_to_evaluate
	push hl								;; Save attack struct ptr ------------(3)
	call get_attack_position			;; HL = Attack Position
	push hl 							;; Save HL Values --------------------(4)
	pop iy 								;; Recover HL Values into  IY --------(4)
	call collision_entities_asm
	or a  								;; Active Flags
	jr z , _next_bullet_pop3			;; JUMP If no exist Collision
	pop iy 								;; Recover IY = attack struct --------(3A)
	pop de 								;; Discard list ptr ------------------(2A)
	pop bc 								;; Recover BC ------------------------(1A)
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
	push de
	jr _next_bullet_to_evaluate
_bec_pierce_hit:
	ld (hl) , #4
	ld a  , #1
	or a
ret
_bec_kill_bullet:
	ld 2(iy) , #0						;; Bullet Life = 0
	push iy								;; Save IY = attack struct ptr
	push iy
	pop ix								;; IX = attack struct ptr
	call get_attack_position			;; HL = attack pos ptr (C = slot)
	push hl
	pop iy								;; IY = attack pos ptr
	call disabled_actual_attack			;; Clears active, decrements count, erases sprite
	pop iy								;; Restore IY = attack struct ptr for damage read
	ld a , #1 							;; A = 1
	or a 								;; Active Flags
ret
_next_bullet_pop3:
	pop hl								;; Discard attack struct ptr --------(3B)
_next_bullet_to_evaluate:
	pop hl 								;; Recover active_attack_list ptr ---(2B)
	inc hl
	pop bc 								;; Recover BC -----------------------(1B)
	djnz _loop_bullet_enemy_collision
	xor a 								;; A = 0
ret

;;===============================================================================
;; FUNCTION PLAYER_ENEMIES_COLLISION_ASM
;; Checks contact between the player and tangible EFLAG_CONTACT_DMG enemies when
;; player_damage_cooldown == 0; deals damage, sets cooldown, and applies
;; knockback + stun/AI timer unless EFLAG_NO_KNOCKBACK is set.
;; Input:  None
;; Output: None
;;===============================================================================
player_enemies_collision_asm::
	ld hl , #player_damage_cooldown		;; HL = Player Damage Cooldown
	ld a , (hl)							;;  A = Value
	or a 								;; Active Flags
	ret nz 								;; Return if Cooldown != 0
	;; Precompute player AABB: [D=px, E=px+pw, _pec_y1=py, _pec_y2=py+ph]
	ld hl , #player_position
	ld d  , (hl)
	inc hl
	ld a  , d
	add (hl)
	ld e  , a
	inc hl
	inc hl
	ld a  , (hl)
	ld (_pec_y1) , a
	inc hl
	add (hl)
	ld (_pec_y2) , a

	ld ix , #all_defined_enemies
	ld hl , #all_enemy_position
	ld bc , #(max_enemies_by_room << 8) | 0
_loop_player_enemies_collision:
	ld a  , 0(ix)
	or a
	jr z  , _pec_skip_0
	;; Fast inline AABB reject before archetype/intangibility calls
	ld a  , (hl)
	cp e
	jr nc , _pec_skip_0
	inc hl
	add (hl)
	cp d
	jr c  , _pec_skip_1
	jr z  , _pec_skip_1
	inc hl
	inc hl
	ld a  , (_pec_y2)
	cp (hl)
	jr c  , _pec_skip_3
	jr z  , _pec_skip_3
	ld a  , (hl)
	inc hl
	add (hl)
	push hl
	ld hl , #_pec_y1
	cp (hl)
	pop hl
	jr c  , _pec_skip_4
	jr z  , _pec_skip_4
	jp _pec_on_hit
_pec_skip_0:
	inc hl
_pec_skip_1:
	inc hl
	inc hl
_pec_skip_3:
	inc hl
_pec_skip_4:
	inc hl
	inc hl
_pec_advance_ix:
	push de
	ld de , #defined_enemy_params
	add ix , de
	pop de
	inc c
	dec b
	jp nz , _loop_player_enemies_collision
ret

_pec_on_hit:
	;; Overlap confirmed -> advance HL to next slot (+2) and run full hit handler
	inc hl
	inc hl
	push hl
	push ix
	push bc
	push ix
	pop hl
	push bc
	push hl
	ld a  , c
	ld hl , #enemy_spawn_grace
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jp nz , _next_PE_collision
	pop hl
	push hl
	call _is_burrower_intangible
	jp nz , _next_PE_collision
	call _get_enemy_archetype_flags
	bit 0 , a							;; EFLAG_CONTACT_DMG
	jp z , _next_PE_collision
	pop hl 								;; Recover HL Values
	pop bc 								;; Recover BC Values
	push bc 							;; Save BC Values
	push hl 							;; Save HL Values
	call get_enemy_skills
	push hl 							;; Save HL Values
	pop  ix 							;; Recover HL Values into IX
	ld a , 2(ix)						;; A = Enemy Life Points
	or a
	jp z , _next_PE_collision			;; Skip dead enemy (HP == 0)
	jp m , _next_PE_collision			;; Skip negative HP enemy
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
	call _get_enemy_archetype_flags
	bit 2 , a							;; EFLAG_NO_KNOCKBACK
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
	call revert_entity_pos_asm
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
	pop hl
	pop bc
_pec_hit_cleanup:
	pop bc
	pop ix
	pop hl
	ld a  , (player_damage_cooldown)
	or a
	ret nz
	;; Reload D=px, E=px+pw after hit path
	push hl
	ld hl , #player_position
	ld d  , (hl)
	inc hl
	ld a  , d
	add (hl)
	ld e  , a
	pop hl
	jp _pec_advance_ix

;;===============================================================================
;; FUNCTION MINE_CHECK_ENEMY_CONTACT_ASM
;; Checks if any active enemy overlaps the given mine entity.
;; Input:  IY = Mine entity position pointer
;; Output: A = 1 if contact, 0 otherwise
;;===============================================================================
mine_check_enemy_contact_asm::
	ld de , #_mine_contact_cb
	jp _for_each_active_enemy

_mine_contact_cb:
	call _is_burrower_intangible
	jr nz , _solid_cb_miss
	call get_enemy_position
	push hl
	pop ix
	call collision_entities_asm
	or a
	ret z
	ld a  , #1
	ret

;;===============================================================================
;; FUNCTION CHECK_SOLID_ENEMY_COLLISION_ASM
;; Tests whether an entity collides with any active enemy marked EFLAG_SOLID.
;; Input:  IY = Entity position pointer
;; Output: A = 1 (NZ) if colliding with a solid enemy, 0 (Z) otherwise
;; Preserves: IY
;;===============================================================================
check_solid_enemy_collision_asm::
	ld de , #_solid_enemy_cb
	jp _for_each_active_enemy

_solid_enemy_cb:
	call _get_enemy_archetype_flags
	bit 1 , a							;; EFLAG_SOLID
	jr z  , _solid_cb_miss
	call get_enemy_position
	push hl
	pop ix
	push iy
	call collision_entities_asm
	pop iy
	or a
	ret z
	ld a  , #1
	ret
_solid_cb_miss:
	xor a
	ret

;;===============================================================================
;; FUNCTION MINE_EXPLODE_DAMAGE_ASM
;; Deals 8 AoE damage (and 10-tick hit flash) to all tangible, unarmored
;; active enemies within blast range of the detonating mine.
;; Input:  IY = Mine entity position pointer
;; Output: None
;;===============================================================================
mine_explode_damage_asm::
	ld de , #_mine_dmg_cb
	jp _for_each_active_enemy

_mine_dmg_cb:
	call _is_burrower_intangible
	jr nz , _mine_dmg_ret
	call _is_boss_armored
	jr nz , _mine_dmg_ret
	push bc
	push hl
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
	jr nc , _mine_dmg_pop_ret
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
	jr nc , _mine_dmg_pop_ret
_my_hit:
	pop hl
	pop bc
	call _get_enemy_type_from_def
	cp #ENEMY_SNAKE_BODY
	jr nz , _mine_normal_dmg
	ld a  , #8
	call snake_damage_tail_asm
	jr _mine_dmg_ret
_mine_normal_dmg:
	push bc
	call get_enemy_skills
	push hl
	pop ix
	ld a  , 2(ix)
	sub #8
	jr nc , _mine_hp_ok
	xor a
_mine_hp_ok:
	ld 2(ix) , a
	pop bc
	ld a  , c
	ld hl , #enemy_hit_flash
	call simple_loop_inc_hl
	ld (hl) , #10
	jr _mine_dmg_ret
_mine_dmg_pop_ret:
	pop hl
	pop bc
_mine_dmg_ret:
	xor a
	ret

;;===============================================================================
;; _FOR_EACH_ACTIVE_ENEMY
;; Ensures active_enemy_list is up to date and iterates its active_enemy_count
;; entries. For each active slot C, resolves HL = &all_defined_enemies[C], saves
;; BC, DE, HL, and invokes callback DE via trampoline (preserving IY).
;; Stops early returning A (NZ) when callback returns A != 0; otherwise returns
;; A = 0 (Z) after all active entries finish.
;; Input:  DE = callback address
;; Output: A  = callback result (NZ) or 0 (Z)
;;===============================================================================
_for_each_active_enemy:
	call ensure_active_enemies_asm
	ret z
	ld b  , a
	ld hl , #active_enemy_list
_feae_loop:
	ld c  , (hl)
	push bc
	push de
	push hl
	call get_enemy_def_ptr_asm
	call _feae_invoke
	pop hl
	pop de
	pop bc
	or a
	ret nz
	inc hl
	djnz _feae_loop
	xor a
	ret
_feae_invoke:
	push de
	ret

;;===============================================================================
;; _GET_ENEMY_TYPE_FROM_DEF
;; Reads enemy type ID at offset +3 of a defined_enemy struct.
;; Input:  HL = pointer to all_defined_enemies[slot]
;; Output: A  = enemy type ID
;; Preserves: BC, DE, HL, IX, IY
;;===============================================================================
_get_enemy_type_from_def:
	push hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	pop hl
	ret

;;===============================================================================
;; _GET_ENEMY_ARCHETYPE_FLAGS
;; Reads the archetype flags byte (+4) for the defined enemy pointed to by HL.
;; Input:  HL = pointer to all_defined_enemies[slot]
;; Output: A  = archetype flags byte, HL = pointer to archetype flags byte
;; Preserves: BC, DE, IX, IY
;;===============================================================================
_get_enemy_archetype_flags:
	call _get_enemy_type_from_def
	call get_enemy_archetype_asm
	inc hl
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	ret


;; Returns A != 0 (NZ) when slot is hidden (Mole/Burrower) or Burrower is diving/telegraphing.
_is_burrower_intangible:
	call ai_is_slot_hidden_asm
	ret nz
	call _get_enemy_type_from_def
	cp #ENEMY_BURROWER
	jr z  , _ibi_chk
	cp #ENEMY_MOLE
	jr z  , _ibi_mole
	xor a
ret
_ibi_mole:
	push hl
	ld a  , c
	ld hl , #enemy_phase
	call get_indexed_ptr_asm
	ld a  , (hl)
	pop hl
	cp #2                           ;; MOLE phase 2 = TELEGRAPH (harmless warning)
	jr z  , _ibi_yes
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
	call _get_enemy_type_from_def
	cp #ENEMY_JUMPER
	jr z  , _iba_jumper
	cp #ENEMY_BURROWER
	jr z  , _iba_burrower
	cp #ENEMY_SNAKE_HEAD
	jr z  , _iba_always
	cp #ENEMY_OVERLORD
	jr z  , _iba_overlord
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
_iba_overlord:
	ld a  , (overlord_vulnerable)
	xor #1
ret
