

.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================


.globl simple_loop_inc_hl
.globl draw_entity_asm
.globl clean_last_position_entity
.globl collision_entities_asm
.globl move_entity_asm
.globl all_attack_position
.globl number_of_position_parameters
.globl TradamsMina_0
.globl player_position
.globl player_damage_cooldown
.globl player_add_skills_values_asm
.globl set_damage_cooldown
.globl mine_check_enemy_contact_asm
.globl mine_explode_damage_asm
.globl check_obstacle_collision_asm
.globl draw_room_obstacles_asm
.globl draw_sprite_at_asm
.globl cpct_drawSolidBox_asm
.globl cpct_getScreenPtr_asm
.globl get_indexed_ptr_asm
.globl draw_merged_box_asm
.globl draw_sprite_masked_at_asm
.globl is_mine_in_front_of_enemy_asm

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

enemy_bullet_sprite:
    .db #0x66, #0xff, #0xff, #0x66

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
entity_attack_param_asm:: .db #entity_attack_parameters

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

MAX_ENEMY_HAZARDS = 6
HAZARD_STRIDE     = 10
enemy_hazards:
    .ds MAX_ENEMY_HAZARDS * HAZARD_STRIDE

MAX_PLAYER_MINES  = 3
MINE_STRIDE       = 8
player_mines:
    .ds MAX_PLAYER_MINES * MINE_STRIDE

blast_fx_timer: .db #0
blast_fx_x:     .db #0
blast_fx_y:     .db #0
oct_base_x:     .db #0
oct_base_y:     .db #0
oct_color:      .db #0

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
;; DEFINED FUNCTIONS
;;===============================================================================
;;===============================================================================
;; FUNCTION DRAW_ATTACK_ASM
;;===============================================================================
draw_attack_asm::
    ld b , #max_attack_into_screen          ;; B = Max Number of Iterations
    ld c , #0                               ;; C = Array Pos
    ld hl , #all_attacks                    ;; HL = Pointer to All Attacks
_loop_draw_attacks:
    push bc                                 ;; Save BC Values
    ld a , (hl)                             ;; A = Active Value (0 = Disabled)
    or a                                    ;; Active Flags
    push hl                                 ;; Save HL Value
    call nz , draw_attack                   ;; IF Attack Enabled Call
    pop hl                                  ;; Recover HL
    ld a , #entity_attack_parameters        ;; A = entity_attack_parameters
    call simple_loop_inc_hl                 ;; HL Loop
    pop  bc                                 ;; Recover BC Values
    inc c                                   ;; increment C
    djnz _loop_draw_attacks
ret

draw_attack:
    call get_attack_position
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
    pop ix                              ;; Recover HL into IX
    ld 0(ix) , #1                       ;; Attack Active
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
    jp m , disabled_new_attack
    cp #Max_screen_W                    ;; Compare with Max Screen W
    jp p , disabled_new_attack
ret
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
    or a                                ;; Active Flags
    jp p , _min_y_axis                  ;; IF A >= 0
;;_max_y_axis:
    sub #127                            ;; A = A - 127
    ld b , a                            ;; B = A
    ld a , #Max_screen_H                ;; A = Max Screen
    sub #127                            ;; A = Max Screen - 127
    cp b
    jp m , disabled_new_attack
    jp z , disabled_new_attack
    ret                      
_min_y_axis:
    cp #Min_screen_H
    jp m , disabled_new_attack
ret
disabled_new_attack:
    ex de , hl
    ld (hl) , #0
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
;; Input  Parameters   C = Array Pos
;; Output Parameters: HL = Attack Position by Array pos
;;===============================================================================
get_attack_position::
    ld hl , #number_of_position_parameters  ;; HL = Number Pos Params
    ld b , (hl)                             ;; B = Number of Position Parameters
    ld a , #0                               ;; A = 0
_loop_attack_pos:
    add c                                   ;; A = A + C
    jr z , _prepare_pointer
    djnz _loop_attack_pos
_prepare_pointer:
    ld hl , #all_attack_position
    call simple_loop_inc_hl
ret
;;===============================================================================
;; FUNCTION UPDATE_ATTACKS_ASM
;;===============================================================================
update_attacks_asm::
    ld b , #max_attack_into_screen          ;; B = Max Number of Iterations
    ld c , #0                               ;; C = Array Pos
    ld hl , #all_attacks                    ;; HL = Pointer to All Attacks
_loop_update_attacks:
    push bc                                 ;; Save BC Values
    ld a , (hl)                             ;; A = Active Value (0 = Disabled)
    or a                                    ;; Active Flags
    push hl                                 ;; Save HL Value
    call nz , update_attack                 ;; IF Attack Enabled Call
    pop hl                                  ;; Recover HL
    ld a , #entity_attack_parameters        ;; A = entity_attack_parameters
    call simple_loop_inc_hl                 ;; HL Loop
    pop  bc                                 ;; Recover BC Values
    inc c                                   ;; increment C
    djnz _loop_update_attacks
ret
;;===============================================================================
;; FUNCTION UPDATE_ATTACK
;; Input Parameters: C = Attack Array Pos
;;                  HL = Attack Atributes
;;===============================================================================
update_attack:
    push hl                                 ;; Save HL Values -----------(2)
    call get_attack_position                ;; HL = Attack Pos Pointer
    pop  ix                                 ;; Recover HL into IX -------(2)
    push hl                                 ;; Save HL Values -----------(4)
    pop iy                                  ;; Recover HL Values into IY (4)
    ld a , 2(ix)                            ;; A = Attack Life
    or a                                    ;;
    jr z , disabled_actual_attack
    dec 2(ix)                               ;; Decrement Attack Life
    ld a , 3(ix)                            ;; A = Attack Direction
    ld bc , #0                              ;; Reset BC Values
    cp #3                                   ;; Left
    jr z , _x_attack_movement
    cp #2                                   ;; Right
    jr z , _x_attack_movement
    ld a , 1(ix)
    add a
    ld c , a
    jr _attack_movement
_x_attack_movement:
    ld b , 1(ix)
_attack_movement:
    call move_entity_asm
    call check_obstacle_collision_asm
    or a
    jr z , _attack_no_obs
    call disabled_actual_attack
    call draw_room_obstacles_asm
    ret
_attack_no_obs:
    ld a , 3(ix)                            ;; A = Attack Direction
    cp #3                                   ;; Left
    jr z , _check_x_movement
    cp #2                                   ;; Right
    jr z , _check_x_movement
    ld a , 3(iy)                            ;; A = Attack Y Pos
    cp 5(iy)                                ;; COMPARE WITH LAST Y Pos
    jr z , disabled_actual_attack
ret
_check_x_movement:
    ld a , 0(iy)                            ;; A = Attack X Pos
    cp 2(iy)                                ;; COMPARE WITH LAST X Pos
    jr z , disabled_actual_attack
    cp #Max_screen_W
    jp p , disabled_actual_attack
ret

disabled_actual_attack::
    dec 0(ix)               ;; Disable Actual Attack
    push iy                 ;; Save IY
    pop hl                  ;; Recover IY into HL
    call clean_last_position_entity
ret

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
ret

;;===============================================================================
;; ENEMY HAZARDS POOL (BULLETS & MINES)
;;===============================================================================
reset_enemy_hazards_asm::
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

;; Input: IY = enemy position, A = direction (0=D,1=U,2=R,3=L)
spawn_enemy_bullet_asm::
    push af
    call find_free_enemy_hazard
    jr z , _eh_slot_ok
    pop af
    ret
_eh_slot_ok:
    push hl
    pop ix
    ld 0(ix) , #1
    ld 3(ix) , #45
    ld 5(ix) , #1
    ld 8(ix) , #4
    ld a , 1(iy)
    dec a
    srl a
    add 0(iy)
    ld 4(ix) , a
    ld 6(ix) , a
    ld a , 4(iy)
    sub #4
    srl a
    add 3(iy)
    ld 7(ix) , a
    ld 9(ix) , a
    pop af
    cp #1
    jr z , _eb_up
    cp #2
    jr z , _eb_right
    cp #3
    jr z , _eb_left
_eb_down:
    ld 1(ix) , #0
    ld 2(ix) , #4
    ret
_eb_up:
    ld 1(ix) , #0
    ld 2(ix) , #-4
    ret
_eb_right:
    ld 1(ix) , #2
    ld 2(ix) , #0
    ret
_eb_left:
    ld 1(ix) , #-2
    ld 2(ix) , #0
ret

;; Input: IY = enemy position
spawn_enemy_mine_asm::
    call find_free_enemy_hazard
    ret nz
    push hl
    pop ix
    ld 0(ix) , #2
    ld 1(ix) , #0
    ld 2(ix) , #0
    ld 3(ix) , #120
    ld a , 0(iy)
    ld 4(ix) , a
    ld 6(ix) , a
    ld 5(ix) , #2
    ld a , 3(iy)
    ld 7(ix) , a
    ld 9(ix) , a
    ld 8(ix) , #8
ret

update_enemy_hazards_asm::
    ld b  , #MAX_ENEMY_HAZARDS
    ld ix , #enemy_hazards
_loop_eh_update:
    ld a  , 0(ix)
    or a
    jp z , _next_eh_update
    dec 3(ix)
    jp z , _eh_expire
    cp #1
    jr nz , _eh_check_player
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
    pop iy
    ld a  , 0(iy)
    cp 2(iy)
    jr nz , _eh_check_player
    ld a  , 3(iy)
    cp 5(iy)
    jp z , _eh_expire
    push bc
    push ix
    call check_obstacle_collision_asm
    pop ix
    pop bc
    or a
    jr z , _eh_check_player
    ld 0(ix) , #0
    push bc
    push ix
    push ix
    pop hl
    ld de , #4
    add hl , de
    call clean_last_position_entity
    call draw_room_obstacles_asm
    pop ix
    pop bc
    jr _next_eh_update
_eh_check_player:
    ld hl , #player_damage_cooldown
    ld a  , (hl)
    or a
    jr nz , _next_eh_update
    push bc
    push ix
    push ix
    pop hl
    ld de , #4
    add hl , de
    push hl
    pop ix
    ld iy , #player_position
    call collision_entities_asm
    pop ix
    pop bc
    or a
    jr z , _next_eh_update
    ld a  , 0(ix)
    cp #2
    jr z  , _eh_expire
    push bc
    push ix
    ld a  , #2
    ld e  , #-1
    call player_add_skills_values_asm
    call set_damage_cooldown
    pop ix
    pop bc
_eh_expire:
    ld a  , 0(ix)
    ld 0(ix) , #0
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
    call z , detonate_mine_at_asm
    pop ix
    pop bc
_next_eh_update:
    ld de , #HAZARD_STRIDE
    add ix , de
    dec b
    jp nz , _loop_eh_update
ret

draw_enemy_hazards_asm::
    ld b  , #MAX_ENEMY_HAZARDS
    ld ix , #enemy_hazards
_loop_eh_draw:
    ld a  , 0(ix)
    or a
    jr z , _next_eh_draw
    push bc
    push ix
    cp #1
    jr nz , _draw_eh_mine
    push ix
    pop hl
    ld de , #4
    add hl , de
    ld de , #enemy_bullet_sprite
    call draw_entity_asm
    jr _eh_draw_done
_draw_eh_mine:
    ld a  , 3(ix)
    cp #25
    jr nc , _draw_eh_mine_sprite
    and #2
    jr z , _draw_eh_mine_sprite
    push ix
    pop hl
    ld de , #4
    add hl , de
    call clean_last_position_entity
    jr _eh_draw_done
_draw_eh_mine_sprite:
    ld c  , 4(ix)
    ld b  , 7(ix)
    ld e  , #2
    ld d  , #8
    ld hl , #TradamsMina_0
    call draw_sprite_masked_at_asm
_eh_draw_done:
    pop ix
    pop bc
_next_eh_draw:
    ld de , #HAZARD_STRIDE
    add ix , de
    dec b
    jp nz , _loop_eh_draw
ret

;;===============================================================================
;; ACTIVE PLAYER MINES POOL
;;===============================================================================
reset_player_mines_asm::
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

spawn_player_mine_asm::
    ld b  , #MAX_PLAYER_MINES
    ld hl , #player_mines
_loop_find_pm:
    ld a  , (hl)
    or a
    jr z , _pm_slot_found
    ld de , #MINE_STRIDE
    add hl , de
    djnz _loop_find_pm
    xor a
    ret
_pm_slot_found:
    push hl
    pop ix
    ld iy , #player_position
    ld 0(ix) , #1
    ld 1(ix) , #60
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

update_player_mines_asm::
    ld b  , #MAX_PLAYER_MINES
    ld ix , #player_mines
_loop_pm_update:
    ld a  , 0(ix)
    or a
    jr z , _next_pm_update
    dec 1(ix)
    jr z , _detonate_pm
    push bc
    push ix
    push ix
    pop hl
    inc hl
    inc hl
    push hl
    pop iy
    call mine_check_enemy_contact_asm
    pop ix
    pop bc
    or a
    jr z , _next_pm_update
_detonate_pm:
    ld 0(ix) , #0
    push bc
    push ix
    push ix
    pop hl
    inc hl
    inc hl
    push hl
    call clean_last_position_entity
    pop iy
    call detonate_mine_at_asm
    pop ix
    pop bc
_next_pm_update:
    ld de , #MINE_STRIDE
    add ix , de
    dec b
    jp nz , _loop_pm_update
ret

draw_player_mines_asm::
    ld b  , #MAX_PLAYER_MINES
    ld ix , #player_mines
_loop_pm_draw:
    ld a  , 0(ix)
    or a
    jr z , _next_pm_draw
    push bc
    push ix
    ld a  , 1(ix)
    cp #20
    jr nc , _draw_pm_sprite
    and #2
    jr z , _draw_pm_sprite
    push ix
    pop hl
    inc hl
    inc hl
    call clean_last_position_entity
    jr _pm_draw_done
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
    dec b
    jp nz , _loop_pm_draw
ret

;;===============================================================================
;; DRAW_FRONT_MINES_ASM (Redraw mines positioned in front of any enemy)
;;===============================================================================
draw_front_mines_asm::
    ld b  , #MAX_ENEMY_HAZARDS
    ld ix , #enemy_hazards
_loop_fm_eh:
    ld a  , 0(ix)
    cp #2
    jr nz , _next_fm_eh
    ld a  , 3(ix)
    cp #25
    jr nc , _chk_fm_eh
    and #2
    jr nz , _next_fm_eh
_chk_fm_eh:
    push bc
    push ix
    ld a  , 7(ix)
    call is_mine_in_front_of_enemy_asm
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
    ld b  , #MAX_PLAYER_MINES
    ld ix , #player_mines
_loop_fm_pm:
    ld a  , 0(ix)
    or a
    jr z  , _next_fm_pm
    ld a  , 1(ix)
    cp #20
    jr nc , _chk_fm_pm
    and #2
    jr nz , _next_fm_pm
_chk_fm_pm:
    push bc
    push ix
    ld a  , 5(ix)
    call is_mine_in_front_of_enemy_asm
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

;;===============================================================================
;; DETONATE MINE AT ASM (BLAST FX + DAMAGE ALL ENEMIES & PLAYER IN RADIUS)
;; Input: IY = mine TEntity (preserves IY)
;;===============================================================================
detonate_mine_at_asm:
    push iy
    call start_blast_fx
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
    ld a  , #2
    ld e  , #-2
    call player_add_skills_values_asm
    call set_damage_cooldown
    pop iy
ret

;;===============================================================================
;; BLAST RADIUS VISUAL FX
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

update_blast_fx_asm::
    ld hl , #blast_fx_timer
    ld a  , (hl)
    or a
    ret z
    dec (hl)
    ret nz
    ld a  , #0x00
    call render_blast_fx_boxes
    call draw_room_obstacles_asm
ret

start_blast_fx:
    ld hl , #blast_fx_timer
    ld a  , (hl)
    or a
    jr z , _sbf_new
    ld a  , #0x00
    call render_blast_fx_boxes
_sbf_new:
    ld hl , #blast_fx_x
    ld a  , 0(iy)
    ld (hl) , a
    ld hl , #blast_fx_y
    ld a  , 3(iy)
    ld (hl) , a
    ld hl , #blast_fx_timer
    ld (hl) , #10
    ld a  , #0xF2
    call render_blast_fx_boxes
ret

;; Input: A = fill byte (#0xFF draw, #0x00 erase)
render_blast_fx_boxes:
    ld hl , #blast_fx_x
    ld c  , (hl)
    ld hl , #blast_fx_y
    ld b  , (hl)
;; Input: C = base_x, B = base_y, A = fill_byte (#0x00, #0xF2, #0xFF)
;; Preserves: IX, IY
render_mine_octagon_asm:
    ld hl , #oct_color
    ld (hl) , a
    ld hl , #oct_base_x
    ld (hl) , c
    ld hl , #oct_base_y
    ld (hl) , b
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
    ld hl , #oct_base_x
    ld a  , (hl)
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
    ld hl , #oct_base_y
    ld a  , (hl)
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
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    pop bc
    ld hl , #oct_color
    ld a  , (hl)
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
    push bc
    push de
    push hl
    push ix
    push iy
    ;; Check enemy mines (enemy_hazards where active == 2)
    ld b  , #MAX_ENEMY_HAZARDS
    ld ix , #enemy_hazards
_loop_chk_eh_mine:
    ld a  , 0(ix)
    cp #2
    jr nz , _next_chk_eh_mine
    push bc
    push ix
    push iy
    push ix
    pop hl
    ld de , #4
    add hl , de
    push hl
    pop ix
    call collision_entities_asm
    pop iy
    pop ix
    pop bc
    or a
    jr nz , _mine_collided
_next_chk_eh_mine:
    ld de , #HAZARD_STRIDE
    add ix , de
    djnz _loop_chk_eh_mine
    ;; Check player mines (player_mines where active == 1)
    ld b  , #MAX_PLAYER_MINES
    ld ix , #player_mines
_loop_chk_pm_mine:
    ld a  , 0(ix)
    or a
    jr z  , _next_chk_pm_mine
    push bc
    push ix
    push iy
    push ix
    pop hl
    inc hl
    inc hl
    push hl
    pop ix
    call collision_entities_asm
    pop iy
    pop ix
    pop bc
    or a
    jr nz , _mine_collided
_next_chk_pm_mine:
    ld de , #MINE_STRIDE
    add ix , de
    djnz _loop_chk_pm_mine
    xor a
    jr _mine_chk_done
_mine_collided:
    ld a  , #1
    or a
_mine_chk_done:
    pop iy
    pop ix
    pop hl
    pop de
    pop bc
ret