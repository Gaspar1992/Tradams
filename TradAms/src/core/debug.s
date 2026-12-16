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
.globl Sentences_values
.globl draw_sentence
.globl int_to_string_asm
.globl max_unlocked_tier
.globl get_max_level_cap_asm

debug_key_cooldown: .db #0
debug_hud_tick:     .db #0
dbg_tmp_val:        .db #0

DBG_R: .db 18 , 99   ;; R
DBG_T: .db 20 , 99   ;; T
DBG_E: .db 5  , 99   ;; E
DBG_L: .db 12 , 99   ;; L
DBG_MENU_HDR: .db 4 , 5 , 22 , 0 , 27 , 0 , 31 , 0 , 20 , 9 , 5 , 18 , 0 , 99 ;; "DEV 0 4 TIER "
DBG_CAP_LBL:  .db 0 , 13 , 1 , 24 , 0 , 99 ;; " MAX "
DBG_TIER_KEYS:
	.dw #0x0104 , #0x0108 , #0x0208 , #0x0207 , #0x0107 ;; Key_0..Key_4

.area _CODE

;; ============================================================================
;; debug_update_asm
;;   Polls dev hotkeys with a 15-frame cooldown: Key 1 grants +5 keys and +5
;;   mines, Key 2 kills all active enemies in the room, Key 3 advances level.
;; Inputs: None.
;; Outputs: None.
;; Preserves: None (clobbers A, B, DE, HL, IX, IY).
;; ============================================================================
debug_update_asm::
	ld hl , #debug_key_cooldown
	ld a  , (hl)
	or a
	jr z , _dbg_check_keys
	dec (hl)
	ret
_dbg_check_keys:
	ld hl , #0x0108              ;; Key_1: +5 keys, +5 mines
	call cpct_isKeyPressed_asm
	or a
	jr z , _dbg_chk_k2
	ld a , #1
	ld e , #5
	call player_add_consumables_values_asm
	ld a , #2
	ld e , #5
	call player_add_consumables_values_asm
	jr _dbg_set_cd
_dbg_chk_k2:
	ld hl , #0x0208              ;; Key_2: kill all active enemies in room
	call cpct_isKeyPressed_asm
	or a
	jr z , _dbg_chk_k3
	ld ix , #all_defined_enemies
	ld iy , #all_enemy_skills
	ld b  , #8
_dbg_kill_loop:
	ld a  , 0(ix)
	or a
	jr z , _dbg_kill_next
	ld 2(iy) , #0
_dbg_kill_next:
	ld de , #5
	add ix , de
	ld de , #8
	add iy , de
	djnz _dbg_kill_loop
	jr _dbg_set_cd
_dbg_chk_k3:
	ld hl , #0x0207              ;; Key_3: jump to next level
	call cpct_isKeyPressed_asm
	or a
	ret z
	ld hl , #change_level
	ld (hl) , #1
_dbg_set_cd:
	ld hl , #debug_key_cooldown
	ld (hl) , #15
ret

;; ============================================================================
;; debug_draw_hud_asm
;;   Draws compact room/entity diagnostics at Y=12 every 8th frame:
;;   R=actual_room[0], T=actual_room[2], E=active enemies, L=combat lock.
;; Inputs: None.
;; Outputs: None.
;; Preserves: None (clobbers A, C, DE, HL, IX).
;; ============================================================================
debug_draw_hud_asm::
	ld hl , #debug_hud_tick
	inc (hl)
	ld a  , (hl)
	and #7
	ret nz

	;; R = actual_room[0] at X=56, Y=0
	ld c , #56
	ld hl , #DBG_R
	ld de , #actual_room
	call _dbg_draw_pair

	;; T = actual_room[2] at X=62, Y=0
	ld c , #62
	ld hl , #DBG_T
	ld de , #actual_room
	inc de
	inc de
	call _dbg_draw_pair

	;; E = active enemies at X=68, Y=0
	call count_active_enemies_asm
	ld hl , #dbg_tmp_val
	ld (hl) , a
	ex de , hl
	ld c , #68
	ld hl , #DBG_E
	call _dbg_draw_pair

	;; L = room_combat_locked at X=74, Y=0
	ld c , #74
	ld hl , #DBG_L
	ld de , #room_combat_locked
	call _dbg_draw_pair
ret

;; Input: C = X pos, HL = label sentence, DE = pointer to 8-bit value
_dbg_draw_pair:
	push de
	push hl
	ld ix , #Sentences_values
	ld 0(ix) , c
	ld 1(ix) , #12
	ld 2(ix) , #0
	pop hl
	call draw_sentence
	pop hl
	call int_to_string_asm
	call draw_sentence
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
	ld ix , #Sentences_values
	ld 0(ix) , #10
	ld 1(ix) , #184
	ld 2(ix) , #0
	ld hl , #DBG_MENU_HDR
	call draw_sentence
	ld hl , #max_unlocked_tier
	call int_to_string_asm
	call draw_sentence
	ld hl , #DBG_CAP_LBL
	call draw_sentence
	call get_max_level_cap_asm
	ld hl , #dbg_tmp_val
	ld (hl) , a
	call int_to_string_asm
	call draw_sentence
ret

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
	ld c  , #0
_dmi_loop:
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
	jr nz , _dmi_hit
	inc hl
	inc hl
	inc c
	djnz _dmi_loop
	xor a
ret
_dmi_hit:
	ld a  , c
	ld (max_unlocked_tier) , a
	call debug_menu_draw_asm
	ld a  , #1
	or a
ret

.endif
