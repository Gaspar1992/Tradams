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
.globl enemy_masked_draw_mask

;; Scratch bytes for fast inline AABB overlap checks (non-reentrant, single-threaded)
;; _ovl_ly and _ovl_ly2 must stay adjacent for 16-bit ld (_ovl_ly), hl stores
_ovl_ly::     .db #0
_ovl_ly2:     .db #0
_ovl_exclude: .db #0
enemy_drawn_mask:: .db #0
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
.globl clean_last_position_vram_only_asm
.globl mark_overlap_dirty_entity_asm
.globl mark_snake_interior_overlap_asm
.globl clear_solid_box_at_asm
.globl snake_tail_slot
.globl update_entity_position
.globl ai_is_slot_hidden_asm
.globl check_floor_decor_overlap_asm
.globl draw_sprite_at_asm
.globl draw_sprite_masked_at_asm
.globl active_enemy_list
.globl active_enemy_mask
.globl active_enemies_dirty
.globl ensure_active_enemies_asm
.globl refresh_active_enemy_mask_asm
.globl _ovl_ent_lx2
.globl _ovl_ent_ly

.area _CODE
;;===============================================================================
;; FUNCTION REDRAW_PLAYER_IF_ENEMY_OVERLAP_ASM
;; The player is drawn early (tight clean->draw gap to avoid beam flicker). Enemies are
;; drawn afterwards, so repaint the player on top only if one of them overlaps it.
;;===============================================================================
redraw_player_if_enemy_overlap_asm::
	;; Consume PASS 3 drawn-enemy mask up front (prevents stale bits across frames)
	ld hl , #enemy_drawn_mask
	ld c  , (hl)
	xor a
	ld (hl) , a
	;; If player is already marked dirty (e.g. floor heal / erase overlap), skip AABB scan
	ld hl , #player_dirty_after
	or (hl)
	ld b  , a
	jr nz , _rpo_clear_pda
	;; If no enemy drew in PASS 3, player cannot have been overwritten
	or c
	jr z  , _rpo_clear_dirty_0
	jr _rpo_chk_blink
_rpo_clear_pda:
	ld (hl) , #0
_rpo_chk_blink:
	;; Skip AABB scan and draw on invulnerability blink-off frames (unless dashing)
	ld a  , (player_dash_timer)
	or a
	jr nz , _rpo_blink_ok
	ld a  , (player_damage_cooldown)
	and #2
	jr nz , _rpo_clear_dirty
_rpo_blink_ok:
	ld a  , b
	or a
	jr nz , _rpo_do_draw
	;; Exclude all slots that did NOT draw in PASS 3 (~enemy_drawn_mask)
	ld a  , c
	cpl
	ld (_ovl_exclude) , a
	call _scan_player_aabb_with_exclude
	jr nz , _rpo_do_draw
_rpo_clear_dirty:
	xor a
_rpo_clear_dirty_0:
	ld  (frame_redraw_dirty) , a
ret
_rpo_do_draw:
	ld  a , #1
	ld  (frame_redraw_dirty) , a
	jp  draw_player_asm

;;===============================================================================
;; FUNCTION CHECK_PLAYER_ENEMY_OVERLAP_ASM
;; Precomputes player AABB [D=px, E=px+pw, _ovl_ly=py, _ovl_ly2=py+ph], sets
;; _ovl_exclude = enemy_hidden_mask, and scans active enemies via
;; _scan_enemy_aabb_overlap_asm (independent of player_damage_cooldown).
;; Output: A = hit bitmask (Z if 0, NZ if overlap), D=px, E=px+pw,
;;         (_ovl_ly)=py, (_ovl_ly2)=py+ph.
;; Clobbers: AF, BC, HL (preserves IX, IY).
;;===============================================================================
check_player_enemy_overlap_asm::
	ld a  , (enemy_hidden_mask)
	ld (_ovl_exclude) , a
_scan_player_aabb_with_exclude:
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
	jp _scan_enemy_aabb_overlap_asm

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
	ld (enemy_masked_draw_mask) , a
	ld (enemy_drawn_mask) , a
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
	ld  a , (enemy_clean_mask)
	or a
	jp z  , _next_clean_moved_e
	ld  b , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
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
	call get_enemy_def_ptr_asm
	push hl
	pop ix								;; IX = all_defined_enemies[c]
	;; Run overlap dirtying while 2(iy), 5(iy) still hold (lx, ly)
	push iy
	pop hl
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_BODY
	jr nz , _cme_mark_full
	ld a  , (snake_tail_slot)
	cp c
	jr z  , _cme_mark_full
	push bc
	call mark_snake_interior_overlap_asm
	pop bc
	jr _cme_after_mark
_cme_mark_full:
	call mark_overlap_dirty_entity_asm
_cme_after_mark:
	;; Save (lx, ly) on stack (0 B static RAM) before updating (lx, ly) = (x, y)
	ld e  , 2(iy)
	ld d  , 5(iy)
	push de
	call update_entity_position			;; HL is already IY
	;; If Burrower or Mole is hidden underground, erase old box and skip draw
	call ai_is_slot_hidden_asm
	jp nz , _cme_clean_and_next
	ld  a , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _cme_chk_flash
	ld  a , (burrower_hidden)
	or a
	jp nz , _cme_clean_and_next
_cme_chk_flash:
	ld  a , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld  a , (hl)
	and #2
	jr z  , _cme_flash_on
	ld  b , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld  a , (hl)
	cpl
	ld hl , #enemy_dirty_mask
	and (hl)
	ld (hl) , a
	jp _cme_clean_and_next
_cme_flash_on:
	push iy
	pop hl
	call check_floor_decor_overlap_asm
	call nz , _cme_chk_decor_boss
	jp nz , _cme_clean_defer_masked
_cme_chk_snake:
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_HEAD
	jr nz , _cme_chk_snake_body
	call check_other_enemy_collision_asm
	or a
	jp nz , _cme_clean_defer_masked
	jr _cme_fast_draw
_cme_chk_snake_body:
	cp #ENEMY_SNAKE_BODY
	jr nz , _cme_chk_other
	ld a  , c
	cp #1
	jr nz , _cme_fast_draw
	call _check_other_enemy_mask_asm
	rrca
	jr nc , _cme_fast_draw
	ld hl , #enemy_dirty_mask
	set 0 , (hl)
	ld hl , #dirty_groups
	set 2 , (hl)
	jr _cme_fast_draw
_cme_chk_other:
	call _check_and_dirty_other_enemies_asm
	or a
	jr z  , _cme_fast_draw
	ld hl , #enemy_masked_draw_mask
	or (hl)
	ld (hl) , a
	jp _cme_clean_defer_masked
_cme_fast_draw:
	;; Fast path: draw-then-strip-erase on axis-aligned overlapping moves and
	;; wide (w >= 6) diagonal overlapping moves (2-strip L-erase),
	;; full-box erase-then-draw on small diagonal or disjoint moves.
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	ld hl , #enemy_drawn_mask
	ld b  , a
	or (hl)
	ld (hl) , a
	ld a  , b
	cpl
	ld hl , #enemy_dirty_mask
	and (hl)
	ld (hl) , a
	pop de								;; E = lx, D = ly
	ld a  , 3(iy)						;; A = y
	sub d								;; A = y - ly = dy
	jr nz , _cme_fd_dy_nz
	;; dy == 0: check dx = x - lx
	ld a  , 0(iy)						;; A = x
	sub e								;; A = x - lx = dx
	jr z  , _cme_fd_draw_only			;; dx == 0 && dy == 0: stationary sprite swap
	jr c  , _cme_fd_move_left			;; x < lx
	;; Right move: dx > 0
	cp 1(iy)							;; dx < w?
	jr nc , _cme_fd_full_erase			;; Disjoint (dx >= w)
	ld c  , e							;; strip_x = lx
	ld b  , d							;; strip_y = ly
	ld e  , a							;; strip_w = dx
	ld d  , 4(iy)						;; strip_h = h
	jr _cme_fd_draw_then_strip
_cme_fd_move_left:
	neg									;; A = lx - x = |dx|
	cp 1(iy)							;; |dx| < w?
	jr nc , _cme_fd_full_erase			;; Disjoint (|dx| >= w)
	ld e  , a							;; strip_w = |dx|
	ld a  , 0(iy)
	add 1(iy)
	ld c  , a							;; strip_x = x + w
	ld b  , d							;; strip_y = ly
	ld d  , 4(iy)						;; strip_h = h
	jr _cme_fd_draw_then_strip
_cme_fd_dy_nz:
	;; A = y - ly (non-zero), C set if y < ly, E = lx, D = ly
	ld b  , d							;; strip2_y = ly (dy > 0)
	ld c  , e							;; strip2_x = lx (both vertical and diagonal)
	jr nc , _cme_fd_dy_pos
	neg									;; A = ly - y = |dy|
	ld h  , a							;; Save |dy|
	ld a  , 3(iy)
	add 4(iy)
	ld b  , a							;; strip2_y = y + h (dy < 0)
	ld a  , h
_cme_fd_dy_pos:
	cp 4(iy)							;; |dy| < h?
	jr nc , _cme_fd_full_erase			;; Disjoint Y (DE intact)
	ld h  , a							;; H = |dy| (strip2_h)
	ld a  , 0(iy)
	sub e								;; A = x - lx = dx (C if dx < 0)
	jr nz , _cme_fd_diag				;; Diagonal (dx != 0 && dy != 0)
	ld d  , h							;; strip_h = |dy|
	ld e  , 1(iy)						;; strip_w = w
_cme_fd_draw_then_strip:
	push bc								;; Save strip (B=strip_y, C=strip_x)
	push de								;; Save strip (D=strip_h, E=strip_w)
	call _cme_draw_iy_ix
_cme_fd_pop_clear:
	pop de
	pop bc
	call clear_solid_box_at_asm
	jr _next_clean_moved_e
_cme_fd_full_erase:
	call _cme_erase_saved_box
_cme_fd_draw_only:
	call _cme_draw_iy_ix
	jr _next_clean_moved_e
_cme_fd_diag:
	;; Diagonal (dx != 0 && dy != 0, |dy| < h):
	;; A=dx (C if dx<0), B=strip2_y, C=lx, D=ly, E=lx, H=|dy|
	bit 3 , 1(iy)						;; Wide sprite (w >= 8, e.g. 12x48)? Preserves A, C!
	jr z  , _cme_fd_full_erase			;; Small enemies (3x12, 4x16) stay on full erase
	ld l  , e							;; L = lx (strip1_x if dx > 0)
	jr nc , _cme_fd_dx_pos
	neg									;; A = |dx|
	ld c  , a							;; Temp save |dx|
	ld a  , 0(iy)
	add 1(iy)
	ld l  , a							;; L = x + w (strip1_x if dx < 0)
	ld a  , c
	ld c  , e							;; Restore C = lx (strip2_x)
_cme_fd_dx_pos:
	cp 1(iy)							;; |dx| < w?
	jr nc , _cme_fd_full_erase			;; Disjoint X (DE intact)
	push bc								;; Push Strip 2 (B=strip2_y, C=lx)
	ld c  , l							;; C = strip1_x
	ld e  , a							;; E = |dx| (strip1_w)
	ld l  , 1(iy)						;; HL = (H=|dy|=strip2_h, L=w=strip2_w)
	push hl								;; Push Strip 2 (D=strip2_h, E=strip2_w on pop)
	ld a  , 3(iy)						;; A = y
	cp d								;; y < ly?
	jr nc , _cme_fd_s1y_ok
	ld a  , d							;; strip1_y = max(ly, y) = ly
_cme_fd_s1y_ok:
	ld b  , a							;; B = strip1_y = max(ly, y)
	ld a  , 4(iy)
	sub h								;; A = h - |dy| (strip1_h)
	ld d  , a							;; D = strip1_h
	push bc								;; Push Strip 1 (B=strip1_y, C=strip1_x)
	push de								;; Push Strip 1 (D=strip1_h, E=strip1_w)
	call _cme_draw_iy_ix
	pop de
	pop bc
	call clear_solid_box_at_asm			;; Clear Strip 1 (vertical, h-|dy| rows)
	jr _cme_fd_pop_clear				;; Pop & clear Strip 2 (horizontal, w x |dy|)
_cme_clean_and_next:
	pop de
	call _cme_erase_saved_box
	jr _next_clean_moved_e
_cme_clean_defer_masked:
	pop de
	call _cme_erase_saved_box
_cme_defer_masked:
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld a  , (hl)
	ld hl , #enemy_masked_draw_mask
	or (hl)
	ld (hl) , a
_cme_defer_dirty:
	call _mark_enemy_c_dirty
_next_clean_moved_e:
	pop hl
	inc hl
	pop bc
	dec b
	jp nz , _loop_clean_moved_e
ret

;; Module-private helper: draws enemy sprite IX at TEntity IY via draw_sprite_at_asm.
;; Preserves: IX, IY (clobbers AF, BC, DE, HL).
_cme_draw_iy_ix:
	ld c  , 0(iy)
	ld b  , 3(iy)
	ld e  , 1(iy)
	ld d  , 4(iy)
	ld h  , 1(ix)
	ld l  , 2(ix)
	jp draw_sprite_at_asm

;; Module-private helper: erases full previous box (E=lx, D=ly, w=1(iy), h=4(iy))
;; in VRAM while preserving 2(iy)=x and 5(iy)=y.
;; Preserves: BC, IX, IY (clobbers AF, DE, HL).
_cme_erase_saved_box:
	push bc
	ld 2(iy) , e
	ld 5(iy) , d
	push iy
	pop hl
	call clean_last_position_vram_only_asm
	ld a  , 0(iy)
	ld 2(iy) , a
	ld a  , 3(iy)
	ld 5(iy) , a
	pop bc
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
	xor a
_dae_zero_ret:
	ld (_dae_draw_count) , a
	ret
_dae_has_dirty:
	res 2 , (hl)
	ld hl , #enemy_dirty_mask
	ld a  , (hl)
	ld (hl) , #0
	or a
	jr z  , _dae_zero_ret
	ld (_dae_draw_mask) , a
_dae_do_draw:
	xor a
	ld (_dae_draw_count) , a
	call ensure_active_enemies_asm
	ret z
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
	ld hl , #_dae_draw_count
	inc (hl)
_dae_col_next:
	pop hl
	inc hl
	pop bc
	djnz _dae_collect
	ld a  , (_dae_draw_count)
	or a
	jp z  , _dae_done_clear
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
	or a
	jr z , _draw_sorted_sprite_e
	and #2
	jr z , _draw_sorted_sprite_e
	call get_enemy_position
	call clean_last_position_entity
	jr _next_sorted_draw_e
_draw_sorted_sprite_e:
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
	ld d  , (hl)
	ld hl , #enemy_drawn_mask
	ld a  , (hl)
	or d
	ld (hl) , a
	call get_enemy_position
	push hl
	pop iy
	ld a  , (enemy_masked_draw_mask)
	and d
	jr nz , _use_masked_e
_dse_fallback_chk:
	call check_floor_decor_overlap_asm
	call nz , _cme_chk_decor_boss
	jr nz , _use_masked_e
_dse_chk_snake:
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_BODY
	jr z  , _dse_fast_draw
	call check_other_enemy_collision_asm
	or a
	jr nz , _use_masked_e
_dse_fast_draw:
	or a
	jr _dse_load_regs
_use_masked_e:
	scf
_dse_load_regs:
	ld c  , 0(iy)
	ld b  , 3(iy)
	ld e  , 1(iy)
	ld d  , 4(iy)
	ld h  , 1(ix)
	ld l  , 2(ix)
	jr c  , _dse_call_masked
	call draw_sprite_at_asm
	jr _next_sorted_draw_e
_dse_call_masked:
	call draw_sprite_masked_at_asm
_next_sorted_draw_e:
	pop hl
	inc hl
	pop bc
	dec b
	jp nz , _draw_sorted_enemies
_dae_done_clear:
	xor a
	ld (enemy_masked_draw_mask) , a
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
	ld b  , #0
	ld hl , #ENEMY_BIT_MASKS
	add hl , bc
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
	ld a  , l
	add #6
	ld l  , a
	jr nc , _ovl_adv_next
	inc h
	jr _ovl_adv_next
_ovl_skip_1:
	inc hl
	inc hl
_ovl_skip_3:
	inc hl
_ovl_skip_4:
	inc hl
	inc hl
_ovl_adv_next:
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
	call _check_other_enemy_mask_asm
	ret z
	ld a  , #1
	ret

;; Input:  C = enemy slot index (0..7), IY = enemy TEntity
;; Output: A = bitmask of overlapping active enemies (0/Z if none, NZ if any)
;; Preserves: BC, DE, HL, IX, IY
_check_other_enemy_mask_asm:
	push bc
	push de
	push hl
	call _setup_enemy_iy_overlap_asm
	call _scan_enemy_aabb_overlap_asm
	jr _other_enemy_done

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
_other_enemy_done:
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
	call _commit_enemy_dirty_mask_asm
	pop hl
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
	ld a  , (dirty_groups)
	and #0x04
	jr z  , _med_no_excl
	ld a  , (enemy_dirty_mask)
_med_no_excl:
	ld (_ovl_exclude) , a
	ld de , (_ovl_ent_lx2)
	ld hl , (_ovl_ent_ly)
	ld (_ovl_ly) , hl
	call _scan_enemy_aabb_overlap_asm
	jp _commit_enemy_dirty_mask_asm

;;===============================================================================
;; _CME_CHK_DECOR_BOSS (module-private helper)
;; Input:  A = non-zero floor decor bitmask (bits 0..6), IX = enemy def ptr.
;; Output: Z=1 if boss suppresses floor-decor masking (bits 0..6) in
;;         clean_moved_enemies_asm and draw_all_enemies_asm, NZ if masked needed.
;;===============================================================================
_cme_chk_decor_boss:
	ld a  , 3(ix)
	cp #ENEMY_OVERLORD
	ret z
	cp #ENEMY_BURROWER
	ret z
	cp #ENEMY_JUMPER
	ret z
	cp #ENEMY_SNAKE_HEAD
	ret z
	cp #ENEMY_SNAKE_BODY
	ret

;;===============================================================================
;; _FLOOR_DECOR_AABBS (36-byte read-only table of 9 floor-decoration AABBs)
;; Each entry is 4 bytes: (x, x+w, y, y+h) matching Tools.s _mark_floor_heal_body.
;; Primary entries 0..6 are ordered from bit 6 down to bit 0 so the hottest
;; center-emblem heal (bit 6) dispatches on iteration 0; trailing entries
;; _FLOOR_DECOR_AABB_5B and _FLOOR_DECOR_AABB_4B hold the 2nd AABBs for bits 5 & 4.
;;===============================================================================
_FLOOR_DECOR_AABBS:
	.db #35, #45, #86,  #114			;; bit 6 (0x40): center emblem
	.db #39, #40, #46,  #60				;; bit 5 (0x20): top vertical trace
	.db #10, #20, #108, #109			;; bit 4 (0x10): left horizontal trace
	.db #70, #74, #170, #178			;; bit 3 (0x08): bottom-right corner
	.db #6,  #10, #170, #178			;; bit 2 (0x04): bottom-left corner
	.db #70, #74, #44,  #52				;; bit 1 (0x02): top-right corner
	.db #6,  #10, #44,  #52				;; bit 0 (0x01): top-left corner
_FLOOR_DECOR_AABB_5B:
	.db #39, #40, #154, #168			;; bit 5 (0x20): bottom vertical trace
_FLOOR_DECOR_AABB_4B:
	.db #60, #70, #108, #109			;; bit 4 (0x10): right horizontal trace

;;===============================================================================
;; _MEDF_PREP_EXCLUDE (module-private helper)
;; Loads (_ovl_exclude) = enemy_dirty_mask | enemy_hidden_mask and computes
;; A = active_enemy_mask & ~(_ovl_exclude) (Z set iff no candidates remain).
;; Clobbers: AF, HL (preserves BC, DE, IX, IY).
;;===============================================================================
_medf_prep_exclude:
	ld a  , (enemy_dirty_mask)
	ld hl , #enemy_hidden_mask
	or (hl)
	ld (_ovl_exclude) , a
	cpl
	ld hl , #active_enemy_mask
	and (hl)
	ret

;;===============================================================================
;; MARK_ENEMIES_DIRTY_FOR_FLOOR_MASK_ASM
;; Bit-gated dispatcher over floor_heal_cur bits 6..0 using _scan_enemy_aabb_overlap_asm.
;; Input:  A = floor_heal_cur bitmask of repainted floor decorations.
;; Preserves: AF, BC, DE, HL, IX, IY.
;;===============================================================================
mark_enemies_dirty_for_floor_mask_asm::
	push af
	and #0x7F
	jr z  , _medf_ret_af
	push bc
	ld b  , a							;; B = floor_mask (preserved by ensure_active_enemies_asm)
	call ensure_active_enemies_asm
	jr z  , _medf_ret_bc
	push de
	push hl
	call _medf_prep_exclude
	jr z  , _medf_done
	ld a  , b
	add a , a							;; shift bits 6..0 into bits 7..1
	ld c  , a							;; C = left-shifting mask for bits 6..0
	ld hl , #_FLOOR_DECOR_AABBS
_medf_loop:
	sla c
	jr nc , _medf_adv
	push bc
	push hl
	ld d  , (hl)						;; D = x
	inc hl
	ld e  , (hl)						;; E = x + w
	inc hl
	ld a  , (hl)						;; A = y
	inc hl
	ld h  , (hl)						;; H = y + h
	ld l  , a							;; L = y
	ld (_ovl_ly) , hl
	call _scan_enemy_aabb_overlap_asm
	call nz , _commit_enemy_dirty_mask_asm
	pop hl
	pop bc
	ld a  , c
	or a
	jr z  , _medf_extra
	push hl
	call _medf_prep_exclude				;; reload _ovl_exclude & test remaining candidates
	pop hl
	jr z  , _medf_done
_medf_adv:
	ld de , #4
	add hl , de
	jr _medf_loop
_medf_extra:
	ld a  , b
	and #0x30
	jr z  , _medf_done
	add a , a
	add a , a							;; bit 5 -> bit 7, bit 4 -> bit 6
	ld c  , a
	ld b  , #0
	call _medf_prep_exclude				;; reload _ovl_exclude & test remaining candidates
	jr z  , _medf_done
	ld hl , #_FLOOR_DECOR_AABB_5B
	jr _medf_loop
_medf_done:
	pop hl
	pop de
_medf_ret_bc:
	pop bc
_medf_ret_af:
	pop af
ret

;;===============================================================================
;; GET_ENEMY_ARCHETYPE_ASM
;; Input: A = enemy type (0..3). Output: HL = &ENEMY_ARCHETYPES[A].
