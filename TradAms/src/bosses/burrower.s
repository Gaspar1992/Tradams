.area _DATA

.globl get_enemy_position
.globl player_position
.globl all_defined_enemies
.globl clean_last_position_entity
.globl collision_entities_asm
.globl player_damage_cooldown
.globl player_add_skills_values_asm
.globl set_damage_cooldown
.globl frame_redraw_dirty
.globl dirty_groups
.globl enemy_dirty_mask
.globl BURROWER_SPRITE_NORMAL
.globl BURROWER_SPRITE_DIG
.globl BURROWER_SPRITE_STUN

;;===============================================================================
;; BURROWER BOSS (type 4): 12x48, three times the player in each axis.
;; Cycle: INTRO -> DIVE -> UNDERGROUND (hidden/invulnerable) -> TELEGRAPH (at
;; player's position) -> EMERGE (strikes player; if missed -> STUN vulnerable).
;;===============================================================================
BURROWER_INTRO_TICKS     = #20
BURROWER_DIVE_TICKS      = #12
BURROWER_UNDER_TICKS     = #25
BURROWER_TELEGRAPH_TICKS = #30
BURROWER_EMERGE_TICKS    = #10
BURROWER_STUN_TICKS      = #60
BURROWER_CENTER_X        = #4
BURROWER_CENTER_Y        = #16

BURROWER_PHASE_INTRO     = #0
BURROWER_PHASE_DIVE      = #1
BURROWER_PHASE_UNDER     = #2
BURROWER_PHASE_TELEGRAPH = #3
BURROWER_PHASE_EMERGE    = #4
BURROWER_PHASE_STUN      = #5

burrower_phase::         .db #0
burrower_timer::         .db #0
burrower_hidden::        .db #0           ;; 1 while underground (invisible & invulnerable)
burrower_stunned::       .db #0           ;; 1 while stunned & vulnerable
burrower_telegraph_len:: .db #BURROWER_TELEGRAPH_TICKS
burrower_stun_len::      .db #BURROWER_STUN_TICKS
burrower_under_len::     .db #BURROWER_UNDER_TICKS
burrower_dmg::           .db #2

.area _CODE

;;===============================================================================
;; BURROWER_RESET_ASM
;;===============================================================================
burrower_reset_asm::
    xor a
    ld (burrower_phase)   , a
    ld (burrower_hidden)  , a
    ld (burrower_stunned) , a
    ld a  , #BURROWER_INTRO_TICKS
    ld (burrower_timer)   , a
ret

;;===============================================================================
;; BURROWER_STATE_MACHINE (boss is always enemy slot 0)
;;===============================================================================
burrower_state_machine::
    ld c  , #0
    call get_enemy_position
    push hl
    pop iy                          ;; IY = boss position
    ld a  , (burrower_phase)
    cp #BURROWER_PHASE_DIVE
    jr z  , _bs_dive
    cp #BURROWER_PHASE_UNDER
    jr z  , _bs_under
    cp #BURROWER_PHASE_TELEGRAPH
    jp z  , _bs_telegraph
    cp #BURROWER_PHASE_EMERGE
    jp z  , _bs_emerge
    cp #BURROWER_PHASE_STUN
    jp z  , _bs_stun

_bs_intro:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    jp _bs_enter_dive

_bs_dive:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    push iy
    pop hl
    call clean_last_position_entity
    ld a  , #1
    ld (burrower_hidden) , a
    ld a  , #BURROWER_PHASE_UNDER
    ld (burrower_phase)  , a
    ld a  , (burrower_under_len)
    ld (burrower_timer)  , a
ret

_bs_under:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    ;; Compute clamped target (player_x - 4 in [4..64], player_y - 16 in [40..135])
    ld a  , (player_position)
    sub #BURROWER_CENTER_X
    jr nc , _bu_x_min
    ld a  , #4
_bu_x_min:
    cp #4
    jr nc , _bu_x_max
    ld a  , #4
_bu_x_max:
    cp #65
    jr c  , _bu_x_ok
    ld a  , #64
_bu_x_ok:
    ld 0(iy) , a
    ld 2(iy) , a
    ld a  , (player_position + 3)
    sub #BURROWER_CENTER_Y
    jr nc , _bu_y_min
    ld a  , #40
_bu_y_min:
    cp #40
    jr nc , _bu_y_max
    ld a  , #40
_bu_y_max:
    cp #136
    jr c  , _bu_y_ok
    ld a  , #135
_bu_y_ok:
    ld 3(iy) , a
    ld 5(iy) , a
    xor a
    ld (burrower_hidden) , a
    ld a  , #BURROWER_PHASE_TELEGRAPH
    ld (burrower_phase)  , a
    ld a  , (burrower_telegraph_len)
    ld (burrower_timer)  , a
    ld hl , #BURROWER_SPRITE_DIG
    jp _bs_set_sprite

_bs_telegraph:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    ld hl , #BURROWER_SPRITE_NORMAL
    call _bs_set_sprite
    push iy
    pop ix
    ld iy , #player_position
    call collision_entities_asm
    push ix
    pop iy                          ;; restore IY = boss position
    or a
    jr z  , _bs_miss
    ld a  , (player_damage_cooldown)
    or a
    jr nz , _bs_enter_dive
    ld a  , (burrower_dmg)
    neg
    ld e  , a
    ld a  , #2
    call player_add_skills_values_asm
    call set_damage_cooldown
_bs_enter_dive:
    ld a  , #BURROWER_PHASE_DIVE
    ld (burrower_phase) , a
    ld a  , #BURROWER_DIVE_TICKS
    ld (burrower_timer) , a
    ld hl , #BURROWER_SPRITE_DIG
    jr _bs_set_sprite

_bs_miss:
    ld a  , #BURROWER_PHASE_EMERGE
    ld (burrower_phase) , a
    ld a  , #BURROWER_EMERGE_TICKS
    ld (burrower_timer) , a
ret

_bs_emerge:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    ld a  , #1
    ld (burrower_stunned) , a
    ld a  , #BURROWER_PHASE_STUN
    ld (burrower_phase)   , a
    ld a  , (burrower_stun_len)
    ld (burrower_timer)   , a
    ld hl , #BURROWER_SPRITE_STUN
    jr _bs_set_sprite

_bs_stun:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    xor a
    ld (burrower_stunned) , a
    jr _bs_enter_dive

;; Input: HL = sprite, IY = boss TEntity. Cleans current rect and flags redraw.
_bs_set_sprite:
    ld a  , h
    ld (all_defined_enemies + 1) , a
    ld a  , l
    ld (all_defined_enemies + 2) , a
    push iy
    pop hl
    call clean_last_position_entity
    ld hl , #frame_redraw_dirty
    ld (hl) , #1
    ld hl , #enemy_dirty_mask
    set 0 , (hl)
    ld hl , #dirty_groups
    set 2 , (hl)
ret
