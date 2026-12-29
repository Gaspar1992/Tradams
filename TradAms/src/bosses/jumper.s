;; ============================================================================
;; Module: bosses/jumper.s
;; Description:
;;   AI state machine for the Jumper boss (enemy type 3, 12x48 in slot 0).
;;   Executes bursts of targeted jumps toward the player's centered position
;;   and becomes vulnerable (jumper_tired = 1) after jumper_max_jumps landings.
;;
;; Data Layouts:
;;   - jumper_phase (0..3): CROUCH, JUMP, LAND, TIRED.
;;   - jumper_tx, jumper_ty: target coordinates latched at end of CROUCH.
;;   - Scaled parameters: jumper_max_jumps, jumper_step_x, jumper_step_y.
;;
;; Engine Integration:
;;   - Runs on the enemy stagger (every 2nd frame); moves via
;;     move_entity_safe_asm and swaps sprites via set_enemy_sprite_cleanly_asm.
;; ============================================================================
.area _DATA

.globl get_enemy_position
.globl move_entity_safe_asm
.globl player_position
.globl all_defined_enemies
.globl JUMPER_SPRITE_NORMAL
.globl JUMPER_SPRITE_TIRED
.globl ai_axis_step_asm
.globl ai_burst_exhaust_advance_asm
.globl set_enemy_sprite_cleanly_asm
.globl sfx_play_shot_asm
.globl sfx_play_explosion_asm
.globl enemy_hit_flash
.globl mark_enemy_c_timers_asm
.globl mark_enemy_c_dirty_asm

;;===============================================================================
;; JUMPER BOSS (type 3): 12x48, three times the player in each axis.
;; Cycle: crouch -> jump towards where the player stood -> land. After
;; JUMPER_JUMPS_BEFORE_TIRED jumps it gets tired and only then takes damage.
;; The AI runs on the enemy stagger (every 2nd frame), so one tick = 2 frames.
;;===============================================================================
JUMPER_CROUCH_TICKS       = #10
JUMPER_JUMP_TICKS         = #8
JUMPER_LAND_TICKS         = #5
JUMPER_TIRED_TICKS        = #60
JUMPER_JUMPS_BEFORE_TIRED = #3
JUMPER_STEP_X             = #2      ;; Bytes per tick (8 px)
JUMPER_STEP_Y             = #8      ;; Lines per tick
JUMPER_CENTER_X           = #4      ;; (boss width - player width) / 2
JUMPER_CENTER_Y           = #16     ;; (boss height - player height) / 2

JUMPER_PHASE_JUMP   = #1
JUMPER_PHASE_LAND   = #2
JUMPER_PHASE_TIRED  = #3

jumper_phase::     .db #0
jumper_timer::     .db #0
jumper_count::     .db #0
jumper_tired::     .db #0               ;; 1 while the boss can be damaged
jumper_max_jumps:: .db #JUMPER_JUMPS_BEFORE_TIRED
jumper_step_x::    .db #JUMPER_STEP_X
jumper_step_y::    .db #JUMPER_STEP_Y
jumper_tx:         .db #0
jumper_ty:         .db #0

.area _CODE

;; ============================================================================
;; jumper_reset_asm
;;   Resets Jumper phase, jump counter, and tired flag, and sets jumper_timer
;;   to JUMPER_CROUCH_TICKS.
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, HL, IX, IY (clobbers A).
;; ============================================================================
jumper_reset_asm::
    xor a
    ld (jumper_phase) , a
    ld (jumper_count) , a
    ld (jumper_tired) , a
    ld a , #JUMPER_CROUCH_TICKS
    ld (jumper_timer) , a
ret

;; ============================================================================
;; jumper_state_machine
;;   Advances the Jumper boss state machine in slot 0 through CROUCH, JUMP,
;;   LAND, and TIRED phases.
;; Inputs: None (reads enemy slot 0 position and player_position).
;; Outputs: Updates boss coordinates, sprite, and vulnerability state.
;; Preserves: None (clobbers A, BC, DE, HL, IX, IY).
;; ============================================================================
jumper_state_machine::
    ld c , #0
    call get_enemy_position
    push hl
    pop iy                          ;; IY = boss position
    ld a , (jumper_phase)
    cp #JUMPER_PHASE_JUMP
    jr z  , _js_jump
    cp #JUMPER_PHASE_LAND
    jr z  , _js_land
    cp #JUMPER_PHASE_TIRED
    jp z  , _js_tired

_js_crouch:
    ld hl , #jumper_timer
    dec (hl)
    jr z  , _js_start_jump
    ld a  , (hl)
    cp #3
    ret nz
    call sfx_play_shot_asm
    ld a  , #6
    ld (enemy_hit_flash) , a
    ld c  , #0
    call mark_enemy_c_timers_asm
    jp mark_enemy_c_dirty_asm
_js_start_jump:
    ld a  , (player_position)       ;; Target = player position, centred
    sub #JUMPER_CENTER_X
    jr nc , _js_tx_ok
    xor a
_js_tx_ok:
    ld (jumper_tx) , a
    ld a  , (player_position + 3)
    sub #JUMPER_CENTER_Y
    jr nc , _js_ty_ok
    xor a
_js_ty_ok:
    ld (jumper_ty) , a
    ld a  , #JUMPER_PHASE_JUMP
    ld (jumper_phase) , a
    ld a  , #JUMPER_JUMP_TICKS
    ld (jumper_timer) , a
ret

_js_jump:
    ld a  , (jumper_tx)
    ld d  , 0(iy)
    ld hl , #jumper_step_x
    ld e  , (hl)
    call ai_axis_step_asm
    ld b  , a
    ld a  , (jumper_ty)
    ld d  , 3(iy)
    ld hl , #jumper_step_y
    ld e  , (hl)
    call ai_axis_step_asm
    ld c  , a
    or b
    jr z  , _js_begin_land          ;; Reached the target
    push iy
    pop hl
    call move_entity_safe_asm       ;; Reverts on obstacle
    ld hl , #jumper_timer
    dec (hl)
    ret nz
_js_begin_land:
    call sfx_play_explosion_asm
    ld a  , #JUMPER_PHASE_LAND
    ld (jumper_phase) , a
    ld a  , #JUMPER_LAND_TICKS
    ld (jumper_timer) , a
ret

_js_land:
    ld hl , #jumper_timer
    dec (hl)
    ret nz
    ld hl , #jumper_max_jumps
    ld b  , (hl)
    ld hl , #jumper_count
    call ai_burst_exhaust_advance_asm
    jr nz , _js_to_crouch
    ld a  , #1
    ld (jumper_tired) , a
    ld a  , #JUMPER_PHASE_TIRED
    ld (jumper_phase) , a
    ld a  , #JUMPER_TIRED_TICKS
    ld (jumper_timer) , a
    ld hl , #JUMPER_SPRITE_TIRED
    jr _js_set_sprite

_js_tired:
    ld hl , #jumper_timer
    dec (hl)
    ret nz
    xor a
    ld (jumper_tired) , a
    ld hl , #JUMPER_SPRITE_NORMAL
    call _js_set_sprite
_js_to_crouch:
    xor a                           ;; JUMPER_PHASE_CROUCH
    ld (jumper_phase) , a
    ld a  , #JUMPER_CROUCH_TICKS
    ld (jumper_timer) , a
ret

;; Input: HL = sprite. Delegates to shared set_enemy_sprite_cleanly_asm for slot 0.
_js_set_sprite:
    ld ix , #all_defined_enemies
    ld c  , #0
    jp set_enemy_sprite_cleanly_asm
