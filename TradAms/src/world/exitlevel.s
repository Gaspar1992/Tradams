;; ============================================================================
;; exitlevel.s - Level-Exit Trapdoor Placement, Rendering & Collision
;;
;; Responsibilities:
;;   - Defines the 4x16 Mode 1 Stairs (cyber-hatch trapdoor) sprite.
;;   - Places the exit trapdoor at the first obstacle-free slot from
;;     STAIRS_CANDIDATES (5 candidate (X, Y) coordinates).
;;   - Draws, erases, and tests player collision to trigger level advance.
;;
;; Key Data & Engine Integration:
;;   - set_stairs: 0 = inactive, 1 = active on screen.
;;   - exit_position: External 6-byte TEntity updated by set_stairs_asm.
;;   - Increments change_level when player_position overlaps exit_position.
;; ============================================================================

.area _DATA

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
.globl position_entity
.globl draw_sprite_4w_vram_asm
.globl dirty_groups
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
;; Draws the Stairs sprite at exit_position when set_stairs != 0 and
;; dirty_groups bit 3 is set, clearing bit 3 without erasing/healing floor art.
;; Clobbers: AF, BC, DE, HL
;;===============================================================================
draw_stairs_asm::
    ld a  , (set_stairs)
    or a
    ret z
    ld hl , #dirty_groups
    bit 3 , (hl)
    ret z
    res 3 , (hl)
    ld hl , #exit_position
    call position_entity
    ld b  , #16
    ld hl , #Stairs
    jp draw_sprite_4w_vram_asm
;;===============================================================================
;; FUNCTION UNSET_STAIRS_ASM
;; Deactivates the exit trapdoor (set_stairs = 0), clears dirty_groups bit 3,
;; and erases exit_position once.
;; Clobbers: HL (plus clean_last_position_entity)
;;===============================================================================
unset_stairs_asm::
    ld hl , #set_stairs
    ld (hl) , #0
    ld hl , #dirty_groups
    res 3 , (hl)
    ld hl , #exit_position
    call clean_last_position_entity
ret
;;===============================================================================
;; FUNCTION SET_STAIRS_ASM
;; Selects the first obstacle-free (X, Y) slot from STAIRS_CANDIDATES
;; via check_obstacle_collision_asm, updates exit_position, sets
;; set_stairs = 1, and flags frame_redraw_dirty = 1.
;; Clobbers: AF, B, HL, IY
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
    ld hl , #dirty_groups
    set 3 , (hl)
    ld hl , #frame_redraw_dirty
    ld (hl) , #1
ret
;;===============================================================================
;; FUNCTION STAIRS_COLLISION_ASM
;; Checks player_position vs exit_position via collision_entities_asm
;; when set_stairs != 0; increments change_level on overlap.
;; Clobbers: AF, HL, IX, IY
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