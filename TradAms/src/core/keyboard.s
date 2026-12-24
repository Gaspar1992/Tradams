;; ============================================================================
;; Module: core/keyboard.s
;; Description:
;;   Reads Amstrad CPC keyboard matrix rows and Joystick 0 directly from
;;   CPCtelera's _cpct_keyboardStatusBuffer (after ISR-safe
;;   cpct_scanKeyboard_i_asm) into the 8-bit actual_action bitmask:
;;     bit 0=S/Down, 1=W/Up, 2=D/Right, 3=A/Left, 4=Space/Fire1,
;;     5=ESC/P/Joy0 hold, 6=E/Joy0 chord pulse (Mine), 7=Q/Fire2 (Dash).
;;   Also handles edge-triggered Key_M audio mute toggling (suppressed in
;;   codes_menu_bucle via key_m_mute_disabled).
;;
;; Engine Integration:
;;   - Called from the 50 Hz game frame loop / ISR (interruption_function).
;;   - Writes actual_action (options.s) and toggles audio_muted (sfx.s).
;; ============================================================================

.area _DATA
;;===============================================================================
;; DEFINED STATE
;;===============================================================================

key_m_prev::          .db #0  ;; Debounce state for Key_M edge detection
key_m_mute_disabled::    .db #0 ;; Non-zero while codes_menu_bucle uses Key_M as letter M
audio_mute_hud_pending:: .db #0 ;; Pending row-2 HUD toast flag (consumed outside ISR)
joy0_chord_ticks::    .db #0  ;; Consecutive 50Hz ticks with both Joy0 fire buttons held
joy0_chord_state::    .db #0  ;; 0=idle, 1=chord armed, 2=consumed (pause or lingering release)
joy0_chord_hold_ticks = #25   ;; 25 * 20ms = 0.5s hold -> Pause (bit 5)

;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _CODE

.globl cpct_scanKeyboard_i_asm
.globl _cpct_keyboardStatusBuffer

.globl actual_action
.globl aim_action
.globl audio_muted
.globl audio_mute_silenced

;; ============================================================================
;; keyboard_function
;;   Scans CPC keyboard/joystick rows directly from _cpct_keyboardStatusBuffer
;;   using ISR-safe cpct_scanKeyboard_i_asm, updates actual_action bitmask
;;   including Joy0 Fire1+Fire2 chord (short release -> mine, 0.5s hold -> pause),
;;   and toggles audio_muted on Key_M rising edge when key_m_mute_disabled == 0.
;; Inputs: None.
;; Outputs: A = C = actual_action bitmask; Z flag set if no bound input pressed.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
keyboard_function::
	call cpct_scanKeyboard_i_asm        ;; Read KeyBoard (rows 0..9 incl. Joy0, ISR-safe)
	ld hl , #_cpct_keyboardStatusBuffer
	ld d , #0                           ;; D = aim_action bitmask (3=L, 2=R, 1=U, 0=D)
	ld a , (hl)                         ;; Row 0 (active-low -> cpl): Up=bit0, Right=bit1, Down=bit2
	cpl
	or a
	jr z , _kb_row1
	bit 0 , a                           ;; Key_CursorUp (0x0100) -> bit 1 (0x02)
	jr z , _kb_r0_right
	set 1 , d
_kb_r0_right:
	bit 1 , a                           ;; Key_CursorRight (0x0200) -> bit 2 (0x04)
	jr z , _kb_r0_down
	set 2 , d
_kb_r0_down:
	bit 2 , a                           ;; Key_CursorDown (0x0400) -> bit 0 (0x01)
	jr z , _kb_row1
	set 0 , d
_kb_row1:
	inc hl                              ;; Row 1 (active-low): bit 0 = Key_CursorLeft (0x0101)
	bit 0 , (hl)
	jr nz , _kb_store_aim
	set 3 , d
_kb_store_aim:
	ld a , d
	ld (aim_action) , a
	inc hl                              ;; Row 2 (skip)
	inc hl                              ;; Row 3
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
	ld a , #1
	ld (audio_mute_hud_pending) , a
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
	ld b , #0                           ;; B bit 0 = Joy0_Fire1, bit 1 = Joy0_Fire2
	or a
	jr z , _j0_not_both                 ;; Still tick chord release when row 9 idle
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
	bit 4 , a                           ;; Joy0_Fire1 (0x1009)
	jr z , _kb_r9_f2
	set 0 , b
_kb_r9_f2:
	bit 5 , a                           ;; Joy0_Fire2 (0x2009)
	jr z , _j0_check_chord
	set 1 , b

_j0_check_chord:
	ld a , b
	cp #3                               ;; Both Fire1 and Fire2 held?
	jr nz , _j0_not_both
	ld a , (joy0_chord_state)
	cp #2                               ;; Already consumed by pause hold?
	jr nz , _j0_chord_tick
	set 5 , c                           ;; Keep pause asserted while held
	jr _kb_done
_j0_chord_tick:
	ld hl , #joy0_chord_ticks
	inc (hl)
	ld a , (hl)
	cp #joy0_chord_hold_ticks
	jr c , _j0_chord_arm
	ld (hl) , #joy0_chord_hold_ticks
	ld a , #2
	ld (joy0_chord_state) , a
	set 5 , c                           ;; 0.5s hold -> Pause (bit 5)
	jr _kb_done
_j0_chord_arm:
	ld a , #1
	ld (joy0_chord_state) , a
	jr _kb_done
_j0_not_both:
	xor a
	ld (joy0_chord_ticks) , a
	ld a , (joy0_chord_state)
	or a
	jr z , _j0_single_fire              ;; Idle: pass single Fire1/Fire2 through
	cp #1
	jr nz , _j0_chord_consumed
	set 6 , c                           ;; Short chord released -> Mine pulse (bit 6)
	ld a , b
	or a
	jr z , _j0_chord_clear
	ld a , #2                           ;; One fire lingering: consume until released
	ld (joy0_chord_state) , a
	jr _kb_done
_j0_chord_consumed:
	ld a , b
	or a
	jr nz , _kb_done                    ;; Wait for both fire buttons to release
_j0_chord_clear:
	xor a
	ld (joy0_chord_state) , a
	jr _kb_done
_j0_single_fire:
	bit 0 , b
	jr z , _j0_single_f2
	set 4 , c                           ;; Joy0_Fire1 -> bit 4 (Shoot)
_j0_single_f2:
	bit 1 , b
	jr z , _kb_done
	set 7 , c                           ;; Joy0_Fire2 -> bit 7 (Dash)

_kb_done:
	ld a , c
	ld (actual_action) , a              ;; Store bitmask
	or a                                ;; Z/NZ flag for interruption handler
ret
