;; ============================================================================
;; Module: bosses/burrower.s
;; Description:
;;   AI state machine for the Burrower boss (enemy type 4, 12x48 in slot 0).
;;   Alternates between diving underground (hidden and invulnerable),
;;   telegraphing at the player's clamped position, and emerging to strike.
;;   Missing the player transitions into a vulnerable STUN phase.
;;
;; Data Layouts:
;;   - burrower_phase (0..5): INTRO, DIVE, UNDER, TELEGRAPH, EMERGE, STUN.
;;   - burrower_hidden / burrower_stunned: flags checked by render/collision.
;;   - Scaled parameters: burrower_telegraph_len, burrower_stun_len,
;;     burrower_under_len, burrower_dmg (configured in bosses.s).
;;
;; Engine Integration:
;;   - Called on enemy AI stagger ticks; updates sprite via
;;     set_enemy_sprite_cleanly_asm and damages player on emerge overlap.
;; ============================================================================
.area _DATA

.globl get_enemy_position
.globl player_position
.globl all_defined_enemies
.globl clean_last_position_entity
.globl collision_entities_asm
.globl player_damage_cooldown
.globl last_damage_source
.globl player_add_skills_values_asm
.globl set_damage_cooldown
.globl dirty_groups
.globl enemy_dirty_mask
.globl BURROWER_SPRITE_NORMAL
.globl BURROWER_SPRITE_DIG
.globl BURROWER_SPRITE_STUN
.globl ai_clamp_target_to_room_asm
.globl set_enemy_sprite_cleanly_asm
.globl sfx_play_explosion_asm
.globl sfx_play_id_asm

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

BURROWER_PHASE_DIVE      = #1
BURROWER_PHASE_UNDER     = #2
BURROWER_PHASE_TELEGRAPH = #3
BURROWER_PHASE_EMERGE    = #4
BURROWER_PHASE_STUN      = #5

burrower_phase::         .db #0
burrower_timer::         .db #0
burrower_hidden::        .db #0           ;; 1 while underground (invisible & invulnerable)
burrower_stunned::       .db #0           ;; 1 while stunned & vulnerable
burrower_emerge_hit::    .db #0           ;; 1 if emerge hit player (dive without stun)
burrower_telegraph_len:: .db #BURROWER_TELEGRAPH_TICKS
burrower_stun_len::      .db #BURROWER_STUN_TICKS
burrower_under_len::     .db #BURROWER_UNDER_TICKS
burrower_dmg::           .db #2

.area _CODE

;; ============================================================================
;; burrower_reset_asm
;;   Resets Burrower phase, hidden/stunned flags, and initializes the intro
;;   timer to BURROWER_INTRO_TICKS.
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, HL, IX, IY (clobbers A).
;; ============================================================================
burrower_reset_asm::
    xor a
    ld (burrower_phase)      , a
    ld (burrower_hidden)     , a
    ld (burrower_stunned)    , a
    ld (burrower_emerge_hit) , a
    ld a  , #BURROWER_INTRO_TICKS
    ld (burrower_timer)      , a
ret

;; ============================================================================
;; burrower_state_machine
;;   Advances the Burrower boss state machine in slot 0 across INTRO, DIVE,
;;   UNDER, TELEGRAPH, EMERGE, and STUN phases.
;; Inputs: None (reads enemy slot 0 position and player_position).
;; Outputs: Updates boss position, sprite, dirty flags, and player HP on hit.
;; Preserves: None (clobbers A, BC, DE, HL, IX, IY).
;; ============================================================================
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
    ld b  , #BURROWER_CENTER_X
    ld c  , #BURROWER_CENTER_Y
    ld d  , #64
    ld e  , #135
    call ai_clamp_target_to_room_asm
    ld 0(iy) , d
    ld 2(iy) , d
    ld 3(iy) , e
    ld 5(iy) , e
    xor a
    ld (burrower_hidden) , a
    ld a  , #BURROWER_PHASE_TELEGRAPH
    ld (burrower_phase)  , a
    ld a  , (burrower_telegraph_len)
    ld (burrower_timer)  , a
    ld hl , #BURROWER_SPRITE_DIG
    ld a  , h
    ld (all_defined_enemies + 1) , a
    ld a  , l
    ld (all_defined_enemies + 2) , a
    ld hl , #enemy_dirty_mask
    set 0 , (hl)
    ld hl , #dirty_groups
    set 2 , (hl)
    ld a  , #4
    jp sfx_play_id_asm

_bs_telegraph:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    ld hl , #BURROWER_SPRITE_NORMAL
    call _bs_set_sprite
    call sfx_play_explosion_asm
    push iy
    pop ix
    ld iy , #player_position
    call collision_entities_asm
    or a
    jr z  , _bs_miss
    ld a  , #1
    ld (burrower_emerge_hit) , a
    ld a  , (player_damage_cooldown)
    or a
    jr nz , _bs_enter_emerge
    ld a  , #5                      ;; DMG_SRC_BURROWER (ENEMY_BURROWER + 1)
    ld (last_damage_source) , a
    ld a  , (burrower_dmg)
    neg
    ld e  , a
    ld a  , #2
    call player_add_skills_values_asm
    call set_damage_cooldown
    jr _bs_enter_emerge

_bs_miss:
    xor a
    ld (burrower_emerge_hit) , a
_bs_enter_emerge:
    ld a  , #BURROWER_PHASE_EMERGE
    ld (burrower_phase) , a
    ld a  , #BURROWER_EMERGE_TICKS
    ld (burrower_timer) , a
ret

_bs_enter_dive:
    ld a  , #BURROWER_PHASE_DIVE
    ld (burrower_phase) , a
    ld a  , #BURROWER_DIVE_TICKS
    ld (burrower_timer) , a
    ld a  , #4
    call sfx_play_id_asm
    ld hl , #BURROWER_SPRITE_DIG
    jr _bs_set_sprite

_bs_emerge:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    ld hl , #burrower_emerge_hit
    ld a  , (hl)
    or a
    jr z  , _bs_enter_stun
    ld (hl) , #0
    jr _bs_enter_dive
_bs_enter_stun:
    ld a  , #1
    ld (burrower_stunned) , a
    ld a  , #BURROWER_PHASE_STUN
    ld (burrower_phase)   , a
    ld a  , (burrower_stun_len)
    ld (burrower_timer)   , a
    ld a  , #5
    call sfx_play_id_asm
    ld hl , #BURROWER_SPRITE_STUN
    jr _bs_set_sprite

_bs_stun:
    ld hl , #burrower_timer
    dec (hl)
    ret nz
    xor a
    ld (burrower_stunned) , a
    jr _bs_enter_dive

;; Input: HL = sprite. Delegates to shared set_enemy_sprite_cleanly_asm for slot 0.
_bs_set_sprite:
    ld ix , #all_defined_enemies
    ld c  , #0
    jp set_enemy_sprite_cleanly_asm
