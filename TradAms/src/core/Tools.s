.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

.include "src/constants.inc"

SCREEN_W_IT = SCREEN_W / #10
SCREEN_H_IT = SCREEN_H / #10

pvideomem          = #0xC000  ;; First byte of video memory
frame_redraw_dirty:: .db #1
player_dirty_after:: .db #0
floor_heal_needed:: .db #1	;; set when a cleaned rect touches floor decor
dirty_groups:: .db #0xFF        ;; Bit 0: special rooms, Bit 1: objects, Bit 2: enemies
MODE1_MASK_LUT_HI = #0x7F       ;; 256-byte aligned mask LUT at 0x7F00..0x7FFF
VRAM_ROW_LO_HI    = #0x98       ;; High-RAM VRAM row low bytes (0x9800..0x98C7)
VRAM_ROW_HI_HI    = #0x99       ;; High-RAM VRAM row high bytes (0x9900..0x99C7)
mask_lut_ready:: .db #0

.globl cpct_getScreenPtr_asm
.globl cpct_drawSprite_asm
.globl cpct_drawSolidBox_asm
.globl StringBuffer
.globl check_obstacle_collision_asm

.globl clear_entity_position
.globl mark_special_dirty_if_overlap_asm
.globl mark_objects_dirty_if_overlap_asm
.globl mark_enemies_dirty_if_overlap_asm
.globl player_position

.area _CODE 

;;===============================================================================
;;      TEntity      B1 X Position                  B2 Width
;;                   B3 X Last Position             
;;                   B4 Y Position                  B5 Height
;;                   B6 Y Last Position
;;===============================================================================
;;===============================================================================
;; FUNCTION MOVE_ENTITY_ASM
;;
;; Input parameters :  HL => Pointer to TEntity
;;                      B => X Movement
;;                      C => Y Movement
;;===============================================================================
move_entity_asm::
    ld d , #Max_screen_W    ;; D = MAX Screen Width
    ld e , #Min_screen_W    ;; E = MIN Screen Width
    call movement           ;; Calculate X Movement
    inc hl                  ;; Next Position HL (Width)
    inc hl                  ;; Next Position HL (X Last Position)
    inc hl                  ;; Next Position HL (Y Position)
    ld d , #Max_screen_H    ;; D = MAX Screen Height
    ld e , #Min_screen_H    ;; E = MIN Screen Height
    ld b , c                ;; B = C | TO PREPARE _Movement_ASM
    call movement           ;; Calculate Y Movement
ret
;;===============================================================================
;; FUNCTION MOVE_ENTITY_ASM
;;
;; Input parameters :  HL => Pointer to TEntity
;;                      B => Force Movement
;;                      D => Max Limit
;;                      E => Min Limit
;;===============================================================================
movement:
    ld a , b                ;; A = Mov(B)
    or a                    ;; Active Flags
    ret z                   ;; IF A = 0
    jp p , limit_max        ;; IF A > 0
    neg                     ;; A = |B| (requested steps)
    ld b , a                ;; B = requested steps
    ld a , (hl)             ;; A = Pos
    sub e                   ;; A = Pos - Min_Limit (margin)
    ret c                   ;; Already < Min_Limit
    ret z                   ;; Already == Min_Limit
    cp b                    ;; Compare margin with requested steps
    jr nc , _min_steps_ok
    ld b , a                ;; Clamp steps to available margin
_min_steps_ok:
    ld a , (hl)
    sub b
    ld (hl) , a
ret

limit_max:
    ld a , d                ;; A = Max_Limit
    inc hl                  ;; HL -> Width | Height
    sub (hl)                ;; A = Max_Limit - Size
    dec hl                  ;; HL -> Pos
    sub (hl)                ;; A = (Max_Limit - Size) - Pos (margin)
    ret c                   ;; Already past Max_Limit - Size
    ret z                   ;; Already at Max_Limit - Size
    cp b                    ;; Compare margin with requested steps
    jr nc , _max_steps_ok
    ld b , a                ;; Clamp steps to available margin
_max_steps_ok:
    ld a , (hl)
    add b
    ld (hl) , a
ret

;;===============================================================================
;; FUNCTION DRAW_ENTITY_ASM
;;
;; Input parameters :  HL => Pointer to TEntity
;;                     DE => Sprite Memory Pointer
;;===============================================================================
draw_entity_asm::
    push de                             ;; Save Memory Sprite Pointer
    push hl                             ;; Save pointer to Entity
    call clean_last_position_entity
    pop  hl                             ;; Recover Pointer to Entity
    call update_entity_position
    call position_entity                ;; Calculate Video Memory Position
    inc hl                              ;; Next Position Width
    ld c , (hl)                         ;; C = Width (HL)
    inc hl                              ;; Next Position X Last Position
    inc hl                              ;; Next Position Y 
    inc hl                              ;; Next Position Height
    ld b , (hl)                         ;; B = Height (HL)
    pop hl                              ;; Recover Memory Sprite Pointer
    call cpct_drawSprite_asm            ;; Draw Sprite            
ret
;;===============================================================================
;; FUNCTION CLEAN_LAST_POSITION_ENTITY
;;
;; Input parameters :  HL => Pointer to TEntity 
;;===============================================================================
clean_last_position_entity::
    call mark_floor_heal
    call mark_special_dirty_if_overlap_asm
    call mark_objects_dirty_if_overlap_asm
    call mark_enemies_dirty_if_overlap_asm
    call mark_player_dirty_if_overlap_asm
    inc hl              ;; Next Position Width
    ld c , (hl)         ;; C = Entity Width
    inc hl              ;; Next Position Last X Pos
    push bc             ;; Save BC
    call position_entity
    pop bc              ;; Recover BC
    inc hl              ;; Next Position X Pos
    inc hl              ;; next Position height
    ld b , (hl)         ;; B = Height Value
    ld a , #0x00        ;; A = Black Pixel
    call cpct_drawSolidBox_asm
ret

;;===============================================================================
;; MARK_PLAYER_DIRTY_IF_OVERLAP_ASM
;; Input: HL => cleaned TEntity (x,w,lx,y,h,ly). Sets player_dirty_after=1 if
;; the cleaned rect overlaps player_position (ignoring self-clean of player).
;; Preserves: AF, BC, DE, HL, IX, IY.
;;===============================================================================
mark_player_dirty_if_overlap_asm:
    push af
    push bc
    push de
    push hl
    ld de , #player_position
    ld a  , h
    cp d
    jr nz , _mpd_chk
    ld a  , l
    cp e
    jr z  , _mpd_done
_mpd_chk:
    inc hl
    ld a  , (hl)                    ;; w
    inc hl
    ld d  , (hl)                    ;; D = lx
    add d
    ld e  , a                       ;; E = lx + w
    inc hl
    inc hl
    ld a  , (hl)                    ;; h
    inc hl
    ld b  , (hl)                    ;; B = ly
    add b
    ld c  , a                       ;; C = ly + h

    ld hl , #player_position
    ld a  , (hl)                    ;; px
    cp e
    jr nc , _mpd_done
    inc hl
    add (hl)                        ;; px + pw
    dec hl
    cp d
    jr c  , _mpd_done
    jr z  , _mpd_done
    inc hl
    inc hl
    inc hl
    ld a  , (hl)                    ;; py
    cp c
    jr nc , _mpd_done
    inc hl
    add (hl)                        ;; py + ph
    cp b
    jr c  , _mpd_done
    jr z  , _mpd_done
    ld a  , #1
    ld (player_dirty_after) , a
_mpd_done:
    pop hl
    pop de
    pop bc
    pop af
ret

;;===============================================================================
;; FUNCTION CHECK_FLOOR_DECOR_OVERLAP_ASM
;; Input: HL => TEntity (x,w,lx,y,h,ly). Output: A != 0 (NZ) if floor decor touched.
;; Preserves: BC, DE, HL, IX, IY and floor_heal_needed.
;;===============================================================================
check_floor_decor_overlap_asm::
    push bc
    ld a  , (floor_heal_needed)
    ld b  , a
    xor a
    ld (floor_heal_needed) , a
    call mark_floor_heal
    ld a  , (floor_heal_needed)
    ld c  , a
    ld a  , b
    ld (floor_heal_needed) , a
    ld a  , c
    pop bc
    or a
ret
;;===============================================================================
;; FUNCTION MARK_FLOOR_HEAL (per-piece rect overlap, preserves all registers)
;; Input: HL => TEntity (x,w,lx,y,h,ly). Sets one bit per decoration piece touched.
;;===============================================================================
mark_floor_heal:
    push af
    push bc
    push de
    push hl
    inc hl
    ld  a , (hl)         ;; width
    inc hl
    ld  d , (hl)         ;; D = lx
    add d
    ld  e , a            ;; E = lx + width
    inc hl
    inc hl
    inc hl
    ld  b , (hl)         ;; B = ly
    dec hl
    ld  a , (hl)         ;; height
    inc hl
    add b
    ld  c , a            ;; C = ly + height
    ld  a , #6
    cp  e
    jr  nc , _mfh_n0
    ld  a , d
    cp  #10
    jr  nc , _mfh_n0
    ld  a , #44
    cp  c
    jr  nc , _mfh_n0
    ld  a , b
    cp  #52
    jr  nc , _mfh_n0
    ld  a , (floor_heal_needed)
    or  #1
    ld  (floor_heal_needed) , a
_mfh_n0:
    ld  a , #70
    cp  e
    jr  nc , _mfh_n1
    ld  a , d
    cp  #74
    jr  nc , _mfh_n1
    ld  a , #44
    cp  c
    jr  nc , _mfh_n1
    ld  a , b
    cp  #52
    jr  nc , _mfh_n1
    ld  a , (floor_heal_needed)
    or  #2
    ld  (floor_heal_needed) , a
_mfh_n1:
    ld  a , #6
    cp  e
    jr  nc , _mfh_n2
    ld  a , d
    cp  #10
    jr  nc , _mfh_n2
    ld  a , #170
    cp  c
    jr  nc , _mfh_n2
    ld  a , b
    cp  #178
    jr  nc , _mfh_n2
    ld  a , (floor_heal_needed)
    or  #4
    ld  (floor_heal_needed) , a
_mfh_n2:
    ld  a , #70
    cp  e
    jr  nc , _mfh_n3
    ld  a , d
    cp  #74
    jr  nc , _mfh_n3
    ld  a , #170
    cp  c
    jr  nc , _mfh_n3
    ld  a , b
    cp  #178
    jr  nc , _mfh_n3
    ld  a , (floor_heal_needed)
    or  #8
    ld  (floor_heal_needed) , a
_mfh_n3:
    ld  a , #10
    cp  e
    jr  nc , _mfh_n4
    ld  a , d
    cp  #20
    jr  nc , _mfh_n4
    ld  a , #108
    cp  c
    jr  nc , _mfh_n4
    ld  a , b
    cp  #109
    jr  nc , _mfh_n4
    ld  a , (floor_heal_needed)
    or  #16
    ld  (floor_heal_needed) , a
_mfh_n4:
    ld  a , #60
    cp  e
    jr  nc , _mfh_n5
    ld  a , d
    cp  #70
    jr  nc , _mfh_n5
    ld  a , #108
    cp  c
    jr  nc , _mfh_n5
    ld  a , b
    cp  #109
    jr  nc , _mfh_n5
    ld  a , (floor_heal_needed)
    or  #16
    ld  (floor_heal_needed) , a
_mfh_n5:
    ld  a , #39
    cp  e
    jr  nc , _mfh_n6
    ld  a , d
    cp  #40
    jr  nc , _mfh_n6
    ld  a , #46
    cp  c
    jr  nc , _mfh_n6
    ld  a , b
    cp  #60
    jr  nc , _mfh_n6
    ld  a , (floor_heal_needed)
    or  #32
    ld  (floor_heal_needed) , a
_mfh_n6:
    ld  a , #39
    cp  e
    jr  nc , _mfh_n7
    ld  a , d
    cp  #40
    jr  nc , _mfh_n7
    ld  a , #154
    cp  c
    jr  nc , _mfh_n7
    ld  a , b
    cp  #168
    jr  nc , _mfh_n7
    ld  a , (floor_heal_needed)
    or  #32
    ld  (floor_heal_needed) , a
_mfh_n7:
    ld  a , #35
    cp  e
    jr  nc , _mfh_n8
    ld  a , d
    cp  #45
    jr  nc , _mfh_n8
    ld  a , #86
    cp  c
    jr  nc , _mfh_n8
    ld  a , b
    cp  #114
    jr  nc , _mfh_n8
    ld  a , (floor_heal_needed)
    or  #64
    ld  (floor_heal_needed) , a
_mfh_n8:
    pop hl
    pop de
    pop bc
    pop af
ret
;;===============================================================================
;; FUNCTION POSITION_ENTITY
;;
;; Input parameters :  HL => Pointer to TEntity (Positions => X Pos OR X LPos)
;; Return Values: DE => Position Value (X , Y)   
;;===============================================================================
position_entity:
    push hl                         ;; Save Entity Pointer
    ld c , (hl)                     ;; C  = X Pos || X LPos

    inc hl                          ;; Next Position HL (Width || Y Pos)
    inc hl                          ;; Next Position HL (X LPos || Height)
    inc hl                          ;; Next Position HL (Y Pos || Y LPos)

    ld b , (hl)                     ;; B  = Y Pos || Y LPos
    call fast_get_screen_ptr_asm    ;; HL = Screen Pointer to (X, Y) byte
    ex  de , hl                     ;; Exchange Values DE <-> HL
    pop hl                          ;; Recover Entity Pointer

ret
;;============================================================
;;  FUNCTION CHECK_SPRITE_DRAW
;;
;;  Input Parameters: HL = Position Entity
;; Output Parameters:  F = Active Flag Z
;;============================================================
check_sprite_draw::
	ld  a , (hl)				;; A = X Pos
	inc hl 						;; Next Position Width Value
	inc hl 						;; Next Position X Last Pos
	cp (hl)						;; Compare
	ret nz                      ;; Return IF A == 0
	inc hl 						;; Next Position Y Pos
	ld a , (hl)					;; A = Y Pos
	inc hl 						;; Next Position Height
	inc hl 						;; Next Position Y Last Pos
	cp (hl)						;; Compare
ret  						
;;===============================================================================
;; FUNCTION UPDATE_ENTITY_POSITION
;;
;; Input parameters :  HL => Pointer to TEntity            
;;===============================================================================
update_entity_position::
    push hl                     ;; Save Entity Pointer
    ld a , (hl)                 ;; A = X Pos
    inc hl                      ;; Next Position HL (Width)
    inc hl                      ;; Next Position HL (X LPos)
    ld (hl) , a                 ;; HL(X LPos) = X Pos
    inc hl                      ;; Next Position HL (Y Pos)
    ld a , (hl)                 ;; A = Y Pos
    inc hl                      ;; Next Position HL (Height)
    inc hl                      ;; Next Position HL (Y LPos)
    ld (hl) , a                 ;; HL(Y LPos) = Y Pos
    pop hl                      ;; Recover Entity Pointer
ret
;;===============================================================================
;;      TEntity      B1 X Position                  B2 Width
;;                   B3 X Last Position             
;;                   B4 Y Position                  B5 Height
;;                   B6 Y Last Position
;;===============================================================================
;;===============================================================================
;; FUNCTION COLLISION_ENTITIES_ASM
;;
;; Input parameters :  IX => Pointer to First TEntity
;;                     IY => Pointer to Second TEntity
;; Return parameters:   A => A = 0 (No Collision) || A != 0 (Collision)            
;;===============================================================================
collision_entities_asm::
    call axis_collision
    inc ix                      ;; Next Position IX (Width)
    inc iy                      ;; Next Position IY (Width)
    inc ix                      ;; Next Position IX (X LPos)
    inc iy                      ;; Next Position IY (X LPos)
    inc ix                      ;; Next Position IX (Y Pos)
    inc iy                      ;; Next Position IY (Y Pos)
    or a                        ;; Active Flags
    jr nz , axis_collision      ;; IF A != 0 CHECK COLLISION
ret

axis_collision:
    ld a , (ix)         ;; First Entity X/Y Pos
    add 1(ix)           ;; A = X/Y Pos(A) + Width/Height(IX) 
    cp (iy)             ;; Unsigned compare with Second Entity X/Y Pos
    jr c , no_collision ;; No collision
    jr z , no_collision ;; No collision

    ;; Second Check

    ld a , (iy)         ;; Second Entity X/Y Pos 
    add 1(iy)           ;; A = X/Y Pos(A) + Width/Height(IY)
    cp (ix)             ;; Unsigned compare with First Entity X/Y Pos
    jr c , no_collision ;; No collision
    jr z , no_collision ;; No collision
    ld a , #1
ret

no_collision:
    ld a , #0
ret
;;===============================================================================
;; FUNCTION SIMPLE_LOOP_INC_HL
;;
;; Input parameters:   HL => Pointer to "Array"
;;                      A => Iterator
;; Return parameters:  HL => Specific position into Array
;;===============================================================================
simple_loop_inc_hl::
    ld  bc , #0             ;; BC = 0
    ld  c , a               ;; B = ITERATOR        
    add hl , bc             ;; HL = HL + BC
ret

;;===============================================================================
;; FUNCTION GET_INDEXED_PTR_ASM
;; Input: HL = array base, A = 8-bit offset | Output: HL = HL + A (preserves BC/DE/IX/IY)
;;===============================================================================
get_indexed_ptr_asm::
    add l
    ld l , a
    ret nc
    inc h
ret

;;===============================================================================
;; FUNCTION DRAW_SPRITE_AT_ASM
;; Input: HL = sprite pointer, B = Y, C = X, D = height, E = width
;;===============================================================================
draw_sprite_at_asm::
    push de
    push hl
    call fast_get_screen_ptr_asm
    ex de , hl
    pop hl
    pop bc
    call cpct_drawSprite_asm
ret

;;===============================================================================
;; FUNCTION MOVE_ENTITY_SAFE_ASM
;; Input: HL = TEntity, B = dx, C = dy
;; Output: IY = TEntity, A = 1 (NZ) if obstacle hit & reverted, 0 (Z) otherwise
;;===============================================================================
move_entity_safe_asm::
    push hl
    call move_entity_asm
    pop iy
    call check_obstacle_collision_asm
    or a
    ret z
    ld a , 2(iy)
    ld 0(iy) , a
    ld a , 5(iy)
    ld 3(iy) , a
    ld a , #1
    or a
ret
;;===============================================================================
;; FUNCTION INT_TO_STRING_ASM
;;
;; Input parameters:   HL => Pointer to INT
;; Return parameters:  HL => Pointer to Generated String
;;===============================================================================
first_number = #27

int_to_string_asm::
    ld a , (hl)                     ;; E = INT(HL)
    ld hl , #0
    ld l , a                
    ld c , #0x0A                    ;; C = Division Value
    call Bit_division
    ld ix , #StringBuffer           ;; HL = Pointer to String Value
    ld a , l                        ;;  A = Result of Division
    add #first_number               ;;  A += First Number of Charset
    ld (ix) , a                     ;; First String Value
    ld a , h                        ;;  A = Division MOD
    add #first_number               ;;  A += First Number of Charset
    ld 1(ix) , a                     ;; Second String Value
    ld hl , #StringBuffer
ret
;;===============================================================================
;; FUNCTION Bit_division - (http://www.cpcwiki.eu/index.php/Programming:Integer_Division)
;;
;; Input parameters:   HL = Value 1 && C = Value 2
;; Return parameters:  H  = Value 1 MOD Value 2 && L = Value 1 / 2
;;===============================================================================
Bit_division:
        LD B , #8
Div_Next:
        ADD     HL,HL
        LD      A,H
        SUB     C
        JR      C,Div_NXTB
        LD      H,A
        INC     L
Div_NXTB:
        DJNZ    Div_Next
RET
;;=======================================================================================
;; FUNCTION CLEAR_SCREEN_ASM
;;=======================================================================================
clear_screen_asm::
    ld ix , #clear_entity_position
    ld 0(ix) , #0
    ld 2(ix) , #0
    ld 3(ix) , #0
    ld 5(ix) , #0
    ld c , #SCREEN_H_IT                 ;; Number of H iterations
_h_loop:
    ld b , #SCREEN_W_IT                 ;; Number of W iteratios
_w_loop:
    push bc                             ;; Save BC Values ---------(0)
    ld hl , #clear_entity_position      ;; HL = Clear Entity Pos
    call clean_last_position_entity     ;; 
    ld hl , #clear_entity_position
    ld  b , #20
    ld  c , #0
    call clear_entity_move_asm
    pop bc 
    djnz _w_loop
    push bc 
    ld hl , #clear_entity_position
    ld (hl), #0
    ld   c , #20
    ld   b , #0
    call clear_entity_move_asm
    pop bc 
    dec c 
    jr nz , _h_loop
ret
;;===============================================================================
;; FUNCTION CLEAR_ENTITY_MOVE_ASM
;;
;; Input parameters :  HL => Pointer to Clear TEntity
;;                      B => X Movement
;;                      C => Y Movement
;;===============================================================================
clear_entity_move_asm::
    push hl
    ld d , #SCREEN_W        ;; D = MAX Screen Width
    ld e , #0               ;; E = MIN Screen Width
    call movement_entity_clear           ;; Calculate X Movement
    inc hl                  ;; Next Position HL (Width)
    inc hl                  ;; Next Position HL (X Last Position)
    inc hl                  ;; Next Position HL (Y Position)
    ld d , #SCREEN_H        ;; D = MAX Screen Height
    ld e , #0               ;; E = MIN Screen Height
    ld b , c                ;; B = C | TO PREPARE _Movement_ASM
    call movement_entity_clear           ;; Calculate Y Movement
    pop hl 
    call update_entity_position
ret
;;===============================================================================
;; FUNCTION MOVE_ENTITY_CLEAR_ASM
;;
;; Input parameters :  HL => Pointer to TEntity
;;                      B => Force Movement
;;                      D => Max Limit
;;                      E => Min Limit
;;===============================================================================
movement_entity_clear:
    ld a , b                ;; A = Mov(B)
    or a                    ;; Active de Flags
    ret z                   ;; IF A = 0
    jp p , limit_clear_max  ;; IF A < 0
    neg                     ;; Negate A
    ld b , a                ;; B = -A
    ld a , (hl)             ;; A = Pos(HL)
    sub e                   ;; A = Pos(HL) - Min_Limit(E)
limit_min_clear_bucle:
    ret z                   ;; IF A = 0
    dec (hl)                ;; (HL)Pos = (HL)Pos--
    dec a                   ;; A = A--
    djnz limit_min_clear_bucle    ;; IF B !=0
ret

limit_clear_max:
    ld a , (hl)             ;; A = Pos(HL)
    inc hl                  ;; Next Position HL (Width | Height)
    add (hl)                ;; A = Pos(A) + (Width | Height)(HL)
    dec hl                  ;; Previous Position HL (Pos X | Pos Y)
    sub d                   ;; A = Pos(A) + (Width | Height)(HL) - Limit Max(D)
limit_clear_max_bucle:
    ret z                   ;; IF A = 0
    inc (hl)                ;; (HL)Pos = (HL)Pos++
    dec a                   ;; A = A--
    djnz limit_clear_max_bucle    ;; IF B !=0
ret

;;===============================================================================
;; FUNCTION DRAW_MERGED_BOX_ASM (Mode 1 bit-level merge: background-only FX)
;; Input: DE = video mem ptr, A = fill byte, C = width (bytes), B = height (lines)
;; Preserves: IX, IY
;;===============================================================================
draw_merged_box_asm::
    ex de , hl              ;; HL = screen ptr
    ld d  , a               ;; D = fill_byte
_dmb_row_loop:
    push bc                 ;; Save B = height, C = width
    push hl                 ;; Save start-of-row video ptr
    ld b  , c               ;; B = width counter
_dmb_col_loop:
    ld a  , (hl)            ;; A = screen byte S
    ld e  , a               ;; E = S
    rrca
    rrca
    rrca
    rrca                    ;; A = ror4(S)
    or e                    ;; A = mask = S | ror4(S)
    cpl                     ;; A = ~mask (1s only in black pixels)
    and d                   ;; A = (~mask) & fill_byte
    or e                    ;; A = S | ((~mask) & fill_byte)
    ld (hl) , a
    inc hl
    djnz _dmb_col_loop
    pop hl                  ;; Restore start-of-row video ptr
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dmb_next_row
    push de                 ;; Preserve D = fill_byte
    ld de , #0xC050
    add hl , de
    pop de
_dmb_next_row:
    pop bc                  ;; Restore B = remaining height, C = width
    djnz _dmb_row_loop
ret

;;===============================================================================
;; FUNCTION INIT_MASK_LUT_ASM
;; Builds 256-byte Mode-1 transparent-black mask LUT at 0x7F00..0x7FFF.
;; Preserves: AF, BC, DE, HL, IX, IY
;;===============================================================================
init_mask_lut_asm::
    push af
    push bc
    push de
    push hl
    ld hl , #0x7F00
_iml_loop:
    ld a  , l
    ld c  , a
    rrca
    rrca
    rrca
    rrca
    or c
    cpl
    ld (hl) , a
    inc l
    jr nz , _iml_loop
    ;; Build 200-entry High-RAM VRAM row LUT at 0x9800..0x98C7 (lo) & 0x9900..0x99C7 (hi)
    ;; Direct CPC Mode-1 address stepping (~4,500T vs ~56,000T via cpct_getScreenPtr_asm)
    ld hl , #0xC000
    ld de , #VRAM_ROW_LO_HI * 256
    ld c  , #200
_ivl_loop:
    ld a  , l
    ld (de) , a
    inc d
    ld a  , h
    ld (de) , a
    dec d
    inc e
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _ivl_next
    push de
    ld de , #0xC050
    add hl , de
    pop de
_ivl_next:
    dec c
    jr nz , _ivl_loop
    ld a  , #1
    ld (mask_lut_ready) , a
    pop hl
    pop de
    pop bc
    pop af
ret

;;===============================================================================
;; FAST_GET_SCREEN_PTR_ASM (O(1) High-RAM LUT lookup: ~58T vs ~230T)
;; Input: B = Y (0..199), C = X (0..79) | Output: HL = VRAM ptr
;; Preserves: DE, IX, IY
;;===============================================================================
fast_get_screen_ptr_asm::
    ld a  , (mask_lut_ready)
    or a
    jr z  , _fgsp_fallback
    ld h  , #VRAM_ROW_LO_HI
    ld l  , b
    ld a  , (hl)
    inc h
    ld h  , (hl)
    add c
    ld l  , a
    ret nc
    inc h
ret
_fgsp_fallback:
    ld de , #0xC000
    jp cpct_getScreenPtr_asm

;;===============================================================================
;; FUNCTION DRAW_SPRITE_MASKED_AT_ASM (Mode 1 transparent-black sprite blit)
;; Input: C = x, B = y, E = width (bytes), D = height (lines), HL = sprite ptr
;; Preserves: IX, IY
;;===============================================================================
draw_sprite_masked_at_asm::
    ld a  , (mask_lut_ready)
    or a
    call z , init_mask_lut_asm
    push de
    push hl
    call fast_get_screen_ptr_asm
    pop de
    pop bc
    ld a  , c
    cp #4
    jr z  , _dsm_row_exact4
    and #3
    jp nz , _dsm_row_generic
    jr _dsm_row_4
_dsm_row_exact4:
    ld a  , b
    push bc
    push hl
    ld b  , #MODE1_MASK_LUT_HI
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme_1:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme_2
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme_2:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsme_3
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsme_3:
    pop hl
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsme_next
    push de
    ld de , #0xC050
    add hl , de
    pop de
_dsme_next:
    pop bc
    djnz _dsm_row_exact4
ret

_dsm_row_4:
    push bc
    push hl
    ld a  , c
    rrca
    rrca
    ld b  , #MODE1_MASK_LUT_HI
_dsm4_grp:
    push af
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_0
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_0:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_1
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_1:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_2
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_2:
    inc hl
    ld a  , (de)
    inc de
    or a
    jr z  , _dsm4_3
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsm4_3:
    inc hl
    pop af
    dec a
    jr nz , _dsm4_grp
    pop hl
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsm4_next
    push de
    ld de , #0xC050
    add hl , de
    pop de
_dsm4_next:
    pop bc
    djnz _dsm_row_4
ret

_dsm_row_generic:
    push bc
    push hl
    ld a  , c
    ld b  , #MODE1_MASK_LUT_HI
_dsmg_col:
    push af
    ld a  , (de)
    inc de
    or a
    jr z  , _dsmg_skip
    ld c  , a
    ld a  , (bc)
    and (hl)
    or c
    ld (hl) , a
_dsmg_skip:
    inc hl
    pop af
    dec a
    jr nz , _dsmg_col
    pop hl
    ld a  , h
    add #0x08
    ld h  , a
    jr nc , _dsmg_next
    push de
    ld de , #0xC050
    add hl , de
    pop de
_dsmg_next:
    pop bc
    djnz _dsm_row_generic
ret
