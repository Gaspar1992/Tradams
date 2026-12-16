;; ============================================================================
;; sms.s - Bitmap Font, Sentence Renderer & UI Screen Layouts
;;
;; Responsibilities:
;;   - Defines the 1x6-pixel bitmap charset (CharSet: A-Z, 0-9, punctuation)
;;     and all 99-terminated UI string tables.
;;   - Renders and clears character-index sentences at Sentences_values
;;     coordinates (draw_sentence) and draws 3D-beveled keycaps (draw_keycap_asm).
;;   - Renders menu, codes-entry, initial-room controls, pause (+ minimap),
;;     game-over, victory, and level-transition screens.
;; ============================================================================

.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

Chars_Width  = #1   ;; Charset Width (Bytes)
Chars_Height = #6   ;; Charset height (Pixels)

pvideomem    = #0xC000  ;; First byte of video memory

Sentences_values::
    .db initial_main_text_pos_x;; X Pos
    .db initial_main_text_pos_y;; Y Pos
    .db 0                      ;; Num Setence

First_sentence_x_pos: .db #0

initial_main_text_pos_x = #34
initial_main_text_pos_y = #100

game_instruction_text_pos_x = #10
game_instruction_text_pos_y = #120

pause_text_pos_x     = #34
pause_text_pos_y     = #46
gameover_text_pos_x  = #35
gameover_text_pos_y  = #72
gameover_sub_pos_x   = #33
gameover_sub_pos_y   = #110
level_text_pos_x     = #36
level_text_pos_y     = #92



CharSet::
        Char_A:     .db #0x06,#0x09,#0x09,#0x0f,#0x09,#0x09 ;; 1
        Char_B:     .db #0x0e,#0x09,#0x0a,#0x09,#0x09,#0x0e ;; 2
        Char_C:     .db #0x07,#0x08,#0x08,#0x08,#0x08,#0x07 ;; 3
        Char_D:     .db #0x0e,#0x09,#0x09,#0x09,#0x09,#0x0e ;; 4
        Char_E:     .db #0x0f,#0x08,#0x0e,#0x08,#0x08,#0x0f ;; 5
        Char_F:     .db #0x0f,#0x08,#0x0e,#0x08,#0x08,#0x08 ;; 6
        Char_G:     .db #0x07,#0x08,#0x0a,#0x09,#0x09,#0x06 ;; 7
        Char_H:     .db #0x09,#0x09,#0x0f,#0x09,#0x09,#0x09 ;; 8
        Char_I:     .db #0x0f,#0x0f,#0x06,#0x06,#0x0f,#0x0f ;; 9
        Char_J:     .db #0x0f,#0x02,#0x02,#0x02,#0x0a,#0x06 ;; 10
        Char_K:     .db #0x09,#0x0a,#0x0e,#0x0c,#0x0a,#0x09 ;; 11
        Char_L:     .db #0x08,#0x08,#0x08,#0x08,#0x08,#0x0f ;; 12
        Char_M:     .db #0x09,#0x0f,#0x09,#0x09,#0x09,#0x09 ;; 13
        Char_N:     .db #0x09,#0x0d,#0x0d,#0x0b,#0x0b,#0x09 ;; 14
        Char_O:     .db #0x06,#0x09,#0x09,#0x09,#0x09,#0x06 ;; 15
        Char_P:     .db #0x0e,#0x09,#0x09,#0x0e,#0x08,#0x08 ;; 16
        Char_Q:     .db #0x06,#0x09,#0x09,#0x09,#0x0a,#0x05 ;; 17
        Char_R:     .db #0x0e,#0x09,#0x09,#0x0e,#0x0a,#0x09 ;; 18
        Char_S:     .db #0x07,#0x08,#0x08,#0x06,#0x01,#0x0e ;; 19
        Char_T:     .db #0x0f,#0x0f,#0x06,#0x06,#0x06,#0x06 ;; 20
        Char_U:     .db #0x09,#0x09,#0x09,#0x09,#0x09,#0x06 ;; 21
        Char_V:     .db #0x09,#0x09,#0x06,#0x06,#0x02,#0x02 ;; 22
        Char_W:     .db #0x09,#0x09,#0x09,#0x0b,#0x0b,#0x06 ;; 23
        Char_X:     .db #0x09,#0x0f,#0x06,#0x06,#0x0f,#0x09 ;; 24
        Char_Y:     .db #0x09,#0x09,#0x06,#0x06,#0x06,#0x06 ;; 25
        Char_Z:     .db #0x0f,#0x01,#0x02,#0x04,#0x08,#0x0f ;; 26
        Char_0:     .db #0x06,#0x09,#0x09,#0x09,#0x09,#0x06 ;; 27
        Char_1:     .db #0x02,#0x06,#0x0e,#0x02,#0x02,#0x0f ;; 28
        Char_2:     .db #0x06,#0x09,#0x01,#0x02,#0x04,#0x0f ;; 29
        Char_3:     .db #0x0e,#0x01,#0x0e,#0x01,#0x01,#0x0e ;; 30
        Char_4:     .db #0x09,#0x09,#0x0f,#0x01,#0x01,#0x01 ;; 31
        Char_5:     .db #0x07,#0x08,#0x08,#0x0e,#0x01,#0x0f ;; 32
        Char_6:     .db #0x07,#0x08,#0x08,#0x0f,#0x09,#0x0f ;; 33
        Char_7:     .db #0x0f,#0x01,#0x01,#0x01,#0x01,#0x01 ;; 34
        Char_8:     .db #0x0f,#0x09,#0x0f,#0x09,#0x09,#0x0f ;; 35
        Char_9:     .db #0x0f,#0x09,#0x0f,#0x01,#0x01,#0x01 ;; 36
        Char_Point: .db #0x00,#0x00,#0x00,#0x00,#0x06,#0x06 ;; 37
        Char_EX:    .db #0x06,#0x06,#0x06,#0x06,#0x00,#0x06 ;; 38
        Char_QU:    .db #0x06,#0x09,#0x02,#0x02,#0x00,#0x02 ;; 39


                ;;   N    E   W    _   G   A   M    E   FN
    New_Game:    .db 14 , 5 , 23 , 0 , 7 , 1 , 13 , 5 , 99
                ;;   G   A   M    E   _   P    A   U    S    E   D   FN
    Game_Paused: .db 7 , 1 , 13 , 5 , 0 , 16 , 1 , 21 , 19 , 5 , 4 , 99
    Pause_Map_Label: .db 13 , 1 , 16 , 99
                ;;   C   O    N    T    I   N    U    E   FN
    Continue:    .db 3 , 15 , 14 , 20 , 9 , 14 , 21 , 5 , 99 
                ;;   C   O    D   E   S
    Codes:       .db 3 , 15 , 4 , 5 , 19 , 99
                ;;   M    U    S    I   C   _   O    N    FN
    Music_ON:    .db 13 , 21 , 19 , 9 , 3 , 0 , 15 , 14 , 99
                ;;   M    U    S    I   C   _   O    F   F   FN
    Music_OFF:   .db 13 , 21 , 19 , 9 , 3 , 0 , 15 , 6 , 6 , 99
                ;;   W    .    U    P    _   _   S    .    D    O   W    N    _     
    Controlls:   .db 16 , 38 , 21 , 16 , 0 , 0 , 19 , 38 , 4 , 15 , 23 , 14 , 0
                ;;   _   A    .    L    E    F   T    _   _   D   .    R    I   G   H   T     
                 .db 0 , 1 , 37 , 12 ,  5 ,  6 , 20 , 0 , 0 , 4 , 39 , 18 , 9 , 7 , 8 , 20
                ;;   _   _    S    P    A    C   E    .   A   T    T    A   C   K    FN        
                 .db 0 , 0 , 19 , 16 ,  1 ,  3 , 5 , 39 , 1 , 20 , 20 , 1 , 3 , 11 , 99 
                ;;   P    R    E    S   S    _   A   N    Y    _   K    E   Y    FN
    Press_any:   .db 16 , 18 , 5 , 19 , 19 , 0 , 1 , 14 , 25 , 0 , 11 , 5 , 25 , 99
                ;;   W   A  S   D  _  M   O   V   E  _  _  S   P   A  C  E  _  S   H  O   O   T   FN
    Menu_Ctrl_1: .db 23, 1, 19, 4, 0, 13, 15, 22, 5, 0, 0, 19, 16, 1, 3, 5, 0, 19, 8, 15, 15, 20, 99
                ;;   M   _  M   I  N   E  _  _  E  S   C  _  P   A  U   S   E   FN
    Menu_Ctrl_2: .db 13, 0, 13, 9, 14, 5, 0, 0, 5, 19, 3, 0, 16, 1, 21, 19, 5, 99
    KEY_W:       .db 23 , 99
    KEY_A:       .db 1  , 99
    KEY_S:       .db 19 , 99
    KEY_D:       .db 4  , 99
    KEY_SPACE:   .db 19 , 16 , 1 , 3 , 5 , 99
    KEY_E:       .db 5  , 99
    KEY_ESC:     .db 5  , 19 , 3 , 99
    LBL_MOVE:    .db 13 , 15 , 22 , 5 , 99
    LBL_SHOOT:   .db 19 , 8  , 15 , 15 , 20 , 99
    LBL_MINE:    .db 13 , 9  , 14 , 5 , 99
    LBL_PAUSE:   .db 16 , 1  , 21 , 19 , 5 , 99
    KEY_C:       .db 3  , 99
    LBL_CODES:   .db 3  , 15 , 4  , 5  , 19 , 99
    Enter_Code:  .db 5  , 14 , 20 , 5  , 18 , 0  , 3 , 15 , 4 , 5 , 99
    Code_Help:   .db 18 , 5  , 20 , 0  , 15 , 11 , 0 , 0  , 5 , 19 , 3 , 0 , 2 , 1 , 3 , 11 , 99
    Code_Valid:  .db 3  , 15 , 4  , 5  , 0  , 15 , 11 , 99
    Code_Bad:    .db 9  , 14 , 22 , 1  , 12 , 9  , 4  , 99
                ;;   G   A   M    E   _   O    V    E   R    FN
    Game_Over:   .db 7 , 1 , 13 , 5 , 0 , 15 , 22 , 5 , 18 , 99
                ;;   R   U   N   _   C   O   M   P   L   E   T   E   FN
    Run_Complete: .db 18 , 21 , 14 , 0 , 3 , 15 , 13 , 16 , 12 , 5 , 20 , 5 , 99
                ;;   S   Y   S   T   E   M   _   F   R   E   E   FN
    System_Free:  .db 19 , 25 , 19 , 20 , 5 , 13 , 0 , 6 , 18 , 5 , 5 , 99
                ;;   T   I   E   R   _   U   N   L   O   C   K   E   D   FN
    Tier_Unlocked: .db 20 , 9 , 5 , 18 , 0 , 21 , 14 , 12 , 15 , 3 , 11 , 5 , 4 , 99
                ;;   L    E   V    E   L    _   FN
    Level_Text:  .db 12 , 5 , 22 , 5 , 12 , 0 , 99

    ;; BUFFER TO FUNCTION INT TO STRING
                        ;;   0    0    FN
    StringBuffer::      .db 27 , 27  , 99

Music:
    .dw Music_OFF , Music_ON

.globl cpct_getScreenPtr_asm
.globl cpct_drawSprite_asm
.globl Music_option
.globl cpct_drawSolidBox_asm
.globl int_to_string_asm
.globl actual_level
.globl actual_room
.globl generated_rooms
.globl NUMBER_OF_GENERATED_ROOMS
.globl cpct_getScreenPtr_asm
.globl cpct_drawSolidBox_asm
.globl run_rooms_cleared
.globl run_items_collected
.globl actual_level
.globl actual_room
.globl generated_rooms
.globl NUMBER_OF_GENERATED_ROOMS
.globl cpct_getScreenPtr_asm
.globl cpct_drawSolidBox_asm
.globl run_rooms_cleared
.globl run_items_collected

;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _CODE 

;;================================================================
;; DRAW_SENTENCE
;; Renders a 99-terminated character-index string starting at
;; Sentences_values (X, Y), advancing X by 2 bytes per glyph (0 = space).
;; Input:  HL = pointer to 99-terminated sentence
;; Output: None
;;================================================================
draw_sentence::
    ld ix , #First_sentence_x_pos    ;; First Sentence X Pos
    ld iy , #Sentences_values        ;; Sentence Values
    ld a , (iy)
    ld (ix) , a
_draw_sentence_loop:         
    ld a , (hl)                     ;; B = Number of Letter
    cp #99                          ;; IF A = 99
    ret z                           ;; FINISH SENTENCE
    push hl                         ;; SAVE HL POINTER
    or a                            ;; Active Flags
    jp z , space_char               ;; IF Char is a Space
    dec a                           ;; Decrement a
    jr z , next_action              ;; IF A = 0
    ld b , a                        ;; B = A
    xor a 
calculate_pos:
    add #Chars_Height   ;; A = A + Char Height
    djnz calculate_pos  ;; IF B = 0
next_action:
    ld bc , #0          ;; BC = 0
    ld c  , a           ;; C = A
    ld hl , #CharSet    ;; Pointer to Charset
    add hl , bc         ;; HL = Pos Pointer(HL) + Letter Pos(BC)
    call draw_letter    ;; Draw Letter
    pop hl              ;; Recover Sentence Pointer
    inc hl              ;; Next Char of Sentence
    jp _draw_sentence_loop    ;; Continue Loop to finish the Sentence

ret
;;================================================================
;; DRAW_LETTER
;; INPUT : HL = LETTER   
;; ==============================================================
draw_letter:
    push hl                     ;; Save Letter Pos
    ld de , #pvideomem          ;; Screen Start Position
    ld hl , #Sentences_values   ;; Pointer to Values
    ld c , (hl)                 ;; X Pos
    inc hl                      ;; Next Position (Y Pos)
    ld b , (hl)                 ;; Y Pos
    dec hl                      ;; Previous Position X Pos
    ld a , (hl)                 ;; A = Y Pos
    add #Chars_Width            ;; A = Y Pos + Char Width
    ;inc a                       ;; Give Space Between Chars
    ld (hl) , a                 ;; Update HL to next Position
    call cpct_getScreenPtr_asm  ;; Get Screen Position
    ;; Return Position in HL

    ex de , hl                  ;; Exchange DE<->HL
    pop hl                      ;; Recover Letter Sprite Pointer
    ld c , #Chars_Width         ;; Char Width
    ld b , #Chars_Height        ;; Char Height
    call cpct_drawSprite_asm    ;; Draw Char

ret
;;=====================================================
;; SPACE_BAR 
;;=====================================================
space_char:
    ld hl , #Sentences_values   ;; Pointer to Values
    ld a , (hl)                 ;; A = X Pos
    add #Chars_Width            ;; A = X Pos + Char Width
    ld (hl) , a                 ;; Update HL to next Position
    pop hl                      ;; Recover Sentence Pointer
    inc hl                      ;; Next Char
    jr draw_sentence            ;; Come back to Function

;;======================================================
;;  NEXT LINE
;;======================================================
next_line:
    ld hl , #Sentences_values   ;; Pointer to Sentences Values
    ld ix , #First_sentence_x_pos;; First Sentence X Pos
    ld a , (ix)                 ;; A = First..
    ld (hl) , a                 ;; HL (X Pos) = A
    inc hl                      ;; Next Position Y Pos
    ld a , (hl)                 ;; A = Y Pos
    add #Chars_Height           ;; A = Y Pos(A) + Chars_Height(HL)
    add #Chars_Height           ;; A = Y Pos(A) + 2*Chars_Height(HL|A)
    ld (hl) , a                 ;; HL(Y Pos) = A
    inc hl                      ;; Next Position Num Sentences
    inc (hl)                    ;; Num Sentences++
ret
;;======================================================
;;  RESET VALUES
;;======================================================
reset_values:
    ld hl , #Sentences_values   ;; Pointer to Sentences Values
    ld a , #0                   ;; Reset X Pos a initial
    ld (hl) , a                 ;; HL (X Pos) = A
    inc hl                      ;; Next Position Y Pos
    ld a , #0                   ;; A = Y Ini Pos
    ld (hl) , a                 ;; HL(Y Pos) = A
    inc hl                      ;; Next Position Num Sentences
    xor (hl)
ret
;;======================================================
;;  CLEAR SENTENCE
;; INPUT : HL = SENTENCE
;;======================================================
clear_sentence:
    ld ix , #First_sentence_x_pos    ;; First Sentence X Pos
    ld iy , #Sentences_values        ;; Sentence Values
    ld a , (iy)
    ld (ix) , a
_clear_sentence_loop:
    ld a , (hl)                     ;; A = No Letter
    cp #99                          ;; End of the line
    ret z                           ;; Return if CP is true
    inc hl                          ;; Next HL Value
    

    push hl                         ;; Save HL Values

    ld c , 0(iy)                    ;; C  = X Pos
    ld b , 1(iy)                    ;; B  = Y Pos
    ld  de , #pvideomem             ;; Video Memory Position
    call cpct_getScreenPtr_asm      ;; Get Screen Pointer

    ex  de , hl                     ;; Exchange Values DE <-> HL
    ld b , #Chars_Height
    ld c , #Chars_Width
    ld a , #0x00                    ;; A = Black Pixel
    call cpct_drawSolidBox_asm

    ld a , (iy)                     ;; A = X pos
    add #Chars_Width
    ld (iy) , a                     ;; Update X pos

    pop hl                          ;; Recover HL

    jp _clear_sentence_loop
;;======================================================
;;  CLEAR_MAIN_MENU_SENTENCES
;;  Erases the "PRESS ANY KEY" prompt and the keycap controls panel.
;;  Input:  None
;;  Output: None
;;======================================================
clear_main_menu_sentences::
    ld hl , #Sentences_values
    ld (hl) , #initial_main_text_pos_x
    inc hl 
    ld (hl) , #initial_main_text_pos_y
    inc hl 
    ld (hl) , #0
    ld hl , #Press_any
    call clear_sentence
    ld c  , #10
    ld b  , #112
    ld de , #pvideomem
    call cpct_getScreenPtr_asm
    ex de , hl
    xor a
    ld c  , #62
    ld b  , #56
    call cpct_drawSolidBox_asm
    call reset_values
ret

;;======================================================
;;  DRAW_KEYCAP_ASM
;;  Input: C = x (bytes), B = y (lines), E = inner_w (bytes), HL = label ptr
;;======================================================
draw_keycap_asm::
    push hl
    push bc
    push de
    ;; Outer beveled keycap border (pen 3 = 0xFF): (C-1, B-2, E+2, 10)
    dec c
    dec b
    dec b
    ld de , #pvideomem
    call cpct_getScreenPtr_asm
    ex de , hl
    pop bc                      ;; C = inner_w
    push bc
    ld a  , c
    add #2
    ld c  , a
    ld b  , #10
    ld a  , #0xFF
    call cpct_drawSolidBox_asm
    ;; Bottom 3D shadow edge (pen 1 = 0xF0): (C-1, B+8, E+2, 2)
    pop de
    pop bc
    push bc
    push de
    dec c
    ld a  , b
    add #8
    ld b  , a
    ld de , #pvideomem
    call cpct_getScreenPtr_asm
    ex de , hl
    pop bc
    push bc
    ld a  , c
    add #2
    ld c  , a
    ld b  , #2
    ld a  , #0xF0
    call cpct_drawSolidBox_asm
    ;; Inner dark key face (pen 0 = 0x00): (C, B-1, E, 8)
    pop de
    pop bc
    push bc
    push de
    dec b
    ld de , #pvideomem
    call cpct_getScreenPtr_asm
    ex de , hl
    pop bc                      ;; C = inner_w
    ld b  , #8
    xor a
    call cpct_drawSolidBox_asm
    ;; Key label centered at (C, B)
    pop bc
    ld hl , #Sentences_values
    ld (hl) , c
    inc hl
    ld (hl) , b
    inc hl
    ld (hl) , #0
    pop hl
    call draw_sentence
ret

;;======================================================
;;  DRAW_MAIN_SENTECES_MENU
;;  Draws the "PRESS ANY KEY" prompt and the WASD / SPACE / E / ESC / C
;;  keycap control legend on the main menu.
;;  Input:  None
;;  Output: None
;;======================================================
draw_main_senteces_menu::
    ld hl , #Sentences_values
    ld (hl) , #initial_main_text_pos_x
    inc hl 
    ld (hl) , #initial_main_text_pos_y
    inc hl 
    ld (hl) , #0
    ld hl , #Press_any
    call draw_sentence          ;; Draw Sentences
    ;; WASD inverted-T cluster + MOVE (centered X=13..68)
    ld c  , #17
    ld b  , #114
    ld e  , #1
    ld hl , #KEY_W
    call draw_keycap_asm
    ld c  , #13
    ld b  , #128
    ld e  , #1
    ld hl , #KEY_A
    call draw_keycap_asm
    ld c  , #17
    ld b  , #128
    ld e  , #1
    ld hl , #KEY_S
    call draw_keycap_asm
    ld c  , #21
    ld b  , #128
    ld e  , #1
    ld hl , #KEY_D
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #16
    ld 1(ix) , #142
    ld 2(ix) , #0
    ld hl , #LBL_MOVE
    call draw_sentence
    ;; SPACE + SHOOT
    ld c  , #34
    ld b  , #128
    ld e  , #5
    ld hl , #KEY_SPACE
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #34
    ld 1(ix) , #142
    ld 2(ix) , #0
    ld hl , #LBL_SHOOT
    call draw_sentence
    ;; E + MINE, ESC + PAUSE
    ld c  , #53
    ld b  , #116
    ld e  , #1
    ld hl , #KEY_E
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #57
    ld 1(ix) , #116
    ld 2(ix) , #0
    ld hl , #LBL_MINE
    call draw_sentence
    ld c  , #53
    ld b  , #132
    ld e  , #3
    ld hl , #KEY_ESC
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #59
    ld 1(ix) , #132
    ld 2(ix) , #0
    ld hl , #LBL_PAUSE
    call draw_sentence
    ;; C + CODES (centered below)
    ld c  , #34
    ld b  , #156
    ld e  , #1
    ld hl , #KEY_C
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #38
    ld 1(ix) , #156
    ld 2(ix) , #0
    ld hl , #LBL_CODES
    call draw_sentence
ret

;;======================================================
;;  DRAW_CODES_SCREEN_ASM
;;  Renders the "ENTER CODE" header and "RET OK  ESC BACK" help prompt.
;;  Input:  None
;;  Output: None
;;======================================================
draw_codes_screen_asm::
    ld ix , #Sentences_values
    ld 0(ix) , #30
    ld 1(ix) , #76
    ld 2(ix) , #0
    ld hl , #Enter_Code
    call draw_sentence
    ld ix , #Sentences_values
    ld 0(ix) , #24
    ld 1(ix) , #124
    ld 2(ix) , #0
    ld hl , #Code_Help
    call draw_sentence
    call reset_values
ret

;;======================================================
;;  DRAW_CODES_INPUT_ASM
;;  Clears the code input box and draws the current 4-character buffer.
;;  Input:  HL = pointer to code_input_buf (4 bytes + 99 terminator)
;;  Output: None
;;======================================================
draw_codes_input_asm::
    push hl
    ld c  , #34
    ld b  , #96
    ld de , #pvideomem
    call cpct_getScreenPtr_asm
    ex de , hl
    xor a
    ld c  , #12
    ld b  , #10
    call cpct_drawSolidBox_asm
    ld ix , #Sentences_values
    ld 0(ix) , #36
    ld 1(ix) , #98
    ld 2(ix) , #0
    pop hl
    call draw_sentence
    call reset_values
ret

;;======================================================
;;  DRAW_CODES_STATUS_ASM
;;  Displays "CODE OK" or "INVALID" below the code input box.
;;  Input:  A = 1 if valid, 0 if invalid
;;  Output: None
;;======================================================
draw_codes_status_asm::
    or a
    ld hl , #Code_Bad
    jr z  , _dcs_draw
    ld hl , #Code_Valid
_dcs_draw:
    ld ix , #Sentences_values
    ld 0(ix) , #33
    ld 1(ix) , #110
    ld 2(ix) , #0
    call draw_sentence
    call reset_values
ret

;;======================================================
;;  DRAW_REAL_MAIN_SENTECES_MENU
;;  Draws the New Game / Continue / Codes menu option list.
;;  Input:  None
;;  Output: None
;;======================================================
draw_real_main_senteces_menu::
    ld hl , #Sentences_values
    ld (hl) , #initial_main_text_pos_x
    inc hl 
    ld (hl) , #initial_main_text_pos_y
    inc hl 
    ld (hl) , #0
    ld hl , #New_Game
    call draw_sentence          ;; Draw Sentences
    call next_line
    ld hl , #Continue
    call draw_sentence          ;; Draw Sentences
    call next_line
    ld hl , #Codes
    call draw_sentence          ;; Draw Sentences

ret

;;======================================================
;;  CLEAR_INITIAL_SENTENCES
;;  Erases the initial-room control instructions text.
;;  Input:  None
;;  Output: None
;;======================================================
clear_initial_sentences::
    ld ix , #Sentences_values
    ld 0(ix) , #game_instruction_text_pos_x
    ld 1(ix) , #game_instruction_text_pos_x
    ld 2(ix) , #0
    ld hl , #Controlls
    call clear_sentence
    call reset_values
ret
;;======================================================
;;  DRAW_INITIAL_SENTECES
;;  Draws the initial-room control instructions text.
;;  Input:  None
;;  Output: None
;;======================================================
draw_initial_senteces::
    ld ix , #Sentences_values
    ld 0(ix) , #game_instruction_text_pos_x
    ld 1(ix) , #game_instruction_text_pos_x
    ld 2(ix) , #0
    ld hl , #Controlls
    call draw_sentence          ;; Draw Sentences
    call reset_values
ret

;;======================================================
;;  DRAW_PAUSE_SCREEN
;;  Renders "GAME PAUSED" and the procedural floor minimap.
;;  Input:  None
;;  Output: None
;;======================================================
draw_pause_screen::
    ld ix , #Sentences_values
    ld 0(ix) , #pause_text_pos_x
    ld 1(ix) , #pause_text_pos_y
    ld 2(ix) , #0
    ld hl , #Game_Paused
    call draw_sentence
    call draw_pause_minimap_asm
    call reset_values
ret

;;======================================================
;;  CLEAR_PAUSE_SCREEN
;;  Erases "GAME PAUSED" and the minimap bounding box.
;;  Input:  None
;;  Output: None
;;======================================================
clear_pause_screen::
    ld ix , #Sentences_values
    ld 0(ix) , #pause_text_pos_x
    ld 1(ix) , #pause_text_pos_y
    ld 2(ix) , #0
    ld hl , #Game_Paused
    call clear_sentence
    call _clear_pause_minimap_box
    call reset_values
ret

_dpm_min_col: .db #0
_dpm_max_col: .db #0
_dpm_min_row: .db #0
_dpm_max_row: .db #0
_dpm_orig_x:  .db #28
_dpm_orig_y:  .db #74

_clear_pause_minimap_box:
    ld c  , #24
    ld b  , #58
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    xor a
    ld c  , #32
    ld b  , #84
    jp cpct_drawSolidBox_asm

_dpm_draw_box:
    ;; Entry: C = X, B = Y, E = W, D = H, A = color
    push af
    push de
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    pop bc                          ;; B = H, C = W
    pop af
    jp cpct_drawSolidBox_asm

;;======================================================
;;  DRAW_PAUSE_MINIMAP_ASM
;;  Clears the minimap box, draws its outer frame, computes the grid
;;  bounding box of generated_rooms, and renders room nodes + current room.
;;  Input:  None
;;  Output: None
;;======================================================
draw_pause_minimap_asm::
    call _clear_pause_minimap_box
    ;; Draw outer frame (X=24..55, Y=58..141)
    ld c  , #24
    ld b  , #58
    ld e  , #32
    ld d  , #2
    ld a  , #0xF0
    call _dpm_draw_box              ;; Top border
    ld c  , #24
    ld b  , #140
    ld e  , #32
    ld d  , #2
    ld a  , #0xF0
    call _dpm_draw_box              ;; Bottom border
    ld c  , #24
    ld b  , #58
    ld e  , #1
    ld d  , #84
    ld a  , #0xC0
    call _dpm_draw_box              ;; Left border
    ld c  , #55
    ld b  , #58
    ld e  , #1
    ld d  , #84
    ld a  , #0x30
    call _dpm_draw_box              ;; Right border
    ;; Header "MAP" + divider
    ld ix , #Sentences_values
    ld 0(ix) , #38
    ld 1(ix) , #62
    ld 2(ix) , #0
    ld hl , #Pause_Map_Label
    call draw_sentence
    ld c  , #25
    ld b  , #70
    ld e  , #30
    ld d  , #1
    ld a  , #0x0F
    call _dpm_draw_box              ;; Divider line

    ld a  , (NUMBER_OF_GENERATED_ROOMS)
    or a
    ret z

    ;; Pass 1: compute bounding box (min/max col & row)
    ld b  , a
    ld ix , #generated_rooms
    ld a  , #7
    ld (_dpm_min_col) , a
    ld (_dpm_min_row) , a
    xor a
    ld (_dpm_max_col) , a
    ld (_dpm_max_row) , a
_dpm_bbox_loop:
    ld a  , 0(ix)
    ld c  , a
    and #7                          ;; col
    ld hl , #_dpm_min_col
    cp (hl)
    jr nc , _dpm_not_minc
    ld (hl) , a
_dpm_not_minc:
    ld hl , #_dpm_max_col
    cp (hl)
    jr c  , _dpm_not_maxc
    ld (hl) , a
_dpm_not_maxc:
    ld a  , c
    rrca
    rrca
    rrca
    and #7                          ;; row
    ld hl , #_dpm_min_row
    cp (hl)
    jr nc , _dpm_not_minr
    ld (hl) , a
_dpm_not_minr:
    ld hl , #_dpm_max_row
    cp (hl)
    jr c  , _dpm_not_maxr
    ld (hl) , a
_dpm_not_maxr:
    ld de , #4
    add ix , de
    djnz _dpm_bbox_loop

    ;; Compute centered origin X = 26 + ((28 - ((max_col - min_col)*3 + 2)) >> 1)
    ld a  , (_dpm_max_col)
    ld hl , #_dpm_min_col
    sub (hl)
    ld c  , a
    add a
    add c
    add #2                          ;; span_x
    ld c  , a
    ld a  , #28
    sub c
    jr nc , _dpm_ox_ok
    xor a
_dpm_ox_ok:
    srl a
    add #26
    ld (_dpm_orig_x) , a

    ;; Compute centered origin Y = 73 + ((64 - ((max_row - min_row)*8 + 5)) >> 1)
    ld a  , (_dpm_max_row)
    ld hl , #_dpm_min_row
    sub (hl)
    add a
    add a
    add a
    add #5                          ;; span_y
    ld c  , a
    ld a  , #64
    sub c
    jr nc , _dpm_oy_ok
    xor a
_dpm_oy_ok:
    srl a
    add #73
    ld (_dpm_orig_y) , a

    ;; Pass 2: draw rooms relative to bounding box origin
    ld a  , (NUMBER_OF_GENERATED_ROOMS)
    ld b  , a
    ld ix , #generated_rooms
_dpm_loop:
    push bc
    ld a  , 0(ix)                   ;; A = room_id (col = &7, row = >>3)
    ld c  , a
    and #7
    ld hl , #_dpm_min_col
    sub (hl)
    ld d  , a
    add a
    add d                           ;; (col - min_col) * 3
    ld hl , #_dpm_orig_x
    add (hl)
    ld d  , a                       ;; D = X
    ld a  , c
    rrca
    rrca
    rrca
    and #7
    ld hl , #_dpm_min_row
    sub (hl)
    add a
    add a
    add a                           ;; (row - min_row) * 8
    ld hl , #_dpm_orig_y
    add (hl)
    ld e  , a                       ;; E = Y
    ;; Pick cell color
    ld a  , (actual_room)
    cp c
    jr nz , _dpm_not_cur
    ld a  , #0xFF                   ;; current room (bright pen 3)
    jr _dpm_draw
_dpm_not_cur:
    ld a  , 2(ix)                   ;; room_type
    cp #9                           ;; BOSSES_ROOM
    jr nz , _dpm_not_boss
    ld a  , #0xF0                   ;; boss room (pen 2)
    jr _dpm_draw
_dpm_not_boss:
    cp #6                           ;; STORE_ROOM
    jr z  , _dpm_special
    cp #8                           ;; OBJECT_ROOM
    jr nz , _dpm_not_spec
_dpm_special:
    ld a  , #0xAA                   ;; special room
    jr _dpm_draw
_dpm_not_spec:
    ld a  , 3(ix)                   ;; finished?
    or a
    jr z  , _dpm_unvisited
    ld a  , #0x0F                   ;; visited (pen 1)
    jr _dpm_draw
_dpm_unvisited:
    ld a  , #0x55                   ;; unvisited (dim pattern)
_dpm_draw:
    push af
    ld c  , d
    ld b  , e
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    pop af
    ld c  , #2
    ld b  , #5
    call cpct_drawSolidBox_asm
    ld de , #4
    add ix , de
    pop bc
    djnz _dpm_loop
ret

;;======================================================
;;  DRAW_GAME_OVER_SCREEN
;;  Renders "GAME OVER", the run stats row (LV/RM/IT), and "PRESS ANY KEY".
;;  Input:  None
;;  Output: None
;;======================================================
draw_game_over_screen::
    ld ix , #Sentences_values
    ld 0(ix) , #gameover_text_pos_x
    ld 1(ix) , #gameover_text_pos_y
    ld 2(ix) , #0
    ld hl , #Game_Over
    call draw_sentence
    ld a  , #90
    call _draw_run_stats_row
    ld ix , #Sentences_values
    ld 0(ix) , #gameover_sub_pos_x
    ld 1(ix) , #gameover_sub_pos_y
    ld 2(ix) , #0
    ld hl , #Press_any
    call draw_sentence
    call reset_values
ret

;;======================================================
;;  DRAW_VICTORY_SCREEN
;;  Renders "RUN COMPLETE" (or "SYSTEM FREE" for level >= 16), "TIER UNLOCKED",
;;  run stats row (LV/RM/IT), and "PRESS ANY KEY".
;;  Input:  None
;;  Output: None
;;======================================================
draw_victory_screen::
    ld ix , #Sentences_values
    ld 0(ix) , #28
    ld 1(ix) , #78
    ld 2(ix) , #0
    ld a  , (actual_level)
    cp #16
    ld hl , #Run_Complete
    jr c  , _dvs_title
    ld hl , #System_Free
_dvs_title:
    call draw_sentence
    ld ix , #Sentences_values
    ld 0(ix) , #27
    ld 1(ix) , #92
    ld 2(ix) , #0
    ld hl , #Tier_Unlocked
    call draw_sentence
    ld a  , #106
    call _draw_run_stats_row
    ld ix , #Sentences_values
    ld 0(ix) , #27
    ld 1(ix) , #122
    ld 2(ix) , #0
    ld hl , #Press_any
    call draw_sentence
    call reset_values
ret

_SMS_LBL_LV: .db #12, #22, #99       ;; "LV"
_SMS_LBL_RM: .db #18, #13, #99       ;; "RM"
_SMS_LBL_IT: .db #9,  #20, #99       ;; "IT"

;; Input: A = Y coordinate | Draws "LV xx RM xx IT xx" centered (X=22..56)
_draw_run_stats_row:
    ld b  , a
    push bc
    ld c  , #22
    ld hl , #_SMS_LBL_LV
    call _drs_lbl
    ld c  , #27
    ld hl , #actual_level
    call _drs_num
    pop bc
    push bc
    ld c  , #34
    ld hl , #_SMS_LBL_RM
    call _drs_lbl
    ld c  , #39
    ld hl , #run_rooms_cleared
    call _drs_num
    pop bc
    ld c  , #46
    ld hl , #_SMS_LBL_IT
    call _drs_lbl
    ld c  , #51
    ld hl , #run_items_collected
_drs_num:
    push bc
    push hl
    pop hl
    call int_to_string_asm
    pop bc
    ld ix , #Sentences_values
    ld 0(ix) , c
    ld 1(ix) , b
    ld 2(ix) , #0
    jp draw_sentence
_drs_lbl:
    push bc
    ld ix , #Sentences_values
    ld 0(ix) , c
    ld 1(ix) , b
    ld 2(ix) , #0
    call draw_sentence
    pop bc
ret

;;======================================================
;;  DRAW_LEVEL_SCREEN
;;  Renders "LEVEL <actual_level>" centered on the transition screen.
;;  Input:  None
;;  Output: None
;;======================================================
draw_level_screen::
    ld ix , #Sentences_values
    ld 0(ix) , #level_text_pos_x
    ld 1(ix) , #level_text_pos_y
    ld 2(ix) , #0
    ld hl , #Level_Text
    call draw_sentence
    ld hl , #actual_level
    call int_to_string_asm
    call draw_sentence
    call reset_values
ret

