;; ============================================================================
;; door.s - Room Door Rendering, Collision, Unlocking & Secret Glitch Wall
;;
;; Responsibilities:
;;   - Decompresses ZX7B-packed door sprites (DOOR_PACK_ZX7B) once into
;;     0xA600..0xAD7F (15 frames: 5 DOWN, 5 RIGHT, 5 LEFT; UP uses V-flipped DOWN).
;;   - Handles player-door collision, key consumption, mine-breached locked doors,
;;     and room-transition trigger setup (change_room).
;;   - Manages the per-level destructible secret wall (secret_wall_room /
;;     secret_wall_dir) that opens a portal to/from the hidden glitch room.
;;
;; Key Data Layouts:
;;   - DOORS_POSITIONS (4 x 2 bytes): Screen (X, Y) byte coordinates for
;;     0=DOWN (0xB824), 1=UP (0x1824), 2=RIGHT (0x584C), 3=LEFT (0x5800).
;;   - EXISTING_DOORS (4 bytes): -1 = no door, 0 = key-locked, 1 = open.
;;   - door_entry_cd: Frame cooldown after entering a room to prevent bounce-back.
;;
;; Engine Integration:
;;   - Called by room.s (draw_door_room) and main/collision loops
;;     (doors_collision_asm, try_blast_locked_doors_asm).
;; ============================================================================

.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

.include "src/constants.inc"

TRADAMS_DOWN_DOOR_TILESET: 
    .dw TRADAMS_DOWN_DOOR_1 , TRADAMS_DOWN_DOOR_2
    .dw TRADAMS_DOWN_DOOR_3 , TRADAMS_DOWN_DOOR_4
    .dw TRADAMS_DOWN_DOOR_5

TRADAMS_DOWN_DOOR_WIDTH = #8
TRADAMS_DOWN_DOOR_HEIGHT = #16

TRADAMS_RIGHT_DOOR_TILESET: 
    .dw TRADAMS_RIGHT_DOOR_1 , TRADAMS_RIGHT_DOOR_2
    .dw TRADAMS_RIGHT_DOOR_3 , TRADAMS_RIGHT_DOOR_4
    .dw TRADAMS_RIGHT_DOOR_5

TRADAMS_RIGHT_DOOR_WIDTH = #4
TRADAMS_RIGHT_DOOR_HEIGHT = #32

TRADAMS_LEFT_DOOR_TILESET: 
    .dw TRADAMS_LEFT_DOOR_1 , TRADAMS_LEFT_DOOR_2
    .dw TRADAMS_LEFT_DOOR_3 , TRADAMS_LEFT_DOOR_4
    .dw TRADAMS_LEFT_DOOR_5

TRADAMS_LEFT_DOOR_WIDTH = #4
TRADAMS_LEFT_DOOR_HEIGHT = #32

;; Door sprites (ZX7B compressed, decompressed once to 0xA600..0xAD7F)
doors_sprites_ready:: .db #0
TRADAMS_DOWN_DOOR_1 == #0xA600
TRADAMS_DOWN_DOOR_2 == #0xA680
TRADAMS_DOWN_DOOR_3 == #0xA700
TRADAMS_DOWN_DOOR_4 == #0xA780
TRADAMS_DOWN_DOOR_5 == #0xA800
TRADAMS_RIGHT_DOOR_1 == #0xA880
TRADAMS_RIGHT_DOOR_2 == #0xA900
TRADAMS_RIGHT_DOOR_3 == #0xA980
TRADAMS_RIGHT_DOOR_4 == #0xAA00
TRADAMS_RIGHT_DOOR_5 == #0xAA80
TRADAMS_LEFT_DOOR_1 == #0xAB00
TRADAMS_LEFT_DOOR_2 == #0xAB80
TRADAMS_LEFT_DOOR_3 == #0xAC00
TRADAMS_LEFT_DOOR_4 == #0xAC80
TRADAMS_LEFT_DOOR_5 == #0xAD00

DOOR_PACK_ZX7B::
	.db #0xC0 , #0xAA , #0x7F , #0x6A , #0xF9 , #0xF9 , #0x7F , #0xB2 , #0x00 , #0x7F , #0xBB , #0x1F
	.db #0xE7 , #0x0F , #0xA3 , #0x3D , #0x1F , #0xD5 , #0xCB , #0x0F , #0x28 , #0x7F , #0x07 , #0xDD
	.db #0x7F , #0x07 , #0xC7 , #0x7F , #0x34 , #0xC7 , #0x1B , #0x0F , #0x33 , #0x7F , #0xB7 , #0x5D
	.db #0xDE , #0x7F , #0xBF , #0x46 , #0xDF , #0x7F , #0x8F , #0x46 , #0x1F , #0x7F , #0x00 , #0x76
	.db #0x7F , #0xF7 , #0x47 , #0xFE , #0x7F , #0x46 , #0x57 , #0x7F , #0x0F , #0xFB , #0x0F , #0xFD
	.db #0x7F , #0xB5 , #0x0F , #0x3D , #0x57 , #0x03 , #0x67 , #0xF2 , #0x7F , #0x0F , #0xEF , #0x3E
	.db #0x03 , #0xD5 , #0x3B , #0x7F , #0x03 , #0xFB , #0x07 , #0xFF , #0x7F , #0xF4 , #0x5B , #0x08
	.db #0x01 , #0x1F , #0x0F , #0x64 , #0x8C , #0x13 , #0xFF , #0x7F , #0x62 , #0xFB , #0x84 , #0x12
	.db #0xFD , #0x7F , #0x61 , #0x0F , #0x7F , #0x77 , #0xF4 , #0x07 , #0xF2 , #0x7F , #0x2D , #0x03
	.db #0xD1 , #0xC8 , #0x31 , #0xF2 , #0xF4 , #0x7F , #0x03 , #0xE1 , #0x07 , #0x5B , #0x7F , #0xFD
	.db #0x7F , #0xC8 , #0x07 , #0x31 , #0xFB , #0x7F , #0x50 , #0xE6 , #0x07 , #0x4E , #0x7F , #0xF2
	.db #0x7F , #0x5E , #0x60 , #0xF4 , #0xCB , #0x0F , #0xCF , #0x3E , #0xFD , #0xEA , #0x07 , #0x8A
	.db #0x75 , #0xFB , #0x7F , #0x1F , #0x79 , #0xCF , #0x1F , #0x07 , #0xF4 , #0x1F , #0x0F , #0x07
	.db #0xFE , #0xFF , #0x7F , #0xFD , #0x2F , #0xDA , #0xFB , #0x7F , #0xFF , #0x7E , #0x5A , #0x33
	.db #0xFF , #0x7F , #0xF2 , #0xE4 , #0x32 , #0x1E , #0x72 , #0xF4 , #0x7F , #0x03 , #0xF3 , #0x88
	.db #0x11 , #0xFF , #0xFF , #0x7F , #0x03 , #0xF0 , #0xC4 , #0x32 , #0xFD , #0xFB , #0x7F , #0x10
	.db #0x79 , #0x80 , #0x07 , #0xC8 , #0x10 , #0xE9 , #0x7F , #0xEE , #0x07 , #0xC2 , #0x77 , #0xEF
	.db #0x7E , #0x37 , #0x62 , #0xE7 , #0x0F , #0xB4 , #0x3D , #0x07 , #0x1A , #0xCB , #0x0F , #0xAD
	.db #0x3E , #0x07 , #0xC7 , #0x46 , #0x3F , #0x07 , #0xCF , #0x46 , #0x1F , #0x3F , #0x8F , #0x46
	.db #0x17 , #0x07 , #0x8E , #0x46 , #0x16 , #0x1F , #0x86 , #0x46 , #0x17 , #0x0F , #0x8E , #0x46
	.db #0x1F , #0xC0 , #0x07 , #0x30 , #0x8F , #0x2C , #0x03 , #0xCC , #0x07 , #0x33 , #0x7F , #0xAC
	.db #0x88 , #0x0E , #0x11 , #0x7F , #0xAD , #0x07 , #0xC0 , #0x08 , #0x55 , #0x07 , #0x01 , #0x07
	.db #0xA3 , #0x55 , #0x0C , #0x07 , #0x8D , #0x03 , #0x1F , #0x07 , #0xD6 , #0x06 , #0x55 , #0x07
	.db #0x06 , #0x0E , #0x23 , #0x07 , #0x07 , #0x07 , #0xA3 , #0x03 , #0x00 , #0x55 , #0x00 , #0x0C
	.db #0x00 , #0xC8 , #0x7F , #0xBA , #0x88 , #0x23 , #0x1B , #0xBB , #0x13 , #0xC7 , #0x03 , #0x2B
	.db #0x0B , #0x03 , #0x7D , #0x7F , #0x6F , #0xC7 , #0x2C , #0x6F , #0xCF , #0x31 , #0x63 , #0xF7
	.db #0x7F , #0x69 , #0x55 , #0x3F , #0x13 , #0x23 , #0x1B , #0xDD , #0x13 , #0x0B , #0xDD , #0x77
	.db #0x4C , #0xF1 , #0x9C , #0x6D , #0x0E , #0x5F , #0x0F , #0x7D , #0x37 , #0xEF , #0x33 , #0x0B
	.db #0xAC , #0x7F , #0x26 , #0x63 , #0xE2 , #0x57 , #0x26 , #0xED , #0x43 , #0x3B , #0xDA , #0x33
	.db #0x2B , #0xDD , #0x1F , #0x5D , #0x67 , #0x13 , #0x03 , #0x4A , #0x23 , #0x7D , #0xD4 , #0x93
	.db #0x67 , #0x00 , #0x75 , #0x0B , #0x00 , #0x03 , #0x58 , #0x11 , #0x0B , #0x1A , #0xED , #0x03
	.db #0x00 , #0xED , #0x23 , #0xFD , #0x7F , #0x4B , #0x73 , #0x70 , #0x6B , #0x63 , #0x77 , #0x5B
	.db #0x53 , #0x77 , #0x4B , #0x73 , #0x37 , #0x10 , #0x20 , #0x00 , #0x21 , #0x00 , #0x77 , #0x04
	.db #0x03 , #0x11 , #0x06 , #0xE7 , #0x31 , #0xFD , #0x1B , #0xFD , #0x8F , #0xF7 , #0xF7 , #0x02
	.db #0xE7 , #0x7F , #0xB0 , #0x7B , #0x74 , #0x73 , #0x6B , #0x77 , #0x63 , #0x03 , #0x37 , #0x55
	.db #0x01 , #0x04 , #0xCC , #0x07 , #0x69 , #0xFD , #0x01 , #0x08 , #0x56 , #0x38 , #0xF8 , #0x7F
	.db #0xA7 , #0xFE , #0x1B , #0xA2 , #0x13 , #0x0B , #0xDD , #0x03 , #0x4D , #0x3F , #0x6F , #0xEF
	.db #0x03 , #0x6F , #0x2A , #0xB1 , #0x3E , #0x63 , #0x3F , #0x03 , #0xA5 , #0x7F , #0x5D , #0x3F
	.db #0xD5 , #0x44 , #0xCC , #0x1B , #0x13 , #0xED , #0x0B , #0x0E , #0x87 , #0x89 , #0x23 , #0x8B
	.db #0x20 , #0x07 , #0x69 , #0x7F , #0xEB , #0x0F , #0x0D , #0x8B , #0xCC , #0x58 , #0x0B , #0xAB
	.db #0x7F , #0x81 , #0x57 , #0x98 , #0x4B , #0x98 , #0x73 , #0x3B , #0x33 , #0xFE , #0x2B , #0x1F
	.db #0xEE , #0x6B , #0x98 , #0x03 , #0xE8 , #0x4C , #0x4B , #0x6E , #0x4A , #0x00 , #0x66 , #0x00
	.db #0x0B , #0xEA , #0x03 , #0xD8 , #0x8B , #0x42 , #0x7B , #0x0B , #0x28 , #0x03 , #0x23 , #0x1B
	.db #0xF7 , #0x1A , #0x7F , #0x3D , #0x7E , #0x41 , #0x6B , #0x63 , #0xBB , #0x5B , #0x53 , #0x9B
	.db #0x4B , #0x73 , #0x1B , #0x08 , #0x48 , #0x00 , #0x40 , #0x03 , #0x22 , #0xEE , #0x00 , #0x7E
	.db #0x08 , #0x88 , #0x1F , #0x31 , #0xFB , #0xFB , #0xC8 , #0x04 , #0xFE , #0xFE , #0x0B , #0x98
	.db #0x7E , #0x03 , #0xB4 , #0x7B , #0x73 , #0xBB , #0x6B , #0x0E , #0x03 , #0x2B , #0x55 , #0x08
	.db #0x03 , #0x94 , #0x0E , #0x00 , #0x09 , #0x00 , #0x4E , #0x00 , #0x09 , #0x04 , #0x08 , #0x09
	.db #0x00 , #0x0F , #0x0C
DOOR_PACK_ZX7B_END::
	.db #0x0F

DOORS_WIDTH:    .db TRADAMS_DOWN_DOOR_WIDTH , TRADAMS_DOWN_DOOR_WIDTH
                .db TRADAMS_RIGHT_DOOR_WIDTH, TRADAMS_LEFT_DOOR_WIDTH

DOORS_HEIGHT:   .db TRADAMS_DOWN_DOOR_HEIGHT, TRADAMS_DOWN_DOOR_HEIGHT
                .db TRADAMS_RIGHT_DOOR_HEIGHT,TRADAMS_LEFT_DOOR_HEIGHT

DOORS:          .dw TRADAMS_DOWN_DOOR_TILESET 
				.dw TRADAMS_DOWN_DOOR_TILESET
                .dw TRADAMS_RIGHT_DOOR_TILESET
				.dw TRADAMS_LEFT_DOOR_TILESET
                
				  ;; DOWN		UP		  RIGHT		  LEFT
DOORS_POSITIONS::.dw #0xB824 , #0x1824  , #0x584C  ,  #0x5800
;; -1 = No Door , 0 = Door Closed , 1 = Door Open
EXISTING_DOORS:: .db #-1 , #-1 , #-1 , #-1

DOOR_OPEN = #1
TILE_DOOR_OPEN = #4
door_draw_idx:  .db #0
door_entry_cd:: .db #0
door_deny_cd::  .db #0
DOOR_DIR_MASK:  .db #0x01, #0x02, #0x04, #0x08
DOOR_MSG_BREACH:.db #4, #15, #15, #18, #0, #2, #18, #5, #1, #3, #8, #5, #4, #99 ;; "DOOR BREACHED"
DOOR_MSG_GLITCH:.db #7, #12, #9, #20, #3, #8, #0, #2, #18, #5, #1, #3, #8, #99 ;; "GLITCH BREACH"
DOOR_MSG_NEED_KEY:: .db #14, #5, #5, #4, #0, #11, #5, #25, #99 ;; "NEED KEY"
GLITCH_ROOM_BANNER:: .db #7, #12, #9, #20, #3, #8, #0, #18, #15, #15, #13, #99 ;; "GLITCH ROOM"

CHANGE_ROOM_GLITCH   == #0x7F
secret_wall_room::    .db #0xFF
secret_wall_dir::     .db #0
secret_wall_opened::  .db #0
glitch_room_active::  .db #0
glitch_room_cleared:: .db #0
glitch_return_room::  .ds 4
glitch_return_dir::   .db #0


;; TOOLS
.globl simple_loop_inc_hl
.globl sfx_play_id_asm
.globl cpct_getScreenPtr_asm
.globl cpct_drawSprite_asm
.globl cpct_drawSolidBox_asm
.globl cpct_zx7b_decrunch_s_asm
.globl cpct_getRandom_xsp40_u8_asm
.globl collision_entities_asm

;; ROOM VALUES
.globl actual_room
.globl CONNECTION_VALUES
.globl CONNECTIONS_OPENED
.globl CONNECTS_COMPARATOR
.globl change_room
;; PLAYER
.globl player_add_consumables_values_asm

;; ENTITTIES
.globl entity_doors_asm
.globl player_position
.globl player_bag
.globl room_combat_locked
.globl actual_action
.globl get_indexed_ptr_asm
.globl hud_show_msg_asm
.globl breached_room_id
.globl generated_rooms
.globl NUMBER_OF_GENERATED_ROOMS

.area _CODE 
;;================================================================
;; FUNCTIONS
;;================================================================

;;================================================================
;; DOORS_COLLISION_ASM
;; Checks player collision against the 4 room doors and triggers
;; unlocking (via key) or room transition (change_room).
;;   - Skips checks while door_entry_cd > 0 (decrements it) or
;;     room_combat_locked != 0.
;;   - Loops over B = 4..1 with IX = &EXISTING_DOORS[0..3]; ignores
;;     slots where (IX) < 0 (-1 = no door).
;;================================================================
doors_collision_asm::
	ld hl , #door_deny_cd
	ld a  , (hl)
	or a
	jr z  , _dc_deny_ok
	dec (hl)
_dc_deny_ok:
	ld hl , #door_entry_cd
	ld a  , (hl)
	or a
	jr z  , _dc_cd_ok
	dec (hl)
	ret
_dc_cd_ok:
	ld hl , #room_combat_locked
	ld a  , (hl)
	or a
	ret nz
	ld hl , #entity_doors_asm		;; Pointer to Entity Doors
	ld ix , #EXISTING_DOORS			;; Existing Doors
	ld  b , #4						;; Number of Doors
_doors_loop_collision:
	ld  e , (hl)					;; First Part of Pointer
	inc hl							;; Increment HL
	ld  d , (hl)					;; Second part of Pointer
	inc hl							;; Increment HL
	ld a , (ix)						;; A = existing door
	or a 							;; Active Flags
	jp m , _next_doors_iteration
	push ix 						;; Save IX
	push de 						;; Push DE
	pop ix 							;; Pop IX
	ld iy , #player_position		;; Pointer to Player Position
	call collision_entities_asm		;; IF A !=0 THEN COLLISION
	or a 							;; Active Flags
	pop ix 							;; Recover IX
	push ix 						;; Save IX
	call nz , doors_collision_action;; Collision Action
	pop ix 							;; Recover IX
_next_doors_iteration::
	inc ix 							;; Increment IX
	djnz _doors_loop_collision
ret

doors_collision_action:
	push bc
	push hl
	ld a  , b
	dec a
	ld hl , #DOOR_DIR_MASK
	call get_indexed_ptr_asm
	ld c  , (hl)
	ld hl , #actual_action
	ld a  , (hl)
	and c
	pop hl
	pop bc
	ret z
	ld a , (ix)						;; A = Actual Door
	or a 							;; Type of Door	
	jp nz , prepare_change					
	call z , check_door_changes		
ret

prepare_change:
	push hl 						;; Save HL
	push ix 						;; Save IX
	ld a  , (glitch_room_active)
	or a
	jr z  , _pc_chk_secret
	ld a  , #CHANGE_ROOM_GLITCH
	ld (change_room) , a
	pop ix
	pop hl
	ret
_pc_chk_secret:
	ld a  , (secret_wall_opened)
	or a
	jr z  , _pc_normal
	ld a  , (actual_room)
	ld hl , #secret_wall_room
	cp (hl)
	jr nz , _pc_normal
	ld a  , b
	dec a							;; A = door dir (0..3)
	ld hl , #secret_wall_dir
	cp (hl)
	jr nz , _pc_normal
	ld a  , #CHANGE_ROOM_GLITCH
	ld (change_room) , a
	pop ix
	pop hl
	ret
_pc_normal:
	ld ix , #change_room			;; Change Room Flag
	ld hl ,#CONNECTS_COMPARATOR		;; HL = Pointer to Connects Comparator
	ld a , b 						;; A = B
	dec a 
	push bc 						;; Save BC
	call simple_loop_inc_hl
	pop bc 							;; Recover BC
	ld a, (hl)						;; A = Connect Comp.. Value
	ld (ix) , a 					;; Update Change Room
	pop ix 							;; Recover IX
	pop hl 							;; Recover HL
ret
;;======================================================================================
;; FUNCTION CHECK_DOOR_CHANGES
;; Unlocks a closed door (IX -> 1) if player_bag[1] (keys) > 0:
;;   - Consumes 1 key via player_add_consumables_values_asm.
;;   - Redraws the door open via draw_door_room (B = B-1, C = 1).
;;   - Sets the open-door bit from CONNECTIONS_OPENED in actual_room+1.
;; Input:  IX = &EXISTING_DOORS[4-B], B = loop counter (4..1)
;; Output: IX = &actual_room (on unlock). Preserves HL and BC.
;;======================================================================================
check_door_changes::
	push hl
	ld iy , #player_bag						;; IY = PLAYER BAG
	ld  a , 1(iy)							;;  A = Number of Player keys
	or  a 									;; Active Flags
	jr nz , _cdc_unlock
	ld hl , #door_deny_cd
	ld a  , (hl)
	or a
	jr nz , _cdc_deny_ret
	ld (hl) , #25
	push bc
	push de
	push ix
	ld a  , #10								;; SFX_DENY
	call sfx_play_id_asm
	ld hl , #DOOR_MSG_NEED_KEY
	call hud_show_msg_asm
	pop ix
	pop de
	pop bc
_cdc_deny_ret:
	pop hl
	ret
_cdc_unlock:
	inc (ix)								;; Increment Door Value to Open
	push bc 								;; Save BC
	ld a , #1								;; A = Position in Player Bag
	ld e , #-1								;; E = Number of Keys Consumed(NEG)
	call player_add_consumables_values_asm
	ld a , #7
	call sfx_play_id_asm
	ld ix , #actual_room					;; IX = Actual Room
	pop bc 
	push bc 								;; Save BC
	dec b									;; Decrement B to Adapt
	ld c , #1								;; Open Door
	call draw_door_room 					;; Draw Door ROOM
	pop bc 									;; Recover BC
	ld hl , #CONNECTIONS_OPENED				;; HL = Connections Opened Pointer
	push bc 								;; Save BC Values
	dec b 									;; Decrement B to Adapt
	ld a , b 								;; A = B
	call simple_loop_inc_hl					;; Simple HL Loop
	ld a , 1(ix)							;; A = Connection Value
	add (hl)								;; A = A + Door Open Value
	ld 1(ix) , a 							;; IX = New Connection Value
	pop bc 									;; Recover BC
	pop hl 									;; Recover HL
ret
;;===============================================================================
;; FUNCTION DRAW_DOOR_ROOM:
;;
;; Input parameters :  B  = Number of Door (0 = DOWN | 1 = LEFT | 2 = RIGHT | 3 = UP )
;;					   C  = Open Value (0 = Close | 1 = Open) 
;;===============================================================================

;;===============================================================================
;; FUNCTION INIT_DOORS_SPRITES_ASM
;; Decompresses door sprites once into 0xA600..0xAD7F. Preserves all regs.
;;===============================================================================
init_doors_sprites_asm::
	push af
	ld a  , (doors_sprites_ready)
	or a
	jr nz , _ids_done
	push bc
	push de
	push hl
	push ix
	push iy
	ld a  , #1
	ld (doors_sprites_ready) , a
	ld hl , #DOOR_PACK_ZX7B_END
	ld de , #0xAD7F
	call cpct_zx7b_decrunch_s_asm
	pop iy
	pop ix
	pop hl
	pop de
	pop bc
_ids_done:
	pop af
ret

;;===============================================================================
;; FUNCTION DRAW_DOOR_ROOM
;; Draws a door sprite at its fixed screen slot (UP door uses V-flip).
;; Input:  B = door index (0 = DOWN, 1 = UP, 2 = RIGHT, 3 = LEFT)
;;         C = door state (0 = Closed, 1 = Open)
;;===============================================================================
draw_door_room::
	call init_doors_sprites_asm
    ld hl , #DOORS_WIDTH    ;; HL = Pointer to Doors Width
    ld  a , b               ;; A  = Number of Door
    push bc                 ;; Save BC Values
    call simple_loop_inc_hl ;; HL LOOP
    ld e , (hl)             ;; E  = Width Value(HL)
    pop  bc                 ;; Recover BC Values
    push bc                 ;; Save BC Values 
    ld  a , b               ;; A  = Number of Door
    ld hl , #DOORS_HEIGHT   ;; HL = Pointer to Doors Height
    call simple_loop_inc_hl ;; HL LOOP
    ld d , (hl)             ;; D  = height Value(HL)
    pop  bc                 ;; Recover BC Values
    push bc                 ;; Save BC Values 
    push de                 ;; Save DE Values
    call select_door_room   ;; Select Door
    pop  de 				;; Recover DE Value
	pop  bc 				;; Recover BC Value
	call draw_door_tile
ret

;;===============================================================================
;; FUNCTION SELECT_DOOR_ROOM:
;;
;; Input parameters :  B  = Number of Door (0 = DOWN | 1 = UP | 2 = RIGHT | 3 = LEFT )
;; Output parameters: HL  = Pointer to TileSet Door Array 
;;===============================================================================
select_door_room:
    ld hl , #DOORS              ;; Pointer to Doors
    ld a  , b                   ;; A = B
    or a                        ;; Active Flags
    jr z , _give_selected_door
_loop_select_door_room:
    inc hl                      ;; Second Part of Word
    inc hl                      ;; First Part of Word (NEXT DOOR)
    djnz _loop_select_door_room
_give_selected_door:
    ld e , (hl)                 ;; E = First Middle Door Part
    inc hl                      ;; Next Position Array TileSet
    ld d , (hl)                 ;; D = Second Middle Door Part
	ex de , hl 					;; Exchange DE <-> HL                 
ret
;;===============================================================================
;; FUNCTION DRAW_DOOR_TILE:
;;
;; Input parameters :  C  = Open Value (0 = Close | 1 = Open)
;;					   B  = Number of Door				   
;;                     DE = SIZE
;;					   HL = TILE  
;;===============================================================================
draw_door_tile:
	push hl
	ld hl , #door_draw_idx
	ld (hl) , b
	pop hl
	push de 						;; Save DE Values (SIZE)
	push hl 						;; Save Pointer to Array Tile
	push bc 						;; Save BC Values

	ld a , b 						;; A = Number of Door(B)
	add b 							;; A = Number of Door(B)*2
	ld hl , #DOORS_POSITIONS		;; HL = Doors Positions
	call simple_loop_inc_hl 		;; HL LOOP
	;; GET POSITION YX INTO HL

	ld c , (hl)						;; B = Y Value (HL)
	inc hl 							;; Next Pointer Position  (X Value)
	ld b , (hl)						;; C = X Value

	ld de , #Screen_Start			;; Pointer to Screen
	call cpct_getScreenPtr_asm		;; Get Screen Pointer
	ex    de, hl                    ;; DE = pointer to video memory location to draw the sprite

	pop bc 							;; Recover BC Values
	pop hl 							;; Recover Pointer to Array Tile

	ld a , c 						;; A = State Door(C)
	cp #DOOR_OPEN					;; COMPARE
	jr nz ,_closed_door_draw

_opened_door_draw:
	ld b , #TILE_DOOR_OPEN			;; B = Tile Door Open
	ld a , b 						;; A = Tile Door Open(B)
	add b 							;; A = Tile Door Open(A)*2

	call simple_loop_inc_hl		
_closed_door_draw:		
	ld c , (hl)						;; GET FIRST PART VALUE
	inc hl 							;; GET NEXT PART VALUE
	ld b , (hl)						;; GET SECOND PART VALUE
	ld h , b 						;; H = First Part of Pointer
	ld l , c						;; L = Second Part of Pointer

_draw_tile:
	pop bc 							;; Recover Size
	ld a  , (door_draw_idx)
	cp #1
	jr z  , _draw_tile_vflip
	call cpct_drawSprite_asm		;; Draw Sprite
ret
_draw_tile_vflip:
	call draw_sprite_vflip_asm
ret

draw_sprite_vflip_asm:
	push de
	ld a  , b
	dec a
	ld e  , c
	ld d  , #0
_vflip_adv:
	or a
	jr z  , _vflip_ready
	add hl , de
	dec a
	jr _vflip_adv
_vflip_ready:
	pop de
_vflip_row:
	push bc
	push hl
	ld b  , #0
	push de
	ldir
	pop de
	pop hl
	pop bc
	ld a  , l
	sub c
	ld l  , a
	jr nc , _vflip_hl_ok
	dec h
_vflip_hl_ok:
	ld a  , d
	add #0x08
	ld d  , a
	jr nc , _vflip_next
	push hl
	ld hl , #0xC050
	add hl , de
	ex de , hl
	pop hl
_vflip_next:
	djnz _vflip_row
ret

;;===============================================================================
;; TRY_BLAST_LOCKED_DOORS_ASM (Player mine blasts open adjacent key-locked door)
;; Input: IY = player mine TEntity
;;===============================================================================
try_blast_locked_doors_asm::
	ld hl , #room_combat_locked
	ld a  , (hl)
	or a
	ret nz
	ld ix , #EXISTING_DOORS
	ld b  , #4
_loop_blast_door:
	ld a  , (ix)
	or a
	jr nz , _next_blast_door
	push bc
	ld a  , b
	dec a
	call _door_in_blast_range
	jr nc , _bd_no_hit
	;; Breach this locked door!
	ld (ix) , #1
	pop bc
	push bc
	ld a  , b
	dec a
	ld hl , #CONNECTIONS_OPENED
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld hl , #actual_room + 1
	or (hl)
	ld (hl) , a
	pop bc
	push bc
	dec b
	ld c  , #1
	call draw_door_room
	pop bc
	push bc
	ld a  , b
	dec a
	ld hl , #CONNECTS_COMPARATOR
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld hl , #actual_room
	add (hl)
	ld (breached_room_id) , a
	ld hl , #DOOR_MSG_BREACH
	call hud_show_msg_asm
	ld a  , #8
	call sfx_play_id_asm
	pop bc
	jr _next_blast_door
_bd_no_hit:
	pop bc
_next_blast_door:
	inc ix
	djnz _loop_blast_door

	;; Also check destructible secret wall if still unopened in secret_wall_room
	ld a  , (glitch_room_active)
	or a
	ret nz
	ld a  , (secret_wall_opened)
	or a
	ret nz
	ld a  , (actual_room)
	ld hl , #secret_wall_room
	cp (hl)
	ret nz
	ld a  , (secret_wall_dir)
	ld b  , a
	call _door_in_blast_range
	ret nc
	;; Blast open secret wall!
	ld a  , #1
	ld (secret_wall_opened) , a
	ld a  , #3
	sub b							;; A = 3 - dir (EXISTING_DOORS index)
	ld hl , #EXISTING_DOORS
	call get_indexed_ptr_asm
	ld (hl) , #1
	ld c  , #1
	call draw_door_room				;; B = secret_wall_dir, C = 1
	ld hl , #DOOR_MSG_GLITCH
	call hud_show_msg_asm
	ld a  , #8
	jp sfx_play_id_asm

;;===============================================================================
;; _DOOR_IN_BLAST_RANGE (Checks if mine entity IY is within 14x26 box of door)
;; Input:     A = door direction index (0..3), IY = player mine TEntity
;; Output:    Carry set (C) on hit, carry clear (NC) on miss
;; Preserves: BC, DE, IX, IY (clobbers AF, HL)
;;===============================================================================
_door_in_blast_range:
	add a
	ld hl , #DOORS_POSITIONS
	call get_indexed_ptr_asm
	ld a  , (hl)
	inc hl
	ld h  , (hl)				;; A = door_x, H = door_y
	sub 0(iy)
	jr nc , _dibr_dx_ok
	neg
_dibr_dx_ok:
	cp #14
	ret nc
	ld a  , h
	sub 3(iy)
	jr nc , _dibr_dy_ok
	neg
_dibr_dy_ok:
	cp #26
	ret

;;===============================================================================
;; INIT_SECRET_WALL_ASM
;; Picks a CONNECTOR_ROOM wall with no door to act as the destructible glitch wall.
;;===============================================================================
init_secret_wall_asm::
	xor a
	ld (secret_wall_opened) , a
	ld (glitch_room_active) , a
	ld (glitch_room_cleared) , a
	ld a  , #0xFF
	ld (secret_wall_room) , a

	ld a  , (NUMBER_OF_GENERATED_ROOMS)
	or a
	ret z
	ld e  , a						;; E = total room count
	push de
	call cpct_getRandom_xsp40_u8_asm
	pop de
_isw_mod:
	cp e
	jr c  , _isw_mod_ok
	sub e
	jr _isw_mod
_isw_mod_ok:
	ld d  , a						;; D = current room index (random start)
	ld b  , e						;; B = remaining rooms to check
_isw_room_loop:
	push bc
	push de
	ld a  , d
	add a
	add a
	ld hl , #generated_rooms
	call get_indexed_ptr_asm
	push hl
	inc hl
	inc hl
	ld a  , (hl)					;; room[2] = type
	cp #1							;; CONNECTOR_ROOM
	jr nz , _isw_next_room
	pop hl
	push hl
	inc hl
	ld d  , (hl)					;; D = connections bitmask
	push de
	call cpct_getRandom_xsp40_u8_asm
	pop de
	and #3
	ld c  , a						;; C = random start dir (0..3)
	ld b  , #4
_isw_dir_loop:
	ld a  , c
	ld hl , #CONNECTION_VALUES
	call get_indexed_ptr_asm
	ld a  , (hl)
	and d
	jr z  , _isw_found
	ld a  , c
	inc a
	and #3
	ld c  , a
	djnz _isw_dir_loop
_isw_next_room:
	pop hl
	pop de
	inc d
	ld a  , d
	cp e
	jr c  , _isw_idx_ok
	ld d  , #0
_isw_idx_ok:
	pop bc
	djnz _isw_room_loop
ret
_isw_found:
	pop hl
	ld a  , (hl)					;; room[0] = room index
	ld (secret_wall_room) , a
	ld a  , c
	ld (secret_wall_dir) , a
	pop de
	pop bc
ret

;; 4 jagged crack strokes within [base_x..base_x+3] x [base_y..base_y+15]:
;; (dx, dy, width, height, color_byte)
_SECRET_CRACK_STROKES:
	.db #1, #2, #2, #3, #0xFF
	.db #2, #5, #2, #4, #0x00
	.db #1, #9, #2, #3, #0xFF
	.db #0, #6, #1, #2, #0x0F

;;===============================================================================
;; DRAW_SECRET_WALL_CRACK_ASM
;; Draws a high-contrast jagged crack on the secret wall (or open door if breached).
;;===============================================================================
draw_secret_wall_crack_asm::
	ld a  , (glitch_room_active)
	or a
	ret nz
	ld a  , (actual_room)
	ld hl , #secret_wall_room
	cp (hl)
	ret nz
	ld a  , (secret_wall_opened)
	or a
	jr z  , _dswc_crack
	ld a  , (secret_wall_dir)
	ld b  , a
	ld a  , #3
	sub b
	ld hl , #EXISTING_DOORS
	call get_indexed_ptr_asm
	ld (hl) , #1
	ld c  , #1
	jp draw_door_room
_dswc_crack:
	ld a  , (secret_wall_dir)
	add a
	ld hl , #DOORS_POSITIONS
	call get_indexed_ptr_asm
	ld e  , (hl)					;; E = base_x
	inc hl
	ld d  , (hl)					;; D = base_y
	ld ix , #_SECRET_CRACK_STROKES
	ld b  , #4
_dswc_stroke_loop:
	push bc
	push de
	ld a  , e
	add 0(ix)
	ld c  , a						;; C = base_x + dx
	ld a  , d
	add 1(ix)
	ld b  , a						;; B = base_y + dy
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	ld c  , 2(ix)					;; width
	ld b  , 3(ix)					;; height
	ld a  , 4(ix)					;; color byte
	call cpct_drawSolidBox_asm
	ld de , #5
	add ix , de
	pop de
	pop bc
	djnz _dswc_stroke_loop
ret


