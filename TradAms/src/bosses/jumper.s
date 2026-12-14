.area _DATA

.globl get_enemy_position
.globl move_entity_safe_asm
.globl player_position
.globl all_defined_enemies
.globl JUMPER_SPRITE_NORMAL
.globl JUMPER_SPRITE_TIRED
.globl clean_last_position_entity
.globl frame_redraw_dirty
.globl dirty_groups
.globl enemy_dirty_mask

;;===============================================================================
;; JUMPER BOSS (type 3): 12x48, three times the player in each axis.
;; Cycle: crouch -> jump towards where the player stood -> land. After
;; JUMPER_JUMPS_BEFORE_TIRED jumps it gets tired and only then takes damage.
;; The AI runs on the enemy stagger (every 2nd frame), so one tick = 2 frames.
;;===============================================================================
ENEMY_JUMPER              = #3
JUMPER_CROUCH_TICKS       = #10
JUMPER_JUMP_TICKS         = #8
JUMPER_LAND_TICKS         = #5
JUMPER_TIRED_TICKS        = #60
JUMPER_JUMPS_BEFORE_TIRED = #3
JUMPER_STEP_X             = #2      ;; Bytes per tick (8 px)
JUMPER_STEP_Y             = #8      ;; Lines per tick
JUMPER_CENTER_X           = #4      ;; (boss width - player width) / 2
JUMPER_CENTER_Y           = #16     ;; (boss height - player height) / 2

JUMPER_PHASE_CROUCH = #0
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

;;===============================================================================
;; JUMPER_RESET_ASM
;;===============================================================================
jumper_reset_asm::
    xor a
    ld (jumper_phase) , a
    ld (jumper_count) , a
    ld (jumper_tired) , a
    ld a , #JUMPER_CROUCH_TICKS
    ld (jumper_timer) , a
ret

;;===============================================================================
;; JUMPER_STATE_MACHINE (boss is always enemy slot 0)
;;===============================================================================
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
    ret nz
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
    call _js_axis_step
    ld b  , a
    ld a  , (jumper_ty)
    ld d  , 3(iy)
    ld hl , #jumper_step_y
    ld e  , (hl)
    call _js_axis_step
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
    ld hl , #jumper_count
    inc (hl)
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
    ld a  , (jumper_count)
    cp (hl)
    jr c  , _js_to_crouch
    xor a                           ;; Exhausted: vulnerable window
    ld (jumper_count) , a
    inc a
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

;; Input: HL = sprite. Stores it in enemy slot 0 (hi, lo) and forces a clean+redraw.
_js_set_sprite:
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

;; Input: A = target, D = current, E = max step. Output: A = signed step (0 = reached)
_js_axis_step:
    sub d
    ret z
    jr c  , _jas_neg
    cp e
    ret c
    ld a  , e
ret
_jas_neg:
    neg
    cp e
    jr c  , _jas_neg_ok
    ld a  , e
_jas_neg_ok:
    neg
ret
