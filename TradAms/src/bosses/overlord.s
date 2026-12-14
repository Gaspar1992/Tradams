.area _DATA

.globl get_enemy_position
.globl get_enemy_skills
.globl get_indexed_ptr_asm
.globl move_entity_safe_asm
.globl all_defined_enemies
.globl clean_last_position_entity
.globl frame_redraw_dirty
.globl dirty_groups
.globl enemy_dirty_mask
.globl ENEMY_BIT_MASKS
.globl rebuild_active_enemies_asm
.globl spawn_enemy_bullet_asm
.globl actual_level
.globl ENEMY_ROBOT_SPRITE
.globl OVERLORD_SPRITE_SHIELD
.globl OVERLORD_SPRITE_CORE

;;===============================================================================
;; MAINFRAME OVERLORD FINAL BOSS (type 7): 12x48, spawns on milestone levels 8, 12, 16.
;; Cycle: BARRAGE (armored patrol + bullet spread) -> SUMMON (spawns support drone)
;;        -> VULNERABLE (core exposed). Enrages at <= 50% HP (faster + 3-way).
;;===============================================================================
ENEMY_ROBOT    = #1
ENEMY_OVERLORD = #7

OVERLORD_PHASE_BARRAGE    = #0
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

.area _CODE

;;===============================================================================
;; OVERLORD_RESET_ASM
;;===============================================================================
overlord_reset_asm::
    xor a
    ld (overlord_phase)      , a
    ld (overlord_vulnerable) , a
    ld (overlord_enraged)    , a
    ld (overlord_cycles)     , a
    ld a  , #1
    ld (overlord_dir_x)      , a
    ld a  , #10
    ld (overlord_shot_cd)    , a
    ld a  , #OVERLORD_BARRAGE_TICKS
    ld (overlord_timer)      , a
ret

;;===============================================================================
;; OVERLORD_STATE_MACHINE (boss is always enemy slot 0)
;;===============================================================================
overlord_state_machine::
    ld c  , #0
    call get_enemy_position
    push hl
    pop iy                          ;; IY = boss position
    ld c  , #0
    call get_enemy_skills
    push hl
    pop ix                          ;; IX = boss skills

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
    ld hl , #enemy_dirty_mask
    set 0 , (hl)
    ld hl , #dirty_groups
    set 2 , (hl)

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

;; Input: HL = sprite, IY = boss TEntity. Cleans current rect and flags redraw.
_os_set_sprite:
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

;; Spawns a support Robot in slot 1 (X=18, Y=120) or slot 2 (X=54, Y=120) if free.
_os_try_spawn_minion:
    ld c  , #1
    ld hl , #all_defined_enemies + 5
    ld a  , (hl)
    or a
    jr z  , _otsm_slot_ok
    inc c
    ld hl , #all_defined_enemies + 10
    ld a  , (hl)
    or a
    ret nz
_otsm_slot_ok:
    ld de , #ENEMY_ROBOT_SPRITE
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
    call get_enemy_position
    push hl
    pop ix
    pop bc
    ld a  , #18
    dec c
    jr z  , _otsm_x_ok
    inc c
    ld a  , #54
    jr _otsm_pos_set
_otsm_x_ok:
    inc c
_otsm_pos_set:
    ld 0(ix) , a
    ld 1(ix) , #4
    ld 2(ix) , a
    ld 3(ix) , #120
    ld 4(ix) , #16
    ld 5(ix) , #120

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

    ld a  , c
    ld hl , #ENEMY_BIT_MASKS
    call get_indexed_ptr_asm
    ld a  , (hl)
    ld hl , #enemy_dirty_mask
    or (hl)
    ld (hl) , a
    ld hl , #dirty_groups
    set 2 , (hl)
    jp rebuild_active_enemies_asm

;;===============================================================================
;; OVERLORD_ON_DEATH_ASM
;; Clears any remaining support minions (slots 1..2) when Overlord dies.
;;===============================================================================
overlord_on_death_asm::
    ld b  , #2
    ld c  , #1
_ood_loop:
    push bc
    ld a  , c
    add a
    add a
    add c
    ld hl , #all_defined_enemies
    call get_indexed_ptr_asm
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
