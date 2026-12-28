;; ============================================================================
;; enemy_render.s - Enemy Sprite Rendering, Erasure & VRAM Integrity
;;
;; Responsibilities:
;;   - Erases previous enemy positions cleanly (clean_moved_enemies_asm) before
;;     drawing updated sprites (draw_all_enemies_asm) to prevent ghost trails.
;;   - Ensures sprite pointer changes go through set_enemy_sprite_cleanly_asm
;;     so dirty flags and dimensions stay synchronized.
;;   - Preserves player/enemy overlap integrity via
;;     redraw_player_if_enemy_overlap_asm and check_other_enemy_collision_asm.
;;   - Coordinates floor-art healing and Bloque C+ masked draws via
;;     mark_enemy_c_dirty_asm, mark_enemies_dirty_if_overlap_aabb_asm, and
;;     mark_enemies_dirty_for_floor_mask_asm.
;; ============================================================================

.area _DATA

.include "src/entities/enemy_constants.inc"

.globl all_enemy_position
.globl enemy_draw_order
.globl _dae_draw_count
.globl enemy_hit_flash
.globl enemy_dirty_mask
.globl enemy_clean_mask

;; Scratch bytes for fast inline AABB overlap checks (non-reentrant, single-threaded)
;; _ovl_ly and _ovl_ly2 must stay adjacent for 16-bit ld (_ovl_ly), hl stores
_ovl_ly:      .db #0
_ovl_ly2:     .db #0
_ovl_exclude: .db #0
_cme_cleaned_mask: .db #0
enemy_draw_y_cache: .ds 8
.globl ENEMY_BIT_MASKS
.globl _dae_draw_mask
.globl enemy_hidden_mask
.globl burrower_hidden
.globl dirty_groups
.globl frame_redraw_dirty
.globl player_position
.globl player_dirty_after
.globl player_dash_timer
.globl player_damage_cooldown
.globl draw_player_asm
.globl get_enemy_position
.globl get_enemy_def_ptr_asm
.globl get_indexed_ptr_asm
.globl check_sprite_draw
.globl clean_last_position_entity
.globl update_entity_position
.globl ai_is_slot_hidden_asm
.globl check_floor_decor_overlap_asm
.globl collision_entities_asm
.globl draw_sprite_at_asm
.globl draw_sprite_masked_at_asm
.globl active_enemy_count
.globl active_enemy_list
.globl active_enemy_mask
.globl active_enemies_dirty
.globl ensure_active_enemies_asm
.globl refresh_active_enemy_mask_asm
.globl _ovl_ent_lx2
.globl _ovl_ent_ly

.area _CODE
	jp get_indexed_ptr_asm
;;===============================================================================
;; FUNCTION REDRAW_PLAYER_IF_ENEMY_OVERLAP_ASM
;; The player is drawn early (tight clean->draw gap to avoid beam flicker). Enemies are
;; drawn afterwards, so repaint the player on top only if one of them overlaps it.
;;===============================================================================
redraw_player_if_enemy_overlap_asm::
	;; Precompute player AABB: [D=px, E=px+pw, _ovl_ly=py, _ovl_ly2=py+ph]
	ld hl , #player_position
	ld d  , (hl)
	inc hl
	ld a  , d
	add (hl)
	ld e  , a
	inc hl
	inc hl
	ld a  , (hl)
	ld (_ovl_ly) , a
	inc hl
	add (hl)
	ld (_ovl_ly2) , a
	ld a  , (enemy_hidden_mask)
	ld (_ovl_exclude) , a
	call _scan_enemy_aabb_overlap_asm
	jr z  , _rpo_chk_player
	call _commit_enemy_dirty_mask_asm
	ld a  , #1
	ld (player_dirty_after) , a
_rpo_chk_player:
	ld  a , (player_dirty_after)
	or  a
	jr  nz , _rpo_force_draw
_rpo_clear_dirty:
	xor a
	ld  (frame_redraw_dirty) , a
ret
_rpo_force_draw:
	xor a
	ld  (player_dirty_after) , a
	ld  a , (player_dash_timer)
	or  a
	jr  nz , _rpo_do_draw
	ld  a , (player_damage_cooldown)
	and #2
	jr  nz , _rpo_clear_dirty
_rpo_do_draw:
	ld  a , #1
	ld  (frame_redraw_dirty) , a
	jp  draw_player_asm

;;===============================================================================
;; FUNCTION CLEAN_MOVED_ENEMIES_ASM
;; Erases previous VRAM positions for moved or enemy_clean_mask-flagged enemies,
;; updates their last coordinates, and fast-draws non-overlapping enemies or
;; defers overlapping/flashing/Snake enemies to draw_all_enemies_asm.
;; Input:  None
;; Output: None
;;===============================================================================
clean_moved_enemies_asm::
	xor a
	ld (_cme_cleaned_mask) , a
	call ensure_active_enemies_asm
	ret z
	ld  b , a
	ld hl , #active_enemy_list
_loop_clean_moved_e:
	ld  c , (hl)						;; C = active slot index (0..7)
	push bc 							;; Save (B=rem, C=slot)
	push hl 							;; Save active_enemy_list ptr
	call get_enemy_position
	push hl
	pop iy								;; IY = enemy TEntity (cached for entire iteration)
	call check_sprite_draw
	jr nz , _cme_do_clean
	ld  b , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld  a , (enemy_clean_mask)
	and (hl)
	jp z  , _next_clean_moved_e
	ld  a , (hl)
	cpl
	ld hl , #enemy_clean_mask
	and (hl)
	ld (hl) , a
_cme_do_clean:
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	push bc
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (_cme_cleaned_mask)
	or (hl)
	ld (_cme_cleaned_mask) , a
	push iy
	pop hl
	call clean_last_position_entity
	pop bc
	push iy
	pop hl
	call update_entity_position
	;; If Burrower or Mole is hidden underground, do not draw or mark dirty
	call ai_is_slot_hidden_asm
	jp nz , _next_clean_moved_e
	call get_enemy_def_ptr_asm
	push hl
	pop ix								;; IX = all_defined_enemies[c]
	ld  a , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _cme_chk_flash
	ld  a , (burrower_hidden)
	or a
	jp nz , _next_clean_moved_e
_cme_chk_flash:
	ld  a , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld  a , (hl)
	and #2
	jp nz , _cme_flash_hide
	ld  a , 3(ix)
	cp #ENEMY_OVERLORD
	jr z  , _cme_chk_player
	push iy
	pop hl
	call check_floor_decor_overlap_asm
	jr nz , _cme_defer_dirty
_cme_chk_player:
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
	jr z  , _cme_defer_dirty
	cp #ENEMY_SNAKE_BODY
	jr nz , _cme_chk_other
	ld a  , c
	cp #1
	jr nz , _cme_fast_draw
	push hl
	ld hl , #enemy_dirty_mask
	set 0 , (hl)
	ld hl , #dirty_groups
	set 2 , (hl)
	pop hl
	jr _cme_fast_draw
_cme_chk_other:
	call _check_and_dirty_other_enemies_asm
	or a
	jr z  , _cme_fast_draw
	jr _cme_defer_dirty
_cme_fast_draw:
	;; Fast path: immediate erase->draw with zero overlap, skip Y-sort pass
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	cpl
	ld hl , #enemy_dirty_mask
	and (hl)
	ld (hl) , a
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
	jr _next_clean_moved_e
_cme_flash_hide:
	;; Odd hit-flash tick: already erased by clean_last_position_entity above.
	;; Clear enemy_dirty_mask bit so draw_all_enemies_asm skips this slot.
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	cpl
	ld hl , #enemy_dirty_mask
	and (hl)
	ld (hl) , a
_next_clean_moved_e:
	pop hl
	inc hl
	pop bc
	dec b
	jp nz , _loop_clean_moved_e
ret

;;===============================================================================
;; FUNCTION DRAW_ALL_ENEMIES_ASM
;; Renders all enemies flagged in enemy_dirty_mask (when dirty_groups bit 2 is
;; set) in Y-sorted back-to-front order using transparent masked draws.
;; Input:  None
;; Output: None (clears dirty_groups bit 2 and enemy_dirty_mask)
;;===============================================================================
draw_all_enemies_asm::
	ld hl , #dirty_groups
	bit 2 , (hl)
	jr nz , _dae_has_dirty
_dae_zero_ret:
	xor a
	ld (_dae_draw_count) , a
	ld (_cme_cleaned_mask) , a
	ret
_dae_has_dirty:
	res 2 , (hl)
	ld hl , #enemy_dirty_mask
	ld a  , (hl)
	ld (hl) , #0
	or a
	jr nz , _dae_has_mask
	jr _dae_zero_ret
_dae_has_mask:
	ld (_dae_draw_mask) , a
_dae_do_draw:
	xor a
	ld (_dae_draw_count) , a
	call ensure_active_enemies_asm
	jr z  , _dae_zero_ret
	ld b  , a
	ld hl , #active_enemy_list
	ld de , #enemy_draw_order
	ld iy , #enemy_draw_y_cache
_dae_collect:
	ld c  , (hl)						;; C = active slot index (0..7)
	push bc
	push hl
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (_dae_draw_mask)
	and (hl)
	jr z  , _dae_col_next
	ld a  , (enemy_hidden_mask)
	and (hl)
	jr nz , _dae_col_next
	call get_enemy_def_ptr_asm
	push hl
	pop ix
	ld a  , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _dae_vis
	ld a  , (burrower_hidden)
	or a
	jr nz , _dae_col_next
_dae_vis:
	ld a  , c
	ld (de) , a
	inc de
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_HEAD
	jr nz , _dae_y_pos
	ld a  , #255
	jr _dae_y_store
_dae_y_pos:
	call get_enemy_position
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
_dae_y_store:
	ld 0(iy) , a
	inc iy
	ld a  , (_dae_draw_count)
	inc a
	ld (_dae_draw_count) , a
_dae_col_next:
	pop hl
	inc hl
	pop bc
	djnz _dae_collect
	ld a  , (_dae_draw_count)
	or a
	jr z  , _dae_zero_ret
	cp #2
	jr c  , _dae_sort_done
	dec a
	ld b  , a
_dae_sort_outer:
	push bc
	ld hl , #enemy_draw_y_cache
	ld de , #enemy_draw_order
_dae_sort_inner:
	ld a  , (hl)						;; A = y[i]
	inc hl
	cp (hl)								;; y[i] <= y[i+1]?
	jr c  , _dae_no_swap
	jr z  , _dae_no_swap
	;; Swap cached Y keys
	ld c  , (hl)
	ld (hl) , a
	dec hl
	ld (hl) , c
	inc hl
	;; Swap slot order entries
	ld a  , (de)
	ld c  , a
	inc de
	ld a  , (de)
	dec de
	ld (de) , a
	inc de
	ld a  , c
	ld (de) , a
	djnz _dae_sort_inner
	jr _dae_sort_outer_next
_dae_no_swap:
	inc de
	djnz _dae_sort_inner
_dae_sort_outer_next:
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
	call get_enemy_def_ptr_asm
	push hl
	pop ix
	ld a  , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld a  , (hl)
	and #2
	jr z , _draw_sorted_sprite_e
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (_cme_cleaned_mask)
	and (hl)
	jr nz , _next_sorted_draw_e
	call get_enemy_position
	call clean_last_position_entity
	jr _next_sorted_draw_e
_draw_sorted_sprite_e:
	call get_enemy_position
	push hl
	pop iy
	push ix
	push iy
	ld ix , #player_position
	call collision_entities_asm
	pop iy
	pop ix
	or a
	jr nz , _use_masked_e
	ld a  , 3(ix)
	cp #ENEMY_OVERLORD
	jr z  , _dse_fast_draw
	call check_floor_decor_overlap_asm
	jr nz , _use_masked_e
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_HEAD
	jr z  , _use_masked_e
	cp #ENEMY_SNAKE_BODY
	jr z  , _dse_fast_draw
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
	xor a
	ld (_cme_cleaned_mask) , a
ret

;;===============================================================================
;; FUNCTION SET_ENEMY_SPRITE_CLEANLY_ASM
;; Updates an enemy's sprite pointer in 1..2(IX); if stationary, marks its bit
;; in enemy_clean_mask so transparent pixels leave zero ghosting, and dirties it.
;; Input:  HL = new sprite pointer, IX = all_defined_enemies[c], C = slot (0..7)
;; Output: None
;;===============================================================================
set_enemy_sprite_cleanly_asm::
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
	call check_sprite_draw
	jr nz , _sesc_moved
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (enemy_clean_mask)
	or (hl)
	ld (enemy_clean_mask) , a
_sesc_moved:
	pop ix
	pop bc
	jp _mark_enemy_c_dirty
;;===============================================================================
;; _SCAN_ENEMY_AABB_OVERLAP_ASM (module-private helper)
;; Scans active, non-excluded enemy slots against AABB [D=x, E=x+w, _ovl_ly=y,
;; _ovl_ly2=y+h] using active_enemy_mask & ~_ovl_exclude and an HL-only loop
;; over all_enemy_position (zero IX dereferences, zero per-slot stack traffic).
;; Input:  D = x, E = x+w, (_ovl_ly) = y, (_ovl_ly2) = y+h, (_ovl_exclude) = skip mask
;; Output: A = hit bitmask (Z set if 0, NZ if non-zero)
;; Clobbers: AF, BC, HL (preserves DE, IX, IY)
;;===============================================================================
_scan_enemy_aabb_overlap_asm:
	ld a  , (active_enemies_dirty)
	or a
	call nz , refresh_active_enemy_mask_asm
	ld a  , (_ovl_exclude)
	cpl
	ld hl , #active_enemy_mask
	and (hl)
	ret z                       ;; Early exit: no active non-excluded candidate
	ld b  , a                   ;; B = remaining candidate bitmask (non-zero)
	xor a
	ld (_ovl_exclude) , a       ;; Reuse dead _ovl_exclude scratch as hit bitmask
	ld c  , #0x01               ;; C = current slot bitmask (0x01..0x80)
	ld hl , #all_enemy_position
	srl b                       ;; Carry = slot 0 candidate, B = higher slots
	jr nc , _ovl_skip_0
_ovl_check:
	;; X overlap: ex < E && ex+ew > D
	ld a  , (hl)
	cp e
	jr nc , _ovl_skip_0
	inc hl
	add (hl)
	cp d
	jr c  , _ovl_skip_1
	jr z  , _ovl_skip_1
	;; Y overlap: _ovl_ly2 > ey && ey+eh > _ovl_ly
	inc hl
	inc hl
	ld a  , (_ovl_ly2)
	cp (hl)
	jr c  , _ovl_skip_3
	jr z  , _ovl_skip_3
	ld a  , (_ovl_ly)
	sub (hl)                    ;; Carry iff _ovl_ly < ey => ey + eh > _ovl_ly
	inc hl                      ;; HL -> eh (preserves Carry)
	jr c  , _ovl_hit
	cp (hl)                     ;; Carry iff (_ovl_ly - ey) < eh => ey + eh > _ovl_ly
	jr nc , _ovl_skip_4
_ovl_hit:
	ld a  , (_ovl_exclude)
	or c
	ld (_ovl_exclude) , a
	jr _ovl_skip_4
_ovl_skip_0:
	inc hl
_ovl_skip_1:
	inc hl
	inc hl
_ovl_skip_3:
	inc hl
_ovl_skip_4:
	inc hl
	inc hl
	sla c
	srl b                       ;; Carry = next slot active, Z = (remaining B == 0)
	jr c  , _ovl_check
	jr nz , _ovl_skip_0
	ld a  , (_ovl_exclude)
	or a
	ret

;;===============================================================================
;; _COMMIT_ENEMY_DIRTY_MASK_ASM (module-private helper)
;; When hit bitmask A is non-zero, ORs it into enemy_dirty_mask and sets
;; dirty_groups bit 2. Preserves A as the hit bitmask with Z/NZ flags set.
;; Input:  A = hit bitmask
;; Output: A = hit bitmask (Z set if 0, NZ if non-zero)
;; Clobbers: F, C, HL
;;===============================================================================
_commit_enemy_dirty_mask_asm:
	or a
	ret z
	ld c  , a
	ld hl , #enemy_dirty_mask
	or (hl)
	ld (hl) , a
	ld hl , #dirty_groups
	set 2 , (hl)
	ld a  , c
	or a
	ret

;;===============================================================================
;; _SETUP_ENEMY_IY_OVERLAP_ASM (module-private helper)
;; Loads ENEMY_BIT_MASKS[C] into _ovl_exclude and computes IY's current AABB
;; bounds [D=x, E=x+w, _ovl_ly=y, _ovl_ly2=y+h].
;; Input:  C = enemy slot index (0..7), IY = enemy TEntity
;; Output: D = x, E = x+w, (_ovl_ly) = y, (_ovl_ly2) = y+h, (_ovl_exclude) = mask
;; Clobbers: AF, B, DE, HL (preserves C, IX, IY)
;;===============================================================================
_setup_enemy_iy_overlap_asm:
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	ld (_ovl_exclude) , a       ;; self slot bitmask to exclude
	;; Precompute moved enemy AABB bounds [D=x, E=x+w, _ovl_ly=y, _ovl_ly2=y+h]
	ld d  , 0(iy)
	ld a  , d
	add 1(iy)
	ld e  , a
	ld a  , 3(iy)
	ld (_ovl_ly) , a
	add 4(iy)
	ld (_ovl_ly2) , a
	ret

;;===============================================================================
;; FUNCTION EXTRACT_ENTITY_LAST_AABB_ASM
;; Extracts a cleaned TEntity's last-position AABB bounds.
;; Input:  HL = cleaned TEntity [x, w, lx, y, h, ly]
;; Output: D = lx, E = lx + w, L = ly, H = ly + h
;; Clobbers: AF, B, DE, HL
;;===============================================================================
extract_entity_last_aabb_asm::
	inc hl                      ;; +1 = w
	ld b  , (hl)                ;; B = w
	inc hl                      ;; +2 = lx
	ld d  , (hl)                ;; D = lx
	ld a  , d
	add b
	ld e  , a                   ;; E = lx + w
	inc hl                      ;; +3 = y
	inc hl                      ;; +4 = h
	ld b  , (hl)                ;; B = h
	inc hl                      ;; +5 = ly
	ld a  , (hl)                ;; A = ly
	ld l  , a                   ;; L = ly
	add b
	ld h  , a                   ;; H = ly + h
	ret

;;===============================================================================
;; FUNCTION CHECK_OTHER_ENEMY_COLLISION_ASM
;; Checks whether enemy slot C overlaps any other active, tangible enemy.
;; Input:  C = enemy slot index (0..7)
;; Output: A = 1 (NZ) if overlapping another enemy, 0 (Z) otherwise
;; Preserves: BC, DE, HL, IX, IY
;;===============================================================================
check_other_enemy_collision_asm::
	push bc
	push de
	push hl
	call _setup_enemy_iy_overlap_asm
	call _scan_enemy_aabb_overlap_asm
	jr z  , _other_enemy_done
	ld a  , #1
	or a
_other_enemy_done:
	pop hl
	pop de
	pop bc
	ret

;; Input: C = moved slot (0..7), IY = moved enemy TEntity.
;; Output: A = bitmask of overlapping active enemies (0 if none); sets
;;         enemy_dirty_mask and dirty_groups bit 2 in a single pass.
;; Preserves: BC, DE, HL, IX, IY.
_check_and_dirty_other_enemies_asm:
	push bc
	push de
	push hl
	call _setup_enemy_iy_overlap_asm
	call _scan_enemy_aabb_overlap_asm
	call _commit_enemy_dirty_mask_asm
	pop hl
	pop de
	pop bc
	ret


;;===============================================================================
;; FUNCTION MARK_ENEMY_C_DIRTY_ASM
;; Sets enemy slot C's bit in enemy_dirty_mask and sets dirty_groups bit 2.
;; Input:  C = enemy slot index (0..7)
;; Output: None
;; Preserves: AF, BC, DE, HL, IX, IY
;;===============================================================================
mark_enemy_c_dirty_asm::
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
	;; Precompute cleaned entity's last-pos AABB: [D=lx, E=lx+w, _ovl_ly=ly, _ovl_ly2=ly+h]
	call extract_entity_last_aabb_asm
	ld (_ovl_ly) , hl
	xor a
	ld (_ovl_exclude) , a
	call _scan_enemy_aabb_overlap_asm
	call _commit_enemy_dirty_mask_asm
	pop hl
	pop de
	pop bc
	pop af
ret

;;===============================================================================
;; MARK_ENEMIES_DIRTY_IF_OVERLAP_AABB_ASM
;; Fast-path reading precomputed AABB from _ovl_ent_lx2.._ovl_ent_ly2.
;; Copies Y bounds to _ovl_ly/_ovl_ly2 (private to enemy_render.s) and runs scan.
;; Clobbers: AF, BC, DE, HL, IX (preserves IY).
;;===============================================================================
mark_enemies_dirty_if_overlap_aabb_asm::
	ld de , (_ovl_ent_lx2)
	ld hl , (_ovl_ent_ly)
	ld (_ovl_ly) , hl
	xor a
	ld (_ovl_exclude) , a
	call _scan_enemy_aabb_overlap_asm
	jp _commit_enemy_dirty_mask_asm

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

;;===============================================================================
;; GET_ENEMY_ARCHETYPE_ASM
;; Input: A = enemy type (0..3). Output: HL = &ENEMY_ARCHETYPES[A].
