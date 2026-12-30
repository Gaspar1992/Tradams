;; ============================================================================
;; Module: core/debug.s
;; Description:
;;   Developer-only debug overlay, hotkeys, and main-menu tier selector
;;   compiled only when DEBUG_BUILD != 0 (via src/build_mode.inc).
;;
;; Data Layouts:
;;   - DBG_TIER_KEYS: CPCtelera keycodes for keys 0..4 to force unlock tiers.
;;   - debug_key_cooldown / debug_hud_tick: debounce & HUD refresh throttlers.
;;
;; Engine Integration:
;;   - debug_update_asm & debug_draw_hud_asm are called from game.s main loop.
;;   - debug_menu_draw_asm & debug_menu_input_asm hook into main_menu.
;; ============================================================================
.include "src/build_mode.inc"

.ifne DEBUG_BUILD

.area _DATA

.globl cpct_isKeyPressed_asm
.globl player_add_consumables_values_asm
.globl all_defined_enemies
.globl all_enemy_skills
.globl change_level
.globl actual_room
.globl count_active_enemies_asm
.globl room_combat_locked
.globl draw_text_at_asm
.globl draw_sentence
.globl int_to_string_asm
.globl max_unlocked_tier
.globl get_max_level_cap_asm
.globl snake_total_hp

debug_key_cooldown: .db #0
debug_hud_tick:     .db #0
dbg_tmp_val:        .db #0
_dbg_lbl_buf:       .db #0 , #99

DBG_HUD_TABLE:
	.db 18                ;; R = actual_room[0]
	.dw actual_room
	.db 20                ;; T = actual_room[2]
	.dw actual_room + 2
	.db 5                 ;; E = active enemies
	.dw dbg_tmp_val
	.db 12                ;; L = room_combat_locked
	.dw room_combat_locked

DBG_MENU_HDR: .db 4 , 5 , 22 , 0 , 20 , 0 , 99 ;; "DEV T "
DBG_CAP_LBL:  .db 0 , 13 , 0 , 99              ;; " M "
DBG_TIER_KEYS:
	.dw #0x0104 , #0x0108 , #0x0208 , #0x0207 , #0x0107 ;; Key_0..Key_4

.area _CODE

;; ============================================================================
;; _dbg_scan_keys
;;   Scans a table of .dw CPCtelera keycodes for the first pressed key.
;; Inputs: HL = pointer to .dw keycode table, B = entry count.
;; Outputs: A = 1 (NZ) and C = 0-based index if pressed, else A = 0 (Z).
;; Preserves: IX, IY.
;; ============================================================================
_dbg_scan_keys:
	ld c  , #0
_dsk_loop:
	push bc
	push hl
	ld e  , (hl)
	inc hl
	ld d  , (hl)
	ex de , hl
	call cpct_isKeyPressed_asm
	pop hl
	pop bc
	or a
	jr nz , _dsk_hit
	inc hl
	inc hl
	inc c
	djnz _dsk_loop
	xor a
ret
_dsk_hit:
	ld a  , #1
	or a
ret

;; ============================================================================
;; debug_update_asm
;;   Polls dev hotkeys with a 15-frame cooldown: Key 1 grants +5 keys and +5
;;   mines, Key 2 kills all active enemies in the room, Key 3 advances level.
;; Inputs: None.
;; Outputs: None.
;; Preserves: None (clobbers A, BC, DE, HL, IX, IY).
;; ============================================================================
debug_update_asm::
	ld hl , #debug_key_cooldown
	ld a  , (hl)
	or a
	jr z  , _dbg_check_keys
	dec (hl)
	ret
_dbg_check_keys:
	ld hl , #DBG_TIER_KEYS + 2   ;; Key_1..Key_3
	ld b  , #3
	call _dbg_scan_keys
	ret z
	ld hl , #debug_key_cooldown
	ld (hl) , #15
	ld a  , c
	or a
	jr z  , _dbg_act_k1
	dec a
	jr z  , _dbg_act_k2
	ld hl , #change_level        ;; Key_3: jump to next level
	ld (hl) , #1
ret
_dbg_act_k1:                         ;; Key_1: +5 keys, +5 mines
	ld a  , #1
	ld e  , #5
	call player_add_consumables_values_asm
	ld a  , #2
	ld e  , #5
	jp player_add_consumables_values_asm
_dbg_act_k2:                         ;; Key_2: kill all active enemies in room
	ld ix , #all_defined_enemies
	ld iy , #all_enemy_skills
	ld b  , #8
_dbg_kill_loop:
	ld a  , 0(ix)
	or a
	jr z  , _dbg_kill_next
	ld 2(iy) , #0
_dbg_kill_next:
	ld de , #5
	add ix , de
	ld de , #8
	add iy , de
	djnz _dbg_kill_loop
	xor a
	ld (snake_total_hp) , a
ret

;; ============================================================================
;; debug_draw_hud_asm
;;   Draws compact room/entity diagnostics at Y=12 every 8th frame:
;;   R=actual_room[0], T=actual_room[2], E=active enemies, L=combat lock.
;; Inputs: None.
;; Outputs: None.
;; Preserves: None (clobbers A, BC, DE, HL, IX).
;; ============================================================================
debug_draw_hud_asm::
	ld hl , #debug_hud_tick
	inc (hl)
	ld a  , (hl)
	and #7
	ret nz
	call count_active_enemies_asm
	ld (dbg_tmp_val) , a
	ld hl , #DBG_HUD_TABLE
	ld bc , #(4 << 8) | 56       ;; B = 4 entries, C = X=56 (+6 per entry)
_dbg_hud_loop:
	push bc
	ld a  , (hl)
	ld (_dbg_lbl_buf) , a
	inc hl
	ld e  , (hl)
	inc hl
	ld d  , (hl)
	inc hl
	push hl
	push de
	ld b  , #12
	ld hl , #_dbg_lbl_buf
	call draw_text_at_asm
	pop hl
	call _dbg_draw_u8
	pop hl
	pop bc
	ld a  , c
	add #6
	ld c  , a
	djnz _dbg_hud_loop
ret

;; ============================================================================
;; debug_menu_draw_asm
;;   Renders the active max_unlocked_tier and level cap banner at (10, 184)
;;   on the main menu screen.
;; Inputs: None.
;; Outputs: None.
;; Preserves: None (clobbers A, HL, IX).
;; ============================================================================
debug_menu_draw_asm::
	ld c  , #10
	ld b  , #184
	ld hl , #DBG_MENU_HDR
	call draw_text_at_asm
	ld hl , #max_unlocked_tier
	call _dbg_draw_u8
	ld hl , #DBG_CAP_LBL
	call draw_sentence
	call get_max_level_cap_asm
	ld hl , #dbg_tmp_val
	ld (hl) , a
_dbg_draw_u8:
	call int_to_string_asm
	jp draw_sentence

;; ============================================================================
;; debug_menu_input_asm
;;   Checks keys 0..4 on the main menu to set max_unlocked_tier directly and
;;   redraws the dev banner if changed.
;; Inputs: None.
;; Outputs: A = 1 (NZ) if a tier key was pressed, 0 (Z) otherwise.
;; Preserves: None (clobbers A, BC, DE, HL, IX).
;; ============================================================================
debug_menu_input_asm::
	ld hl , #DBG_TIER_KEYS
	ld b  , #5
	call _dbg_scan_keys
	ret z
	ld a  , c
	ld (max_unlocked_tier) , a
	call debug_menu_draw_asm
	ld a  , #1
	or a
ret

.endif
