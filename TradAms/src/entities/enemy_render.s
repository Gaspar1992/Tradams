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
.globl enemy_draw_order
.globl _dae_draw_count
.globl enemy_hit_flash
.globl enemy_dirty_mask
.globl enemy_clean_mask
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
.globl ai_is_slot_hidden_asm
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
	ld  b , #max_enemies_by_room
	ld  c , #0
_rpo_loop:
	push bc
	call get_enemy_def_ptr_asm
	ld  a , (hl)
	or  a
	jr  z , _rpo_next
	call ai_is_slot_hidden_asm
	jr  nz , _rpo_next
	call get_enemy_position
	push hl
	pop iy
	ld  ix , #player_position
	call collision_entities_asm
	or  a
	jr  z , _rpo_next
	call _mark_enemy_c_dirty
	ld  a , #1
	ld  (player_dirty_after) , a
_rpo_next:
	pop bc
	inc c
	djnz _rpo_loop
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
;; Erases previous VRAM positions for moved or enemy_clean_mask-flagged enemies,
;; updates their last coordinates, and fast-draws non-overlapping enemies or
;; defers overlapping/flashing/Snake enemies to draw_all_enemies_asm.
;; Input:  None
;; Output: None
;;===============================================================================
clean_moved_enemies_asm::
	ld ix , #all_defined_enemies
	ld  b , #max_enemies_by_room
	ld  c , #0
_loop_clean_moved_e:
	push bc
	ld  a , 0(ix)
	or a
	jp z , _next_clean_moved_e
	call get_enemy_position
	push hl
	call check_sprite_draw
	pop hl
	jr nz , _cme_do_clean
	push hl
	ld a  , c
	ld hl , #ENEMY_BIT_MASKS
	call get_indexed_ptr_asm
	ld a  , (enemy_clean_mask)
	and (hl)
	jr z  , _cme_skip_clean
	ld a  , (hl)
	cpl
	ld hl , #enemy_clean_mask
	and (hl)
	ld (hl) , a
	pop hl
	jr _cme_do_clean
_cme_skip_clean:
	pop hl
	jp _next_clean_moved_e
_cme_do_clean:
	push hl
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	pop hl
	push hl
	call clean_last_position_entity
	pop hl
	call update_entity_position
	;; If Burrower or Mole is hidden underground, do not draw or mark dirty
	call ai_is_slot_hidden_asm
	jr nz , _next_clean_moved_e
	ld  a , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _cme_chk_flash
	ld  a , (burrower_hidden)
	or a
	jr nz , _next_clean_moved_e
_cme_chk_flash:
	ld  a , c
	ld hl , #enemy_hit_flash
	call get_indexed_ptr_asm
	ld  a , (hl)
	or a
	jr nz , _cme_defer_dirty
	call get_enemy_position
	push hl
	pop iy
	call check_floor_decor_overlap_asm
	jr nz , _cme_defer_dirty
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
	call check_other_enemy_collision_asm
	or a
	jr z  , _cme_fast_draw
	call _dirty_overlapped_enemies_asm
	jr _cme_defer_dirty
_cme_fast_draw:
	;; Fast path: immediate erase->draw with zero overlap, skip Y-sort pass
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
_next_clean_moved_e:
	ld de , #defined_enemy_params
	add ix , de
	pop bc
	inc c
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
	ret z
	res 2 , (hl)
	ld hl , #enemy_dirty_mask
	ld a  , (hl)
	ld (hl) , #0
	ld (_dae_draw_mask) , a
_dae_do_draw:
	ld ix , #all_defined_enemies
	ld de , #enemy_draw_order
	ld hl , #ENEMY_BIT_MASKS
	ld b  , #max_enemies_by_room
	ld c  , #0
	xor a
	ld (_dae_draw_count) , a
_dae_collect:
	ld a  , 0(ix)
	or a
	jr z  , _dae_col_next
	ld a  , 3(ix)
	cp #ENEMY_BURROWER
	jr nz , _dae_vis
	ld a  , (burrower_hidden)
	or a
	jr nz , _dae_col_next
_dae_vis:
	ld a  , (enemy_hidden_mask)
	and (hl)
	jr nz , _dae_col_next
	ld a  , (_dae_draw_mask)
	and (hl)
	jr z  , _dae_col_next
	ld a  , c
	ld (de) , a
	inc de
	ld a  , (_dae_draw_count)
	inc a
	ld (_dae_draw_count) , a
_dae_col_next:
	inc hl
	push bc
	ld bc , #defined_enemy_params
	add ix , bc
	pop bc
	inc c
	djnz _dae_collect
	ld a  , (_dae_draw_count)
	or a
	ret z
	cp #2
	jr c  , _dae_sort_done
	dec a
	ld b  , a
_dae_sort_outer:
	push bc
	ld hl , #enemy_draw_order
	ld de , #enemy_draw_order + 1
_dae_sort_inner:
	push bc
	call _cmp_swap_enemies
	pop bc
	inc hl
	inc de
	djnz _dae_sort_inner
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
	call get_enemy_position
	push hl
	pop iy
	call check_floor_decor_overlap_asm
	jr nz , _use_masked_e
	push ix
	push iy
	ld ix , #player_position
	call collision_entities_asm
	pop iy
	pop ix
	or a
	jr nz , _use_masked_e
	ld a  , 3(ix)
	cp #ENEMY_SNAKE_HEAD
	jr z  , _use_masked_e
	cp #ENEMY_SNAKE_BODY
	jr z  , _dse_fast_draw
	cp #ENEMY_OVERLORD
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
	call get_enemy_def_ptr_asm
	ld a  , (hl)
	or a
	ret z
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
	cp #ENEMY_SNAKE_HEAD
	jr nz , _gedy_pos
	ld a  , #255
	ret
_gedy_pos:
	call get_enemy_position
	inc hl
	inc hl
	inc hl
	ld a  , (hl)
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

;; Input: C = moved slot, IY = moved enemy TEntity.
;; Marks every overlapping active enemy slot dirty so stationary enemies repaint same-frame.
_dirty_overlapped_enemies_asm:
	push bc
	push de
	push hl
	push ix
	push iy
	ld d  , c
	ld e  , #0
	ld b  , #max_enemies_by_room
	ld hl , #all_defined_enemies
_loop_doe:
	ld a  , e
	cp d
	jr z  , _next_doe
	ld a  , (hl)
	or a
	jr z  , _next_doe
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
	jr z  , _next_doe
	push bc
	ld c  , e
	call _mark_enemy_c_dirty
	pop bc
_next_doe:
	push bc
	ld bc , #defined_enemy_params
	add hl , bc
	pop bc
	inc e
	djnz _loop_doe
	pop iy
	pop ix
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
	push ix
	push iy
	push hl
	pop ix                      ;; IX = cleaned TEntity
	ld hl , #all_defined_enemies
	ld b  , #max_enemies_by_room
	ld c  , #0
_med_loop:
	push bc
	push hl
	ld a  , (hl)
	or a
	jr z  , _med_next
	call get_enemy_position
	push hl
	pop iy                      ;; IY = enemy TEntity
	;; X overlap: lx < ex+ew && ex < lx+w
	ld a  , 0(iy)
	add 1(iy)
	dec a
	cp 2(ix)
	jr c  , _med_next
	ld a  , 2(ix)
	add 1(ix)
	dec a
	cp 0(iy)
	jr c  , _med_next
	;; Y overlap: ly < ey+eh && ey < ly+h
	ld a  , 3(iy)
	add 4(iy)
	dec a
	cp 5(ix)
	jr c  , _med_next
	ld a  , 5(ix)
	add 4(ix)
	dec a
	cp 3(iy)
	jr c  , _med_next
	call _mark_enemy_c_dirty
_med_next:
	pop hl
	ld de , #defined_enemy_params
	add hl , de
	pop bc
	inc c
	djnz _med_loop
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
