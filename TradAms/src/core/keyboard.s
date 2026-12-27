;; ============================================================================
;; Module: core/keyboard.s
;; Description:
;;   Keyboard matrix & Joystick 0 scanner and action bitmask builder. Polls 8
;;   bound keys (Q=bit7, E=bit6, ESC/P=bit5, SPACE=bit4, A=bit3, D=bit2,
;;   W=bit1, S=bit0) plus KEY_P pause alias and Amstrad CPC Joystick 0 row-9
;;   inputs (Up=bit1, Down=bit0, Left=bit3, Right=bit2, Fire1=bit4, Fire2=bit7)
;;   via CPCtelera and packs their pressed states into actual_action.
;;
;; Engine Integration:
;;   - keyboard_function is called at 50Hz (every 6th 300Hz interrupt) from
;;     interruption_function in core/options.s.
;; ============================================================================
.area _DATA
;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

keys:
    .dw #0x0808 ;; KEY_Q (DASH) | 7
    .dw #0x0407 ;; KEY_E	| 6
    .dw #0x0408 ;; KEY_ESC	| 5
    .dw #0x8005 ;; KEY_SPACE| 4
	.dw #0x2008 ;; KEY_A	| 3
	.dw #0x2007 ;; KEY_D	| 2
    .dw #0x0807 ;; KEY_W	| 1
    .dw #0x1007 ;; KEY_S	| 0

number_actions 	= #8		  ;; Number of Used Keys
key_p_code      = #0x0803     ;; KEY_P (Pause alias) | 5
key_m_code      = #0x4004     ;; KEY_M (Audio mute toggle)

key_m_prev::    .db #0        ;; Debounce state for Key_M edge detection
joy0_up_code          = #0x0109     ;; Joy0_Up             | 1
joy0_down_code        = #0x0209     ;; Joy0_Down           | 0
joy0_left_code        = #0x0409     ;; Joy0_Left           | 3
joy0_right_code       = #0x0809     ;; Joy0_Right          | 2
joy0_fire1_code       = #0x1009     ;; Joy0_Fire1          | 4
joy0_fire2_code       = #0x2009     ;; Joy0_Fire2          | 7
joy0_chord_hold_ticks = #25         ;; 0.5s at 50Hz for pause hold

joy0_chord_ticks::    .db #0        ;; Consecutive 50Hz ticks with Fire1+Fire2 held
joy0_chord_state::    .db #0        ;; 0=idle, 1=short-chord armed, 2=consumed (wait release)

extra_keys:
    .dw #key_p_code
    .db #0x20                 ;; KEY_P      -> bit 5
    .dw #joy0_up_code
    .db #0x02                 ;; Joy0_Up    -> bit 1
    .dw #joy0_down_code
    .db #0x01                 ;; Joy0_Down  -> bit 0
    .dw #joy0_left_code
    .db #0x08                 ;; Joy0_Left  -> bit 3
    .dw #joy0_right_code
    .db #0x04                 ;; Joy0_Right -> bit 2

number_extra_keys = #5



;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _CODE 

.globl cpct_scanKeyboard_asm
.globl cpct_isKeyPressed_asm

.globl actual_action
.globl audio_muted
.globl audio_mute_silenced



;; ============================================================================
;; keyboard_function
;;   Scans the CPC keyboard matrix (rows 0..9) and packs the bound keyboard
;;   and Joystick 0 action bits into actual_action (bit 7..0 = Q/Fire2, E/Chord,
;;   ESC/P/Hold, SPACE/Fire1, A/Left, D/Right, W/Up, S/Down).
;; Inputs: None.
;; Outputs: A = C = actual_action bitmask; Z flag set if no bound input pressed.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
keyboard_function::
	call cpct_scanKeyboard_asm  ;; Read KeyBoard (rows 0..9 incl. Joy0)
	ld hl , #keys			    ;; Keys
	ld b , #number_actions		;; Prepare to KeyBoard Function
	ld c , #0					;; Bitmask accumulator
	call key_check				;; Check all Keys
	ld hl , #extra_keys			;; Secondary pause key + Joystick 0 directions
	ld b , #number_extra_keys
	call or_key_check			;; OR active extra bindings into C
	;; Probe Joystick 0 Fire1 (bit 0 of B) and Fire2 (bit 1 of B)
	ld b , #0
	push bc
	ld hl , #joy0_fire1_code
	call cpct_isKeyPressed_asm
	pop bc
	or a
	jr z , _j0_chk_fire2
	set 0 , b
_j0_chk_fire2:
	push bc
	ld hl , #joy0_fire2_code
	call cpct_isKeyPressed_asm
	pop bc
	or a
	jr z , _j0_eval_chord
	set 1 , b
_j0_eval_chord:
	ld a , b
	cp #3						;; Both Fire1 and Fire2 held?
	jr nz , _j0_not_both
	;; Chord held: suppress Joy0 shoot/dash (keyboard SPACE/Q in C stay intact)
	ld a , (joy0_chord_state)
	cp #2						;; Already consumed by pause hold?
	jr nz , _j0_chord_tick
	set 5 , c					;; Keep pause asserted while held
	jr _j0_chord_done
_j0_chord_tick:
	ld hl , #joy0_chord_ticks
	inc (hl)
	ld a , (hl)
	cp #joy0_chord_hold_ticks
	jr c , _j0_chord_arm
	;; Reached 25 ticks (0.5s): assert pause (bit 5) and mark consumed
	ld (hl) , #joy0_chord_hold_ticks
	ld a , #2
	ld (joy0_chord_state) , a
	set 5 , c
	jr _j0_chord_done
_j0_chord_arm:
	ld a , #1
	ld (joy0_chord_state) , a
	jr _j0_chord_done
_j0_not_both:
	xor a
	ld (joy0_chord_ticks) , a
	ld a , (joy0_chord_state)
	or a
	jr z , _j0_single_fire		;; Idle: pass single Fire1/Fire2 through immediately
	cp #1
	jr nz , _j0_chord_consumed
	;; Short chord released (< 25 ticks): pulse mine (bit 6) once
	set 6 , c
	ld a , b
	or a
	jr z , _j0_chord_clear
	;; One fire button still lingering: consume until both released
	ld a , #2
	ld (joy0_chord_state) , a
	jr _j0_chord_done
_j0_chord_consumed:
	ld a , b
	or a
	jr nz , _j0_chord_done		;; Wait for both fire buttons to release
_j0_chord_clear:
	xor a
	ld (joy0_chord_state) , a
	jr _j0_chord_done
_j0_single_fire:
	bit 0 , b
	jr z , _j0_single_f2
	set 4 , c					;; Joy0_Fire1 -> bit 4 (Shoot)
_j0_single_f2:
	bit 1 , b
	jr z , _j0_chord_done
	set 7 , c					;; Joy0_Fire2 -> bit 7 (Dash)
_j0_chord_done:
	push bc						;; Save bitmask in C
	ld hl , #key_m_code			;; Audio mute toggle: KEY_M (0x4004)
	call cpct_isKeyPressed_asm
	or a
	jr z , _key_m_released
	ld a , (key_m_prev)
	or a
	jr nz , _key_m_done
	ld a , #1
	ld (key_m_prev) , a
	ld a , (audio_muted)
	xor #1
	ld (audio_muted) , a
	xor a
	ld (audio_mute_silenced) , a
	jr _key_m_done
_key_m_released:
	xor a
	ld (key_m_prev) , a
_key_m_done:
	pop bc						;; Recover bitmask in C
	ld hl , #actual_action		;; Actual_Action
	ld (hl) , c					;; Store bitmask
	ld a , c
	or a						;; Z/NZ flag for interruption handler
ret

key_check:
	ld e , (hl)					;; First Part of Key (16 bit)
	inc hl						;; Increment to Next Part of Key
	ld d , (hl)					;; Second Part of key 
	inc hl 						;; Increment to Next Key
	sla c						;; Shift bitmask left
	push hl						;; Save next key pointer
	push bc						;; Save B (counter) & C (bitmask)
	ex de , hl					;; HL = key code
	call cpct_isKeyPressed_asm	;; Check Key hl
	pop bc						;; Recover B & C
	pop hl						;; Recover next key pointer
	or a						;; Active Flags
	jr z , _key_not_pressed
	set 0 , c
_key_not_pressed:
	djnz key_check
ret

or_key_check:
	ld e , (hl)					;; Keycode low byte (matrix row)
	inc hl
	ld d , (hl)					;; Keycode high byte (bitmask)
	inc hl
	ld a , (hl)					;; Action bitmask to OR into C
	inc hl
	push hl						;; Save next entry pointer
	push bc						;; Save B (counter) & C (bitmask)
	push af						;; Save action bitmask in high byte
	ex de , hl					;; HL = key code
	call cpct_isKeyPressed_asm	;; Check Key hl
	or a						;; Set Z/NZ flags
	pop de						;; Recover action bitmask in D (flags intact)
	pop bc						;; Recover B & C (flags intact)
	pop hl						;; Recover next entry pointer (flags intact)
	jr z , _or_key_not_pressed
	ld a , c
	or d
	ld c , a					;; OR active action bit into C
_or_key_not_pressed:
	djnz or_key_check
ret
