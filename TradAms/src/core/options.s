;; ============================================================================
;; Module: core/options.s
;; Description:
;;   Global game-state flags, CPC hardware colour palettes (Mode 1, 4 inks
;;   each), and the 300Hz CPCtelera interrupt handler.
;;
;; Data Layouts:
;;   - actual_action: 8-bit input bitmask updated at 50Hz.
;;   - aim_action: 4-bit cursor aim bitmask (bit3=Left, bit2=Right, bit1=Up, bit0=Down).
;;   - change_room / change_level / actual_level: level & room progression.
;;   - raster_zone: 0..5 counter incremented on each 300Hz interrupt.
;;   - palette_*: 4-byte Gate Array hardware colour tables.
;;
;; Engine Integration:
;;   - interruption_function runs at 300Hz, driving sfx_update_asm,
;;     music_update_asm, and keyboard_function every 6th tick (50Hz).
;; ============================================================================
.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

actual_action:: .db #0      ;; Actual Action
aim_action::    .db #0      ;; 4-way cursor aim bitmask (L=bit3, R=bit2, U=bit1, D=bit0)

change_room:: .db #0		;; Change Room Flag

change_level:: .db #0		;; Change Level Flag

actual_level:: .db #0		;; Actual Level

run_rooms_cleared::   .db #0
run_items_collected:: .db #0

interruption:   .db interruption_value      ;; Wait interruptions
raster_zone::   .db #0                      ;; 0..5 across 300Hz frame interrupts

interruption_value = #6

.globl keyboard_function
.globl sfx_update_asm
.globl music_update_asm

palette_GREEN::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x52	;; BRIGHT GREEN
	.db #0x40	;; GREY

palette_WHITE::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x4B	;; WHITE
	.db #0x40	;; GREY

palette_RED::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x4C	;; Bright Red
	.db #0x40	;; GREY

palette_YELLOW::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x4A	;; Bright Yellow
	.db #0x40	;; GREY

palette_BLUEP::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x5F	;; Pastel Blue
	.db #0x40	;; GREY

palette_ORANGE::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x4E	;; Orange
	.db #0x40	;; GREY

palette_BLACK::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x58	;; PURPLE (keeps walls/HUD visible in HIDDEN_ROOM)
	.db #0x40	;; GREY

palette_MAUVE::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x5D	;; Mauve
	.db #0x40	;; GREY

palette_BIOME_CYAN::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x53	;; BRIGHT CYAN
	.db #0x40	;; GREY

palette_BIOME_MAGENTA::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x4D	;; BRIGHT MAGENTA
	.db #0x40	;; GREY

palette_BIOME_CRIMSON::
	.db #0x54	;; BLACK
	.db #0x44	;; BLUE
	.db #0x4E	;; ORANGE
	.db #0x4B	;; WHITE

.area _CODE 

;;===============================================================================
;; CODE SECTION
;;===============================================================================

;; ============================================================================
;; interruption_function
;;   300Hz CPCtelera interrupt handler. Updates raster_zone (0..5) every tick,
;;   and updates music_update_asm, sfx_update_asm, and keyboard_function every
;;   6th tick (50Hz).
;; Inputs: None.
;; Outputs: None.
;; Preserves: Registers saved by CPCtelera ISR wrapper.
;; ============================================================================
interruption_function::
	ld hl , #raster_zone
	inc (hl)
	ld a  , (hl)
	cp #6
	jr c  , _rz_ok
	ld (hl) , #0
_rz_ok:
	ld hl , #interruption 			;; Asign Interruption Value
	dec (hl)						;; Decement (HL)
	ld a , (hl)						;; A = Updated Interruption Value
	or a							;; Active Flags
	ret nz							;; RETURN IF A != 0 
	ld (hl) , #interruption_value	;; UPDATE interruption value
	call music_update_asm			;; 50Hz MUSIC UPDATE
	call sfx_update_asm				;; 50Hz SFX UPDATE
	call keyboard_function			;; KEYBOARD UPDATE
ret