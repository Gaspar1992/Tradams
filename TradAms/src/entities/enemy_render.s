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
;;     mark_enemy_c_dirty_asm, mark_enemies_dirty_if_overlap_asm, and
;;     mark_enemies_dirty_for_floor_mask_asm.
;; ============================================================================

.area _DATA

ENEMY_BURROWER   = #4
ENEMY_SNAKE_HEAD = #5
ENEMY_SNAKE_BODY = #6
ENEMY_OVERLORD   = #7
max_enemies_by_room  = #8
defined_enemy_params = #5

.globl all_defined_enemies
.globl all_enemy_position
.globl enemy_draw_order
.globl _dae_draw_count
.globl enemy_hit_flash
.globl enemy_dirty_mask
.globl enemy_clean_mask

;; Scratch bytes for fast inline AABB overlap checks (non-reentrant, single-threaded)
;; _ovl_ly and _ovl_ly2 must stay adjacent for 16-bit ld (_ovl_ly), hl stores
_ovl_ly:           .db #0
_ovl_ly2:          .db #0
_ovl_exclude:      .db #0
enemy_draw_y::     .ds 8         ;; Cached draw-Y sort keys parallel to enemy_draw_order
_cme_cleaned_mask: .db #0        ;; Bitmask of active slots erased in Pass A
_cme_ovl_checked:: .db #0        ;; Bitmask of slots classified in Pass B
_cme_ovl_masked::  .db #0        ;; Bitmask of classified slots requiring masked draw
.globl ENEMY_BIT_MASKS
.globl _dae_draw_mask
.globl enemy_hidden_mask
.globl burrower_hidden
.globl dirty_groups
.globl frame_redraw_dirty
.globl player_position
.globl player_dirty_after
.globl draw_player_asm
.globl get_enemy_position
.globl get_enemy_def_ptr_asm
.globl get_indexed_ptr_asm
.globl check_sprite_draw
.globl clean_last_position_entity
.globl update_entity_position
.globl check_floor_decor_overlap_asm
.globl collision_entities_asm
.globl draw_sprite_at_asm
.globl draw_sprite_masked_at_asm
.globl active_enemy_count
.globl active_enemy_list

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
;; Pass A: Erases previous VRAM positions for moved or enemy_clean_mask-flagged
;;   active enemies and updates their last coordinates.
;; Pass B: Classifies cleaned visible enemies for immediate fast-draw or
;;   deferred sorted draw, caching overlap decisions for draw_all_enemies_asm.
;; Input:  None
;; Output: None
;;===============================================================================
clean_moved_enemies_asm::
	xor a
	ld (_cme_cleaned_mask) , a
	ld (_cme_ovl_checked) , a
	ld (_cme_ovl_masked) , a
	ld a  , (active_enemy_count)
	or a
	ret z
	;; --------------------------------------------------------------------------
	;; PASS A: Erase all moved or enemy_clean_mask-flagged active enemies
	;; --------------------------------------------------------------------------
	ld b  , a
	ld hl , #active_enemy_list
_cme_pass_a_loop:
	ld c  , (hl)                    ;; C = active slot index (0..7)
	push hl                         ;; Save active_enemy_list ptr ----(1)
	push bc                         ;; Save (B=rem, C=slot) ---------(2)
	;; Inline HL = &all_enemy_position[c * 6]
	ld a  , c
	add a                           ;; 2*c
	add c                           ;; 3*c
	add a                           ;; 6*c
	ld hl , #all_enemy_position
	add a , l
	ld l  , a
	jr nc , _cme_pa_pos_nc
	inc h
_cme_pa_pos_nc:
	push hl
	call check_sprite_draw
	pop hl
	jr nz , _cme_pass_a_chk_act
	ld a  , (enemy_clean_mask)
	or a
	jr z  , _cme_pass_a_next
	push hl
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	and (hl)
	jr z  , _cme_pass_a_skip
	ld a  , (hl)
	cpl
	ld hl , #enemy_clean_mask
	and (hl)
	ld (hl) , a
	pop hl
_cme_pass_a_chk_act:
	;; Verify slot is still active in all_defined_enemies[c * 5]
	push hl
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	add a , l
	ld l  , a
	jr nc , _cme_pa_def_nc
	inc h
_cme_pa_def_nc:
	ld a  , (hl)
	pop hl
	or a
	jr z  , _cme_pass_a_next
	ld a  , #1
	ld (frame_redraw_dirty) , a
	push bc
	push hl
	call clean_last_position_entity
	pop hl
	pop bc
	call update_entity_position
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	ld hl , #_cme_cleaned_mask
	or (hl)
	ld (hl) , a
	jr _cme_pass_a_next
_cme_pass_a_skip:
	pop hl
_cme_pass_a_next:
	pop bc                          ;; Recover (B=rem, C=slot) ------(2)
	pop hl                          ;; Recover active_enemy_list ptr -(1)
	inc hl
	djnz _cme_pass_a_loop
	;; Early exit if no active enemy needed erasure
	ld a  , (_cme_cleaned_mask)
	or a
	ret z
	;; --------------------------------------------------------------------------
	;; PASS B: Classify & fast-draw cleaned visible enemies (all erasures done)
	;; Iterates only set bits in _cme_cleaned_mask: D = remaining shifted mask,
	;; E = current slot bitmask (1 << C), C = slot index (0..7).
	;; --------------------------------------------------------------------------
	ld d  , a                       ;; D = _cme_cleaned_mask (non-zero)
	ld e  , #1                      ;; E = 1 << 0
	ld c  , #0                      ;; C = slot 0
_cme_pass_b_loop:
	srl d                           ;; Carry = bit C of _cme_cleaned_mask
	jr c  , _cme_pass_b_do
	inc c
	sla e
	ld a  , d
	or a
	jr nz , _cme_pass_b_loop
	ret
_cme_pass_b_do:
	push de                         ;; Save (D=rem_mask, E=slot_bit) -(1)
	push bc                         ;; Save (C=slot) -----------------(2)
	;; If Mole/slot is hidden underground, do not draw or mark dirty
	ld a  , (enemy_hidden_mask)
	and e
	jp nz , _cme_pass_b_next
	call get_enemy_def_ptr_asm
	push hl
	pop ix
	ld a  , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _cme_chk_flash
	ld a  , (burrower_hidden)
	or a
	jp nz , _cme_pass_b_next
_cme_chk_flash:
	ld b  , #0
	ld hl , #enemy_hit_flash
	add hl , bc
	ld a  , (hl)
	or a
	jp nz , _cme_defer_uncached
	call get_enemy_position
	push hl
	pop iy
	;; 1. Floor decor overlap -> defer (non-Overlord is always masked; Overlord checks player)
	call check_floor_decor_overlap_asm
	jr z  , _cme_chk_player
	ld a  , 3(ix)
	cp #ENEMY_OVERLORD
	jr nz , _cme_defer_masked
	push ix
	push iy
	ld ix , #player_position
	call collision_entities_asm
	pop iy
	pop ix
	or a
	jr nz , _cme_defer_masked
	jr _cme_defer_unmasked
_cme_chk_player:
	;; 2. Player overlap -> always defer with cached masked=1
	push ix
	push iy
	ld ix , #player_position
	call collision_entities_asm
	pop iy
	pop ix
	or a
	jr nz , _cme_defer_masked
	;; 3. Snake Head -> defer with cached masked=1 (draws last at Y=255)
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_HEAD
	jr z  , _cme_defer_masked
	;; 4. Snake Body -> fast-draw immediately (dirty Head if slot 1)
	cp #ENEMY_SNAKE_BODY
	jr nz , _cme_chk_other
	ld a  , c
	cp #1
	jr nz , _cme_fast_draw
	ld hl , #enemy_dirty_mask
	set 0 , (hl)
	ld hl , #dirty_groups
	set 2 , (hl)
	jr _cme_fast_draw
_cme_chk_other:
	;; 5. Other enemy overlap -> defer if hit (Overlord unmasked, others masked)
	call _check_and_dirty_other_enemies_asm
	or a
	jr z  , _cme_fast_draw
	ld a  , 3(ix)
	cp #ENEMY_OVERLORD
	jr z  , _cme_defer_unmasked
_cme_defer_masked:
	call _mark_enemy_c_dirty
	pop bc
	pop de
	ld hl , #_cme_ovl_checked
	ld a  , (hl)
	or e
	ld (hl) , a
	ld hl , #_cme_ovl_masked
	ld a  , (hl)
	or e
	ld (hl) , a
	jr _cme_pass_b_adv
_cme_defer_unmasked:
	call _mark_enemy_c_dirty
	pop bc
	pop de
	ld hl , #_cme_ovl_checked
	ld a  , (hl)
	or e
	ld (hl) , a
	jr _cme_pass_b_adv
_cme_defer_uncached:
	call _mark_enemy_c_dirty
	jr _cme_pass_b_next
_cme_fast_draw:
	;; Fast path: immediate draw with zero overlap, skip Y-sort pass
	pop bc
	pop de
	push de
	push bc
	ld a  , e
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
_cme_pass_b_next:
	pop bc                          ;; Recover (C=slot) --------------(2)
	pop de                          ;; Recover (D=rem_mask, E=bit) ---(1)
_cme_pass_b_adv:
	ld a  , d
	or a
	ret z
	inc c
	sla e
	jp _cme_pass_b_loop

;;===============================================================================
;; FUNCTION DRAW_ALL_ENEMIES_ASM
;; Renders all enemies flagged in enemy_dirty_mask (when dirty_groups bit 2 is
;; set) in Y-sorted back-to-front order using cached draw-Y keys and cached
;; Pass B overlap decisions when valid.
;; Input:  None
;; Output: None (clears dirty_groups bit 2, enemy_dirty_mask, and overlap cache)
;;===============================================================================
draw_all_enemies_asm::
	ld hl , #dirty_groups
	bit 2 , (hl)
	ret z
	res 2 , (hl)
	ld hl , #enemy_dirty_mask
	ld a  , (hl)
	ld (hl) , #0
	or a
	ret z
	ld (_dae_draw_mask) , a
_dae_do_draw:
	xor a
	ld (_dae_draw_count) , a
	ld a  , (active_enemy_count)
	or a
	jp z  , _dae_exit_clear_cache
	ld b  , a
	ld hl , #active_enemy_list
	ld de , #enemy_draw_order
_dae_collect:
	ld c  , (hl)                    ;; C = active slot index (0..7)
	push hl                         ;; Save active_enemy_list ptr ----(1)
	push bc                         ;; Save (B=rem, C=slot) ---------(2)
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld b  , (hl)                    ;; B = slot bitmask
	ld a  , (_dae_draw_mask)
	and b
	jr z  , _dae_col_next
	ld a  , (enemy_hidden_mask)
	and b
	jr nz , _dae_col_next
	call get_enemy_def_ptr_asm      ;; HL = &all_defined_enemies[c]
	ld a  , (hl)
	or a
	jr z  , _dae_col_next
	inc hl
	inc hl
	inc hl
	ld a  , (hl)                    ;; A = enemy type
	cp #ENEMY_BURROWER
	jr nz , _dae_vis
	ld a  , (burrower_hidden)
	or a
	jr nz , _dae_col_next
_dae_vis:
	ld a  , c
	ld (de) , a
	ld a  , (hl)                    ;; A = enemy type
	cp #ENEMY_SNAKE_HEAD
	jr nz , _dae_y_from_pos
	ld a  , #255
	jr _dae_store_y
_dae_y_from_pos:
	call get_enemy_position         ;; HL = &all_enemy_position[c*6]
	inc hl
	inc hl
	inc hl
	ld a  , (hl)                    ;; A = enemy Y
_dae_store_y:
	ld hl , #_dae_draw_count
	ld c  , (hl)
	inc (hl)
	ld b  , #0
	ld hl , #enemy_draw_y
	add hl , bc
	ld (hl) , a
	inc de
_dae_col_next:
	pop bc                          ;; Recover (B=rem, C=slot) ------(2)
	pop hl                          ;; Recover active_enemy_list ptr -(1)
	inc hl
	djnz _dae_collect
	ld a  , (_dae_draw_count)
	or a
	jp z  , _dae_exit_clear_cache
	cp #2
	jr c  , _dae_sort_done
	dec a
	ld b  , a
_dae_sort_outer::
	push bc
	ld hl , #enemy_draw_y
	ld de , #enemy_draw_order
_dae_sort_inner:
	ld c  , (hl)                    ;; C = y[i]
	inc hl                          ;; HL -> &y[i+1]
	ld a  , (hl)                    ;; A = y[i+1]
	cp c                            ;; y[i+1] - y[i]
	jr nc , _dae_no_swap            ;; y[i+1] >= y[i] -> preserve order (stable)
	;; Swap cached Y keys
	ld (hl) , c
	dec hl
	ld (hl) , a
	inc hl
	;; Swap enemy_draw_order slots
	ex de , hl
	ld c  , (hl)
	inc hl
	ld a  , (hl)
	ld (hl) , c
	dec hl
	ld (hl) , a
	ex de , hl
_dae_no_swap:
	inc de
	djnz _dae_sort_inner
	pop bc
	djnz _dae_sort_outer
_dae_sort_done::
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
	;; Reuse cached overlap classification when valid for slot C
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	ld hl , #_cme_ovl_checked
	and (hl)
	jr z  , _dse_live_check
	ld hl , #_cme_ovl_masked
	and (hl)
	jr nz , _use_masked_e
	jr _dse_fast_draw
_dse_live_check:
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
	push iy
	pop hl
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
_dae_exit_clear_cache:
	xor a
	ld (_cme_ovl_checked) , a
	ld (_cme_ovl_masked) , a
ret

;;===============================================================================
;; FUNCTION SET_ENEMY_SPRITE_CLEANLY_ASM
;; Updates an enemy's sprite pointer in 1..2(IX); if stationary, marks its bit
;; in enemy_clean_mask so transparent pixels leave zero ghosting, and dirties it.
;; Input:  HL = new sprite pointer, IX = all_defined_enemies[c], C = slot (0..7)
;; Output: None
;;===============================================================================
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
;; Scans active enemies from active_enemy_list against AABB
;; [D=x, E=x+w, _ovl_ly=y, _ovl_ly2=y+h], skipping inactive slots (0(def) == 0)
;; and any slot bit set in _ovl_exclude.
;; Input:  D = x, E = x+w, (_ovl_ly) = y, (_ovl_ly2) = y+h, (_ovl_exclude) = skip mask
;; Output: A = hit bitmask (Z set if 0, NZ if non-zero)
;; Clobbers: AF, BC, HL, IX (preserves DE, IY)
;;===============================================================================
_scan_enemy_aabb_overlap_asm:
	ld a  , (active_enemy_count)
	or a
	ret z
	ld b  , a
	ld c  , #0                      ;; C = hit accumulator
	ld ix , #active_enemy_list
_ovl_scan_loop:
	ld a  , 0(ix)                   ;; A = active slot index (0..7)
	ld l  , a
	add a                           ;; 2*slot
	add l                           ;; 3*slot
	add a                           ;; 6*slot
	ld hl , #all_enemy_position
	add a , l
	ld l  , a
	jr nc , _ovl_pos_nc
	inc h
_ovl_pos_nc:
	;; X overlap: ex < E && ex+ew > D
	ld a  , (hl)
	cp e
	jr nc , _ovl_skip
	inc hl
	add (hl)
	cp d
	jr c  , _ovl_skip
	jr z  , _ovl_skip
	;; Y overlap: _ovl_ly2 > ey && ey+eh > _ovl_ly
	inc hl
	inc hl
	ld a  , (_ovl_ly2)
	cp (hl)
	jr c  , _ovl_skip
	jr z  , _ovl_skip
	ld a  , (hl)
	inc hl
	add (hl)
	ld hl , #_ovl_ly
	cp (hl)
	jr c  , _ovl_skip
	jr z  , _ovl_skip
	;; Confirm slot is still active in all_defined_enemies[slot * 5]
	ld a  , 0(ix)
	ld l  , a
	add a                           ;; 2*slot
	add a                           ;; 4*slot
	add l                           ;; 5*slot
	ld hl , #all_defined_enemies
	add a , l
	ld l  , a
	jr nc , _ovl_def_nc
	inc h
_ovl_def_nc:
	ld a  , (hl)
	or a
	jr z  , _ovl_skip
	push bc
	ld b  , #0
	ld c  , 0(ix)
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	pop bc
	or c
	ld c  , a
_ovl_skip:
	inc ix
	djnz _ovl_scan_loop
	ld a  , (_ovl_exclude)
	cpl
	and c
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
	push ix
	push iy
	call _setup_enemy_iy_overlap_asm
	call _scan_enemy_aabb_overlap_asm
	jr z  , _other_enemy_done
	ld a  , #1
	or a
_other_enemy_done:
	pop iy
	pop ix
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
	push ix
	push iy
	call _setup_enemy_iy_overlap_asm
	call _scan_enemy_aabb_overlap_asm
	call _commit_enemy_dirty_mask_asm
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
	ret


;;===============================================================================
;; FUNCTION MARK_ENEMY_C_DIRTY_ASM
;; Sets enemy slot C's bit in enemy_dirty_mask, invalidates its cached overlap
;; bit in _cme_ovl_checked, and sets dirty_groups bit 2.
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
	ld c  , (hl)
	ld hl , #enemy_dirty_mask
	ld a  , (hl)
	or c
	ld (hl) , a
	ld a  , c
	cpl
	ld hl , #_cme_ovl_checked
	and (hl)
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
	;; Precompute cleaned entity's last-pos AABB: [D=lx, E=lx+w, _ovl_ly=ly, _ovl_ly2=ly+h]
	call extract_entity_last_aabb_asm
	ld (_ovl_ly) , hl
	xor a
	ld (_ovl_exclude) , a
	call _scan_enemy_aabb_overlap_asm
	call _commit_enemy_dirty_mask_asm
	jr z  , _med_done
	cpl
	ld hl , #_cme_ovl_checked
	and (hl)
	ld (hl) , a
_med_done:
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
