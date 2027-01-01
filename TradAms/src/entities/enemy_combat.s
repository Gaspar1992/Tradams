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

.globl all_enemy_position
.globl ensure_active_enemies_asm
.globl active_enemy_list
.globl active_enemy_mask
.globl solid_enemy_mask
.globl burrower_or_mole_mask
.globl active_enemies_dirty
.globl enemy_hidden_mask
.globl ENEMY_BIT_MASKS
.globl get_enemy_position
.globl get_enemy_def_ptr_asm
.globl get_enemy_skills
.globl get_enemy_archetype_asm
.globl get_indexed_ptr_asm
.globl revert_entity_pos_asm

_aabb_y1: .db #0
_aabb_y2: .db #0
.globl move_entity_safe_asm
.globl check_other_enemy_collision_asm
.globl all_attacks
.globl all_attack_position
.globl active_attack_count
.globl disabled_actual_attack
.globl get_attack_position
.globl max_attack_into_screen_asm
.globl player_position
.globl player_damage_cooldown
.globl last_damage_source
.globl player_add_skills_values_asm
.globl set_damage_cooldown
.globl player_shot_flags
.globl attack_pierce_cd
.globl ai_is_slot_hidden_asm
.globl enemy_phase

.globl enemy_hit_flash
.globl mark_enemy_c_timers_asm
.globl mark_enemy_c_dirty_asm
.globl ai_set_stun_asm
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

;; Packed active bullet AABB cache + ephemeral scratch in High-RAM (0xB380..0xB3B5)
;; Above EXT_OBJ_END (0xB380) and well below stack reserve (0xBF00); ephemeral to
;; enemies_bullet_collision_asm.
;; Layout per entry (10 x 5 B, 0xB380..0xB3B1): +0=bx1 (0xFF when deactivated mid-frame), +1=bx2, +2=by1, +3=by2, +4=slot
_bec_bullet_table = #0xB380
_bec_list_len     = #0xB3B2
_bec_ey1          = #0xB3B3
_bec_end_e        = #0xB3B4
_bec_intang_mask  = #0xB3B5

.area _CODE

;;===============================================================================
;; FUNCTION ENEMIES_BULLET_COLLISION_ASM
;; Builds a compact active bullet AABB table and tests collisions against all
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
	;; Build packed bullet AABB table [bx1, bx2, by1, by2, slot] in page 0xB3 (0xB380..0xB3B1).
	;; Precompute _bec_end_e = 0x80 + active_attack_count * 5 to stop immediately once all active bullets are packed.
	ld a  , (active_attack_count)
	ld (_bec_list_len) , a
	ld b  , a
	add a
	add a
	add b								;; A = active_attack_count * 5
	add #0x80							;; A = low byte of _bec_bullet_table end
	ld (_bec_end_e) , a
	ld a  , (max_attack_into_screen_asm)
	ld b  , a
	ld c  , #0
	ld ix , #all_attacks				;; IX = all_attacks[C] (+5/slot)
	ld hl , #all_attack_position		;; HL = all_attack_position[C] (+6/slot)
	ld de , #_bec_bullet_table			;; DE = packed table ptr (always page 0xB3)
_bec_scan_atk:
	ld a  , 0(ix)
	or a
	jr z  , _bec_scan_skip
	ld a  , (hl)						;; A = bx1
	ld (de) , a							;; entry[+0] = bx1
	inc e
	inc hl								;; HL -> bw (+1)
	add (hl)							;; A = bx1 + bw
	ld (de) , a							;; entry[+1] = bx2
	inc e
	inc hl								;; HL -> blx (+2)
	inc hl								;; HL -> by1 (+3)
	ld a  , (hl)						;; A = by1
	ld (de) , a							;; entry[+2] = by1
	inc e
	inc hl								;; HL -> bh (+4)
	add (hl)							;; A = by1 + bh
	ld (de) , a							;; entry[+3] = by2
	inc e
	ld a  , c							;; A = slot (0..9)
	ld (de) , a							;; entry[+4] = slot
	inc e
	ld a  , (_bec_end_e)
	cp e
	jr z  , _bec_scan_ok				;; All active bullets packed -> early exit
	inc hl								;; HL -> bly (+5)
	inc hl								;; HL -> next slot (+6)
	ld a  , e
	ld de , #5
	add ix , de							;; IX += 5
	ld d  , #0xB3						;; Restore high byte of _bec_bullet_table
	ld e  , a
	inc c
	djnz _bec_scan_atk
	jr _bec_scan_fallback
_bec_scan_skip:
	ld a  , e
	ld de , #5
	add ix , de							;; IX += 5
	inc e								;; DE = 6
	add hl , de							;; HL += 6
	ld d  , #0xB3						;; Restore high byte of _bec_bullet_table
	ld e  , a
	inc c
	djnz _bec_scan_atk
_bec_scan_fallback:
	;; Defensive fallback if active_attack_count exceeded actual active slots: count = (E - 0x80) / 5
	ld a  , e
	sub #0x80
	ld b  , #0xFF
_bec_div5:
	inc b
	sub #5
	jr nc , _bec_div5
	ld a  , b
	ld (_bec_list_len) , a
	ld (active_attack_count) , a
	or a
	ret z
_bec_scan_ok:
	ld a  , (enemy_hidden_mask)
	ld hl , #burrower_or_mole_mask
	or (hl)
	ld (_bec_intang_mask) , a			;; Combined intangibility mask (0 in standard rooms)
	ld a  , (active_enemy_mask)
	ld b  , a							;; B = active_enemy_mask (non-zero)
	ld c  , #0							;; C = enemy slot index (0..7)
	ld hl , #all_enemy_position			;; HL = &all_enemy_position[0] (+6/slot)
	srl b								;; Carry = slot 0 active, B = higher slots
	jr nc , _bec_enemy_skip
_bec_enemy_active:
	push bc								;; Save B=remaining mask, C=enemy slot --------(0)
	;; Hoist enemy AABB once: D = ex1, E = ex2, C = ey2, (_bec_ey1) = ey1
	ld d  , (hl)						;; D = ex1
	inc hl								;; HL -> ew (+1)
	ld a  , d
	add (hl)							;; A = ex1 + ew
	ld e  , a							;; E = ex2
	inc hl								;; HL -> elx (+2)
	inc hl								;; HL -> ey1 (+3)
	ld a  , (hl)						;; A = ey1
	ld (_bec_ey1) , a					;; (_bec_ey1) = ey1
	inc hl								;; HL -> eh (+4)
	add (hl)							;; A = ey1 + eh
	ld c  , a							;; C = ey2
	inc hl								;; HL -> ely (+5)
	inc hl								;; HL -> next enemy (+6)
	push hl								;; Save next enemy_pos_ptr --------------------(1)
	ld a  , (_bec_list_len)
	ld b  , a							;; B = Scanned bullet table length
	ld hl , #_bec_bullet_table
_loop_bullet_enemy_collision:
	;; Strict unsigned 4-edge AABB overlap (0xFF sentinel in bx1 always rejects)
	;; _bec_bullet_table lies within page 0xB3 (0xB380..0xB3B1), so low-byte strides suffice.
	ld a  , (hl)						;; A = bx1 (0xFF if deactivated mid-frame)
	cp e								;; bx1 < ex2 ? (C set iff ex2 > bx1)
	jr nc , _bec_skip_0
	inc l								;; HL -> bx2 (+1)
	ld a  , d							;; A = ex1
	cp (hl)								;; ex1 < bx2 ? (C set iff bx2 > ex1)
	jr nc , _bec_skip_1
	inc l								;; HL -> by1 (+2)
	ld a  , (hl)						;; A = by1
	cp c								;; by1 < ey2 ? (C set iff ey2 > by1)
	jr nc , _bec_skip_2
	inc l								;; HL -> by2 (+3)
	ld a  , (_bec_ey1)					;; A = ey1
	cp (hl)								;; ey1 < by2 ? (C set iff by2 > ey1)
	jr nc , _bec_skip_3
	inc l								;; HL -> slot (+4)
	jr _bec_hit_candidate
_bec_skip_0:
	ld a  , l
	add #5
	ld l  , a
	djnz _loop_bullet_enemy_collision
	jr _bec_enemy_next
_bec_skip_1:
	ld a  , l
	add #4
	ld l  , a
	djnz _loop_bullet_enemy_collision
	jr _bec_enemy_next
_bec_skip_2:
	ld a  , l
	add #3
	ld l  , a
	djnz _loop_bullet_enemy_collision
	jr _bec_enemy_next
_bec_skip_3:
	inc l
_bec_skip_4:
	inc l
	djnz _loop_bullet_enemy_collision
_bec_enemy_next:
	pop hl								;; Restore next enemy_pos_ptr -----------------(1)
	pop bc								;; Restore B=remaining mask, C=enemy slot -----(0)
_bec_enemy_adv:
	inc c								;; Next enemy slot index
	srl b								;; Carry = next slot active, Z = (remaining B == 0)
	jr c  , _bec_enemy_active
	jr nz , _bec_enemy_skip
	jp ensure_active_enemies_asm
_bec_enemy_skip:
	ld de , #6
	add hl , de							;; HL += 6 (skip inactive enemy position)
	jr _bec_enemy_adv
_bec_hit_candidate:
	;; Check mid-pass deactivation / intangibility before consuming bullet
	ld a  , (active_enemies_dirty)
	push hl								;; Save ptr to entry +4 (slot)
	ld hl , #_bec_intang_mask
	or (hl)
	pop hl								;; Restore ptr to entry +4
	jr z  , _bec_on_hit					;; Fast path: no hidden/burrower/mole & no mid-pass kill
	push bc								;; Save inner BC (B=rem_bullets, C=ey2) -------(2)
	push de								;; Save inner DE (D=ex1, E=ex2) ---------------(3)
	push hl								;; Save inner HL (entry +4 ptr) ---------------(4)
	ld ix , #0
	add ix , sp
	ld c  , 8(ix)						;; C = outer enemy slot (SP+6=next_pos, SP+8=outer C)
	call get_enemy_def_ptr_asm			;; HL = &all_defined_enemies[C] (preserves BC, DE)
	ld a  , (hl)						;; A = active flag
	or a
	jr z  , _bec_intang_skip			;; Skip slot deactivated earlier this pass
	push hl
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm			;; HL = &ENEMY_BIT_MASKS[C] (preserves BC, DE)
	ld a  , (hl)
	pop hl
	ld b  , a
	ld a  , (_bec_intang_mask)
	and b
	jr z  , _bec_intang_ok				;; Slot not in hidden or burrower/mole mask
	call _is_burrower_intangible
	jr nz , _bec_intang_skip
_bec_intang_ok:
	pop hl								;; Restore inner HL (entry +4 ptr) ------------(4)
	pop de								;; Restore inner DE ---------------------------(3)
	pop bc								;; Restore inner BC ---------------------------(2)
	jr _bec_on_hit
_bec_intang_skip:
	pop hl								;; Discard inner HL ---------------------------(4)
	pop de								;; Discard inner DE ---------------------------(3)
	pop bc								;; Discard inner BC ---------------------------(2)
	jr _bec_enemy_next
_bec_on_hit:
	ld a  , (player_shot_flags)
	bit 0 , a							;; SHOT_PIERCE
	jr z  , _bec_kill_entry
	push bc								;; Save inner B=rem, C=ey2 --------------------(2)
	push de								;; Save inner D=ex1, E=ex2 --------------------(3)
	push hl								;; Save ptr to entry +4 (slot) ----------------(4)
	ld a  , (hl)						;; A = active attack slot index (0..9)
	ld c  , a
	ld hl , #attack_pierce_cd
	call get_indexed_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _bec_pierce_hit
	pop hl								;; Restore ptr to entry +4 --------------------(4)
	pop de								;; Restore D=ex1, E=ex2 -----------------------(3)
	pop bc								;; Restore B=rem, C=ey2 -----------------------(2)
	jr _bec_skip_4
_bec_pierce_hit:
	ld (hl) , #4
	pop hl								;; Discard ptr to entry +4 --------------------(4)
	pop de								;; Discard D, E -------------------------------(3)
	pop de								;; Discard inner B, C (preserve C=slot) -------(2)
	call _bec_calc_attack_hl			;; HL = &all_attacks[C * 5]
	push hl
	pop iy								;; IY = attack struct ptr
	jr _bec_apply_hit
_bec_kill_entry:
	ld c  , (hl)						;; C = active attack slot index (0..9)
	ld a  , l
	sub #4
	ld l  , a							;; HL = ptr to entry +0 (bx1) in page 0xB3
	ld (hl) , #0xFF						;; Mark packed entry inactive in place
	call _bec_calc_attack_hl			;; HL = &all_attacks[C * 5]
_bec_kill_bullet:
	push hl								;; Save attack struct ptr for IY return
	push hl
	pop ix								;; IX = attack struct ptr
	ld 2(ix) , #0						;; Bullet Life = 0
	call get_attack_position			;; HL = attack pos ptr (C = slot)
	push hl
	pop iy								;; IY = attack pos ptr
	call disabled_actual_attack			;; Clears active, decrements count, erases sprite
	pop iy								;; Restore IY = attack struct ptr for damage read
_bec_apply_hit:
	pop hl								;; Recover next enemy_pos_ptr -----------------(1)
	pop bc								;; Recover B=remaining mask, C=enemy slot -----(0)
	push bc								;; Save outer BC ------------------------------(0)
	push hl								;; Save next enemy_pos_ptr --------------------(1)
	call get_enemy_def_ptr_asm			;; HL = &all_defined_enemies[C] (preserves BC, DE, IY)
	call _is_boss_armored
	jr z  , _bec_not_armored
	ld a  , #9							;; SFX_CLINK
	call sfx_play_id_asm
	ld a  , #0x0B						;; Bright white border flash
	call trigger_border_flash_asm
	jr _bec_after_hit					;; Armored boss absorbs bullet
_bec_not_armored:
	call _get_enemy_type_from_def
	cp #ENEMY_SNAKE_BODY
	jr nz , _bec_damage
	ld a  , 4(iy)
	call snake_damage_tail_asm
	jr _bec_after_hit
_bec_damage:
	ld a  , 4(iy)
	call _apply_enemy_damage_a
	ld a  , #5
	call sfx_play_id_asm
_bec_after_hit:
	ld a  , (active_attack_count)
	or a
	jp nz , _bec_enemy_next
	pop hl								;; Discard next enemy_pos_ptr -----------------(1)
	pop bc								;; Discard outer BC ---------------------------(0)
	jp ensure_active_enemies_asm
;; Computes HL = &all_attacks[C * 5] (preserves C)
_bec_calc_attack_hl:
	ld a  , c
	add a
	add a
	add c								;; A = slot * 5
	ld e  , a
	ld d  , #0
	ld hl , #all_attacks
	add hl , de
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
	call ensure_active_enemies_asm
	ret z
	ld a  , (active_enemy_mask)
	ld b  , a							;; B = active_enemy_mask (non-zero)
	;; Precompute player AABB: [D=px, E=px+pw, _aabb_y1=py, _aabb_y2=py+ph]
	ld hl , #player_position
	ld d  , (hl)
	inc hl
	ld a  , d
	add (hl)
	ld e  , a
	inc hl
	inc hl
	ld a  , (hl)
	ld (_aabb_y1) , a
	inc hl
	add (hl)
	ld (_aabb_y2) , a

	ld c  , #0							;; C = current slot index (0..7)
	ld hl , #all_enemy_position
	srl b								;; Carry = slot 0 active, B = higher slots
	jr nc , _pec_skip_0
_pec_check:
	;; Fast inline AABB reject before archetype/intangibility calls
	;; X overlap: ex < E && ex+ew > D
	ld a  , (hl)
	cp e
	jr nc , _pec_skip_0
	inc hl								;; HL -> ew (+1)
	add (hl)
	cp d
	jr c  , _pec_skip_1
	jr z  , _pec_skip_1
	;; Y overlap: _aabb_y2 > ey && ey+eh > _aabb_y1
	inc hl								;; HL -> elx (+2)
	inc hl								;; HL -> ey (+3)
	ld a  , (_aabb_y2)
	cp (hl)
	jr c  , _pec_skip_3
	jr z  , _pec_skip_3
	ld a  , (_aabb_y1)
	sub (hl)							;; Carry iff py1 < ey => ey + eh > py1
	inc hl								;; HL -> eh (+4), preserves Carry
	jr c  , _pec_on_hit
	cp (hl)								;; Carry iff (py1 - ey) < eh => ey + eh > py1
	jr nc , _pec_skip_4
	jr _pec_on_hit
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
_pec_advance:
	inc c								;; Next slot index
	srl b								;; Carry = next slot active, Z = (remaining B == 0)
	jr c  , _pec_check
	jr nz , _pec_skip_0
ret

_pec_on_hit:
	;; Overlap confirmed -> advance HL to next slot (+2) and run full hit handler
	inc hl
	inc hl
	push hl
	push bc
	call get_enemy_def_ptr_asm			;; HL = &all_defined_enemies[C] (preserves BC)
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
	push hl 							;; Save HL Values
	call _get_enemy_type_from_def
	inc a
	ld (last_damage_source) , a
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
	push hl
	ld a  , #25
	call ai_set_stun_asm
	ld a  , c
	ld hl , #enemy_ai_timer
	call get_indexed_ptr_asm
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
	jp _pec_advance

;;===============================================================================
;; FUNCTION MINE_CHECK_ENEMY_CONTACT_ASM
;; Checks if any tangible active enemy overlaps the given mine entity.
;; Uses an inlined HL-only bitmask scan over active_enemy_mask and hoisted mine
;; AABB bounds, deferring intangibility checks until an overlap passes.
;; Input:  IY = Mine entity position pointer
;; Output: A = 1 (NZ) if contact, 0 (Z) otherwise
;; Preserves: IY
;;===============================================================================
mine_check_enemy_contact_asm::
	call ensure_active_enemies_asm
	ret z
	ld a  , (active_enemy_mask)
	ld b  , a							;; B = active_enemy_mask (non-zero)
	;; Hoist mine AABB once: D = mx1, E = mx1+mw, (_aabb_y1) = my1, (_aabb_y2) = my1+mh
	ld d  , 0(iy)
	ld a  , d
	add 1(iy)
	ld e  , a
	ld a  , 3(iy)
	ld (_aabb_y1) , a
	add 4(iy)
	ld (_aabb_y2) , a
	ld c  , #0							;; C = current slot index (0..7)
	ld hl , #all_enemy_position
	srl b								;; Carry = slot 0 active, B = higher slots
	jr nc , _mc_skip_0
_mc_check:
	;; Strict unsigned 4-edge AABB overlap (equivalent to collision_entities_asm)
	;; X overlap: ex < E && ex+ew > D
	ld a  , (hl)						;; A = ex
	cp e								;; ex < mx2 ?
	jr nc , _mc_skip_0
	inc hl								;; HL -> ew (+1)
	add (hl)							;; A = ex + ew
	cp d								;; ex + ew > mx1 ?
	jr c  , _mc_skip_1
	jr z  , _mc_skip_1
	;; Y overlap: _aabb_y2 > ey && ey+eh > _aabb_y1
	inc hl								;; HL -> elx (+2)
	inc hl								;; HL -> ey (+3)
	ld a  , (_aabb_y2)
	cp (hl)								;; my2 > ey ?
	jr c  , _mc_skip_3
	jr z  , _mc_skip_3
	ld a  , (_aabb_y1)
	sub (hl)							;; Carry iff my1 < ey => ey + eh > my1
	inc hl								;; HL -> eh (+4), preserves Carry
	jr c  , _mc_overlap
	cp (hl)								;; Carry iff (my1 - ey) < eh => ey + eh > my1
	jr nc , _mc_skip_4
_mc_overlap:
	;; Defer intangibility check until AABB overlap passes
	push hl								;; Save &all_enemy_position[C]+4
	call get_enemy_def_ptr_asm			;; HL = &all_defined_enemies[C] (preserves BC, DE, IX, IY)
	call _is_burrower_intangible		;; NZ if intangible (preserves BC, DE, HL, IX, IY)
	pop hl								;; Restore &all_enemy_position[C]+4 (preserves flags)
	jr nz , _mc_skip_4					;; Intangible -> continue scanning remaining active bits
	ld a  , #1
	or a								;; NZ
	ret
_mc_skip_0:
	inc hl
_mc_skip_1:
	inc hl
	inc hl
_mc_skip_3:
	inc hl
_mc_skip_4:
	inc hl
	inc hl
	inc c								;; Next slot index
	srl b								;; Carry = next slot active, Z = (remaining B == 0)
	jr c  , _mc_check
	jr nz , _mc_skip_0
	xor a								;; A = 0 (Z)
	ret

;;===============================================================================
;; FUNCTION CHECK_SOLID_ENEMY_COLLISION_ASM
;; Tests whether an entity collides with any active enemy marked EFLAG_SOLID.
;; Early-exits immediately when solid_enemy_mask == 0; otherwise hoists entity
;; AABB bounds once and walks only set bits of solid_enemy_mask.
;; Input:  IY = Entity position pointer
;; Output: A = 1 (NZ) if colliding with a solid enemy, 0 (Z) otherwise
;; Preserves: IY
;;===============================================================================
check_solid_enemy_collision_asm::
	call ensure_active_enemies_asm
	ret z
	ld a  , (solid_enemy_mask)
	or a
	ret z
	ld b  , a							;; B = solid_enemy_mask (non-zero)
	;; Hoist entity AABB once: D = x1, E = x1+w1, (_aabb_y1) = y1, C = y1+h1
	ld d  , 0(iy)
	ld a  , d
	add 1(iy)
	ld e  , a
	ld a  , 3(iy)
	ld (_aabb_y1) , a
	add 4(iy)
	ld c  , a							;; C = y2
	ld hl , #all_enemy_position
	srl b								;; Carry = slot 0 solid, B = higher slots
	jr nc , _sec_skip_0
_sec_check:
	;; Strict unsigned 4-edge AABB overlap (equivalent to collision_entities_asm)
	;; X overlap: ex < E && ex+ew > D
	ld a  , (hl)						;; A = ex
	cp e								;; ex < x2 ?
	jr nc , _sec_skip_0
	inc hl								;; HL -> ew (+1)
	add (hl)							;; A = ex + ew
	cp d								;; ex + ew > x1 ?
	jr c  , _sec_skip_1
	jr z  , _sec_skip_1
	;; Y overlap: C (y2) > ey && ey+eh > _aabb_y1
	inc hl								;; HL -> elx (+2)
	inc hl								;; HL -> ey (+3)
	ld a  , c
	cp (hl)								;; y2 > ey ?
	jr c  , _sec_skip_3
	jr z  , _sec_skip_3
	ld a  , (_aabb_y1)
	sub (hl)							;; Carry iff y1 < ey => ey + eh > y1
	inc hl								;; HL -> eh (+4), preserves Carry
	jr c  , _sec_hit
	cp (hl)								;; Carry iff (y1 - ey) < eh => ey + eh > y1
	jr nc , _sec_skip_4
_sec_hit:
	ld a  , #1
	or a								;; NZ
	ret
_sec_skip_0:
	inc hl
_sec_skip_1:
	inc hl
	inc hl
_sec_skip_3:
	inc hl
_sec_skip_4:
	inc hl
	inc hl
	srl b								;; Carry = next slot solid, Z = (remaining B == 0)
	jr c  , _sec_check
	jr nz , _sec_skip_0
	xor a								;; A = 0 (Z)
	ret

;;===============================================================================
;; FUNCTION MINE_EXPLODE_DAMAGE_ASM
;; Deals 8 AoE damage (and 10-tick hit flash) to all tangible, unarmored
;; active enemies within blast range of the detonating mine.
;; Input:  IY = Mine entity position pointer
;; Output: None
;;===============================================================================
mine_explode_damage_asm::
	call ensure_active_enemies_asm
	ret z
	ld b  , a
	ld hl , #active_enemy_list
_mine_dmg_loop:
	ld c  , (hl)
	push bc
	push hl
	call get_enemy_def_ptr_asm
	ld a  , (hl)
	or a
	jr z  , _mine_dmg_next
	call _is_burrower_intangible
	jr nz , _mine_dmg_next
	call _is_boss_armored
	jr nz , _mine_dmg_next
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
	jr nc , _mine_dmg_pop_next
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
	jr nc , _mine_dmg_pop_next
_my_hit:
	pop hl
	pop bc
	call _get_enemy_type_from_def
	cp #ENEMY_SNAKE_BODY
	jr nz , _mine_normal_dmg
	ld a  , #8
	call snake_damage_tail_asm
	jr _mine_dmg_next
_mine_normal_dmg:
	ld a  , #8
	call _apply_enemy_damage_a
	jr _mine_dmg_next
_mine_dmg_pop_next:
	pop hl
	pop bc
_mine_dmg_next:
	pop hl
	pop bc
	inc hl
	djnz _mine_dmg_loop
	jp ensure_active_enemies_asm

;; Applies A damage to enemy slot C (clamped to 0), sets 10-tick hit-flash, and marks timers.
_apply_enemy_damage_a:
	ld e  , a
	call get_enemy_skills
	inc hl
	inc hl
	ld a  , (hl)
	sub e
	jr nc , _aed_hp_ok
	xor a
_aed_hp_ok:
	ld (hl) , a
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld (hl) , #10
	and #2
	call z , mark_enemy_c_dirty_asm
	jp mark_enemy_c_timers_asm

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
