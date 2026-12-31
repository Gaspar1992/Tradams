

;; ============================================================================
;; attack.s - Player Projectile Pool, Movement & Lifecycle
;;
;; Responsibilities:
;;   - Manages the 10-slot player projectile pool (all_attacks, 5 bytes/slot:
;;     active, speed, life, direction, damage) and parallel per-slot modifiers
;;     (attack_pierce_cd, attack_arc_step, attack_bounced).
;;   - Spawns centered projectiles relative to the firing entity
;;     (set_attack_into_screen), updates trajectories including parabolic arc,
;;     obstacle/wall collisions, and one-time bounce (update_attacks_asm).
;;   - Renders active bullets (draw_attack_asm) and clears/resets slots on
;;     room transitions (reset_attacks_asm, disabled_actual_attack).
;; ============================================================================

.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================


.globl simple_loop_inc_hl
.globl draw_entity_asm
.globl clean_last_position_entity
.globl move_entity_asm
.globl all_attack_position
.globl check_obstacle_collision_asm
.globl mark_obstacle_dirty_asm
.globl mark_obstacles_dirty_if_overlap_asm
.globl get_indexed_ptr_asm
.globl sfx_play_shot_asm
.globl player_shot_flags

.include "src/constants.inc"


bullet_sprite:
    .db #0x33, #0xcc
    .db #0x77, #0xee
    .db #0xff, #0xff
    .db #0xff, #0xff
    .db #0x77, #0xee
    .db #0x33, #0xcc

bullet_width = #2
bullet_height = #6

attack_pierce_cd:: .ds 10
attack_arc_step::  .ds 10
attack_bounced::   .ds 10
active_attack_count:: .db #0
PARABOLIC_ARC_DY:  .db #-3, #-3, #-2, #-2, #-1, #-1, #0, #0, #0, #0, #1, #1, #2, #2, #3, #3

;; Vision ( 0 = DOWN , 1 = UP , 2 = RIGHT , 3 = LEFT)****
.macro defineEntityAttack name , Active,  Speed , life , Direction , Damage
    attack_'name':: 
    attack_'name'_active:       .db Active           ;; Active = 1 , Not Active = 0
    attack_'name'_speed:        .db Speed            ;; Bullet Speed
    attack_'name'_life:         .db life             ;; life
    attack_'name'_direction:    .db Direction        ;; Direction Like Vision****
    attack_'name'_damge:        .db Damage           ;; Damage
.endm

entity_attack_parameters = 5

all_attacks::
defineEntityAttack a , 0 , 0 , 0 , 0 , 0   ;; 1
defineEntityAttack b , 0 , 0 , 0 , 0 , 0   ;; 2
defineEntityAttack c , 0 , 0 , 0 , 0 , 0   ;; 3
defineEntityAttack d , 0 , 0 , 0 , 0 , 0   ;; 4
defineEntityAttack e , 0 , 0 , 0 , 0 , 0   ;; 5
defineEntityAttack f , 0 , 0 , 0 , 0 , 0   ;; 6
defineEntityAttack g , 0 , 0 , 0 , 0 , 0   ;; 7
defineEntityAttack h , 0 , 0 , 0 , 0 , 0   ;; 8
defineEntityAttack i , 0 , 0 , 0 , 0 , 0   ;; 9
defineEntityAttack j , 0 , 0 , 0 , 0 , 0   ;; 10

max_attack_into_screen = 10

max_attack_into_screen_asm:: .db #max_attack_into_screen
defineEntityAttack aux , 0 , 0 , 0 , 0 , 0   ;; AUXILIAR

.area _CODE 

;;===============================================================================
;; DEFINED FUNCTIONS
;;===============================================================================
;;===============================================================================
;; FUNCTION DRAW_ATTACK_ASM
;; Renders all active player projectiles in all_attacks using bullet_sprite.
;; Input:  None
;; Output: None (draws active bullets via draw_entity_asm)
;;===============================================================================
draw_attack_asm::
    ld a , (active_attack_count)
    or a
    ret z
    push af                                 ;; Save Remaining Active Count
    ld b , #max_attack_into_screen          ;; B = Max Number of Iterations
    ld c , #0                               ;; C = Array Pos
    ld hl , #all_attacks                    ;; HL = Pointer to All Attacks
    ld de , #entity_attack_parameters       ;; DE = Stride (5)
_loop_draw_attacks:
    ld a , (hl)                             ;; A = Active Value (0 = Disabled)
    or a                                    ;; Active Flags
    jr z , _next_draw_attack
    push bc                                 ;; Save BC Values
    push de                                 ;; Save DE Stride
    push hl                                 ;; Save HL Value
    call draw_attack                        ;; Attack Enabled -> Draw
    pop hl                                  ;; Recover HL
    pop de                                  ;; Recover DE Stride
    pop bc                                  ;; Recover BC Values
    pop af                                  ;; A = Remaining Active Bullets
    dec a
    ret z                                   ;; All active bullets drawn -> early exit
    push af                                 ;; Save Updated Remaining Count
_next_draw_attack:
    add hl , de                             ;; HL += entity_attack_parameters
    inc c                                   ;; increment C
    djnz _loop_draw_attacks
    pop af                                  ;; Balance stack if loop bound reached
ret

draw_attack:
    call get_attack_position
    ld a  , (player_shot_flags)
    bit 1 , a
    call nz , mark_obstacles_dirty_if_overlap_asm
    ld de , #bullet_sprite
    call draw_entity_asm
ret
;;===============================================================================
;; defineEntityAttack name , Active,  Speed , life , Direction , Damage
;;===============================================================================
;; FUNCTION SET_ATTACK_INTO_SCREEN
;; Input Parameters: HL = Entity Vision Pointer
;;                   IX = Entity Skills Pointer
;;                   DE = Entity Position Pointer
;;===============================================================================
set_attack_into_screen::
    ld iy , #attack_aux                 ;; IY = Pointer to Attack Aux
    ld a , 6(ix)                        ;; A = Entity Attack Speed
    ld 1(iy) , a                        ;; Attack Aux Speed = A
    ld a , 7(ix)                        ;; A = Entity Attack Range
    ld 2(iy) , a                        ;; Attack Aux Life = A
    ld a , (hl)                         ;; A = Entity Last Vision
    ld 3(iy) , a                        ;; Attack Aux Direction = A
    ld a , 4(ix)                        ;; A = Entity Attack Damage
    ld 4(iy) , a                        ;; Attack Aux Damage = A
    call get_disabled_attack            ;; HL = GET DISABLED ATTACK
    ld a , h                            ;;  A = H
    cp #not_found_disabled              ;; COMPARE WITH NOT FOUND
    ret z                               ;; IF COMPARE == TRUE RETURN
    push hl                             ;; Save HL Values
    ld a , c
    ld hl , #attack_pierce_cd
    call get_indexed_ptr_asm
    ld (hl) , #0
    ld a , c
    ld hl , #attack_arc_step
    call get_indexed_ptr_asm
    ld (hl) , #0
    ld a , c
    ld hl , #attack_bounced
    call get_indexed_ptr_asm
    ld (hl) , #0
    pop ix                              ;; Recover HL into IX
    ld 0(ix) , #1                       ;; Attack Active
    ld hl , #active_attack_count
    inc (hl)
    ld a , 1(iy)                        ;; A = Aux Speed
    ld 1(ix) , a                        ;; Attack Speed = A
    ld a , 2(iy)                        ;; A = Aux Life
    ld 2(ix) , a                        ;; Attack Life = A
    ld a , 3(iy)                        ;; A = Aux Direction
    ld 3(ix) , a                        ;; Attack Direction = A
    ld a , 4(iy)                        ;; A = Aux Damage
    ld 4(ix) , a                        ;; Attack Damage = A
    push ix                             ;; Save IX ---------------(1)
    call get_attack_position            ;; HL = Get Attack Pos
    push de                             ;; Save DE Value
    pop  iy                             ;; Recover DE Value into IY
    push hl                             ;; Save HL Values
    pop  ix                             ;; Recover HL Values into IX
    pop  de                             ;; Recover IX into DE ----(1)
    ld a , 0(iy)                        ;; A = Entity X Pos
    ld 0(ix) , a                        ;; Attack X pos = A
    ld 1(ix) , #bullet_width            ;; Attack Width = Bullet Width
    ld 2(ix) , a                        ;; Attack X last pos = A
    ld a , 3(iy)                        ;; A = Entity Y Pos
    ld 3(ix) , a                        ;; Attack Y pos = A
    ld 4(ix) , #bullet_height           ;; Attack Height = Bullet Height
    ld 5(ix) , a                        ;; Attack Y last pos = A
    ld hl , #attack_aux                 ;; Attack Aux
    ld a , #3                           ;; A = 3
    call simple_loop_inc_hl             ;; HL Loop
;; Vision ( 0 = DOWN , 1 = UP , 2 = RIGHT , 3 = LEFT)****
    ld a , (hl)                         ;; A = Aux Direction
    cp #1                               ;; UP
    jr z , _up_attack_direction
    cp #0                               ;; DOWN
    jr z , _down_attack_direction
    cp #3                               ;; LEFT
    jr z , _left_attack_direction
_right_attack_direction:
    ld a , 1(iy)                        ;; A = Entity Width
    add 0(ix)                           ;; A = A + Attack X Pos
    jr _x_axis_changes
_left_attack_direction:
    inc de                              ;; Next Position Speed Attack
    ld a , (de)                         ;; A = Speed Attack
    neg                                 ;; A = -A
    ld (de) , a                         ;; Update Speed Attack
    dec de                              ;; Previous Position Active Attack
    ld a , 1(ix)                        ;; A = Attack Width
    neg                                 ;; A = -A
    add 0(ix)                           ;; A = Attack X Pos - A
_x_axis_changes:
    ld 0(ix) , a                        ;; Attack X pos = A
    ld 2(ix) , a                        ;; Attack X Last pos = A
    push af
    ld a , 4(iy)                        ;; Entity Height
    sub #bullet_height                  ;; Height - Bullet Height
    srl a                               ;; / 2
    add 3(iy)                           ;; + Entity Y
    ld 3(ix) , a                        ;; Centered Attack Y pos
    ld 5(ix) , a                        ;; Centered Attack Y Last pos
    pop af
    cp #Min_screen_W                    ;; Compare with Min Screen W
    jr c , disabled_new_attack
    cp #Max_screen_W - bullet_width     ;; Compare with Max Screen W - bullet_width
    jr nc , disabled_new_attack
    jr _spawn_attack_ok
_down_attack_direction:
    ld a , 4(iy)                        ;; A = Entity Height
    add 3(ix)                           ;; A = A + Attack Y Pos
    jr _y_axis_changes
_up_attack_direction:
    inc de                              ;; Next Position Speed Attack
    ld a , (de)                         ;; A = Speed Attack
    neg                                 ;; A = -A
    ld (de) , a                         ;; Update Speed Attack
    dec de                              ;; Previous Position Active Attack
    ld a , 4(ix)                        ;; A = Attack Height
    neg                                 ;; A = -A
    add 3(ix)                           ;; A = Attack Y Pos - A
_y_axis_changes:
    ld 3(ix) , a                        ;; Attack Y pos = A
    ld 5(ix) , a                        ;; Attack Y Last pos = A
    push af
    ld a , 1(iy)                        ;; Entity Width
    sub #bullet_width                   ;; Width - Bullet Width
    srl a                               ;; / 2
    add 0(iy)                           ;; + Entity X
    ld 0(ix) , a                        ;; Centered Attack X pos
    ld 2(ix) , a                        ;; Centered Attack X Last pos
    pop af
    cp #Min_screen_H                    ;; Compare with Min Screen H
    jr c , disabled_new_attack
    cp #Max_screen_H - bullet_height    ;; Compare with Max Screen H - bullet_height
    jr nc , disabled_new_attack
_spawn_attack_ok:
    jp sfx_play_shot_asm
disabled_new_attack:
    ex de , hl
    ld a , (hl)
    or a
    ret z
    ld (hl) , #0
_dec_active_attack_count:
    ld hl , #active_attack_count
    ld a , (hl)
    or a
    ret z
    dec (hl)
ret
;;===============================================================================
;; FUNCTION GET_DISABLED_ATTACK
;; Output Parameters: HL = First Disabled Attack or not_found
;;                     C = Array Pos
not_found_disabled  = #0xFF
;;===============================================================================
get_disabled_attack::
    ld b , #max_attack_into_screen          ;; B = Max Number of Iterations
    ld c , #0                               ;; C = Array Pos
    ld hl , #all_attacks                    ;; HL = Pointer to All Attacks
_loop_get_disabled_attack:
    ld a , (hl)                             ;; A = Active Value (0 = Disabled)
    or a                                    ;; Active Flags
    ret z                                   ;; IF Attack Disabled RETURN
    ld a , #entity_attack_parameters        ;; A = entity_attack_parameters
    push bc                                 ;; Save BC Values
    call simple_loop_inc_hl                 ;; HL Loop
    pop  bc                                 ;; Recover BC Values
    inc c                                   ;; increment C
    djnz _loop_get_disabled_attack
    ld h , #not_found_disabled
ret
;;===============================================================================
;; FUNCTION GET_ATTACK_POSITION
;; Returns a pointer to the 6-byte position block for attack slot C.
;; Input:  C = attack slot index (0..9)
;; Output: HL = &all_attack_position[C * 6]
;; Preserves: BC, DE, IX, IY
;;===============================================================================
get_attack_position::
    ld a , c
    add a
    add c
    add a
    ld hl , #all_attack_position
    jp get_indexed_ptr_asm
;;===============================================================================
;; FUNCTION UPDATE_ATTACKS_ASM
;; Advances all active player projectiles (lifetime, movement, parabolic arc,
;; obstacle/wall collision, and bounce handling).
;; Input:  None
;; Output: None
;;===============================================================================
update_attacks_asm::
    ld a , (active_attack_count)
    or a
    ret z
    ld e , a                                ;; E = Remaining Active Bullets
    ld a , (player_shot_flags)
    ld d , a                                ;; D = Cached player_shot_flags
    push de                                 ;; Save (D=flags, E=remaining)
    ld b , #max_attack_into_screen          ;; B = 10-slot safety bound
    ld c , #0                               ;; C = Array Pos (0..9)
    ld ix , #all_attacks                    ;; IX = &all_attacks[0]
    ld iy , #all_attack_position            ;; IY = &all_attack_position[0]
    ld de , #entity_attack_parameters       ;; DE = Stride (5)
_loop_update_attacks:
    ld a , 0(ix)                            ;; A = Active Value (0 = Disabled)
    or a                                    ;; Active Flags
    jp z , _next_update_attack
    pop de                                  ;; D = Cached flags, E = Remaining
    dec e                                   ;; Decrement local remaining count
    push de                                 ;; Save updated (D=flags, E=remaining-1)
    bit 0 , d                               ;; SHOT_PIERCE?
    jr z , _ua_no_pcd
    ld a , c
    ld hl , #attack_pierce_cd
    call get_indexed_ptr_asm
    ld a , (hl)
    or a
    jr z , _ua_no_pcd
    dec (hl)
_ua_no_pcd:
    ld a , 2(ix)                            ;; A = Attack Life
    or a
    jp z , _ua_die
    dec 2(ix)                               ;; Decrement Attack Life
    push bc                                 ;; Save (B=loop, C=slot) across move
    ld e , c                                ;; E = slot index for parabolic lookup
    ld a , 3(ix)                            ;; A = Attack Direction
    ld bc , #0                              ;; Reset BC Values
    cp #2                                   ;; 0=DOWN, 1=UP -> carry; 2=RIGHT, 3=LEFT -> nc
    jr nc , _x_attack_movement
    ld a , 1(ix)
    add a
    ld c , a
    jr _attack_movement
_x_attack_movement:
    ld b , 1(ix)
_attack_movement:
    bit 1 , d                               ;; SHOT_PARABOLIC?
    jr nz , _ua_parabolic
    push iy
    pop hl
    call move_entity_asm
    pop bc                                  ;; Restore (B=loop, C=slot)
    jr _ua_chk_obs
_ua_parabolic:
    push bc                                 ;; Save (dx, dy)
    ld a , e                                ;; A = slot index
    ld hl , #attack_arc_step
    call get_indexed_ptr_asm
    ld a , (hl)                             ;; A = pre-increment arc step
    ld e , a                                ;; E = pre-increment arc step
    cp #15
    jr nc , _ua_arc_max
    inc (hl)
    inc e                                   ;; E = post-increment arc step
_ua_arc_max:
    ld hl , #PARABOLIC_ARC_DY
    call get_indexed_ptr_asm
    ld d , (hl)                             ;; D = arc dy
    pop bc                                  ;; Restore (dx, dy)
    ld a , 3(ix)
    cp #2
    jr c , _ua_para_move                    ;; vertical shot keeps X=0, Y=speed
    ld a , c
    add d
    ld c , a
_ua_para_move:
    push de                                 ;; Save E = post-increment step across move
    push iy
    pop hl
    call move_entity_asm
    pop de                                  ;; E = post-increment step
    pop bc                                  ;; Restore (B=loop, C=slot)
    ld a , e
    cp #14                                  ;; Airborne if post-increment step < 14
    jr c , _attack_no_obs
_ua_chk_obs:
    call check_obstacle_collision_asm
    or a
    jr z , _attack_no_obs
    push af
    call _try_bounce_attack
    jr nz , _ua_bounced_obs
    push bc
    call disabled_actual_attack
    pop bc
_ua_bounced_obs:
    pop af
    call mark_obstacle_dirty_asm
    jr _ua_slot_done
_attack_no_obs:
    ld a , 3(ix)                            ;; A = Attack Direction
    cp #2                                   ;; 0=DOWN, 1=UP -> carry; 2=RIGHT, 3=LEFT -> nc
    jr nc , _check_x_movement
    ld a , 3(iy)                            ;; A = Attack Y Pos
    cp 5(iy)                                ;; COMPARE WITH LAST Y Pos
    jr nz , _ua_slot_done
_ua_wall_hit:
    call _try_bounce_attack
    jr nz , _ua_slot_done
_ua_die:
    push bc
    call disabled_actual_attack
    pop bc
    jr _ua_slot_done
_check_x_movement:
    ld a , 0(iy)                            ;; A = Attack X Pos
    cp 2(iy)                                ;; COMPARE WITH LAST X Pos
    jr z , _ua_wall_hit
    cp #Max_screen_W
    jp p , _ua_wall_hit
_ua_slot_done:
    pop de                                  ;; D = Cached flags, E = Remaining
    ld a , e
    or a
    ret z                                   ;; All active bullets updated -> early exit
    push de                                 ;; Save (D=flags, E=remaining)
    ld de , #entity_attack_parameters       ;; DE = Stride (5)
_next_update_attack:
    add ix , de                             ;; IX += entity_attack_parameters (5)
    inc e                                   ;; DE = 6
    add iy , de                             ;; IY += 6
    dec e                                   ;; DE = 5
    inc c                                   ;; increment C
    dec b
    jp nz , _loop_update_attacks
    pop de                                  ;; Balance stack if 10-slot bound reached
ret

;; Input: C = attack slot index (0..9), IX = attack attr ptr, IY = attack pos ptr
;; Returns NZ if bounced (reversed speed & direction), Z if should die
;; Preserves: BC, DE, IX, IY
_try_bounce_attack:
    ld a , (player_shot_flags)
    bit 2 , a                               ;; SHOT_BOUNCE
    ret z
    ld a , c
    ld hl , #attack_bounced
    call get_indexed_ptr_asm
    ld a , (hl)
    or a
    jr nz , _tba_fail
    ld (hl) , #1
    ld a , 2(iy)                            ;; Restore X to last_x
    ld 0(iy) , a
    ld a , 5(iy)                            ;; Restore Y to last_y
    ld 3(iy) , a
    ld a , c
    ld hl , #attack_arc_step
    call get_indexed_ptr_asm
    ld (hl) , #0
    ld a , 1(ix)
    neg
    ld 1(ix) , a
    ld a , 3(ix)
    xor #1                                  ;; flip 0<->1, 2<->3
    ld 3(ix) , a
    ld a , #1
    or a
    ret
_tba_fail:
    xor a
ret

;;===============================================================================
;; FUNCTION DISABLED_ACTUAL_ATTACK
;; Deactivates the current attack slot and erases its last screen position.
;; Input:  IX = attack attribute struct pointer, IY = attack position struct pointer
;; Output: None
;;===============================================================================
disabled_actual_attack::
    ld a , 0(ix)
    or a
    jr z , _daa_clean
    ld 0(ix) , #0           ;; Disable Actual Attack
    call _dec_active_attack_count
_daa_clean:
    push iy                 ;; Save IY
    pop hl                  ;; Recover IY into HL
    ld a  , (player_shot_flags)
    bit 1 , a
    call nz , mark_obstacles_dirty_if_overlap_asm
    call clean_last_position_entity
ret

;;===============================================================================
;; FUNCTION RESET_ATTACKS_ASM
;; Deactivates all active player projectiles, erases their sprites, and clears
;; per-slot pierce/arc/bounce state arrays (30 bytes total).
;; Input:  None
;; Output: None
;;===============================================================================
reset_attacks_asm::
    ld b  , #max_attack_into_screen
    ld c  , #0
    ld hl , #all_attacks
_loop_reset_atk:
    ld a  , (hl)
    or a
    jr z , _next_reset_atk
    ld (hl) , #0
    push bc
    push hl
    call get_attack_position
    call clean_last_position_entity
    pop hl
    pop bc
_next_reset_atk:
    ld a  , #entity_attack_parameters
    call get_indexed_ptr_asm
    inc c
    djnz _loop_reset_atk
    ld hl , #attack_pierce_cd
    ld b  , #30
    xor a
    ld (active_attack_count) , a
_loop_reset_atk_flags:
    ld (hl) , a
    inc hl
    djnz _loop_reset_atk_flags
ret

