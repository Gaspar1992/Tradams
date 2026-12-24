;; ============================================================================
;; Module: core/keyboard.s
;; Description:
;;   Keyboard matrix & Joystick 0 scanner and action bitmask builder. Scans
;;   rows 0..9 once via CPCtelera and reads the 6 touched rows (3, 4, 5, 7, 8,
;;   9) directly from _cpct_keyboardStatusBuffer, packing the 8 bound keys
;;   (Q=bit7, E=bit6, ESC/P=bit5, SPACE=bit4, A=bit3, D=bit2, W=bit1, S=bit0)
;;   plus KEY_P pause alias and Joystick 0 row-9 inputs (Up=bit1, Down=bit0,
;;   Left=bit3, Right=bit2, Fire1=bit4, Fire2=bit7) into actual_action, and
;;   edge-detecting KEY_M (row 4, bit 6) to toggle audio_muted.
;;
;; Engine Integration:
;;   - keyboard_function is called at 50Hz (every 6th 300Hz interrupt) from
;;     interruption_function in core/options.s.
;; ============================================================================
.area _DATA
;;===============================================================================
;; DEFINED STATE
;;===============================================================================

key_m_prev::          .db #0  ;; Debounce state for Key_M edge detection
key_m_mute_disabled:: .db #0  ;; Non-zero while codes_menu_bucle uses Key_M as letter M

;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _CODE 

.globl cpct_scanKeyboard_i_asm
.globl _cpct_keyboardStatusBuffer

.globl actual_action
.globl audio_muted
.globl audio_mute_silenced



;; ============================================================================
;; keyboard_function
;;   Scans the CPC keyboard matrix (rows 0..9) and packs the bound keyboard
;;   and Joystick 0 action bits into actual_action (bit 7..0 = Q/Fire2, E,
;;   ESC/P, SPACE/Fire1, A/Left, D/Right, W/Up, S/Down).
;; Inputs: None.
;; Outputs: A = C = actual_action bitmask; Z flag set if no bound input pressed.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
keyboard_function::
	call cpct_scanKeyboard_i_asm          ;; Read KeyBoard (rows 0..9 incl. Joy0)
	ld hl , #_cpct_keyboardStatusBuffer + 3
	ld c , #0                           ;; Bitmask accumulator

	;; Row 3 (active-low): bit 3 (0x08) = KEY_P -> bit 5 (0x20)
	bit 3 , (hl)
	jr nz , _kb_row4
	set 5 , c

_kb_row4:
	;; Row 4 (active-low): bit 6 (0x40) = KEY_M -> edge-triggered audio_muted toggle
	inc hl
	ld a , (key_m_mute_disabled)
	or a
	jr nz , _key_m_released
	bit 6 , (hl)
	jr nz , _key_m_released
	ld a , (key_m_prev)
	or a
	jr nz , _kb_row5
	ld a , #1
	ld (key_m_prev) , a
	ld a , (audio_muted)
	xor #1
	ld (audio_muted) , a
	xor a
	ld (audio_mute_silenced) , a
	jr _kb_row5
_key_m_released:
	xor a
	ld (key_m_prev) , a

_kb_row5:
	;; Row 5 (active-low): bit 7 (0x80) = KEY_SPACE -> bit 4 (0x10)
	inc hl
	bit 7 , (hl)
	jr nz , _kb_row7
	set 4 , c

_kb_row7:
	;; Row 7 (active-low -> cpl): E=bit2->6, W=bit3->1, S=bit4->0, D=bit5->2
	inc hl
	inc hl
	ld a , (hl)
	cpl
	or a
	jr z , _kb_row8
	bit 2 , a                           ;; KEY_E (0x0407) -> bit 6 (0x40)
	jr z , _kb_r7_w
	set 6 , c
_kb_r7_w:
	bit 3 , a                           ;; KEY_W (0x0807) -> bit 1 (0x02)
	jr z , _kb_r7_s
	set 1 , c
_kb_r7_s:
	bit 4 , a                           ;; KEY_S (0x1007) -> bit 0 (0x01)
	jr z , _kb_r7_d
	set 0 , c
_kb_r7_d:
	bit 5 , a                           ;; KEY_D (0x2007) -> bit 2 (0x04)
	jr z , _kb_row8
	set 2 , c

_kb_row8:
	;; Row 8 (active-low -> cpl): ESC=bit2->5, Q=bit3->7, A=bit5->3
	inc hl
	ld a , (hl)
	cpl
	or a
	jr z , _kb_row9
	bit 2 , a                           ;; KEY_ESC (0x0408) -> bit 5 (0x20)
	jr z , _kb_r8_q
	set 5 , c
_kb_r8_q:
	bit 3 , a                           ;; KEY_Q   (0x0808) -> bit 7 (0x80)
	jr z , _kb_r8_a
	set 7 , c
_kb_r8_a:
	bit 5 , a                           ;; KEY_A   (0x2008) -> bit 3 (0x08)
	jr z , _kb_row9
	set 3 , c

_kb_row9:
	;; Row 9 (active-low -> cpl): Joy0 Up/Down/Left/Right/Fire1/Fire2
	inc hl
	ld a , (hl)
	cpl
	or a
	jr z , _kb_done
	bit 0 , a                           ;; Joy0_Up    (0x0109) -> bit 1 (0x02)
	jr z , _kb_r9_down
	set 1 , c
_kb_r9_down:
	bit 1 , a                           ;; Joy0_Down  (0x0209) -> bit 0 (0x01)
	jr z , _kb_r9_left
	set 0 , c
_kb_r9_left:
	bit 2 , a                           ;; Joy0_Left  (0x0409) -> bit 3 (0x08)
	jr z , _kb_r9_right
	set 3 , c
_kb_r9_right:
	bit 3 , a                           ;; Joy0_Right (0x0809) -> bit 2 (0x04)
	jr z , _kb_r9_f1
	set 2 , c
_kb_r9_f1:
	bit 4 , a                           ;; Joy0_Fire1 (0x1009) -> bit 4 (0x10)
	jr z , _kb_r9_f2
	set 4 , c
_kb_r9_f2:
	bit 5 , a                           ;; Joy0_Fire2 (0x2009) -> bit 7 (0x80)
	jr z , _kb_done
	set 7 , c

_kb_done:
	ld a , c
	ld (actual_action) , a              ;; Store bitmask
	or a                                ;; Z/NZ flag for interruption handler
ret
