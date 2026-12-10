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

debug_key_cooldown: .db #0
debug_hud_tick:     .db #0
dbg_tmp_val:        .db #0

DBG_R: .db 18 , 99   ;; R
DBG_T: .db 20 , 99   ;; T
DBG_E: .db 5  , 99   ;; E
DBG_L: .db 12 , 99   ;; L

.area _CODE

;;===============================================================================
;; FUNCTION DEBUG_UPDATE_ASM (DEV ONLY: 1=+5 keys/mines, 2=clear enemies, 3=next lvl)
;;===============================================================================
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
	ld b  , #3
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

;;===============================================================================
;; FUNCTION DEBUG_DRAW_HUD_ASM (DEV ONLY: R=room T=type E=enemies L=lock)
;;===============================================================================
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

.endif
