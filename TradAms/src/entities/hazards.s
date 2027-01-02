.area _DATA

.include "src/constants.inc"

.globl clean_last_position_entity
.globl move_entity_asm
.globl TradamsMina_0
.globl player_position
.globl player_damage_cooldown
.globl last_damage_source
.globl player_add_skills_values_asm
.globl set_damage_cooldown
.globl mine_check_enemy_contact_asm
.globl mine_explode_damage_asm
.globl check_obstacle_collision_asm
.globl mark_obstacle_dirty_asm
.globl mark_obstacles_in_blast_dirty_asm
.globl mark_overlap_dirty_entity_asm
.globl mark_overlap_dirty_aabb_asm
.globl cpct_drawSolidBox_asm
.globl fast_get_screen_ptr_asm
.globl draw_merged_box_asm
.globl draw_sprite_masked_at_asm
.globl active_enemy_count
.globl enemy_draw_order
.globl get_enemy_position
.globl _dae_draw_count
.globl sfx_play_explosion_asm
.globl try_blast_locked_doors_asm
.globl destroy_obstacles_near_asm
.globl _ovl_ent_lx2
.globl _ovl_ent_ly
.globl _ovl_ent_ly2

MAX_ENEMY_HAZARDS = 6
HAZARD_STRIDE     = 10
enemy_hazards::
    .ds MAX_ENEMY_HAZARDS * HAZARD_STRIDE

MAX_PLAYER_MINES  = 3
MINE_STRIDE       = 8
player_mines::
    .ds MAX_PLAYER_MINES * MINE_STRIDE

enemy_hazards_active::   .db #0
enemy_mines_active::     .db #0
player_mines_active::    .db #0
player_mine_dirty_mask:: .db #0

blast_fx_timer:: .db #0
blast_fx_x::    .db #0
blast_fx_y::    .db #0
oct_base_x:     .db #0
oct_base_y:     .db #0
oct_color:      .db #0
_blast_dirty_rect: .ds 6
_pm_blast_pending: .db #0
_pm_blast_x:       .db #0
_pm_blast_y:       .db #0
_pm_rem:           .db #0
_eh_p_x2:          .db #0
_eh_p_x1:          .db #0
_eh_p_y2:          .db #0
_eh_p_y1:          .db #0

MINE_OCT_COUNT = #12
;; 12 segments x 4 bytes: dx (signed), dy (signed), w, h
mine_oct_segments:
    .db #-4, #-22, #10, #2     ;; Top bar
    .db #-4, #28,  #10, #2     ;; Bottom bar
    .db #-9, #-10, #1,  #28    ;; Left bar
    .db #10, #-10, #1,  #28    ;; Right bar
    .db #-6, #-19, #2,  #3     ;; Top-Left bevel 1
    .db #-8, #-15, #2,  #5     ;; Top-Left bevel 2
    .db #6,  #-19, #2,  #3     ;; Top-Right bevel 1
    .db #8,  #-15, #2,  #5     ;; Top-Right bevel 2
    .db #-6, #24,  #2,  #4     ;; Bottom-Left bevel 1
    .db #-8, #18,  #2,  #6     ;; Bottom-Left bevel 2
    .db #6,  #24,  #2,  #4     ;; Bottom-Right bevel 1
    .db #8,  #18,  #2,  #6     ;; Bottom-Right bevel 2

.area _CODE

;;===============================================================================
;; ENEMY HAZARDS POOL (BULLETS & MINES)
;;===============================================================================
;;===============================================================================
;; RESET_ENEMY_HAZARDS_ASM
;; Deactivates all active enemy bullets/mines and erases their last positions.
;; Input:  None
;; Output: None
;;===============================================================================
reset_enemy_hazards_asm::
    xor a
    ld (enemy_hazards_active) , a
    ld (enemy_mines_active) , a
    ld b  , #MAX_ENEMY_HAZARDS
    ld hl , #enemy_hazards
_loop_reset_eh:
    ld a  , (hl)
    or a
    jr z , _next_reset_eh
    ld (hl) , #0
    push bc
    push hl
    ld de , #4
    add hl , de
    call clean_last_position_entity
    pop hl
    pop bc
_next_reset_eh:
    ld de , #HAZARD_STRIDE
    add hl , de
    djnz _loop_reset_eh
ret

find_free_enemy_hazard:
    ld b  , #MAX_ENEMY_HAZARDS
    ld hl , #enemy_hazards
_loop_find_eh:
    ld a  , (hl)
    or a
    ret z
    ld de , #HAZARD_STRIDE
    add hl , de
    djnz _loop_find_eh
    ld a  , #1
    or a
ret

;;===============================================================================
;; SPAWN_ENEMY_BULLET_ASM
;; Allocates a slot in enemy_hazards (type=1, life=45) on the firing enemy's
;; outer muzzle edge and sets cardinal velocity from direction A. Rejects spawns
;; outside inclusive playfield bounds [Min_screen_W, Max_screen_W - 1] x
;; [Min_screen_H, Max_screen_H - 4] without modifying enemy_hazards_active.
;; Input:  IY = enemy position pointer, A = direction (0=D, 1=U, 2=R, 3=L)
;; Output: None
;; Preserves: IX, IY
;;===============================================================================
spawn_enemy_bullet_asm::
    push ix
    push af
    call find_free_enemy_hazard
    pop bc                          ;; B = direction (0=D, 1=U, 2=R, 3=L)
    jp nz , _eb_done
    push hl
    pop ix
    ld a , b
    cp #2
    jr nc , _eb_horiz
    ;; Vertical: 0=DOWN, 1=UP
    ld d , #0                       ;; vx = 0
    or a
    jr nz , _eb_up
    ld e , #4                       ;; vy = +4
    ld a , 3(iy)                    ;; ey
    add 4(iy)                       ;; by = ey + eh
    jr _eb_chk_y
_eb_up:
    ld e , #-4                      ;; vy = -4
    ld a , 3(iy)                    ;; ey
    sub #4                          ;; by = ey - 4
_eb_chk_y:
    cp #Min_screen_H
    jr c , _eb_done
    cp #Max_screen_H - 3            ;; inclusive max: Max_screen_H - 4 (179)
    jr nc , _eb_done
    ld c , a                        ;; C = by
    ld a , 1(iy)                    ;; ew
    dec a
    srl a
    add 0(iy)                       ;; bx = ex + ((ew - 1) >> 1)
    ld b , a                        ;; B = bx
    jr _eb_commit
_eb_horiz:
    ;; Horizontal: 2=RIGHT, 3=LEFT
    ld e , #0                       ;; vy = 0
    cp #3
    jr z , _eb_left
    ld d , #2                       ;; vx = +2
    ld a , 0(iy)                    ;; ex
    add 1(iy)                       ;; bx = ex + ew
    jr _eb_chk_x
_eb_left:
    ld d , #-2                      ;; vx = -2
    ld a , 0(iy)                    ;; ex
    dec a                           ;; bx = ex - 1
_eb_chk_x:
    cp #Min_screen_W
    jr c , _eb_done
    cp #Max_screen_W                ;; inclusive max: Max_screen_W - 1 (75)
    jr nc , _eb_done
    ld b , a                        ;; B = bx
    ld a , 4(iy)                    ;; eh
    sub #4
    srl a
    add 3(iy)                       ;; by = ey + ((eh - 4) >> 1)
    ld c , a                        ;; C = by
_eb_commit:
    ld 0(ix) , #1
    ld 1(ix) , d
    ld 2(ix) , e
    ld 3(ix) , #45
    ld 4(ix) , b
    ld 5(ix) , #1
    ld 6(ix) , b
    ld 7(ix) , c
    ld 8(ix) , #4
    ld 9(ix) , c
    ld hl , #enemy_hazards_active
    inc (hl)
_eb_done:
    pop ix
ret

;; Input: IY = enemy position
;; ============================================================================
;; hazards.s - Room Hazards, Enemy Mines & Player Mines
;;
;; Responsibilities:
;;   - Spawns and updates enemy mines (spawn_enemy_mine_asm) and player mines
;;     (spawn_player_mine_asm) with a 125-tick (2.5s @ 50Hz) fuse timer.
;;   - Renders hazards cleanly without blinking (draw_enemy_hazards_asm,
;;     draw_player_mines_asm, draw_front_mines_asm) so mines remain solidly
;;     visible in VRAM until detonation.
;; ============================================================================

;;===============================================================================
;; SPAWN_ENEMY_MINE_ASM
;; Allocates a slot in enemy_hazards (type=2, fuse=125 ticks) at the enemy's
;; current position.
;; Input:  IY = enemy position pointer
;; Output: None
;;===============================================================================
spawn_enemy_mine_asm::
    call find_free_enemy_hazard
    ret nz
    push hl
    pop ix
    ld 0(ix) , #2
    ld 1(ix) , #1                   ;; Dirty on spawn so first draw paints it
    ld 2(ix) , #0
    ld hl , #enemy_hazards_active
    inc (hl)
    ld hl , #enemy_mines_active
    inc (hl)
    ;; Fuse = 125 ticks (2.5s at 50Hz); mine stays solidly visible (no blink) until detonation
    ld 3(ix) , #125
    ld a , 0(iy)
    ld 4(ix) , a
    ld 6(ix) , a
    ld 5(ix) , #2
    ld a , 3(iy)
    ld 7(ix) , a
    ld 9(ix) , a
    ld 8(ix) , #8
ret

;;===============================================================================
;; UPDATE_ENEMY_HAZARDS_ASM
;; Advances all active enemy hazards: decrements timers, moves bullets, checks
;; obstacle/player collisions, and detonates expired or triggered mines.
;; Input:  None
;; Output: None
;;===============================================================================
update_enemy_hazards_asm::
    ld a  , (enemy_hazards_active)
    or a
    ret z
    ld c  , a                       ;; C = remaining active hazards to visit
    ld a  , (player_damage_cooldown)
    or a
    jr z  , _eh_hoist_player
    xor a
    ld (_eh_p_x2) , a               ;; Sentinel: hx < 0 is always false while invulnerable
    jr _eh_skip_hoist_p
_eh_hoist_player:
    ld hl , #player_position
    ld a  , (hl)                    ;; px
    ld (_eh_p_x1) , a
    inc hl
    add (hl)                        ;; px + pw
    ld (_eh_p_x2) , a
    inc hl
    inc hl
    ld a  , (hl)                    ;; py
    ld (_eh_p_y1) , a
    inc hl
    add (hl)                        ;; py + ph
    ld (_eh_p_y2) , a
_eh_skip_hoist_p:
    ld b  , #MAX_ENEMY_HAZARDS
    ld ix , #enemy_hazards
_loop_eh_update:
    ld a  , 0(ix)
    or a
    jp z , _next_eh_update_inactive
    dec 3(ix)
    jp z , _eh_expire
    cp #1
    jr nz , _eh_check_player
    ;; Compute IX+4 TEntity pointer once per active bullet
    push ix
    pop hl
    ld de , #4
    add hl , de
    push hl
    push bc
    ld b  , 1(ix)
    ld c  , 2(ix)
    call move_entity_asm
    pop bc
    pop iy                          ;; IY = IX+4 TEntity
    ld a  , 0(iy)
    cp 2(iy)
    jr nz , _eh_chk_obs
    ld a  , 3(iy)
    cp 5(iy)
    jp z , _eh_expire
_eh_chk_obs:
    ;; check_obstacle_collision_asm preserves BC, DE, HL, IX, IY
    call check_obstacle_collision_asm
    or a
    jr z , _eh_check_player
    ld 0(ix) , #0
    push bc
    push ix
    push af
    ld hl , #enemy_hazards_active
    ld a  , (hl)
    or a
    jr z  , _eh_obs_cnt_ok
    dec (hl)
_eh_obs_cnt_ok:
    push iy
    pop hl                          ;; HL = IX+4 (reuses precomputed IY)
    call clean_last_position_entity
    pop af
    call mark_obstacle_dirty_asm
    pop ix
    pop bc
    jp _next_eh_update
_eh_check_player:
    ;; Inline unsigned 4-edge strict-inequality AABB check vs hoisted player bounds
    ;; (_eh_p_x2 == 0 while player_damage_cooldown != 0 -> hx < 0 always fails)
    ld hl , #_eh_p_x2
    ld a  , 4(ix)                   ;; hx
    cp (hl)                         ;; hx < px + pw ?
    jp nc , _next_eh_update
    inc hl                          ;; -> _eh_p_x1
    add 5(ix)                       ;; hx + hw
    cp (hl)                         ;; hx + hw > px ?
    jp c  , _next_eh_update
    jp z  , _next_eh_update
    inc hl                          ;; -> _eh_p_y2
    ld a  , 7(ix)                   ;; hy
    cp (hl)                         ;; hy < py + ph ?
    jp nc , _next_eh_update
    inc hl                          ;; -> _eh_p_y1
    add 8(ix)                       ;; hy + hh
    cp (hl)                         ;; hy + hh > py ?
    jp c  , _next_eh_update
    jp z  , _next_eh_update
    ld a  , 0(ix)
    cp #2
    jr z  , _eh_expire
    push bc
    push ix
    ld a  , #13                     ;; DMG_SRC_BULLET
    ld (last_damage_source) , a
    ld a  , #2
    ld e  , #-1
    call player_add_skills_values_asm
    call set_damage_cooldown
    xor a
    ld (_eh_p_x2) , a               ;; Invulnerable for remaining hazards this frame
    pop ix
    pop bc
_eh_expire:
    ld a  , 0(ix)
    ld 0(ix) , #0
    ld e  , a                       ;; E = hazard type (preserve C countdown)
    ld hl , #enemy_hazards_active
    ld a  , (hl)
    or a
    jr z  , _eh_exp_hcnt_ok
    dec (hl)
_eh_exp_hcnt_ok:
    ld a  , e
    cp #2
    jr nz , _eh_exp_not_mine
    ld 1(ix) , #0
    ld hl , #enemy_mines_active
    ld a  , (hl)
    or a
    jr z  , _eh_exp_cnt_ok
    dec (hl)
_eh_exp_cnt_ok:
    ld a  , e
_eh_exp_not_mine:
    push bc
    push ix
    push af
    push ix
    pop hl
    ld de , #4
    add hl , de
    push hl
    call clean_last_position_entity
    pop iy
    pop af
    cp #2
    jr nz , _eh_exp_done
    call detonate_mine_at_asm
    ld a  , (player_damage_cooldown)
    or a
    jr z  , _eh_exp_done
    xor a
    ld (_eh_p_x2) , a
_eh_exp_done:
    pop ix
    pop bc
_next_eh_update:
    dec c
    ret z
_next_eh_update_inactive:
    ld de , #HAZARD_STRIDE
    add ix , de
    dec b
    jp nz , _loop_eh_update
ret

_eh_erase_1x4_at:
    call fast_get_screen_ptr_asm
    ld de , #0xC050
    ld c  , #0
    ld (hl) , c
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ehe4_r1
    add hl , de
_ehe4_r1:
    ld (hl) , c
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ehe4_r2
    add hl , de
_ehe4_r2:
    ld (hl) , c
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ehe4_r3
    add hl , de
_ehe4_r3:
    ld (hl) , c
ret

_eh_draw_1x4_at:
    call fast_get_screen_ptr_asm
    ld de , #0xC050
    ld bc , #0xFF66                 ;; C = 0x66 (top/bottom), B = 0xFF (middle)
    ld (hl) , c
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ehd4_r1
    add hl , de
_ehd4_r1:
    ld (hl) , b
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ehd4_r2
    add hl , de
_ehd4_r2:
    ld (hl) , b
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ehd4_r3
    add hl , de
_ehd4_r3:
    ld (hl) , c
ret

;;===============================================================================
;; DRAW_ENEMY_HAZARDS_ASM
;; Renders active enemy bullets (1x4 fast-path) and mines (masked 2x8 sprite).
;; Input:  None
;; Output: None
;;===============================================================================
draw_enemy_hazards_asm::
    ld a  , (enemy_hazards_active)
    or a
    ret z
    ld c  , a                       ;; C = remaining active hazards to visit
    ld b  , #MAX_ENEMY_HAZARDS
    ld ix , #enemy_hazards
_loop_eh_draw:
    ld a  , 0(ix)
    or a
    jr z , _next_eh_draw_inactive
    cp #1
    jr nz , _draw_eh_mine
    push bc
    ;; 1x4 enemy bullet fast-path: erase old (lx,ly) only if moved, then draw (x,y)
    ld a  , 4(ix)                   ;; x
    cp 6(ix)                        ;; lx
    jr nz , _eh_b_erase
    ld a  , 7(ix)                   ;; y
    cp 9(ix)                        ;; ly
    jr z  , _eh_b_draw
_eh_b_erase:
    ;; Lightweight 1x4 AABB overlap dirtying: D=lx, E=lx+1, C=ly, B=ly+4
    ld d  , 6(ix)
    ld e  , d
    inc e
    ld c  , 9(ix)
    ld a  , c
    add #4
    ld b  , a
    push ix
    call mark_overlap_dirty_aabb_asm
    pop ix
    ld c  , 6(ix)
    ld b  , 9(ix)
    call _eh_erase_1x4_at
    ld a  , 4(ix)
    ld 6(ix) , a
    ld c  , a
    ld a  , 7(ix)
    ld 9(ix) , a
    ld b  , a
    jr _eh_b_draw_cb
_eh_b_draw:
    ld c  , 4(ix)
    ld b  , 7(ix)
_eh_b_draw_cb:
    call _eh_draw_1x4_at
    pop bc
    jr _eh_draw_active_done
_draw_eh_mine:
    ld a  , 1(ix)
    or a
    jr z  , _eh_draw_active_done
    ld 1(ix) , #0
    push bc
    ld c  , 4(ix)
    ld b  , 7(ix)
    ld e  , #2
    ld d  , #8
    ld hl , #TradamsMina_0
    call draw_sprite_masked_at_asm
    pop bc
_eh_draw_active_done:
    dec c
    ret z
_next_eh_draw_inactive:
    ld de , #HAZARD_STRIDE
    add ix , de
    dec b
    jp nz , _loop_eh_draw
ret

;;===============================================================================
;; ACTIVE PLAYER MINES POOL
;;===============================================================================
;;===============================================================================
;; RESET_PLAYER_MINES_ASM
;; Deactivates all active player mines and erases their last VRAM positions.
;; Input:  None
;; Output: None
;;===============================================================================
reset_player_mines_asm::
    xor a
    ld (player_mines_active) , a
    ld (player_mine_dirty_mask) , a
    ld b  , #MAX_PLAYER_MINES
    ld hl , #player_mines
_loop_reset_pm:
    ld a  , (hl)
    or a
    jr z , _next_reset_pm
    ld (hl) , #0
    push bc
    push hl
    inc hl
    inc hl
    call clean_last_position_entity
    pop hl
    pop bc
_next_reset_pm:
    ld de , #MINE_STRIDE
    add hl , de
    djnz _loop_reset_pm
ret

;;===============================================================================
;; SPAWN_PLAYER_MINE_ASM
;; Allocates a slot in player_mines (fuse=125 ticks) at player_position.
;; Input:  None
;; Output: A = 1 if spawned, 0 if pool is full
;;===============================================================================
spawn_player_mine_asm::
    ld bc , #(MAX_PLAYER_MINES << 8) | 0x01
    ld hl , #player_mines
_loop_find_pm:
    ld a  , (hl)
    or a
    jr z , _pm_slot_found
    ld de , #MINE_STRIDE
    add hl , de
    sla c
    djnz _loop_find_pm
    xor a
    ret
_pm_slot_found:
    push hl
    pop ix
    ld hl , #player_mines_active
    inc (hl)
    inc hl
    ld a  , (hl)
    or c
    ld (hl) , a
    ld iy , #player_position
    ld 0(ix) , #1
    ;; Fuse = 125 ticks (2.5s at 50Hz); player mine stays solidly visible until detonation
    ld 1(ix) , #125
    ld a  , 0(iy)
    inc a
    ld 2(ix) , a
    ld 4(ix) , a
    ld 3(ix) , #2
    ld a  , 3(iy)
    add #4
    ld 5(ix) , a
    ld 7(ix) , a
    ld 6(ix) , #8
    ld a  , #1
ret

;;===============================================================================
;; UPDATE_PLAYER_MINES_ASM
;; Ticks active player mine fuses and checks enemy contact; detonates on timeout
;; or enemy contact, dealing AoE damage, blasting doors/obstacles, and starting FX.
;; Input:  None
;; Output: None
;;===============================================================================
update_player_mines_asm::
    ld a  , (player_mines_active)
    or a
    ret z
    ld (_pm_rem) , a
    xor a
    ld (_pm_blast_pending) , a
    ld bc , #(MAX_PLAYER_MINES << 8) | 0x01
    ld ix , #player_mines
_loop_pm_update:
    ld a  , 0(ix)
    or a
    jr z , _next_pm_update_inactive
    dec 1(ix)
    jr z , _detonate_pm
    push bc
    push ix
    pop hl
    inc hl
    inc hl
    push hl
    pop iy
    call mine_check_enemy_contact_asm
    pop bc
    or a
    jr z , _next_pm_update
_detonate_pm:
    ld 0(ix) , #0
    ld a  , c
    cpl
    ld hl , #player_mine_dirty_mask
    and (hl)
    ld (hl) , a
    ld hl , #player_mines_active
    ld a  , (hl)
    or a
    jr z  , _det_pm_cnt_ok
    dec (hl)
_det_pm_cnt_ok:
    push bc
    push ix
    push ix
    pop hl
    inc hl
    inc hl
    push hl
    call clean_last_position_entity
    pop iy
    ld a  , 0(iy)
    ld (_pm_blast_x) , a
    ld a  , 3(iy)
    ld (_pm_blast_y) , a
    ld a  , #1
    ld (_pm_blast_pending) , a
    call _detonate_mine_no_fx
    push iy
    call try_blast_locked_doors_asm
    pop iy
    call destroy_obstacles_near_asm
    pop ix
    pop bc
_next_pm_update:
    ld hl , #_pm_rem
    dec (hl)
    jr z  , _pm_update_finish
_next_pm_update_inactive:
    ld de , #MINE_STRIDE
    add ix , de
    sla c
    dec b
    jp nz , _loop_pm_update
_pm_update_finish:
    ld a  , (_pm_blast_pending)
    or a
    ret z
    ld a  , (_pm_blast_x)
    ld c  , a
    ld a  , (_pm_blast_y)
    ld b  , a
    jp start_blast_fx_at

;;===============================================================================
;; DRAW_PLAYER_MINES_ASM
;; Renders dirty active player mines using masked 2x8 sprite draws, then clears
;; player_mine_dirty_mask. Early-exits in ~28T when no player mine is dirty.
;; Input:  None
;; Output: None
;;===============================================================================
draw_player_mines_asm::
    ld a  , (player_mine_dirty_mask)
    or a
    ret z
    ld bc , #(MAX_PLAYER_MINES << 8) | 0x01
    ld ix , #player_mines
_loop_pm_draw:
    ld a  , (player_mine_dirty_mask)
    and c
    jr z  , _next_pm_draw
    ld a  , 0(ix)
    or a
    jr z  , _next_pm_draw
    push bc
    push ix
_draw_pm_sprite:
    ld c  , 2(ix)
    ld b  , 5(ix)
    ld e  , #2
    ld d  , #8
    ld hl , #TradamsMina_0
    call draw_sprite_masked_at_asm
_pm_draw_done:
    pop ix
    pop bc
_next_pm_draw:
    ld de , #MINE_STRIDE
    add ix , de
    sla c
    djnz _loop_pm_draw
    xor a
    ld (player_mine_dirty_mask) , a
ret

;;===============================================================================
;; DRAW_FRONT_MINES_ASM
;; Re-renders active enemy and player mines positioned near drawn enemies so
;; mines remain visible in front of overlapping enemy sprites.
;; Input:  None
;; Output: None
;;===============================================================================
draw_front_mines_asm::
    ld a  , (enemy_mines_active)
    ld hl , #player_mines_active
    or (hl)
    ret z
    ld a  , (active_enemy_count)
    or a
    ret z
    ld a  , (_dae_draw_count)
    or a
    ret z
    ld a  , (enemy_mines_active)
    or a
    jr z  , _fm_check_pm
    ld b  , #MAX_ENEMY_HAZARDS
    ld ix , #enemy_hazards
_loop_fm_eh:
    ld a  , 0(ix)
    cp #2
    jr nz , _next_fm_eh
_chk_fm_eh:
    push bc
    push ix
    ld d  , 7(ix)
    ld e  , 4(ix)
    call _is_mine_near_enemy_xy
    or a
    jr z  , _skip_fm_eh
    ld c  , 4(ix)
    ld b  , 7(ix)
    ld e  , #2
    ld d  , #8
    ld hl , #TradamsMina_0
    call draw_sprite_masked_at_asm
_skip_fm_eh:
    pop ix
    pop bc
_next_fm_eh:
    ld de , #HAZARD_STRIDE
    add ix , de
    djnz _loop_fm_eh
_fm_check_pm:
    ld a  , (player_mines_active)
    or a
    ret z
    ld b  , #MAX_PLAYER_MINES
    ld ix , #player_mines
_loop_fm_pm:
    ld a  , 0(ix)
    or a
    jr z  , _next_fm_pm
_chk_fm_pm:
    push bc
    push ix
    ld d  , 5(ix)
    ld e  , 2(ix)
    call _is_mine_near_enemy_xy
    or a
    jr z  , _skip_fm_pm
    ld c  , 2(ix)
    ld b  , 5(ix)
    ld e  , #2
    ld d  , #8
    ld hl , #TradamsMina_0
    call draw_sprite_masked_at_asm
_skip_fm_pm:
    pop ix
    pop bc
_next_fm_pm:
    ld de , #MINE_STRIDE
    add ix , de
    djnz _loop_fm_pm
ret

;; Input: D = mine_y, E = mine_x | Output: A = 1 (NZ) if a drawn enemy overlaps near mine, 0 (Z)
_is_mine_near_enemy_xy:
    ld a  , (_dae_draw_count)
    or a
    ret z
    ld b  , a
    ld hl , #enemy_draw_order
_imn_loop:
    ld c  , (hl)
    push bc
    push de
    push hl
    call get_enemy_position         ;; HL = [0:x, 1:w, 2:lx, 3:y, 4:h, 5:ly]
    ld a  , (hl)                    ;; enemy_x
    sub e                           ;; enemy_x - mine_x
    jr nc , _imn_dx_ok
    neg
_imn_dx_ok:
    cp #12
    jr nc , _imn_next
    inc hl
    inc hl
    inc hl
    ld a  , (hl)                    ;; enemy_y
    add #8
    cp d                            ;; enemy_y + 8 < mine_y ?
    jr nc , _imn_next
    ld a  , (hl)
    add #24
    cp d                            ;; enemy_y + 24 > mine_y ?
    jr c  , _imn_next
    pop hl
    pop de
    pop bc
    ld a  , #1
    or a
    ret
_imn_next:
    pop hl
    inc hl
    pop de
    pop bc
    djnz _imn_loop
    xor a
ret

;;===============================================================================
;; MARK_MINES_DIRTY_IF_OVERLAP_AABB_ASM
;; Fast-path reading precomputed AABB from _ovl_ent_lx2.._ovl_ent_ly2.
;; Clobbers: AF, BC, DE, HL, IX (preserves IY).
;;===============================================================================
mark_mines_dirty_if_overlap_aabb_asm::
    ld a  , (enemy_mines_active)
    or a
    jr z  , _mm_chk_player_only
    ld de , (_ovl_ent_lx2)
    ld b  , #MAX_ENEMY_HAZARDS
    ld hl , #enemy_hazards
_mm_eh_loop:
    ld a  , (hl)                    ;; +0 type
    cp #2
    jr nz , _mm_eh_skip0
    inc hl                          ;; +1 dirty
    ld a  , (hl)
    or a
    jr nz , _mm_eh_skip1
    inc hl                          ;; +2
    inc hl                          ;; +3
    inc hl                          ;; +4 mx
    ;; X overlap: mx < E && mx+2 > D
    ld a  , (hl)
    cp e
    jr nc , _mm_eh_skip4
    add #2
    cp d
    jr c  , _mm_eh_skip4
    jr z  , _mm_eh_skip4
    inc hl                          ;; +5
    inc hl                          ;; +6
    inc hl                          ;; +7 my
    ;; Y overlap: my < _ovl_ent_ly2 && my+8 > _ovl_ent_ly
    ld a  , (_ovl_ent_ly2)
    cp (hl)
    jr c  , _mm_eh_skip7
    jr z  , _mm_eh_skip7
    ld a  , (hl)
    add #8
    push hl
    ld hl , #_ovl_ent_ly
    cp (hl)
    pop hl
    jr c  , _mm_eh_skip7
    jr z  , _mm_eh_skip7
    ;; Mark dirty at +1 (currently at +7 -> -6)
    ld a  , l
    sub #6
    ld l  , a
    jr nc , _mm_eh_set_dirty
    dec h
_mm_eh_set_dirty:
    ld (hl) , #1
_mm_eh_skip1:
    ld a  , l
    add #9
    jr _mm_eh_adv
_mm_eh_skip0:
    ld a  , l
    add #10
    jr _mm_eh_adv
_mm_eh_skip4:
    ld a  , l
    add #6
    jr _mm_eh_adv
_mm_eh_skip7:
    ld a  , l
    add #3
_mm_eh_adv:
    ld l  , a
    jr nc , _mm_eh_next
    inc h
_mm_eh_next:
    djnz _mm_eh_loop

    ld a  , (player_mines_active)
    or a
    ret z
    jr _mm_pm_start

_mm_chk_player_only:
    ld a  , (player_mines_active)
    or a
    ret z
    ld a  , (player_mine_dirty_mask)
    cp #0x07
    ret z
    ld de , (_ovl_ent_lx2)
    jr _mm_pm_loop_init
_mm_pm_start:
    ld a  , (player_mine_dirty_mask)
    cp #0x07
    ret z
_mm_pm_loop_init:
    ld bc , #(MAX_PLAYER_MINES << 8) | 0x01
    ld hl , #player_mines
_mm_pm_loop:
    ld a  , (hl)                    ;; +0 active
    or a
    jr z  , _mm_pm_skip0
    inc hl                          ;; +1 fuse
    inc hl                          ;; +2 mx
    ;; X overlap: mx < E && mx+2 > D
    ld a  , (hl)
    cp e
    jr nc , _mm_pm_skip2
    add #2
    cp d
    jr c  , _mm_pm_skip2
    jr z  , _mm_pm_skip2
    inc hl                          ;; +3 w
    inc hl                          ;; +4 lx
    inc hl                          ;; +5 my
    ;; Y overlap: my < _ovl_ent_ly2 && my+8 > _ovl_ent_ly
    ld a  , (_ovl_ent_ly2)
    cp (hl)
    jr c  , _mm_pm_skip5
    jr z  , _mm_pm_skip5
    ld a  , (hl)
    add #8
    push hl
    ld hl , #_ovl_ent_ly
    cp (hl)
    jr c  , _mm_pm_pop_skip5
    jr z  , _mm_pm_pop_skip5
    ld hl , #player_mine_dirty_mask
    ld a  , (hl)
    or c
    ld (hl) , a
_mm_pm_pop_skip5:
    pop hl
_mm_pm_skip5:
    inc hl                          ;; +6
    inc hl                          ;; +7
    inc hl                          ;; +8
    sla c
    djnz _mm_pm_loop
    ret
_mm_pm_skip0:
    inc hl                          ;; +1
    inc hl                          ;; +2
_mm_pm_skip2:
    ld a  , l
    add #6
    ld l  , a
    jr nc , _mm_pm_next
    inc h
_mm_pm_next:
    sla c
    djnz _mm_pm_loop
ret

;;===============================================================================
;; MARK_ALL_MINES_DIRTY_ASM
;; Marks all active enemy mines and player mines dirty so pause resume repaints
;; them immediately. Early-exits when both active counters are zero.
;; Input:  None
;; Output: None
;; Clobbers: AF, BC, DE, HL
;;===============================================================================
mark_all_mines_dirty_asm::
    ld a  , (enemy_mines_active)
    or a
    jr z  , _mam_chk_pm
    ld b  , #MAX_ENEMY_HAZARDS
    ld hl , #enemy_hazards
    ld de , #HAZARD_STRIDE
_mam_eh_loop:
    ld a  , (hl)
    cp #2
    jr nz , _mam_eh_next
    inc hl
    ld (hl) , #1
    dec hl
_mam_eh_next:
    add hl , de
    djnz _mam_eh_loop
_mam_chk_pm:
    ld a  , (player_mines_active)
    or a
    ret z
    ld a  , #0x07
    ld (player_mine_dirty_mask) , a
ret

;;===============================================================================
;; DETONATE MINE AT ASM (BLAST FX + DAMAGE ALL ENEMIES & PLAYER IN RADIUS)
;; Input: IY = mine TEntity (preserves IY)
;;===============================================================================
detonate_mine_at_asm:
    push iy
    call start_blast_fx
    pop iy
_detonate_mine_no_fx:
    push iy
    call sfx_play_explosion_asm
    pop iy
    push iy
    call mine_explode_damage_asm
    pop iy
    ld hl , #player_damage_cooldown
    ld a  , (hl)
    or a
    ret nz
    ld hl , #player_position
    ld a  , (hl)
    sub 0(iy)
    jr nc , _pm_pdx_ok
    neg
_pm_pdx_ok:
    cp #11
    ret nc
    inc hl
    inc hl
    inc hl
    ld a  , (hl)
    sub 3(iy)
    jr nc , _pm_pdy_ok
    neg
_pm_pdy_ok:
    cp #29
    ret nc
    push iy
    ld a  , #14                     ;; DMG_SRC_MINE
    ld (last_damage_source) , a
    ld a  , #2
    ld e  , #-2
    call player_add_skills_values_asm
    call set_damage_cooldown
    pop iy
ret

;;===============================================================================
;; BLAST RADIUS VISUAL FX
;;===============================================================================
;;===============================================================================
;; RESET_BLAST_FX_ASM
;; Clears any active blast-radius octagon overlay from VRAM and resets its timer.
;; Input:  None
;; Output: None
;;===============================================================================
reset_blast_fx_asm::
    ld hl , #blast_fx_timer
    ld a  , (hl)
    or a
    ret z
    ld (hl) , #0
    ld a  , #0x00
    call render_blast_fx_boxes
ret

;;===============================================================================
;; UPDATE_BLAST_FX_ASM
;; Decrements blast_fx_timer and erases the octagon overlay (restoring room
;; obstacles) when the timer reaches zero.
;; Input:  None
;; Output: None
;;===============================================================================
update_blast_fx_asm::
    ld hl , #blast_fx_timer
    ld a  , (hl)
    or a
    ret z
    dec (hl)
    ret nz
    ld a  , #0x00
    call render_blast_fx_boxes
    call mark_obstacles_in_blast_dirty_asm
    call _mark_blast_overlap_dirty
ret

start_blast_fx:
    ld c  , 0(iy)
    ld b  , 3(iy)
;; Input: C = new blast x, B = new blast y
start_blast_fx_at:
    ld hl , #blast_fx_timer
    ld a  , (hl)
    or a
    jr z , _sbf_new
    ;; Skip erase+redraw when active blast is already at the exact same (x, y)
    ld a  , (blast_fx_x)
    cp c
    jr nz , _sbf_replace
    ld a  , (blast_fx_y)
    cp b
    jr nz , _sbf_replace
    ld (hl) , #10
    ret
_sbf_replace:
    push bc
    ld a  , #0x00
    call render_blast_fx_boxes
    call mark_obstacles_in_blast_dirty_asm
    call _mark_blast_overlap_dirty
    pop bc
_sbf_new:
    ld a  , c
    ld (blast_fx_x) , a
    ld a  , b
    ld (blast_fx_y) , a
    ld a  , #10
    ld (blast_fx_timer) , a
    ld a  , #0xF2
    call render_blast_fx_boxes
ret

;; Computes clamped blast AABB [bx-9..bx+11) x [by-22..by+30) in _blast_dirty_rect
;; and marks all overlapping non-obstacle layers dirty. Preserves: BC, IX, IY.
_mark_blast_overlap_dirty:
    ld a  , (blast_fx_x)
    sub #9
    jr nc , _mbod_x1_ok
    xor a
_mbod_x1_ok:
    ld d  , a                       ;; D = x1
    ld a  , (blast_fx_x)
    add #11
    jr c  , _mbod_x2_clamp
    cp #SCREEN_W
    jr c  , _mbod_x2_ok
_mbod_x2_clamp:
    ld a  , #SCREEN_W
_mbod_x2_ok:
    sub d
    ret c
    ret z
    ld e  , a                       ;; E = w = x2 - x1
    ld hl , #_blast_dirty_rect
    ld (hl) , d                     ;; +0 = x
    inc hl
    ld (hl) , e                     ;; +1 = w
    inc hl
    ld (hl) , d                     ;; +2 = lx
    inc hl
    ld a  , (blast_fx_y)
    sub #22
    jr nc , _mbod_y1_ok
    xor a
_mbod_y1_ok:
    ld d  , a                       ;; D = y1
    ld a  , (blast_fx_y)
    add #30
    jr c  , _mbod_y2_clamp
    cp #SCREEN_H
    jr c  , _mbod_y2_ok
_mbod_y2_clamp:
    ld a  , #SCREEN_H
_mbod_y2_ok:
    sub d
    ret c
    ret z
    ld e  , a                       ;; E = h = y2 - y1
    ld (hl) , d                     ;; +3 = y
    inc hl
    ld (hl) , e                     ;; +4 = h
    inc hl
    ld (hl) , d                     ;; +5 = ly
    ld hl , #_blast_dirty_rect
    jp mark_overlap_dirty_entity_asm

;; Input: A = fill byte (#0xFF draw, #0x00 erase)
render_blast_fx_boxes:
    ld hl , #blast_fx_x
    ld c  , (hl)
    inc hl
    ld b  , (hl)
;; Input: C = base_x, B = base_y, A = fill_byte (#0x00, #0xF2, #0xFF)
;; Preserves: IX, IY
render_mine_octagon_asm:
    ld hl , #oct_base_x
    ld (hl) , c
    inc hl
    ld (hl) , b
    inc hl
    ld (hl) , a
    ld b  , #MINE_OCT_COUNT
    ld hl , #mine_oct_segments
_loop_oct_seg:
    push bc
    ld d  , (hl)
    inc hl
    ld e  , (hl)
    inc hl
    ld c  , (hl)
    inc hl
    ld b  , (hl)
    inc hl
    push hl
    ;; Clip X (d = seg_x, c = w) against [Min_screen_W, Max_screen_W)
    ld a  , (oct_base_x)
    add d
    ld d  , a
    bit 7 , a
    jr nz , _oct_x_clip_l
    cp #Min_screen_W
    jr nc , _oct_x_chk_r
_oct_x_clip_l:
    ld a  , #Min_screen_W
    sub d
    cp c
    jr nc , _oct_skip_seg
    ld h  , a
    ld a  , c
    sub h
    ld c  , a
    ld d  , #Min_screen_W
    jr _oct_x_chk_end
_oct_x_chk_r:
    cp #Max_screen_W
    jr nc , _oct_skip_seg
_oct_x_chk_end:
    ld a  , d
    add c
    jr c  , _oct_x_clip_r
    cp #Max_screen_W + 1
    jr c  , _oct_x_ok
_oct_x_clip_r:
    ld a  , #Max_screen_W
    sub d
    jr z  , _oct_skip_seg
    ld c  , a
_oct_x_ok:
    ;; Clip Y (e = seg_y, b = h) against [Min_screen_H, Max_screen_H)
    ld a  , (oct_base_y)
    add e
    ld e  , a
    cp #Min_screen_H
    jr nc , _oct_y_chk_b
    ld a  , #Min_screen_H
    sub e
    cp b
    jr nc , _oct_skip_seg
    ld h  , a
    ld a  , b
    sub h
    ld b  , a
    ld e  , #Min_screen_H
    jr _oct_y_chk_end
_oct_y_chk_b:
    cp #Max_screen_H
    jr nc , _oct_skip_seg
_oct_y_chk_end:
    ld a  , e
    add b
    jr c  , _oct_y_clip_b
    cp #Max_screen_H + 1
    jr c  , _oct_y_ok
_oct_y_clip_b:
    ld a  , #Max_screen_H
    sub e
    jr z  , _oct_skip_seg
    ld b  , a
_oct_y_ok:
    push bc
    ld c  , d
    ld b  , e
    call fast_get_screen_ptr_asm
    ex de , hl
    pop bc
    ld a  , (oct_color)
    or a
    jr z  , _oct_erase_seg
    call draw_merged_box_asm
    jr _oct_skip_seg
_oct_erase_seg:
    call cpct_drawSolidBox_asm
_oct_skip_seg:
    pop hl
    pop bc
    djnz _loop_oct_seg
ret

;;===============================================================================
;; CHECK_MINE_COLLISION_ASM
;; Input: IY = enemy TEntity | Output: A = 1 (NZ) if touching any mine, 0 (Z)
;; Preserves: BC, DE, HL, IX, IY
;;===============================================================================
check_mine_collision_asm::
    ld a  , (enemy_mines_active)
    or a
    jr nz , _cmc_enter
    ld a  , (player_mines_active)
    or a
    ret z
    xor a
_cmc_enter:
    push bc
    push de
    push hl
    ld c  , a                       ;; C = enemy_mines_active (0 if only player mines)
    ;; Hoist enemy bounds once: E = ex1, D = ex2, (_eh_p_y2) = ey2 (3(iy) = ey1)
    ld e  , 0(iy)
    ld a  , e
    add 1(iy)
    ld d  , a
    ld a  , 3(iy)
    add 4(iy)
    ld (_eh_p_y2) , a
    ld a  , c
    or a
    jr z  , _chk_pm_mines
    ;; Check enemy mines (enemy_hazards where active == 2)
    ld b  , #MAX_ENEMY_HAZARDS
    ld hl , #enemy_hazards
    ld a  , #2
    call _cmc_scan_pool
    jr c  , _cmc_ret_carry
_chk_pm_mines:
    ;; Check player mines (player_mines where active == 1)
    ld a  , (player_mines_active)
    or a
    jr z  , _cmc_ret_carry
    ld c  , a
    ld b  , #MAX_PLAYER_MINES
    ld hl , #player_mines
    ld a  , #1
    call _cmc_scan_pool
_cmc_ret_carry:
    ld a  , #0
    rla
    or a
    pop hl
    pop de
    pop bc
ret

;;===============================================================================
;; _CMC_SCAN_POOL
;; Scans enemy_hazards (tag=2, header=4, stride=10) or player_mines (tag=1,
;; header=2, stride=8) with inline strict-inequality unsigned AABB checks against
;; hoisted enemy bounds (D=ex2, E=ex1, (_eh_p_y2)=ey2, 3(iy)=ey1) and early exit
;; once remaining active mines C reach zero.
;; Input:  HL = pool base, B = max slots, C = remaining active, A = active tag
;; Output: Carry set on collision, Carry clear on miss
;;===============================================================================
_cmc_scan_pool:
    ld (_eh_p_x1) , a               ;; Save tag (header = 2*tag, stride = 2*tag + 6)
_cmc_sp_loop:
    ld a  , (_eh_p_x1)
    cp (hl)
    jr nz , _cmc_sp_inactive
    inc hl                          ;; +1
    inc hl                          ;; +2 (player_mines mx)
    dec a
    jr z  , _cmc_sp_aabb
    inc hl                          ;; +3
    inc hl                          ;; +4 (enemy_hazards mx)
_cmc_sp_aabb:
    ld a  , (hl)                    ;; mx
    cp d                            ;; mx < ex2 ?
    jr nc , _cmc_miss_0
    inc hl                          ;; +1 = mw
    add (hl)                        ;; mx + mw
    cp e                            ;; mx + mw > ex1 ?
    jr c  , _cmc_miss_1
    jr z  , _cmc_miss_1
    inc hl                          ;; +2 = lx
    inc hl                          ;; +3 = my
    ld a  , (_eh_p_y2)              ;; ey2
    cp (hl)                         ;; ey2 > my ?
    jr c  , _cmc_miss_3
    jr z  , _cmc_miss_3
    ld a  , (hl)                    ;; my
    inc hl                          ;; +4 = mh
    add (hl)                        ;; my + mh
    cp 3(iy)                        ;; my + mh > ey1 ?
    jr c  , _cmc_miss_4
    jr z  , _cmc_miss_4
    scf
    ret
_cmc_miss_0:
    inc hl                          ;; +1
_cmc_miss_1:
    inc hl                          ;; +2
    inc hl                          ;; +3
_cmc_miss_3:
    inc hl                          ;; +4
_cmc_miss_4:
    dec c
    jr z  , _cmc_sp_no_hit
    inc hl                          ;; +5
    inc hl                          ;; +6 (next slot)
    djnz _cmc_sp_loop
    jr _cmc_sp_no_hit
_cmc_sp_inactive:
    add a                           ;; 2*tag (2 or 4)
    add #6                          ;; stride (8 or 10)
    add l
    ld l  , a
    jr nc , _cmc_sp_nc
    inc h
_cmc_sp_nc:
    djnz _cmc_sp_loop
_cmc_sp_no_hit:
    or a
ret