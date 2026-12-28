;; ============================================================================
;; floor_art.s - Procedural Room Floor Art & Wall Hardware Decoration
;;
;; Responsibilities:
;;   - Renders procedural PCB corner traces, central emblems, and wall LEDs.
;;   - Heals damaged floor-art regions on demand via a 7-bit dirty mask
;;     (floor_heal_needed), without erasing entities that overlap those zones.
;;
;; Dirty-Mask & Overlap Contract:
;;   - Bits 0..6 of floor_heal_needed correspond to 7 discrete floor-art regions
;;     (4 corners, 2 horizontal/vertical center traces, 1 center emblem).
;;   - When a projectile or entity erases part of a floor trace, its bit is set
;;     in floor_heal_needed.
;;   - redraw_room_floor_art_asm heals only the flagged regions and re-dirties
;;     the player (player_moved) and any overlapping enemies
;;     (mark_enemies_dirty_for_floor_mask_asm) so floor art never overwrites
;;     active sprites on screen.
;; ============================================================================

.area _DATA

.include "src/constants.inc"
.include "src/world/room_constants.inc"
.include "src/entities/enemy_constants.inc"

.globl cpct_getScreenPtr_asm
.globl cpct_drawSprite_asm
.globl cpct_drawSolidBox_asm
.globl cpct_getRandom_xsp40_u8_asm
.globl draw_room_tile
.globl floor_heal_needed
.globl dirty_groups
.globl active_objects_count
.globl frame_redraw_dirty
.globl player_position
.globl player_dirty_after
.globl check_floor_decor_overlap_asm
.globl mark_enemies_dirty_for_floor_mask_asm
.globl set_stairs
.globl actual_room
.globl all_defined_enemies
.globl burrower_hidden

;;===============================================================================
;; MOTHERBOARD 2.5D FLOOR ART (DROP-SHADOWS, PCB TRACES & ROOM EMBLEMS)
;;===============================================================================
PCB_CORNER_TL:
	.db #0xF0, #0xF0, #0xF0, #0x80
	.db #0xF0, #0x60, #0x00, #0x00
	.db #0xF0, #0x00, #0x00, #0x00
	.db #0xF0, #0x00, #0x00, #0x00
	.db #0xF0, #0x00, #0x00, #0x00
	.db #0x80, #0x00, #0x00, #0x00
	.db #0x80, #0x00, #0x00, #0x00
	.db #0x00, #0x00, #0x00, #0x00

PCB_CORNER_TR:
	.db #0x10, #0xF0, #0xF0, #0xF0
	.db #0x00, #0x00, #0x60, #0xF0
	.db #0x00, #0x00, #0x00, #0xF0
	.db #0x00, #0x00, #0x00, #0xF0
	.db #0x00, #0x00, #0x00, #0xF0
	.db #0x00, #0x00, #0x00, #0x10
	.db #0x00, #0x00, #0x00, #0x10
	.db #0x00, #0x00, #0x00, #0x00

;; 6x12 subtle CPU socket emblem
EMBLEM_CPU_SOCKET:
	.db #0x00, #0x80, #0x80, #0x80, #0x80, #0x00
	.db #0x00, #0xF0, #0x60, #0x60, #0xF0, #0x00
	.db #0xF0, #0x80, #0x00, #0x00, #0x10, #0xF0
	.db #0x00, #0x80, #0x00, #0x00, #0x10, #0x00
	.db #0xF0, #0x80, #0x60, #0x60, #0x10, #0xF0
	.db #0x00, #0x80, #0x00, #0x00, #0x10, #0x00
	.db #0xF0, #0x80, #0x00, #0x00, #0x10, #0xF0
	.db #0x00, #0x80, #0x00, #0x00, #0x10, #0x00
	.db #0xF0, #0x80, #0x60, #0x60, #0x10, #0xF0
	.db #0x00, #0x80, #0x00, #0x00, #0x10, #0x00
	.db #0x00, #0xF0, #0xF0, #0xF0, #0xF0, #0x00
	.db #0x00, #0x80, #0x80, #0x80, #0x80, #0x00

;; 4x12 Boss room skull / danger emblem
EMBLEM_BOSS_SKULL:
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x70, #0xF0, #0xF0, #0xE0
	.db #0xF0, #0xF0, #0xF0, #0xF0
	.db #0xF0, #0x0F, #0x0F, #0xF0
	.db #0xF0, #0x0F, #0x0F, #0xF0
	.db #0x70, #0xF0, #0xF0, #0xE0
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x00, #0xA0, #0x50, #0x00
	.db #0x00, #0xF0, #0xF0, #0x00
	.db #0x70, #0x00, #0x00, #0xE0
	.db #0x00, #0x70, #0xE0, #0x00
	.db #0x00, #0x00, #0x00, #0x00

;; 6x6 Object room pedestal under (40, 72) item
EMBLEM_PEDESTAL:
	.db #0x77, #0xFF, #0xFF, #0xFF, #0xFF, #0xEE
	.db #0xFF, #0x0F, #0x0F, #0x0F, #0x0F, #0xFF
	.db #0xF0, #0xF0, #0xF0, #0xF0, #0xF0, #0xF0
	.db #0x00, #0xF0, #0x80, #0x10, #0xF0, #0x00
	.db #0x00, #0xF0, #0xF0, #0xF0, #0xF0, #0x00
	.db #0x00, #0x77, #0xFF, #0xFF, #0xEE, #0x00

;; Living Amstrad hardware wall LED panels (4x16 Mode 1)
wall_anim_tick:: .db #0
WALL_LED_SLOTS:
	.db #12, #24, #20, #24, #56, #24, #64, #24
	.db #12, #184, #20, #184, #56, #184, #64, #184

WALL_LED_ON:
	.db #0x0F, #0x0F, #0x0F, #0x0F
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0x0F, #0x0F, #0x01
	.db #0x08, #0xF0, #0xF0, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0xFF, #0x6F, #0x01
	.db #0x08, #0xF6, #0xFF, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0x6F, #0xF6, #0x01
	.db #0x08, #0xFF, #0xFF, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0xF0, #0xF0, #0x01
	.db #0x08, #0x0F, #0x0F, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x0F, #0x0F, #0x0F, #0x0F

WALL_LED_OFF:
	.db #0x0F, #0x0F, #0x0F, #0x0F
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0x0F, #0x0F, #0x01
	.db #0x08, #0xF0, #0xF0, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0xF0, #0x00, #0x01
	.db #0x08, #0x00, #0xF0, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0x00, #0xF0, #0x01
	.db #0x08, #0xF0, #0x00, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0xF0, #0xF0, #0x01
	.db #0x08, #0x0F, #0x0F, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x08, #0x00, #0x00, #0x01
	.db #0x0F, #0x0F, #0x0F, #0x0F

floor_heal_cur: .db #0

.area _CODE

;;===============================================================================
;; REDRAW_ROOM_FLOOR_ART_ASM
;; Repaints only the floor-art regions flagged in floor_heal_needed
;; (bits 0..3 = corners, 4 = H traces, 5 = V traces, 6 = center emblem),
;; clears floor_heal_needed, sets dirty_groups bit 0 (and bit 1 only when
;; active_objects_count is non-zero), and marks the
;; player or overlapping enemies dirty so active sprites are not overwritten.
;;===============================================================================
redraw_room_floor_art_asm::
	ld hl , #floor_heal_needed
	ld a  , (hl)
	or a
	ret z
	ld (hl) , #0
	;; Suppress center-emblem (bit 6) heals while a 12x48 boss is active and visible
	bit 6 , a
	jr z  , _rrfa_mask_ok
	ld c  , a
	ld a  , (all_defined_enemies)
	or a
	jr z  , _rrfa_restore_c
	ld a  , (all_defined_enemies + 3)
	cp #ENEMY_OVERLORD
	jr z  , _rrfa_suppress_emblem
	cp #ENEMY_JUMPER
	jr z  , _rrfa_suppress_emblem
	cp #ENEMY_BURROWER
	jr nz , _rrfa_restore_c
	ld a  , (burrower_hidden)
	or a
	jr nz , _rrfa_restore_c
_rrfa_suppress_emblem:
	ld a  , c
	and #0xBF
	ret z
	jr _rrfa_mask_ok
_rrfa_restore_c:
	ld a  , c
_rrfa_mask_ok:
	ld (floor_heal_cur) , a
	ld hl , #dirty_groups
	set 0 , (hl)
	ld a  , (active_objects_count)
	or a
	jr z  , _rrfa_no_obj
	set 1 , (hl)
_rrfa_no_obj:
	ld a  , (floor_heal_cur)
	bit 0 , a
	call nz , _fa_corner_tl_top
	ld a  , (floor_heal_cur)
	bit 1 , a
	call nz , _fa_corner_tr_top
	ld a  , (floor_heal_cur)
	bit 2 , a
	call nz , _fa_corner_bl
	ld a  , (floor_heal_cur)
	bit 3 , a
	call nz , _fa_corner_br
	ld a  , (floor_heal_cur)
	bit 4 , a
	call nz , _fa_traces_h
	ld a  , (floor_heal_cur)
	bit 5 , a
	call nz , _fa_traces_v
	ld a  , (floor_heal_cur)
	bit 6 , a
	call nz , _fa_emblem
	ld hl , #player_position
	call check_floor_decor_overlap_asm
	ld hl , #floor_heal_cur
	and (hl)
	jr z  , _rrfa_chk_enemies
	ld a  , #1
	ld (frame_redraw_dirty) , a
	ld (player_dirty_after) , a
_rrfa_chk_enemies:
	ld a  , (floor_heal_cur)
	jp mark_enemies_dirty_for_floor_mask_asm

draw_room_floor_art::
	;; 1. Clear previous center emblem & pedestal areas
	ld c  , #35
	ld b  , #86
	ld e  , #10
	ld d  , #28
	ld a  , #0
	call _dr_box
	;; 2. 2.5D Inner wall drop-shadows (top & left) - unreachable by entities, room entry only
	ld c  , #4
	ld b  , #40
	ld e  , #72
	ld d  , #2
	ld a  , #0xA0
	call _dr_box
	ld c  , #4
	ld b  , #42
	ld e  , #1
	ld d  , #141
	ld a  , #0x80
	call _dr_box
	call _fa_corner_tl_top
	call _fa_corner_tr_top
	call _fa_corner_bl
	call _fa_corner_br
	call _fa_traces_h
	call _fa_traces_v
	jp _fa_emblem

_fa_corner_tl_top:
	ld c  , #6
	ld b  , #44
	ld e  , #4
	ld d  , #8
	ld hl , #PCB_CORNER_TL
	call _dr_spr
ret
_fa_corner_tr_top:
	ld c  , #70
	ld b  , #44
	ld e  , #4
	ld d  , #8
	ld hl , #PCB_CORNER_TR
	call _dr_spr
ret
_fa_corner_bl:
	ld c  , #6
	ld b  , #170
	ld e  , #4
	ld d  , #8
	ld hl , #PCB_CORNER_TL
	call _dr_spr
ret
_fa_corner_br:
	ld c  , #70
	ld b  , #170
	ld e  , #4
	ld d  , #8
	ld hl , #PCB_CORNER_TR
	call _dr_spr
ret
_fa_traces_h:
	ld c  , #10
	ld b  , #108
	ld e  , #10
	ld d  , #1
	ld a  , #0xF0
	call _dr_box
	ld c  , #60
	ld b  , #108
	ld e  , #10
	ld d  , #1
	ld a  , #0xF0
	call _dr_box
ret
_fa_traces_v:
	ld c  , #39
	ld b  , #46
	ld e  , #1
	ld d  , #14
	ld a  , #0x80
	call _dr_box
	ld c  , #39
	ld b  , #154
	ld e  , #1
	ld d  , #14
	ld a  , #0x80
	call _dr_box
ret

_fa_emblem:
	ld a  , (set_stairs)
	or a
	ret nz
	ld hl , #actual_room + 2
	ld a  , (hl)
	cp #OBJECT_ROOM
	jr z  , _fa_object
	cp #BOSSES_ROOM
	jr z  , _fa_boss
	ld c  , #37
	ld b  , #100
	ld e  , #6
	ld d  , #12
	ld hl , #EMBLEM_CPU_SOCKET
	call _dr_spr
ret
_fa_object:
	ld c  , #39
	ld b  , #88
	ld e  , #6
	ld d  , #6
	ld hl , #EMBLEM_PEDESTAL
	call _dr_spr
ret
_fa_boss:
	ld c  , #38
	ld b  , #100
	ld e  , #4
	ld d  , #12
	ld hl , #EMBLEM_BOSS_SKULL
	call _dr_spr
ret

_dr_box:
	push af
	push de
	ld de , #Screen_Start
	call cpct_getScreenPtr_asm
	ex de , hl
	pop bc
	pop af
	call cpct_drawSolidBox_asm
ret

_dr_spr:
	push hl
	push de
	ld de , #Screen_Start
	call cpct_getScreenPtr_asm
	ex de , hl
	pop bc
	pop hl
	call cpct_drawSprite_asm
ret

;;===============================================================================
;; UPDATE_WALL_HARDWARE_ASM
;; Advances wall_anim_tick; every 32 frames, toggles a random slot (0..7)
;; in WALL_LED_SLOTS between WALL_LED_ON and WALL_LED_OFF via draw_room_tile.
;;===============================================================================
update_wall_hardware_asm::
	ld hl , #wall_anim_tick
	inc (hl)
	ld a  , (hl)
	cp #32
	ret c
	ld (hl) , #0
	call cpct_getRandom_xsp40_u8_asm
	push af
	and #7
	add a
	ld hl , #WALL_LED_SLOTS
	ld e  , a
	ld d  , #0
	add hl , de
	ld c  , (hl)
	inc hl
	ld b  , (hl)
	pop af
	bit 3 , a
	ld hl , #WALL_LED_ON
	jr nz , _uwh_draw
	ld hl , #WALL_LED_OFF
_uwh_draw:
	call draw_room_tile
ret
