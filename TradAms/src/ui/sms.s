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

.include "src/constants.inc"

Chars_Width  = #1   ;; Charset Width (Bytes)
Chars_Height = #6   ;; Charset height (Pixels)

Sentences_values::
    .db initial_main_text_pos_x;; X Pos
    .db initial_main_text_pos_y;; Y Pos
    .db 0                      ;; Num Setence

First_sentence_x_pos:: .db #0

initial_main_text_pos_x = #34
initial_main_text_pos_y = #100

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


                ;;   G   A   M    E   _   P    A   U    S    E   D   FN
    Game_Paused: .db 7 , 1 , 13 , 5 , 0 , 16 , 1 , 21 , 19 , 5 , 4 , 99
    Pause_Map_Label: .db 13 , 1 , 16 , 99
    Pause_Resume_Hint: .db 16 , 0 , 5 , 19 , 3 , 99 ;; "P ESC"
    _DPM_LEGEND:
        ;; Row 1 (inside frame, Y=133..138): (x, color, char_idx)
        ;; Y=current, B=boss, S=store, G=glitch, V=visited
        .db #26 , #0xFF , #25
        .db #32 , #0xF0 , #2
        .db #38 , #0xAA , #19
        .db #44 , #0xA5 , #7
        .db #50 , #0x0F , #22
    _DPM_LEGEND_COUNT = #5
    _DPM_LEGEND_ROW2:
        ;; Row 2 (below frame, Y=142..147): (x, color, char_idx)
        ;; T=treasure(object), ?=special, I=initial, U=unvisited
        .db #27 , #0xAF , #20
        .db #34 , #0xFA , #39
        .db #41 , #0x9F , #9
        .db #48 , #0x55 , #21
    _DPM_LEGEND_ROW2_COUNT = #4
    _dpm_leg_buf: .db #0 , #99
    ;; (outer_fill, inner_center) pairs for room types 2..10 (18 bytes)
    _DPM_TYPE_STYLE:
        .db #0xFA , #0x0F           ;; 2: PUZZLE_ROOM (Special)
        .db #0xFA , #0x0F           ;; 3: TEMPLE_ROOM (Special)
        .db #0xFA , #0x0F           ;; 4: SURVIVE_ROOM (Special)
        .db #0xFA , #0x0F           ;; 5: HIDDEN_ROOM (Special)
        .db #0xAA , #0xAA           ;; 6: STORE_ROOM
        .db #0xFA , #0x0F           ;; 7: BET_ROOM (Special)
        .db #0xAF , #0xFF           ;; 8: OBJECT_ROOM (Treasure)
        .db #0xF0 , #0x90           ;; 9: BOSSES_ROOM
        .db #0x9F , #0x00           ;; 10: INITIAL_ROOM
                ;;   P   _  R    E  S    U    M    E  _  _  R    _  R    E  S    T    A  R    T    _  _  X    _  T    I  T    L    E  FN
    Pause_Actions:
        .db 16 , 0 , 18 , 5 , 19 , 21 , 13 , 5 , 0 , 0 , 18 , 0 , 18 , 5 , 19 , 20 , 1 , 18 , 20 , 0 , 0 , 24 , 0 , 20 , 9 , 20 , 12 , 5 , 99
                ;;   R    E  S    T    A  R    T    ?    _  Y    _  O    R    _  N    FN
    Pause_Confirm_Restart:
        .db 18 , 5 , 19 , 20 , 1 , 18 , 20 , 39 , 0 , 25 , 0 , 15 , 18 , 0 , 14 , 99
                ;;   E  X    I  T    _  R    U    N    ?    _  Y    _  O    R    _  N    FN
    Pause_Confirm_Title:
        .db 5 , 24 , 9 , 20 , 0 , 18 , 21 , 14 , 39 , 0 , 25 , 0 , 15 , 18 , 0 , 14 , 99
                ;;   P    R    E    S   S    _   A   N    Y    _   K    E   Y    FN
    Press_any:   .db 16 , 18 , 5 , 19 , 19 , 0 , 1 , 14 , 25 , 0 , 11 , 5 , 25 , 99
                ;;   R    _   R    E   T    R    Y    _   _   M    E   N    U    FN
    Game_Over_Prompt:
        .db 18 , 0 , 18 , 5 , 20 , 18 , 25 , 0 , 0 , 13 , 5 , 14 , 21 , 99
    _SMS_BY_PREFIX:    .db 2  , 25 , 0  , 99                                     ;; "BY "
    _SMS_KILL_BOMBER:  .db 2  , 15 , 13 , 2  , 5  , 18 , 99                      ;; "BOMBER"
    _SMS_KILL_ROBOT:   .db 18 , 15 , 2  , 15 , 20 , 99                           ;; "ROBOT"
    _SMS_KILL_TURRET:  .db 20 , 21 , 18 , 18 , 5  , 20 , 99                      ;; "TURRET"
    _SMS_KILL_JUMPER:  .db 10 , 21 , 13 , 16 , 5  , 18 , 99                      ;; "JUMPER"
    _SMS_KILL_BURROWER:.db 2  , 21 , 18 , 18 , 15 , 23 , 5  , 18 , 99            ;; "BURROWER"
    _SMS_KILL_SNAKE:   .db 19 , 14 , 1  , 11 , 5  , 99                           ;; "SNAKE"
    _SMS_KILL_OVERLORD:.db 15 , 22 , 5  , 18 , 12 , 15 , 18 , 4  , 99            ;; "OVERLORD"
    _SMS_KILL_CHARGER: .db 3  , 8  , 1  , 18 , 7  , 5  , 18 , 99                 ;; "CHARGER"
    _SMS_KILL_SENTINEL:.db 19 , 5  , 14 , 20 , 9  , 14 , 5  , 12 , 99            ;; "SENTINEL"
    _SMS_KILL_HOPPER:  .db 8  , 15 , 16 , 16 , 5  , 18 , 99                      ;; "HOPPER"
    _SMS_KILL_MOLE:    .db 13 , 15 , 12 , 5  , 99                                ;; "MOLE"
    _SMS_KILL_BULLET:  .db 2  , 21 , 12 , 12 , 5  , 20 , 99                      ;; "BULLET"
    _SMS_KILL_MINE:    .db 13 , 9  , 14 , 5  , 99                                ;; "MINE"
    _SMS_KILL_SPIKES:  .db 19 , 16 , 9  , 11 , 5  , 19 , 99                      ;; "SPIKES"
    _SMS_KILLER_COUNT = #15
    _SMS_KILLER_TABLE:
        .dw _SMS_KILL_BOMBER
        .dw _SMS_KILL_ROBOT
        .dw _SMS_KILL_TURRET
        .dw _SMS_KILL_JUMPER
        .dw _SMS_KILL_BURROWER
        .dw _SMS_KILL_SNAKE
        .dw _SMS_KILL_SNAKE
        .dw _SMS_KILL_OVERLORD
        .dw _SMS_KILL_CHARGER
        .dw _SMS_KILL_SENTINEL
        .dw _SMS_KILL_HOPPER
        .dw _SMS_KILL_MOLE
        .dw _SMS_KILL_BULLET
        .dw _SMS_KILL_MINE
        .dw _SMS_KILL_SPIKES
    KEY_W:       .db 23 , 99
    KEY_A:       .db 1  , 99
    KEY_S:       .db 19 , 99
    KEY_D:       .db 4  , 99
    KEY_SPACE:   .db 19 , 16 , 1 , 3 , 5 , 99
    KEY_E:       .db 5  , 99
    KEY_P:       .db 16 , 99
    KEY_Q:       .db 17 , 99
    KEY_ESC:     .db 5  , 19 , 3 , 99
    LBL_MOVE:    .db 13 , 15 , 22 , 5 , 99
    LBL_SHOOT:   .db 19 , 8  , 15 , 15 , 20 , 99
    LBL_MINE:    .db 13 , 9  , 14 , 5 , 99
    LBL_DASH:    .db 4  , 1  , 19 , 8 , 99
    LBL_PAUSE:   .db 16 , 1  , 21 , 19 , 5 , 99
    KEY_C:       .db 3  , 99
    LBL_CODES:   .db 3  , 15 , 4  , 5  , 19 , 99
    KEY_M:       .db 13 , 99
    LBL_MUTE:    .db 13 , 21 , 20 , 5  , 99
                 ;;   J    O    Y   _   F   1    _   F   2    _   M    I   N    E   _   _   H   O    L    D   _   P    A   U    S    E   FN
    LBL_JOY_HINT: .db 10 , 15 , 25 , 0 , 6 , 28 , 0 , 6 , 29 , 0 , 13 , 9 , 14 , 5 , 0 , 0 , 8 , 15 , 12 , 4 , 0 , 16 , 1 , 21 , 19 , 5 , 99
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

.globl cpct_getScreenPtr_asm
.globl cpct_drawSprite_asm
.globl cpct_drawSolidBox_asm
.globl fast_get_screen_ptr_asm
.globl int_to_string_asm
.globl actual_level
.globl actual_room
.globl generated_rooms
.globl NUMBER_OF_GENERATED_ROOMS
.globl secret_wall_room
.globl secret_wall_opened
.globl run_rooms_cleared
.globl run_items_collected
.globl tier_just_unlocked
.globl last_damage_source
.globl code_input_len

;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _CODE 

;;================================================================
;; DRAW_SENTENCE
;; Renders a 99-terminated character-index string starting at
;; Sentences_values (X, Y), advancing X by 1 byte per glyph (0 = space).
;; Uses fast_get_screen_ptr_asm once per sentence, constant-time 2n+4n
;; CharSet indexing, and a specialized 1x6 Mode 1 VRAM blitter.
;; Input:  HL = pointer to 99-terminated sentence
;; Output: None
;;================================================================
draw_sentence::
    ld a  , (Sentences_values)
    ld (First_sentence_x_pos) , a
    ld a  , (hl)
    cp #99
    ret z
    push hl                         ;; Save sentence pointer across screen ptr lookup
    ld hl , #Sentences_values
    ld c  , (hl)                    ;; C = X Pos
    inc hl
    ld b  , (hl)                    ;; B = Y Pos
    call fast_get_screen_ptr_asm    ;; HL = starting VRAM pointer (fallback-safe)
    ex de , hl                      ;; DE = current VRAM column pointer
    pop hl                          ;; HL = sentence pointer
_draw_sentence_loop:
    ld a  , (hl)                    ;; A = char code
    cp #99                          ;; End of sentence?
    ret z
    inc hl                          ;; Next char pointer
    push hl                         ;; Save sentence pointer
    ld hl , #Sentences_values
    inc (hl)                        ;; Advance X Pos by Chars_Width (1)
    or a                            ;; Space (0)?
    jr z  , _ds_space_char
    ;; Constant-time glyph offset: (A - 1) * 6 = 2n + 4n
    dec a                           ;; A = n (0..38)
    add a                           ;; A = 2n
    ld c  , a                       ;; C = 2n
    add a                           ;; A = 4n
    add c                           ;; A = 6n
    ld c  , a
    ld b  , #0
    ld hl , #CharSet
    add hl , bc                     ;; HL = &CharSet[6 * (char - 1)]
    ;; Specialized 1x6 Mode 1 VRAM blitter (+0x0800/line, +0xC050 on carry)
    push de                         ;; Preserve top-of-column VRAM pointer
    ld b  , #Chars_Height - 1       ;; 5 stepped lines + 1 peeled final line
_ds_blit_loop:
    ld a  , (hl)
    ld (de) , a
    inc hl
    ld a  , d
    add #0x08
    ld d  , a
    jr nc , _ds_blit_next
    ld a  , e
    add #0x50
    ld e  , a
    ld a  , d
    adc #0xC0
    ld d  , a
_ds_blit_next:
    djnz _ds_blit_loop
    ld a  , (hl)
    ld (de) , a
    pop de                          ;; Restore top-of-column VRAM pointer
_ds_space_char:
    inc de                          ;; Advance VRAM pointer by 1 byte
    pop hl                          ;; Restore sentence pointer
    jp _draw_sentence_loop

;;================================================================
;; DRAW_LETTER (used by draw_codes_input_asm)
;; INPUT : HL = LETTER
;;================================================================
draw_letter:
    push hl
    ld de , #pvideomem
    ld hl , #Sentences_values
    ld c , (hl)
    inc hl
    ld b , (hl)
    dec hl
    ld a , (hl)
    add #Chars_Width
    ld (hl) , a
    call cpct_getScreenPtr_asm
    ex de , hl
    pop hl
    ld c , #Chars_Width
    ld b , #Chars_Height
    jp cpct_drawSprite_asm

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
    ld b  , #66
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
;;  Draws the "PRESS ANY KEY" prompt and the WASD / SPACE / E / P / ESC / Q / M / C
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
    ;; E + MINE, P / ESC + PAUSE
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
    ld e  , #1
    ld hl , #KEY_P
    call draw_keycap_asm
    ld c  , #57
    ld b  , #132
    ld e  , #3
    ld hl , #KEY_ESC
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #63
    ld 1(ix) , #132
    ld 2(ix) , #0
    ld hl , #LBL_PAUSE
    call draw_sentence
    ;; Q + DASH (right column below ESC)
    ld c  , #53
    ld b  , #148
    ld e  , #1
    ld hl , #KEY_Q
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #57
    ld 1(ix) , #148
    ld 2(ix) , #0
    ld hl , #LBL_DASH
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
    ;; M + MUTE (left column aligned with C + CODES)
    ld c  , #13
    ld b  , #156
    ld e  , #1
    ld hl , #KEY_M
    call draw_keycap_asm
    ld ix , #Sentences_values
    ld 0(ix) , #17
    ld 1(ix) , #156
    ld 2(ix) , #0
    ld hl , #LBL_MUTE
    call draw_sentence
    ;; Joystick 0 chord hint (centered below C + CODES)
    ld ix , #Sentences_values
    ld 0(ix) , #27
    ld 1(ix) , #170
    ld 2(ix) , #0
    ld hl , #LBL_JOY_HINT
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
    ld 0(ix) , #35
    ld 1(ix) , #76
    ld 2(ix) , #0
    ld hl , #Enter_Code
    call draw_sentence
    ld ix , #Sentences_values
    ld 0(ix) , #32
    ld 1(ix) , #124
    ld 2(ix) , #0
    ld hl , #Code_Help
    call draw_sentence
    call reset_values
ret

;;======================================================
;;  DRAW_CODES_INPUT_ASM
;;  Draws a framed 4-slot input box with active-slot cursor and renders
;;  the current 4-character buffer.
;;  Input:  HL = pointer to code_input_buf (4 bytes + 99 terminator)
;;  Output: None
;;======================================================
draw_codes_input_asm::
    push hl
    ;; Outer frame (X=33..46, Y=92..105, pen 3 = 0xFF)
    ld c  , #33
    ld b  , #92
    ld e  , #14
    ld d  , #14
    ld a  , #0xFF
    call _dpm_draw_box
    ;; Inner dark face (X=34..45, Y=94..103, pen 0 = 0x00)
    ld c  , #34
    ld b  , #94
    ld e  , #12
    ld d  , #10
    xor a
    call _dpm_draw_box
    pop hl
    ;; Render 4 centered slots at X = 35, 38, 41, 44
    ld c  , #35
    ld b  , #0
_dci_slot_loop:
    push hl
    push bc
    ld a  , (code_input_len)
    cp b
    jr nz , _dci_inactive_slot
    ld b  , #102
    ld e  , #1
    ld d  , #2
    ld a  , #0x0F
    jr _dci_draw_marker
_dci_inactive_slot:
    ld b  , #102
    ld e  , #1
    ld d  , #1
    ld a  , #0xF0
_dci_draw_marker:
    call _dpm_draw_box
    pop bc
    pop hl
    ld a  , (hl)
    or a
    jr z  , _dci_next_slot
    cp #99
    jr z  , _dci_next_slot
    push hl
    push bc
    ld ix , #Sentences_values
    ld 0(ix) , c
    ld 1(ix) , #95
    ld 2(ix) , #0
    dec a
    jr z  , _dci_glyph_ready
    ld b  , a
    xor a
_dci_glyph_mul:
    add #Chars_Height
    djnz _dci_glyph_mul
_dci_glyph_ready:
    ld c  , a
    ld b  , #0
    ld hl , #CharSet
    add hl , bc
    call draw_letter
    pop bc
    pop hl
_dci_next_slot:
    inc hl
    ld a  , c
    add #3
    ld c  , a
    inc b
    ld a  , b
    cp #4
    jr c  , _dci_slot_loop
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
    ld 0(ix) , #36
    ld 1(ix) , #110
    ld 2(ix) , #0
    call draw_sentence
    call reset_values
ret

_pause_draw_line:
    ;; Entry: C = X, B = Y, HL = 99-terminated string ptr
    push hl
    ld hl , #Sentences_values
    ld (hl) , c
    inc hl
    ld (hl) , b
    inc hl
    ld (hl) , #0
    pop hl
    call draw_sentence
    jp reset_values

_pause_confirm_frame:
    ;; 4 box specs: X, Y, W, H, Color
    .db #30 , #160 , #20 , #1  , #0x0F  ;; Top border
    .db #30 , #171 , #20 , #1  , #0x0F  ;; Bottom border
    .db #30 , #161 , #1  , #10 , #0x08  ;; Left border
    .db #49 , #161 , #1  , #10 , #0x01  ;; Right border

;;======================================================
;;  DRAW_PAUSE_SCREEN
;;  Renders "GAME PAUSED", the procedural floor minimap, and the
;;  "P RESUME  R RESTART  X TITLE" action strip below Y=141.
;;  Input:  None
;;  Output: None
;;======================================================
draw_pause_screen::
    ld c  , #pause_text_pos_x
    ld b  , #pause_text_pos_y
    ld hl , #Game_Paused
    call _pause_draw_line
    ;; Clear Legend Row 2 (Y=142..147) + Action Strip (Y=148..157) backdrop
    ld c  , #24
    ld b  , #142
    ld e  , #32
    ld d  , #16
    xor a
    call _dpm_draw_box
    call draw_pause_minimap_asm
    ld c  , #26
    ld b  , #150
    ld hl , #Pause_Actions
    jp _pause_draw_line

;;======================================================
;;  DRAW_PAUSE_CONFIRM_ASM
;;  Draws the inline confirmation box ("RESTART? Y OR N" or
;;  "EXIT RUN? Y OR N") below the pause action strip.
;;  Input:  A = 1 (restart), A = 2 (title exit)
;;  Output: None
;;======================================================
draw_pause_confirm_asm::
    push af
    call clear_pause_confirm_asm
    ld hl , #_pause_confirm_frame
    ld b  , #4
_dpc_border_loop:
    push bc
    ld c  , (hl)
    inc hl
    ld b  , (hl)
    inc hl
    ld e  , (hl)
    inc hl
    ld d  , (hl)
    inc hl
    ld a  , (hl)
    inc hl
    push hl
    call _dpm_draw_box
    pop hl
    pop bc
    djnz _dpc_border_loop
    pop af
    cp #2
    ld hl , #Pause_Confirm_Restart
    jr nz , _dpc_draw
    ld hl , #Pause_Confirm_Title
_dpc_draw:
    ld c  , #32
    ld b  , #163
    jp _pause_draw_line

;;======================================================
;;  CLEAR_PAUSE_CONFIRM_ASM
;;  Erases the inline pause confirmation row (X=24..55, Y=160..171).
;;  Input:  None
;;  Output: None
;;======================================================
clear_pause_confirm_asm::
    ld c  , #24
    ld b  , #160
    ld e  , #32
    ld d  , #12
    xor a
    jp _dpm_draw_box

;;======================================================
;;  CLEAR_PAUSE_SCREEN
;;  Erases "GAME PAUSED", the minimap bounding box, the action strip,
;;  and the inline confirmation row.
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
    ld c  , #24
    ld b  , #142
    ld e  , #32
    ld d  , #30
    xor a
    call _dpm_draw_box
    jp reset_values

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
    ;; Header "MAP" + resume hint "P ESC" + divider
    ld ix , #Sentences_values
    ld 0(ix) , #27
    ld 1(ix) , #62
    ld 2(ix) , #0
    ld hl , #Pause_Map_Label
    call draw_sentence
    ld ix , #Sentences_values
    ld 0(ix) , #48
    ld 1(ix) , #62
    ld 2(ix) , #0
    ld hl , #Pause_Resume_Hint
    call draw_sentence
    ld c  , #25
    ld b  , #70
    ld e  , #30
    ld d  , #1
    ld a  , #0x0F
    call _dpm_draw_box              ;; Divider line
    call _dpm_draw_legend

    ld a  , (NUMBER_OF_GENERATED_ROOMS)
    or a
    ret z

    ;; Pass 1: compute bounding box (min/max col & row), skipping non-grid IDs (>= 64)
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
    cp #64
    jr nc , _dpm_bbox_next          ;; skip non-grid sentinels (e.g., 0xFE Glitch Room)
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
_dpm_bbox_next:
    ld de , #4
    add ix , de
    djnz _dpm_bbox_loop

    ;; Bail out if no valid grid rooms were found
    ld a  , (_dpm_max_col)
    ld hl , #_dpm_min_col
    cp (hl)
    ret c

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
    ;; Clamp 8-row maps (span_y=61) to Y=72 so row 7 ends at Y=132 above Legend Row 1 (Y=133).
    ld a  , (_dpm_max_row)
    ld hl , #_dpm_min_row
    sub (hl)
    add a
    add a
    add a
    add #5                          ;; span_y
    cp #60
    jr c  , _dpm_oy_calc
    ld a  , #72
    jr _dpm_oy_store
_dpm_oy_calc:
    ld c  , a
    ld a  , #64
    sub c
    jr nc , _dpm_oy_ok
    xor a
_dpm_oy_ok:
    srl a
    add #73
_dpm_oy_store:
    ld (_dpm_orig_y) , a

    ;; Pass 2: draw room glyphs + 4-way corridor ticks relative to bounding box origin
    ld a  , (NUMBER_OF_GENERATED_ROOMS)
    ld b  , a
    ld ix , #generated_rooms
_dpm_loop:
    push bc
    ld a  , 0(ix)                   ;; A = room_id (col = &7, row = >>3)
    cp #64
    jr nc , _dpm_next               ;; skip non-grid sentinels (e.g., 0xFE Glitch Room)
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
    call _dpm_pick_style            ;; H = outer fill, L = inner center (preserves DE, IX)
    push de                         ;; preserve D = X, E = Y for inner + corridor ticks
    push hl                         ;; preserve H = outer, L = inner
    ld c  , d
    ld b  , e
    ld de , #0x0502                 ;; D = H=5, E = W=2
    ld a  , h
    call _dpm_draw_box
    pop hl                          ;; H = outer, L = inner
    pop de                          ;; restore D = X, E = Y
    ld a  , l
    cp h
    jr z  , _dpm_skip_inner
    push de
    ld c  , d
    ld b  , e
    inc b                           ;; Y + 1
    ld de , #0x0302                 ;; D = H=3, E = W=2
    call _dpm_draw_box
    pop de
_dpm_skip_inner:
    call _dpm_draw_corridors
_dpm_next:
    ld de , #4
    add ix , de
    pop bc
    djnz _dpm_loop
ret

_dpm_pick_style:
    ;; Entry: C = room_id (0..63), IX = room descriptor
    ;; Output: H = outer fill byte, L = inner center byte (preserves DE, IX)
    ld a  , (actual_room)
    cp c
    jr nz , _dpm_not_cur
    ld hl , #0xFF99                 ;; current room (bright pen 3 frame + inner target)
    ret
_dpm_not_cur:
    cp #0xFE                        ;; inside Glitch Room?
    jr z  , _dpm_chk_glitch
    ld a  , (secret_wall_opened)
    or a
    jr z  , _dpm_not_glitch
_dpm_chk_glitch:
    ld a  , (secret_wall_room)
    cp c
    jr nz , _dpm_not_glitch
    ld hl , #0xA55A                 ;; Glitch Room host / active 0xFE pattern
    ret
_dpm_not_glitch:
    ld a  , 2(ix)                   ;; room_type (1..10)
    sub #2
    jr c  , _dpm_connector          ;; 0 or 1 -> CONNECTOR_ROOM
    cp #9
    jr nc , _dpm_connector          ;; out of range -> fallback
    add a                           ;; * 2 bytes per entry
    ld c  , a
    ld b  , #0
    ld hl , #_DPM_TYPE_STYLE
    add hl , bc
    ld a  , (hl)                    ;; outer
    inc hl
    ld l  , (hl)                    ;; inner
    ld h  , a
    ret
_dpm_connector:
    ld a  , 3(ix)                   ;; finished?
    or a
    ld hl , #0x5555                 ;; unvisited (dim pattern)
    ret z
    ld hl , #0x0F0F                 ;; visited (pen 1)
ret

_dpm_draw_corridors:
    ;; Entry: D = cell X, E = cell Y, IX = room descriptor
    ;; Checks all 4 door existence bits (7=DOWN, 6=UP, 5=RIGHT, 4=LEFT) in 1(ix).
    bit 5 , 1(ix)                   ;; RIGHT door exists?
    jr z  , _dpm_chk_left
    ld a  , d
    cp #53
    jr nc , _dpm_chk_left           ;; stay inside right frame border (X<55)
    add #2
    call _dpm_htick
_dpm_chk_left:
    bit 4 , 1(ix)                   ;; LEFT door exists?
    jr z  , _dpm_chk_down
    ld a  , d
    cp #26
    jr c  , _dpm_chk_down           ;; stay inside left frame border (X>24)
    dec a
    call _dpm_htick
_dpm_chk_down:
    bit 7 , 1(ix)                   ;; DOWN door exists?
    jr z  , _dpm_chk_up
    ld a  , e
    cp #126
    jr nc , _dpm_chk_up             ;; stay above Legend Row 1 (Y<133)
    add #5
    call _dpm_vtick
_dpm_chk_up:
    bit 6 , 1(ix)                   ;; UP door exists?
    ret z
    ld a  , e
    cp #74
    ret c                           ;; stay below divider line (Y>70)
    sub #3
_dpm_vtick:
    ;; Entry: A = Y, D = cell X (preserves DE)
    push de
    ld c  , d
    ld b  , a
    ld de , #0x0301                 ;; D = H=3, E = W=1
    jr _dpm_tick_go
_dpm_htick:
    ;; Entry: A = X, E = cell Y (preserves DE)
    push de
    ld c  , a
    ld a  , e
    add #2
    ld b  , a
    ld de , #0x0101                 ;; D = H=1, E = W=1
_dpm_tick_go:
    ld a  , #0x0F                   ;; pen 1
    call _dpm_draw_box
    pop de
ret

_dpm_draw_legend:
    ;; Row 1 inside frame (Y=133..138, swatch Y=134..137)
    ld hl , #_DPM_LEGEND
    ld b  , #_DPM_LEGEND_COUNT
    ld d  , #133
    call _dpm_draw_legend_row
    ;; Row 2 below frame (Y=142..147, swatch Y=143..146)
    ld hl , #_DPM_LEGEND_ROW2
    ld b  , #_DPM_LEGEND_ROW2_COUNT
    ld d  , #142
_dpm_draw_legend_row:
    ;; Entry: HL = table ptr, B = count, D = label Y (swatch drawn at D+1)
_dpm_leg_loop:
    push bc
    push de                         ;; save D = label Y
    ld c  , (hl)                    ;; C = swatch X
    inc hl
    ld a  , (hl)                    ;; A = swatch color
    inc hl
    ld e  , (hl)                    ;; E = char_idx
    inc hl
    push hl
    push bc                         ;; save C = swatch X
    push de                         ;; save D = label Y, E = char_idx
    ld b  , d
    inc b                           ;; swatch Y = label Y + 1
    ld e  , #1
    ld d  , #4
    call _dpm_draw_box
    pop de                          ;; restore D = label Y, E = char_idx
    pop bc                          ;; restore C = swatch X
    ld a  , e
    ld (_dpm_leg_buf) , a
    ld ix , #Sentences_values
    ld a  , c
    add #2
    ld 0(ix) , a
    ld 1(ix) , d
    ld 2(ix) , #0
    ld hl , #_dpm_leg_buf
    call draw_sentence
    pop hl
    pop de                          ;; restore D = label Y
    pop bc
    djnz _dpm_leg_loop
ret

;;======================================================
;;  DRAW_GAME_OVER_SCREEN
;;  Renders "GAME OVER", optional killer attribution ("BY <NAME>" when
;;  1 <= last_damage_source <= _SMS_KILLER_COUNT), the run stats row
;;  (LV/RM/IT), and "R RETRY  MENU".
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
    ld a  , (last_damage_source)
    or a
    jr z  , _dgo_stats
    cp #_SMS_KILLER_COUNT + 1
    jr nc , _dgo_stats
    dec a
    add a
    ld e  , a
    ld d  , #0
    ld hl , #_SMS_KILLER_TABLE
    add hl , de
    ld e  , (hl)
    inc hl
    ld d  , (hl)
    ex de , hl                      ;; HL = killer name string ptr
    push hl
    ld c  , #3                      ;; prefix "BY " length
_dgo_len_loop:
    ld a  , (hl)
    cp #99
    jr z  , _dgo_len_done
    inc hl
    inc c
    jr _dgo_len_loop
_dgo_len_done:
    ld a  , #80
    sub c
    srl a
    ld ix , #Sentences_values
    ld 0(ix) , a
    ld 1(ix) , #84
    ld 2(ix) , #0
    ld hl , #_SMS_BY_PREFIX
    call draw_sentence
    pop hl
    call draw_sentence
_dgo_stats:
    ld a  , #98
    call _draw_run_stats_row
    ld ix , #Sentences_values
    ld 0(ix) , #gameover_sub_pos_x
    ld 1(ix) , #114
    ld 2(ix) , #0
    ld hl , #Game_Over_Prompt
    call draw_sentence
    call reset_values
ret

;;======================================================
;;  DRAW_VICTORY_SCREEN
;;  Renders "RUN COMPLETE" (or "SYSTEM FREE" for level >= 16), optional
;;  "TIER UNLOCKED" (when tier_just_unlocked != 0), run stats row (LV/RM/IT),
;;  and "R RETRY  MENU".
;;  Input:  None
;;  Output: None
;;======================================================
draw_victory_screen::
    ld ix , #Sentences_values
    ld 0(ix) , #34
    ld 1(ix) , #78
    ld 2(ix) , #0
    ld a  , (actual_level)
    cp #16
    ld hl , #Run_Complete
    jr c  , _dvs_title
    ld hl , #System_Free
_dvs_title:
    call draw_sentence
    ld a  , (tier_just_unlocked)
    or a
    jr z  , _dvs_stats
    ld ix , #Sentences_values
    ld 0(ix) , #gameover_sub_pos_x
    ld 1(ix) , #92
    ld 2(ix) , #0
    ld hl , #Tier_Unlocked
    call draw_sentence
_dvs_stats:
    ld a  , #106
    call _draw_run_stats_row
    ld ix , #Sentences_values
    ld 0(ix) , #gameover_sub_pos_x
    ld 1(ix) , #122
    ld 2(ix) , #0
    ld hl , #Game_Over_Prompt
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

