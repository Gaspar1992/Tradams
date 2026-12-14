.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

width_stairs = #4
height_stairs = #16

Stairs:
	;; Cyber-hatch trapdoor (4x16 Mode 1): blue PCB pins + accent bevel + metallic rungs
	.db #0xFF, #0xFF, #0xFF, #0xFF
	.db #0xF9, #0xF0, #0xF0, #0xF9
	.db #0x99, #0x00, #0x00, #0x99
	.db #0xB9, #0x0F, #0x0F, #0x9D
	.db #0x99, #0x00, #0x00, #0x99
	.db #0x99, #0x00, #0x00, #0x99
	.db #0xB9, #0x0F, #0x0F, #0x9D
	.db #0x99, #0x00, #0x00, #0x99
	.db #0x99, #0x00, #0x00, #0x99
	.db #0xB9, #0x0F, #0x0F, #0x9D
	.db #0x99, #0x00, #0x00, #0x99
	.db #0x99, #0x00, #0x00, #0x99
	.db #0xB9, #0x0F, #0x0F, #0x9D
	.db #0x99, #0x00, #0x00, #0x99
	.db #0xF9, #0xF0, #0xF0, #0xF9
	.db #0xFF, #0xFF, #0xFF, #0xFF

set_stairs:: .db #0

.globl exit_position
.globl collision_entities_asm
.globl draw_entity_asm
.globl change_level
.globl clean_last_position_entity
.globl player_position
.globl check_obstacle_collision_asm
.globl frame_redraw_dirty

STAIRS_CANDIDATES:
	.db #38 , #96
	.db #38 , #124
	.db #38 , #68
	.db #28 , #96
	.db #48 , #96

.area _CODE 

;;===============================================================================
;; FUNCTION DRAW_STAIRS_ASM
;;===============================================================================
draw_stairs_asm::
    ld hl , #set_stairs
    ld  a , (hl)
    or  a 
    ret z
    ld de , #Stairs
    ld hl , #exit_position
    call draw_entity_asm
ret
;;===============================================================================
;; FUNCTION UNSET_STAIRS_ASM
;;===============================================================================
unset_stairs_asm::
    ld hl , #set_stairs
    ld (hl) , #0
    ld hl , #exit_position
    call clean_last_position_entity
ret
;;===============================================================================
;; FUNCTION SET_STAIRS_ASM
;;===============================================================================
set_stairs_asm::
    ld hl , #STAIRS_CANDIDATES
    ld iy , #exit_position
    ld b  , #5
_loop_stairs_pos:
    ld a  , (hl)
    ld 0(iy) , a
    ld 2(iy) , a
    inc hl
    ld a  , (hl)
    ld 3(iy) , a
    ld 5(iy) , a
    dec hl
    push bc
    push hl
    call check_obstacle_collision_asm
    pop hl
    pop bc
    or a
    jr z , _stairs_slot_ok
    inc hl
    inc hl
    djnz _loop_stairs_pos
_stairs_slot_ok:
    ld hl , #exit_position
    call clean_last_position_entity
    ld hl , #set_stairs
    ld (hl) , #1
    ld hl , #frame_redraw_dirty
    ld (hl) , #1
ret
;;===============================================================================
;; FUNCTION STAIRS_COLLISION_ASM
;;===============================================================================
stairs_collision_asm::
    ld hl , #set_stairs
    ld  a , (hl)
    or  a 
    ret z
    ld ix , #player_position
    ld iy , #exit_position
    call collision_entities_asm
    or a 
    ret z
    ld hl , #change_level
    inc (hl) 
ret