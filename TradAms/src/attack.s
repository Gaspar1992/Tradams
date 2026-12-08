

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
.globl cpct_getScreenPtr_asm
.globl cpct_drawSprite_asm

Min_screen_W       = #4                     ;; Min Width of the screen (bytes)
Max_screen_W       = #80 - Min_screen_W     ;; Max Width of the screen (bytes)
Min_screen_H       = #32 + #8               ;; Min Height of the screen (pixels)
Max_screen_H       = #200 - #16             ;; Max Height of the screen (pixels)


bullet_sprite: .db #0x46, #0x26

bullet_width = #1
bullet_height = #2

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
defineEntityAttack k , 0 , 0 , 0 , 0 , 0   ;; 11
defineEntityAttack l , 0 , 0 , 0 , 0 , 0   ;; 12
defineEntityAttack m , 0 , 0 , 0 , 0 , 0   ;; 13
defineEntityAttack n , 0 , 0 , 0 , 0 , 0   ;; 14
defineEntityAttack o , 0 , 0 , 0 , 0 , 0   ;; 15
defineEntityAttack p , 0 , 0 , 0 , 0 , 0   ;; 16
defineEntityAttack q , 0 , 0 , 0 , 0 , 0   ;; 17
defineEntityAttack r , 0 , 0 , 0 , 0 , 0   ;; 18
defineEntityAttack s , 0 , 0 , 0 , 0 , 0   ;; 19
defineEntityAttack t , 0 , 0 , 0 , 0 , 0   ;; 20
defineEntityAttack u , 0 , 0 , 0 , 0 , 0   ;; 21
defineEntityAttack v , 0 , 0 , 0 , 0 , 0   ;; 22
defineEntityAttack w , 0 , 0 , 0 , 0 , 0   ;; 23
defineEntityAttack x , 0 , 0 , 0 , 0 , 0   ;; 24
defineEntityAttack y , 0 , 0 , 0 , 0 , 0   ;; 25
defineEntityAttack z , 0 , 0 , 0 , 0 , 0   ;; 26
defineEntityAttack aa , 0 , 0 , 0 , 0 , 0  ;; 27
defineEntityAttack ab , 0 , 0 , 0 , 0 , 0  ;; 28
defineEntityAttack ac , 0 , 0 , 0 , 0 , 0  ;; 29
defineEntityAttack ad , 0 , 0 , 0 , 0 , 0  ;; 30

max_attack_into_screen = 30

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
    ld 8(ix) , #2
    ld a , 1(iy)
    dec a
    srl a
    add 0(iy)
    ld 4(ix) , a
    ld 6(ix) , a
    ld a , 4(iy)
    sub #2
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
    jr z , _eh_expire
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
    jr z , _eh_expire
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
    push bc
    push ix
    ld a  , #2
    ld e  , #-1
    call player_add_skills_values_asm
    call set_damage_cooldown
    pop ix
    pop bc
_eh_expire:
    ld 0(ix) , #0
    push bc
    push ix
    push ix
    pop hl
    ld de , #4
    add hl , de
    call clean_last_position_entity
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
    ld de , #bullet_sprite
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
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    ld hl , #TradamsMina_0
    ld c  , #2
    ld b  , #8
    call cpct_drawSprite_asm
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
    call mine_explode_damage_asm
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
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    ld hl , #TradamsMina_0
    ld c  , #2
    ld b  , #8
    call cpct_drawSprite_asm
_pm_draw_done:
    pop ix
    pop bc
_next_pm_draw:
    ld de , #MINE_STRIDE
    add ix , de
    dec b
    jp nz , _loop_pm_draw
ret