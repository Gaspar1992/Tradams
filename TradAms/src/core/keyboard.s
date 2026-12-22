;; ============================================================================
;; Module: core/keyboard.s
;; Description:
;;   Keyboard matrix scanner and action bitmask builder. Polls 8 bound keys
;;   (Q=bit7, E=bit6, ESC/P=bit5, SPACE=bit4, A=bit3, D=bit2, W=bit1, S=bit0)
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



;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _CODE 

.globl cpct_scanKeyboard_asm
.globl cpct_isKeyPressed_asm

.globl actual_action
.globl audio_muted



;; ============================================================================
;; keyboard_function
;;   Scans the CPC keyboard matrix and packs the bound action keys into
;;   actual_action (bit 7..0 = Q, E, ESC/P, SPACE, A, D, W, S).
;; Inputs: None.
;; Outputs: A = C = actual_action bitmask; Z flag set if no bound key pressed.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
keyboard_function::
	call cpct_scanKeyboard_asm  ;; Read KeyBoard
	ld hl , #keys			    ;; Keys
	ld b , #number_actions		;; Prepare to KeyBoard Function
	ld c , #0					;; Bitmask accumulator
	call key_check				;; Check all Keys
	push bc						;; Save bitmask accumulator in C
	ld hl , #key_p_code			;; Secondary pause key: KEY_P (0x0803)
	call cpct_isKeyPressed_asm	;; Check KEY_P
	pop bc						;; Recover bitmask in C
	or a						;; Set Z/NZ flags
	jr z , _key_p_not_pressed
	set 5 , c					;; OR KEY_P into pause bit 5
_key_p_not_pressed:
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
