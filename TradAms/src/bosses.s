.area _DATA

.globl all_defined_enemies
.globl ENEMY_ROBOT_SPRITE
.globl get_enemy_position
.globl get_enemy_skills
.globl actual_level
.globl room_combat_locked
.globl cpct_getRandom_lcg_u8_asm

ENEMY_ROBOT  = #1
ROBOT_WIDTH  = #4
ROBOT_HEIGHT = #16
states_filter = #0x03

.area _CODE

;;===============================================================================
;; FUNCTION SET_BOSS_ROOM_ASM
;;===============================================================================
set_boss_room_asm::
	ld hl , #all_defined_enemies
	ld (hl) , #1						;; Active Boss
	inc hl
	ld ix , #ENEMY_ROBOT_SPRITE
	ld a , 1(ix)
	ld (hl) , a
	inc hl
	ld a , 0(ix)
	ld (hl) , a
	inc hl
	ld (hl) , #ENEMY_ROBOT
	inc hl
	push hl
	call cpct_getRandom_lcg_u8_asm
	pop hl
	and #states_filter
	ld (hl) , a

	ld c , #0
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , #38						;; X Pos
	ld 1(iy) , #ROBOT_WIDTH				;; Width
	ld 2(iy) , #38						;; Last X
	ld 3(iy) , #84						;; Y Pos
	ld 4(iy) , #ROBOT_HEIGHT			;; Height
	ld 5(iy) , #83						;; Last Y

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
ret

