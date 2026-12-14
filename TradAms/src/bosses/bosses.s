.area _DATA

.globl all_defined_enemies
.globl JUMPER_SPRITE_NORMAL
.globl jumper_reset_asm
.globl BURROWER_SPRITE_NORMAL
.globl burrower_reset_asm
.globl SNAKE_SPRITE_HEAD
.globl SNAKE_SPRITE_BODY
.globl SNAKE_SPRITE_TAIL
.globl snake_reset_asm
.globl cpct_zx7b_decrunch_s_asm
.globl JUMPER_PACK_ZX7B_END
.globl BURROWER_PACK_ZX7B_END
.globl SNAKE_PACK_ZX7B_END
.globl get_enemy_position
.globl get_enemy_skills
.globl get_indexed_ptr_asm
.globl rebuild_active_enemies_asm
.globl actual_level
.globl room_combat_locked
.globl frame_redraw_dirty
.globl dirty_groups
.globl enemy_dirty_mask
.globl cpct_getRandom_lcg_u8_asm

ENEMY_JUMPER     = #3
ENEMY_BURROWER   = #4
ENEMY_SNAKE_HEAD = #5
ENEMY_SNAKE_BODY = #6
JUMPER_WIDTH     = #12                   ;; 3x player width (4)
JUMPER_HEIGHT    = #48                   ;; 3x player height (16)
states_filter    = #0x03

.area _CODE

;;===============================================================================
;; FUNCTION SET_BOSS_ROOM_ASM
;;===============================================================================
set_boss_room_asm::
	ld a  , (actual_level)
	or a
	jr z  , set_jumper_boss_asm
_sbr_mod3:
	cp #3
	jr c  , _sbr_mod_done
	sub #3
	jr _sbr_mod3
_sbr_mod_done:
	cp #1
	jr z  , set_jumper_boss_asm
	cp #2
	jr z  , set_burrower_boss_asm
	jr set_snake_boss_asm

set_jumper_boss_asm::
	ld hl , #JUMPER_PACK_ZX7B_END
	ld de , #0x847F
	call cpct_zx7b_decrunch_s_asm
	ld hl , #JUMPER_SPRITE_NORMAL
	ld a  , #ENEMY_JUMPER
	call _setup_boss_common
	jp jumper_reset_asm

set_burrower_boss_asm::
	ld hl , #BURROWER_PACK_ZX7B_END
	ld de , #0x86BF
	call cpct_zx7b_decrunch_s_asm
	ld hl , #BURROWER_SPRITE_NORMAL
	ld a  , #ENEMY_BURROWER
	call _setup_boss_common
	jp burrower_reset_asm

set_snake_boss_asm::
	ld hl , #SNAKE_PACK_ZX7B_END
	ld de , #0x80DF
	call cpct_zx7b_decrunch_s_asm

	;; Slot 0: Immune Head (6x16) at (36, 92)
	ld hl , #all_defined_enemies
	ld de , #SNAKE_SPRITE_HEAD
	ld (hl) , #1
	inc hl
	ld (hl) , d
	inc hl
	ld (hl) , e
	inc hl
	ld (hl) , #ENEMY_SNAKE_HEAD
	inc hl
	ld (hl) , #0

	ld c  , #0
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , #36
	ld 1(iy) , #6
	ld 2(iy) , #36
	ld 3(iy) , #92
	ld 4(iy) , #16
	ld 5(iy) , #92

	ld c  , #0
	call get_enemy_skills
	push hl
	pop iy
	ld 0(iy) , #2
	ld 1(iy) , #4
	ld 2(iy) , #99
	ld 3(iy) , #99
	ld 4(iy) , #2
	ld 5(iy) , #0
	ld 6(iy) , #0
	ld 7(iy) , #0

	;; Segment HP = min(25, 4 + actual_level)
	ld a  , (actual_level)
	add #4
	cp #26
	jr c  , _ssb_hp_ok
	ld a  , #25
_ssb_hp_ok:
	ld d  , a                       ;; D = per-segment HP

	;; Slots 1..5: Body segments (4x16), slot 5 uses SNAKE_SPRITE_TAIL
	ld b  , #5
	ld c  , #1
_ssb_seg_loop:
	push bc
	push de
	ld a  , c
	add a
	add a
	add c
	ld hl , #all_defined_enemies
	call get_indexed_ptr_asm
	ld de , #SNAKE_SPRITE_BODY
	ld a  , c
	cp #5
	jr nz , _ssb_spr_ok
	ld de , #SNAKE_SPRITE_TAIL
_ssb_spr_ok:
	ld (hl) , #1
	inc hl
	ld (hl) , d
	inc hl
	ld (hl) , e
	inc hl
	ld (hl) , #ENEMY_SNAKE_BODY
	inc hl
	ld (hl) , #0

	call get_enemy_position
	push hl
	pop iy
	;; Initial X = 36 - c * 6
	ld a  , c
	add a
	ld e  , a
	add a
	add e                           ;; A = c * 6
	ld e  , a
	ld a  , #36
	sub e
	ld 0(iy) , a
	ld 1(iy) , #4
	ld 2(iy) , a
	ld 3(iy) , #92
	ld 4(iy) , #16
	ld 5(iy) , #92

	call get_enemy_skills
	push hl
	pop iy
	pop de
	ld 0(iy) , #2
	ld 1(iy) , #4
	ld 2(iy) , d
	ld 3(iy) , d
	ld 4(iy) , #1
	ld 5(iy) , #0
	ld 6(iy) , #0
	ld 7(iy) , #0
	pop bc
	inc c
	djnz _ssb_seg_loop

	ld hl , #room_combat_locked
	ld (hl) , #1
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	ld hl , #enemy_dirty_mask
	ld (hl) , #0x3F
	ld hl , #dirty_groups
	set 2 , (hl)
	call snake_reset_asm
	jp rebuild_active_enemies_asm

;; Input: HL = sprite ptr, A = boss enemy type
_setup_boss_common:
	ex de , hl							;; DE = sprite ptr
	ld hl , #all_defined_enemies
	ld (hl) , #1						;; Active Boss
	inc hl
	ld (hl) , d
	inc hl
	ld (hl) , e
	inc hl
	ld (hl) , a
	inc hl
	ld (hl) , #0

	ld c , #0
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , #34						;; X Pos (room centre)
	ld 1(iy) , #JUMPER_WIDTH			;; Width
	ld 2(iy) , #34						;; Last X
	ld 3(iy) , #60						;; Y Pos
	ld 4(iy) , #JUMPER_HEIGHT			;; Height
	ld 5(iy) , #60						;; Last Y

	ld c , #0
	call get_enemy_skills
	push hl
	pop iy
	ld 0(iy) , #2						;; X Speed
	ld 1(iy) , #3						;; Y Speed
	ld hl , #actual_level
	ld b  , (hl)
	ld a  , #12
	inc b
	dec b
	jr z , _boss_hp_ready
_boss_hp_loop:
	add #4
	cp #100
	jr c , _boss_hp_next
	ld a , #100
	jr _boss_hp_ready
_boss_hp_next:
	djnz _boss_hp_loop
_boss_hp_ready:
	ld 2(iy) , a						;; Life
	ld 3(iy) , a						;; Max Life
	ld 4(iy) , #2						;; Damage
	ld 5(iy) , #0						;; Fire Rate
	ld 6(iy) , #0						;; Bullet Speed
	ld 7(iy) , #0						;; Bullet Range

	ld hl , #room_combat_locked
	ld (hl) , #1
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	ld hl , #enemy_dirty_mask
	set 0 , (hl)
	ld hl , #dirty_groups
	set 2 , (hl)
	jp rebuild_active_enemies_asm
;;(ret via rebuild_active_enemies_asm)

