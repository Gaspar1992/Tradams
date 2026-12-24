;; ============================================================================
;; Module: bosses/overlord.s
;; Description:
;;   AI state machine and death cleanup for the Mainframe Overlord final boss
;;   (enemy type 7, 12x48 in slot 0, spawned on levels 8, 12, and 16).
;;   Cycles through BARRAGE (armored patrol + bullet spreads), SUMMON (spawns
;;   support Robot in slot 1 or 2), and VULNERABLE (exposed core).
;;   Enrages at <= 50% HP for 2x patrol speed and 3-way bullet barrages.
;;
;; Data Layouts:
;;   - overlord_phase (0..2): BARRAGE, SUMMON, VULNERABLE.
;;   - overlord_vulnerable / overlord_enraged: combat state flags.
;;   - Scaled parameters: overlord_vuln_len, overlord_barrage_cd.
;;
;; Engine Integration:
;;   - Spawns bullets via spawn_enemy_bullet_asm and support Robots into
;;     slots 1..2; clears remaining minions on death via overlord_on_death_asm.
;; ============================================================================
.area _DATA

.globl get_enemy_position
.globl get_enemy_skills
.globl move_entity_safe_asm
.globl all_defined_enemies
.globl clean_last_position_entity
.globl frame_redraw_dirty
.globl mark_enemy_c_dirty_asm
.globl get_enemy_def_ptr_asm
.globl rebuild_active_enemies_asm
.globl spawn_enemy_bullet_asm
.globl actual_level
.globl Tradams_Robot_0
.globl set_enemy_sprite_cleanly_asm
.globl OVERLORD_SPRITE_SHIELD
.globl OVERLORD_SPRITE_CORE
.globl trigger_border_flash_asm
.globl sfx_play_explosion_asm
.globl cpct_setPALColour_asm
.globl check_enemy_spawn_conflict_asm

;;===============================================================================
;; MAINFRAME OVERLORD FINAL BOSS (type 7): 12x48, spawns on milestone levels 8, 12, 16.
;; Cycle: BARRAGE (armored patrol + bullet spread) -> SUMMON (spawns support drone)
;;        -> VULNERABLE (core exposed). Enrages at <= 50% HP (faster + 3-way).
;;===============================================================================
.include "src/entities/enemy_constants.inc"

OVERLORD_PHASE_SUMMON     = #1
OVERLORD_PHASE_VULNERABLE = #2

OVERLORD_BARRAGE_TICKS = #45
OVERLORD_SUMMON_TICKS  = #12

overlord_phase::      .db #0
overlord_timer::      .db #0
overlord_vulnerable:: .db #0
overlord_enraged::    .db #0
overlord_dir_x::      .db #1
overlord_shot_cd::    .db #0
overlord_vuln_len::   .db #55
overlord_barrage_cd:: .db #14
overlord_cycles::     .db #0
overlord_enrage_flash:: .db #0

.area _CODE

;; ============================================================================
;; overlord_reset_asm
;;   Resets Overlord phase, vulnerability, enrage, and cycle counters, and
;;   initializes patrol direction, shot cooldown, and barrage timer.
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, HL, IX, IY (clobbers A).
;; ============================================================================
overlord_reset_asm::
    xor a
    ld (overlord_phase)      , a
    ld (overlord_vulnerable) , a
    ld (overlord_enraged)    , a
    ld (overlord_cycles)     , a
    ld a  , (overlord_enrage_flash)
    or a
    jr z  , _or_no_flash
    xor a
    ld (overlord_enrage_flash) , a
    push bc
    push hl
    ld hl , #0x1410
    call cpct_setPALColour_asm
    pop hl
    pop bc
_or_no_flash:
    ld a  , #1
    ld (overlord_dir_x)      , a
    ld a  , #10
    ld (overlord_shot_cd)    , a
    ld a  , #OVERLORD_BARRAGE_TICKS
    ld (overlord_timer)      , a
ret

;; ============================================================================
;; overlord_state_machine
;;   Checks <= 50% HP enrage threshold and dispatches slot 0 through BARRAGE,
;;   SUMMON, and VULNERABLE phases.
;; Inputs: None (reads enemy slot 0 position and skills).
;; Outputs: Updates patrol, spawns bullets/minions, and toggles core sprite.
;; Preserves: None (clobbers A, BC, DE, HL, IX, IY).
;; ============================================================================
overlord_state_machine::
    ld c  , #0
    call get_enemy_position
    push hl
    pop iy                          ;; IY = boss position
    ld c  , #0
    call get_enemy_skills
    push hl
    pop ix                          ;; IX = boss skills

    ;; Tick enrage border flash down and restore black border on expiry
    ld hl , #overlord_enrage_flash
    ld a  , (hl)
    or a
    jr z  , _osm_chk_enrage
    dec (hl)
    jr nz , _osm_chk_enrage
    ld hl , #0x1410                 ;; Restore black border
    call cpct_setPALColour_asm
_osm_chk_enrage:
    ;; Enrage check: life <= max_life / 2
    ld a  , (overlord_enraged)
    or a
    jr nz , _osm_dispatch
    ld a  , 3(ix)                   ;; max_life
    srl a
    cp 2(ix)                        ;; max_life/2 - life: NC means life <= max_life/2
    jr c  , _osm_dispatch
    ld a  , #1
    ld (overlord_enraged) , a
    ld a  , #0x0A
    call trigger_border_flash_asm
    ld a  , #8
    ld (overlord_enrage_flash) , a
    call sfx_play_explosion_asm
    ld hl , #0x0C10                 ;; Bright red border flash
    call cpct_setPALColour_asm

_osm_dispatch:
    ld a  , (overlord_phase)
    cp #OVERLORD_PHASE_SUMMON
    jp z  , _os_summon
    cp #OVERLORD_PHASE_VULNERABLE
    jp z  , _os_vulnerable

_os_barrage:
    ;; Patrol horizontally between X=14 and X=54
    ld a  , 0(iy)
    cp #15
    jr nc , _osb_chk_right
    ld a  , #1
    ld (overlord_dir_x) , a
    jr _osb_move
_osb_chk_right:
    cp #54
    jr c  , _osb_move
    ld a  , #-1
    ld (overlord_dir_x) , a
_osb_move:
    ld a  , (overlord_dir_x)
    ld b  , a
    ld a  , (overlord_enraged)
    or a
    ld a  , b
    jr z  , _osb_step
    add a                           ;; 2x patrol speed when enraged
_osb_step:
    ld b  , a
    ld c  , #0
    push iy
    pop hl
    call move_entity_safe_asm

    ;; Bullet barrage
    ld hl , #overlord_shot_cd
    dec (hl)
    jr nz , _osb_tick
    ld a  , (overlord_barrage_cd)
    ld b  , a
    ld a  , (overlord_enraged)
    or a
    ld a  , b
    jr z  , _osb_cd_ok
    srl a
    cp #4
    jr nc , _osb_cd_ok
    ld a  , #4
_osb_cd_ok:
    ld (hl) , a
    xor a                           ;; DOWN (0)
    push iy
    call spawn_enemy_bullet_asm
    pop iy
    ld a  , (overlord_enraged)
    or a
    jr z  , _osb_alt_side
    ld a  , #2                      ;; RIGHT (2)
    push iy
    call spawn_enemy_bullet_asm
    pop iy
    ld a  , #3                      ;; LEFT (3)
    push iy
    call spawn_enemy_bullet_asm
    pop iy
    jr _osb_tick
_osb_alt_side:
    ld a  , (overlord_cycles)
    and #1
    add #2                          ;; alternates RIGHT (2) / LEFT (3)
    push iy
    call spawn_enemy_bullet_asm
    pop iy

_osb_tick:
    ld hl , #overlord_timer
    dec (hl)
    ret nz
    ld a  , #OVERLORD_PHASE_SUMMON
    ld (overlord_phase) , a
    ld a  , #OVERLORD_SUMMON_TICKS
    ld (overlord_timer) , a
ret

_os_summon:
    ld hl , #overlord_timer
    dec (hl)
    ret nz
    call _os_try_spawn_minion
    ld a  , #1
    ld (overlord_vulnerable) , a
    ld a  , #OVERLORD_PHASE_VULNERABLE
    ld (overlord_phase) , a
    ld a  , (overlord_vuln_len)
    ld (overlord_timer) , a
    ld hl , #OVERLORD_SPRITE_CORE
    jr _os_set_sprite

_os_vulnerable:
    ld hl , #overlord_timer
    dec (hl)
    ret nz
    xor a
    ld (overlord_vulnerable) , a
    ld (overlord_phase) , a
    ld a  , #OVERLORD_BARRAGE_TICKS
    ld (overlord_timer) , a
    ld hl , #overlord_cycles
    inc (hl)
    ld hl , #OVERLORD_SPRITE_SHIELD

;; Input: HL = sprite, IY = boss TEntity. Delegates to deferred clean/dirty helper.
_os_set_sprite:
    ld ix , #all_defined_enemies
    ld c  , #0
    jp set_enemy_sprite_cleanly_asm

;; Spawns a support Robot in slot 1 (X=18, Y=120) or slot 2 (X=54, Y=120) if free
;; and clear of the player safety box / other active enemies, falling back to the
;; alternate coordinate or deferring the summon if both are unsafe.
_os_try_spawn_minion:
    ld c  , #1
    ld hl , #all_defined_enemies + 5
    ld de , #0x1236                 ;; D = preferred X (18), E = alternate X (54)
    ld a  , (hl)
    or a
    jr z  , _otsm_slot_ok
    inc c
    ld hl , #all_defined_enemies + 10
    ld de , #0x3612                 ;; D = preferred X (54), E = alternate X (18)
    ld a  , (hl)
    or a
    ret nz
_otsm_slot_ok:
    push hl                         ;; Save def ptr
    push bc                         ;; Save C = slot
    push de                         ;; Save D = pref X, E = alt X
    call get_enemy_position
    push hl
    pop iy                          ;; IY = candidate minion TEntity
    pop de
    ld 0(iy) , d
    ld 1(iy) , #4
    ld 2(iy) , d
    ld 3(iy) , #120
    ld 4(iy) , #16
    ld 5(iy) , #120
    push de
    push iy
    call check_enemy_spawn_conflict_asm
    pop iy
    pop de
    or a
    jr z  , _otsm_pos_ok
    ;; Preferred coordinate unsafe: try alternate coordinate
    ld 0(iy) , e
    ld 2(iy) , e
    push iy
    call check_enemy_spawn_conflict_asm
    pop iy
    or a
    jr z  , _otsm_pos_ok
    ;; Both coordinates unsafe: defer summon without activating slot
    pop bc
    pop hl
    ret
_otsm_pos_ok:
    pop bc                          ;; C = slot
    pop hl                          ;; HL = def ptr
    ld de , #Tradams_Robot_0
    ld (hl) , #1
    inc hl
    ld (hl) , d
    inc hl
    ld (hl) , e
    inc hl
    ld (hl) , #ENEMY_ROBOT
    inc hl
    ld (hl) , #0

    push bc
    call get_enemy_skills
    push hl
    pop ix
    ld a  , (actual_level)
    srl a
    add #6
    ld 0(ix) , #1
    ld 1(ix) , #2
    ld 2(ix) , a
    ld 3(ix) , a
    ld 4(ix) , #1
    ld 5(ix) , #0
    ld 6(ix) , #0
    ld 7(ix) , #0
    pop bc
    call mark_enemy_c_dirty_asm
    jp rebuild_active_enemies_asm

;; ============================================================================
;; overlord_on_death_asm
;;   Deactivates and cleans up any remaining support minions in enemy slots
;;   1 and 2 when the Overlord is defeated, then rebuilds active enemies.
;; Inputs: None.
;; Outputs: Tail-calls rebuild_active_enemies_asm.
;; Preserves: None (clobbers A, BC, DE, HL).
;; ============================================================================
overlord_on_death_asm::
    ld a  , (overlord_enrage_flash)
    or a
    jr z  , _ood_flash_done
    xor a
    ld (overlord_enrage_flash) , a
    ld hl , #0x1410
    call cpct_setPALColour_asm
_ood_flash_done:
    ld b  , #2
    ld c  , #1
_ood_loop:
    push bc
    call get_enemy_def_ptr_asm
    ld a  , (hl)
    or a
    jr z  , _ood_next
    ld (hl) , #0
    call get_enemy_skills
    inc hl
    inc hl
    ld (hl) , #0
    call get_enemy_position
    call clean_last_position_entity
_ood_next:
    pop bc
    inc c
    djnz _ood_loop
    ld a  , #1
    ld (frame_redraw_dirty) , a
    jp rebuild_active_enemies_asm
