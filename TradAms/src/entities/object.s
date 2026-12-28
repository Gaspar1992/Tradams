;; ============================================================================
;; object.s - Room Objects, Pickups, Shop Items & Relic Effects
;;
;; Responsibilities:
;;   - Stores built-in 16x16 item sprites (IDs 6..16) and the 10-slot room
;;     object pool (all_objects, all_objects_room, all_objects_price).
;;   - Spawns free and priced shop items safely clear of obstacles/doors
;;     (set_object_screen_asm, set_priced_object_screen_asm) with optional
;;     room-variant discount (OVAR_STORE_DISCOUNT) and double effect
;;     (OVAR_DOUBLE_EFFECT).
;;   - Handles object rendering (draw_objects_asm), player pickup/purchase
;;     collision (objects_collision_asm, use_object_asm), room transitions
;;     (hide_room_objects_asm, reset_objects_asm), and overlap dirtying.
;; ============================================================================

.area _DATA

TradamsLife::
	.db #0x00, #0x01, #0x00, #0x00
	.db #0x00, #0x13, #0x08, #0x00
	.db #0x00, #0x37, #0x8c, #0x00
	.db #0x00, #0x5f, #0x4e, #0x00
	.db #0x01, #0xaf, #0xef, #0x00
	.db #0x13, #0x5f, #0xdf, #0x08
	.db #0x27, #0xbd, #0xef, #0x8c
	.db #0x7f, #0x78, #0xf9, #0x4e
	.db #0x27, #0xfc, #0xf1, #0xef
	.db #0x13, #0xfe, #0xf3, #0xce
	.db #0x01, #0xfc, #0xf1, #0x8c
	.db #0x00, #0x7c, #0xf8, #0x08
	.db #0x00, #0x37, #0xed, #0x00
	.db #0x00, #0x13, #0xce, #0x00
	.db #0x00, #0x01, #0x8c, #0x00
	.db #0x00, #0x00, #0x08, #0x00

Tradams3_5::
	.db #0x00, #0x01, #0x00, #0x00
	.db #0x00, #0x12, #0x08, #0x00
	.db #0x00, #0x34, #0x84, #0x00
	.db #0x00, #0x1a, #0x4e, #0x00
	.db #0x01, #0x05, #0xef, #0x00
	.db #0x02, #0x1b, #0xce, #0x08
	.db #0x05, #0x37, #0xef, #0x04
	.db #0x08, #0x6f, #0x3f, #0x4e
	.db #0x05, #0xcf, #0x17, #0xef
	.db #0x13, #0xce, #0x1b, #0xce
	.db #0x01, #0xcf, #0x17, #0x8c
	.db #0x00, #0x6f, #0x3f, #0x08
	.db #0x00, #0x37, #0xef, #0x00
	.db #0x00, #0x13, #0xce, #0x00
	.db #0x00, #0x01, #0x8c, #0x00
	.db #0x00, #0x00, #0x08, #0x00

Tradams256Kbs::
	.db #0x0f, #0x0f, #0x0f, #0x0f
	.db #0x0c, #0x0c, #0x03, #0x01
	.db #0x0b, #0x05, #0x0e, #0x0f
	.db #0x0f, #0x06, #0x06, #0x03
	.db #0x0e, #0x0f, #0x0a, #0x0d
	.db #0x0d, #0x0f, #0x0a, #0x0d
	.db #0x08, #0x04, #0x07, #0x03
	.db #0x0f, #0x0f, #0x0f, #0x0f
	.db #0x0c, #0x09, #0x08, #0x07
	.db #0x0c, #0x01, #0x09, #0x0b
	.db #0x0c, #0x03, #0x09, #0x0b
	.db #0x0c, #0x07, #0x08, #0x07
	.db #0x0c, #0x03, #0x09, #0x0b
	.db #0x0c, #0x01, #0x09, #0x0b
	.db #0x0c, #0x09, #0x08, #0x07
	.db #0x0f, #0x0f, #0x0f, #0x0f

CDisk::
    .db #0x00, #0x07, #0x0e, #0x00
	.db #0x01, #0x7f, #0xef, #0x08
	.db #0x13, #0xff, #0xf7, #0x8c
	.db #0x37, #0xfb, #0xff, #0xce
	.db #0x37, #0xff, #0xff, #0xce
	.db #0x7f, #0xcf, #0x3f, #0xef
	.db #0x7c, #0x8c, #0x13, #0xe7
	.db #0x7f, #0x8c, #0x13, #0xef
	.db #0x7f, #0x8c, #0x13, #0xef
	.db #0x7d, #0x8c, #0x13, #0xeb
	.db #0x7f, #0xcf, #0x3f, #0xef
	.db #0x37, #0xff, #0xff, #0xce
	.db #0x37, #0xf7, #0xf7, #0xce
	.db #0x13, #0xff, #0xff, #0x8c
	.db #0x01, #0x7f, #0xef, #0x08
	.db #0x00, #0x07, #0x0e, #0x00

usb::
    .db #0x00, #0x00, #0x00, #0x00
	.db #0x00, #0x88, #0x00, #0x00
	.db #0x11, #0x44, #0x00, #0x00
	.db #0x22, #0xaa, #0x00, #0x00
	.db #0x55, #0x55, #0x00, #0x00
	.db #0x44, #0xaa, #0x88, #0x00
	.db #0x22, #0x55, #0x44, #0x00
	.db #0x11, #0x44, #0xaa, #0x00
	.db #0x00, #0xaa, #0x77, #0x00
	.db #0x00, #0x55, #0x46, #0x00
	.db #0x00, #0x22, #0xe9, #0x00
	.db #0x00, #0x11, #0x78, #0x08
	.db #0x00, #0x00, #0x25, #0x00
	.db #0x00, #0x00, #0x02, #0x00
	.db #0x00, #0x00, #0x00, #0x00
	.db #0x00, #0x00, #0x00, #0x00

jostick::
    .db #0x00, #0x00, #0x00, #0x00
	.db #0x00, #0x03, #0x0c, #0x00
	.db #0x00, #0x34, #0xc2, #0x00
	.db #0x00, #0x34, #0xc2, #0x00
	.db #0x00, #0x34, #0xc2, #0x00
	.db #0x00, #0x13, #0x8c, #0x00
	.db #0x00, #0x11, #0x88, #0x00
	.db #0x00, #0x11, #0x88, #0x00
	.db #0x00, #0xff, #0xff, #0x00
	.db #0x11, #0x11, #0x88, #0x88
	.db #0x11, #0x13, #0x8c, #0x88
	.db #0x22, #0x04, #0x02, #0x44
	.db #0x22, #0x03, #0x0c, #0x44
	.db #0x33, #0xff, #0xff, #0xcc
	.db #0x00, #0x00, #0x00, #0x00
	.db #0x00, #0x00, #0x00, #0x00

glitch::
    .db #0x00, #0x00, #0x00, #0x00
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x12, #0x2d, #0x87, #0x84
	.db #0x00, #0x00, #0x00, #0x00

symbol_a::
    .db #0x00, #0x00, #0x10, #0x00
	.db #0x30, #0xf0, #0xf0, #0x80
	.db #0x00, #0x00, #0x10, #0x00
	.db #0x11, #0x22, #0x00, #0x00
	.db #0x33, #0xff, #0x00, #0x00
	.db #0x11, #0x22, #0x11, #0x00
	.db #0x00, #0x00, #0x11, #0x88
	.db #0x00, #0xff, #0xff, #0xcc
	.db #0x00, #0x00, #0x11, #0x88
	.db #0x00, #0x00, #0x11, #0x00
	.db #0x00, #0x09, #0x00, #0x00
	.db #0x01, #0x0f, #0x08, #0x00
	.db #0x00, #0x09, #0x00, #0x00
	.db #0x00, #0x00, #0x10, #0x00
	.db #0x30, #0xf0, #0xf0, #0x80
	.db #0x00, #0x00, #0x10, #0x00


;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================


.macro defineObjectValues name , id
    name'_object :: .db id          ;; Object ID
.endm
;;===============================================================================
;;  DEFINE OBJECT
;; defineObjectAction name , id , sprite , size , affects , objective , value 
;; defineObjectValues name , id
;;===============================================================================
all_objects::
defineObjectValues a , 1    ;; 1
defineObjectValues b , 2    ;; 2
defineObjectValues c , 3    ;; 3
defineObjectValues d , 4    ;; 4
defineObjectValues e , 5    ;; 5
defineObjectValues f , 6    ;; 6
defineObjectValues g , 7    ;; 7
defineObjectValues h , 8    ;; 8
defineObjectValues i , 9    ;; 9
defineObjectValues j , 10   ;; 10
all_objects_room: .db #0xFF , #0xFF , #0xFF , #0xFF , #0xFF , #0xFF , #0xFF , #0xFF , #0xFF , #0xFF
all_objects_price:: .db #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0 , #0
last_obj_slot: .db #0xFF
active_objects_count:: .db #0
OVAR_DOUBLE_EFFECT  = #0x01
OVAR_STORE_DISCOUNT = #0x02
object_room_variant:: .db #0


;;==============================================================================================
;; SET OBJECTS INTO GAME
;;==============================================================================================
;; ## OBJECT COMPOSITION ##
;; ########################
;; defineObjectAction name , id , sprite , size , affects , objective , value 
;; id = Object ID (UNIQUE)
;; sprite = Pointer to Sprite Object
;; size   = Sprite size
;; affects =>   0 = PLAYER SKILLS   || 1 = PLAYER BAG
;;
;; objective =>  PLAYER SKILLS      ||  PLAYER BAG
;;           0 | Movement Speed X   ||  Player Bits
;;           1 | Movement Speed Y   ||  Player Keys
;;           2 | Actual Player Life ||  Player Bombs
;;           3 | Max Player Life
;;           4 | Attack Damage
;;           5 | Attack Fire Rate
;;           6 | Attack Speed
;;           7 | Attack Range
;; value = how many increment or decrement player values
;;==============================================================================================
;; IMPORTANT! UPDATE number_of_defined_objects_id with last ID OBJECT Value
;;==============================================================================================

.globl all_position_objects
.globl number_of_position_parameters
;;Player
.globl player_add_skills_values_asm
.globl player_add_shot_flag_asm
.globl run_items_collected
.globl sfx_play_id_asm
.globl player_add_consumables_values_asm
.globl player_bag
.globl player_position
;; Objects Sprites
.globl init_extra_objects_sprites_asm

;; Functions
.globl collision_entities_asm
.globl simple_loop_inc_hl
.globl clean_last_position_entity
.globl get_indexed_ptr_asm
.globl get_object_by_id
.globl get_item_pickup_msg_asm
.globl hud_show_msg_asm
.globl hud_show_sticky_msg_asm
.globl hud_msg_timer
.globl actual_action
.globl sr_mode
.globl show_store_banner_msg_asm
.globl room_combat_locked
.globl draw_sprite_at_asm
.globl actual_room
.globl Sentences_values
.globl int_to_string_asm
.globl draw_sentence
.globl _ovl_ent_lx2
.globl _ovl_ent_ly
.globl extract_entity_last_aabb_asm
.globl cpct_getScreenPtr_asm
.globl cpct_drawSolidBox_asm
.globl check_obstacle_collision_asm

shop_deny_cd::      .db #0
shop_hover_slot::   .db #0xFF   ;; Currently hovered priced slot (0..9), or 0xFF = none
shop_confirm_prev:: .db #0      ;; Previous frame actual_action bit 4 state for rising edge
_shop_frame_hover:  .db #0xFF   ;; Scratch: priced slot overlapped during current scan
_shop_frame_id:     .db #0      ;; Scratch: object ID of overlapped priced slot
_shop_confirm_edge: .db #0      ;; Scratch: 1 on rising edge of actual_action bit 4
OBJ_MSG_NEED_BITS:: .db #14, #5, #5, #4, #0, #2, #9, #20, #19, #99 ;; "NEED BITS"

.area _CODE 
.globl dirty_groups

number_of_objects = #10
;;=============================================================
;; FUNCTION GET_OBJECT_VOID
;; Output Parameters: HL = Pointer to Objects Array
;;=============================================================
get_object_void:
    ld hl , #all_objects        ;; HL = Pointer to All Objects
    ld  c , #0                  ;;  C = 0
    ld  b , #number_of_objects  ;; B = Number of Objects
_loop_object_void:
    ld a , (hl)                 ;; A = Value in Array
    or a                        ;; Active Flags
    ret z                       ;; Return if A = 0
    inc c                       ;; Increment C Value
    inc hl                      ;; Next Object Array position
    djnz _loop_object_void
ret
;;=============================================================
;; FUNCTION FIND_EVICTION_SLOT
;; Scans all_objects (0..9) for the best eviction candidate when pool is full.
;; Priority (higher score evicted first):
;;   5: off-room, free (price == 0), common consumable (ID 1..5)
;;   4: off-room, free (price == 0), upgrade/relic (ID >= 6)
;;   3: off-room, priced (price != 0)
;;   2: in-room,  free (price == 0), common consumable (ID 1..5)
;;   1: in-room,  other (upgrade/relic/priced)
;; Low-priority spawns (D <= 5) require score 5; high-priority (D >= 6) accept >= 1.
;; Input:  D = incoming object ID
;; Output: Z set, E = slot (0..9), HL = &all_objects[E] if found;
;;         NZ if no eligible slot. Preserves D.
;;=============================================================
find_eviction_slot:
    push de                     ;; Save incoming D
    ld a  , d
    cp #6
    ld d  , #0                  ;; D = best_score (0 for high-priority D >= 6)
    jr nc , _fes_init
    ld d  , #4                  ;; D = best_score (4 -> require score 5 for D <= 5)
_fes_init:
    ld e  , #0xFF               ;; E = best_slot (0xFF = none)
    ld ix , #all_objects
    ld iy , #all_objects_room
    ld hl , #all_objects_price
    ld b  , #number_of_objects  ;; B = loop counter (10..1)
    ld c  , #0                  ;; C = current slot index (0..9)
_fes_loop:
    ld a  , 0(iy)               ;; A = all_objects_room[C]
    cp #0xFF
    jr z  , _fes_off_room       ;; 0xFF sentinel is never in-room
    ld a  , (actual_room)
    cp 0(iy)                    ;; actual_room == all_objects_room[C]?
    jr z  , _fes_in_room
_fes_off_room:
    ld a  , (hl)                ;; Off-room: check price
    or a
    jr nz , _fes_score3         ;; Off-room priced -> score 3
    ld a  , 0(ix)               ;; Off-room free: check item ID
    cp #6
    jr c  , _fes_score5         ;; Off-room free common consumable (1..5) -> score 5
    ld a  , #4                  ;; Off-room free upgrade/relic (>= 6) -> score 4
    jr _fes_compare
_fes_score5:
    ld a  , #5
    jr _fes_compare
_fes_score3:
    ld a  , #3
    jr _fes_compare
_fes_in_room:
    ld a  , (hl)                ;; In-room: check price
    or a
    jr nz , _fes_score1         ;; In-room priced -> score 1
    ld a  , 0(ix)               ;; In-room free: check item ID
    cp #6
    jr c  , _fes_score2         ;; In-room free common consumable (1..5) -> score 2
_fes_score1:
    ld a  , #1
    jr _fes_compare
_fes_score2:
    ld a  , #2
_fes_compare:
    cp d                        ;; Update if score (A) > best_score (D)
    jr z  , _fes_next
    jr c  , _fes_next
    ld d  , a
    ld e  , c
    cp #5
    jr z  , _fes_done           ;; Early exit on highest possible priority
_fes_next:
    inc ix
    inc iy
    inc hl
    inc c
    djnz _fes_loop
_fes_done:
    ld a  , e
    pop de                      ;; Restore incoming D
    ld e  , a                   ;; E = best_slot
    cp #0xFF
    jr z  , _fes_none
    ld hl , #all_objects
    call get_indexed_ptr_asm    ;; HL = &all_objects[E]
    xor a                       ;; Z set (found)
    ret
_fes_none:
    or #1                       ;; NZ set (no eligible slot)
    ret
;;=============================================================
;; FUNCTION SET_OBJECT_SCREEN_ASM
;; Allocates a free slot (or evicts a lower-priority slot when full) in
;; all_objects for item ID D, binds it to actual_room, nudges it clear of
;; walls/obstacles if needed, and sets dirty_groups bit 1.
;; Input:  D = object ID, BC = screen position (B = Y, C = X)
;; Output: None (updates last_obj_slot; 0xFF if skipped)
;;=============================================================
set_object_screen_asm::
    ld hl , #dirty_groups
    set 1 , (hl)
    ld hl , #last_obj_slot
    ld (hl) , #0xFF
    push bc                 ;; Save BC Values (Screen Position)
    call get_object_void    ;; Get Space to Fill
    ld  e , c               ;; E = Array Position(C)
    jr z  , _sos_alloc_new
    call find_eviction_slot ;; Pool full: select eviction candidate
    jr z  , _sos_evict_slot
    pop bc                  ;; Recover BC
    ret                     ;; No eligible slot (skip low-priority drop)
_sos_alloc_new:
    pop bc                  ;; Recover BC
    push hl
    ld hl , #active_objects_count
    inc (hl)
    jr _sos_fill_slot
_sos_evict_slot:
    ;; If evicted slot is in actual_room (and not 0xFF sentinel), erase old sprite (and price tag)
    push hl
    push de
    ld a  , e
    ld hl , #all_objects_room
    call get_indexed_ptr_asm
    ld a  , (hl)
    cp #0xFF
    jr z  , _sos_evict_offroom
    ld hl , #actual_room
    cp (hl)
    jr nz , _sos_evict_offroom
    call get_object_position_by_array_pos
    push hl
    pop iy
    call clean_last_position_entity
    pop de
    push de
    ld a  , e
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld a  , (hl)
    or a
    jr z  , _sos_evict_offroom
    ld c  , 0(iy)
    ld a  , 3(iy)
    add 4(iy)
    add #2
    ld b  , a
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    xor a
    ld c  , #4
    ld b  , #8
    call cpct_drawSolidBox_asm
_sos_evict_offroom:
    pop de
    pop hl
    pop bc                  ;; Recover BC
    push hl
_sos_fill_slot:
    ld hl , #last_obj_slot
    ld (hl) , e
    ld a  , e
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld (hl) , #0
    pop hl
    push bc                 ;; Save BC Values (Screen Position)
    ld (hl) , d             ;; (HL) Objects Array = Id Object
    push hl
    push de
    ld a , e
    ld hl , #all_objects_room
    call get_indexed_ptr_asm
    ld de , #actual_room
    ld a  , (de)
    ld (hl) , a
    pop de
    pop hl
    call get_object_by_id   ;; Get Object by ID
    push hl                 ;; Save HL
    pop  ix                 ;; Recover HL into IX
    call get_object_position_by_array_pos ;; Get Object by Array Pos
    push hl                 ;; Save HL
    pop  iy                 ;; Recover HL into IY
    pop  bc                 ;; Recover BC
    ld a , 3(ix)            ;; A = Width Object
    ld 1(iy) , a            ;; IY = Width(A)
    ld a , 4(ix)            ;; A = Height Object
    ld 4(iy) , a            ;; IY = Height Object
    ld 0(iy) , c            ;; IY = X Pos
    ld 2(iy) , c            ;; IY = Last X
    ld 3(iy) , b            ;; IY = Y Pos
    ld 5(iy) , b            ;; IY = Last Y
    call _ensure_obj_clear_of_map
ret

_OBJ_NUDGE_OFFSETS:
    .db #0, #20, #0, #-20, #10, #0, #-10, #0

_ensure_obj_clear_of_map:
    call check_obstacle_collision_asm
    or a
    ret z
    ld c  , 0(iy)
    ld b  , 3(iy)
    ld hl , #_OBJ_NUDGE_OFFSETS
    ld e  , #4
_loop_obj_nudge:
    push bc
    push de
    ld a  , c
    add (hl)
    inc hl
    ld d  , a               ;; D = cand_x
    cp #4
    jr c  , _nudge_next
    ld a  , d
    add 1(iy)
    jr c  , _nudge_next
    cp #77
    jr nc , _nudge_next
    ld a  , b
    add (hl)
    ld e  , a               ;; E = cand_y
    cp #40
    jr c  , _nudge_next
    ld a  , e
    add 4(iy)
    jr c  , _nudge_next
    cp #184
    jr nc , _nudge_next
    ld 0(iy) , d
    ld 2(iy) , d
    ld 3(iy) , e
    ld 5(iy) , e
    push hl
    call check_obstacle_collision_asm
    pop hl
    or a
    jr z  , _nudge_found
_nudge_next:
    inc hl
    pop de
    pop bc
    dec e
    jr nz , _loop_obj_nudge
    ld 0(iy) , c
    ld 2(iy) , c
    ld 3(iy) , b
    ld 5(iy) , b
ret
_nudge_found:
    pop de
    pop bc
ret

;;=============================================================
;; FUNCTION SET_PRICED_OBJECT_SCREEN_ASM
;; Spawns an object via set_object_screen_asm and assigns its coin price A
;; (applying a -1 coin discount if OVAR_STORE_DISCOUNT is active and A >= 2).
;; Input:  D = object ID, BC = screen pos (B = Y, C = X), A = price
;; Output: None
;;=============================================================
set_priced_object_screen_asm::
    push af
    ld hl , #object_room_variant
    bit 1 , (hl)
    jr z  , _spos_no_disc
    cp #2
    jr c  , _spos_no_disc
    dec a
    pop hl                      ;; discard original A
    push af                     ;; save discounted A
_spos_no_disc:
    call set_object_screen_asm
    pop af
    ld de , #last_obj_slot
    ld b  , a
    ld a  , (de)
    cp #0xFF
    ret z
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld (hl) , b
ret

;;=============================================================
;; FUNCTION GET OBJECT POSITION BY ARRAY POSITION
;; 
;;  Input Parameters :  E = Array Position
;; Output Parameters : HL = Pointer Object Position
;;=============================================================
get_object_position_by_array_pos:
    ld hl , #all_position_objects           ;; Pointer to Position Objects
    ld a , e                                ;; A = E
    or a                                    ;; Active Flags
    ret z                                   ;; IF A == 0 RETURN
    ld b , e                                ;; B = E
    ld de , #number_of_position_parameters  ;; Pointer to NOPP
    ld  a , (de)                            ;; A = NOPP
    ld  c , a                               ;; C = A
    xor a                                   ;; XOR A
_getter_object_by_array_loop:
    add a , c                               ;; A = A + C
    djnz _getter_object_by_array_loop
    call simple_loop_inc_hl
ret

;;=============================================================
;; FUNCTION RESET_OBJECTS_ASM
;; Clears all 10 object slots, room bindings (0xFF), prices (0), and
;; active_objects_count (0), and clears dirty_groups bit 1.
;; Input:  None
;; Output: None
;;=============================================================
reset_objects_asm::
    ld hl , #all_objects        ;; HL = Pointer to Array Objects
    ld  b , #number_of_objects  ;;  B = Number Of Objects
    ld  c , #0                  ;; Array Position
_loop_reset_objects::
    ld (hl) , #0                ;; HL = 0
    inc hl                      ;; Next Object (HL)
    djnz _loop_reset_objects
    ld hl , #all_objects_room
    ld  b , #number_of_objects
_loop_reset_objects_room:
    ld (hl) , #0xFF
    inc hl
    djnz _loop_reset_objects_room
    ld hl , #all_objects_price
    ld  b , #number_of_objects
_loop_reset_objects_price:
    ld (hl) , #0
    inc hl
    djnz _loop_reset_objects_price
    xor a
    ld (active_objects_count) , a
    ld (shop_deny_cd) , a
    ld (shop_confirm_prev) , a
    ld a  , #0xFF
    ld (shop_hover_slot) , a
    ld hl , #dirty_groups
    res 1 , (hl)
ret

;;=============================================================
;; FUNCTION ERASE_OBJECT_PRICE_TAG
;; Erases the 4x8 VRAM price-tag box at (x, y + h + 2) for an object.
;; Input:  IY = object TEntity pointer (x, w, lx, y, h, ly)
;; Output: None (clobbers AF, BC, DE, HL; preserves IX, IY)
;;=============================================================
erase_object_price_tag:
    ld c  , 0(iy)
    ld a  , 3(iy)
    add 4(iy)
    add #2
    ld b  , a
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    xor a
    ld c  , #4
    ld b  , #8
    jp cpct_drawSolidBox_asm

;;=============================================================
;; FUNCTION IS_SLOT_IN_ACTUAL_ROOM
;; Checks whether all_objects_room[C] == actual_room.
;; Input:  C = array slot (0..9)
;; Output: Z set if slot belongs to actual_room, NZ otherwise
;; Preserves: BC, DE, HL, IX, IY (clobbers A)
;;=============================================================
is_slot_in_actual_room:
    push hl
    ld a  , c
    ld hl , #all_objects_room
    call get_indexed_ptr_asm
    ld a  , (actual_room)
    cp (hl)
    pop hl
ret

;;=============================================================
;; FUNCTION FOR_EACH_ROOM_OBJECT
;; Scans all_objects across number_of_objects and invokes callback IX
;; for each active slot belonging to actual_room.
;; Input:  IX = callback (receives A = ID, C = slot; preserves HL, BC)
;; Output: None (clobbers AF, BC, DE, HL, IX, IY)
;;=============================================================
for_each_room_object:
    ld hl , #all_objects        ;; HL = Pointer to Array Objects
    ld  b , #number_of_objects  ;; B = Number of Objects
    ld  c , #0                  ;; Array Pos
_fero_loop:
    ld a  , (hl)                ;; A = Object ID
    or a
    jr z  , _fero_next
    call is_slot_in_actual_room
    jr nz , _fero_next
    ld a  , (hl)                ;; Reload A = Object ID
    push ix
    call _fero_dispatch
    pop ix
_fero_next:
    inc hl
    inc c
    djnz _fero_loop
ret
_fero_dispatch:
    jp (ix)

;;=============================================================
;; FUNCTION HIDE_ROOM_OBJECTS_ASM
;; Erases sprites (and price tags) of all active objects belonging to
;; actual_room without deactivating them, for room transitions.
;; Input:  None
;; Output: None
;;=============================================================
hide_room_objects_asm::
    xor a
    ld (shop_deny_cd) , a
    ld (shop_confirm_prev) , a
    ld a  , #0xFF
    ld (shop_hover_slot) , a
    ld hl , #dirty_groups
    set 1 , (hl)
    ld ix , #hide_single_object
    jp for_each_room_object

;;=============================================================
;; FUNCTION HIDE_SINGLE_OBJECT
;; Input Parameters : C = Array Pos (preserves HL, BC)
;;=============================================================
hide_single_object:
    push hl
    push bc
    ld e  , c
    call get_object_position_by_array_pos
    push hl
    pop iy
    call clean_last_position_entity
    pop bc
    push bc
    ld a  , c
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld a  , (hl)
    or a
    call nz , erase_object_price_tag
    pop bc
    pop hl
ret
;;=============================================================
;; FUNCTION USE OBJECT ASM
;;=============================================================
;; FUNCTION USE_OBJECT_ASM
;; Erases and consumes an object slot, increments run_items_collected (capped at
;; 99), and applies its skill, consumable bag, or shot-flag effect (doubling
;; positive values when OVAR_DOUBLE_EFFECT is active).
;; Input:  D = object ID, C = array slot (0..9), HL = object position pointer
;; Output: None
;;=============================================================
use_object_asm::
    ld e , c                        ;; E = Array Pos
    push de                         ;; Save DE
    call clean_last_position_entity ;; Clean Entity
    pop  de                         ;; Recover DE
    ld  a , e                       ;; A = Array Pos 
    ld hl , #all_objects            ;; HL = All Objects Pointer
    call simple_loop_inc_hl         ;; HL Loop
    ld a  , (hl)
    or a
    jr z  , _uo_slot_empty
    ld (hl) , #0                    ;; HL = 0
    ld hl , #active_objects_count
    ld a  , (hl)
    or a
    jr z  , _uo_slot_empty
    dec (hl)
_uo_slot_empty:
    ld a  , (run_items_collected)
    cp #99
    jr nc , _uo_ic_ok
    inc a
    ld (run_items_collected) , a
_uo_ic_ok:
    call get_object_by_id           ;; Get Object By ID
    push hl                         ;; Save HL
    pop ix                          ;; Recover HL into IX
    ld a  , #6
    call sfx_play_id_asm
    ld a  , 0(ix)                   ;; Save clamped object ID (1..40) before IX is clobbered
    push af
    ld a , 5(ix)                    ;; Player Part Objective (0=skill, 1=bag, 2=shot_flag)
    cp #2
    jr z  , _player_shot_flag
    ld e , 7(ix)                    ;; E = Value 
    ld hl , #object_room_variant
    bit 0 , (hl)
    jr z  , _uo_no_dbl
    bit 7 , e
    jr nz , _uo_no_dbl              ;; Never double negative values (e.g. fire_rate -3)
    sla e
_uo_no_dbl:
    ld a , 5(ix)                    ;; Player Part Objective
    or a                            ;; Active Flags
    ld a , 6(ix)                    ;; A = Object Increment (preserves Z flag)
    jr nz  , _player_bag
    call z , player_add_skills_values_asm
    jr _uo_banner
_player_bag:
    call player_add_consumables_values_asm
    jr _uo_banner
_player_shot_flag:
    ld a , 7(ix)
    call player_add_shot_flag_asm
_uo_banner:
    pop af                          ;; A = object ID (1..40)
    ld d  , a
    ld a  , (actual_room + 2)
    cp #9                           ;; BOSSES_ROOM
    jr nz , _uo_show_banner
    ld a  , (room_combat_locked)
    or a
    ret nz                          ;; Preserve row-2 boss HP bar while boss fight is locked
_uo_show_banner:
    ld a  , d
    call get_item_pickup_msg_asm
    jp hud_show_msg_asm

;;=============================================================
;; FUNCTION DRAW_OBJECTS_ASM
;; Renders all active objects belonging to actual_room (and their coin price
;; tags) when dirty_groups bit 1 is set, skipping empty pools early.
;; Input:  None
;; Output: None (clears dirty_groups bit 1)
;;=============================================================
draw_objects_asm::
    ld hl , #dirty_groups
    bit 1 , (hl)
    ret z
    res 1 , (hl)
    ld a  , (active_objects_count)
    or a
    ret z
    ld ix , #draw_single_object
    jp for_each_room_object
;;=============================================================
;; FUNCTION DRAW_SINGLE_OBJECT
;; Input Parameters : A = ID
;;                    C = Array Pos
;;=============================================================
draw_single_object:
    push hl                                     ;; Save HL Values
    push bc                                     ;; Save BC Values
    cp #17
    call nc , init_extra_objects_sprites_asm
    ld d , a                                    ;; D = A(ID)
    call get_object_by_id                       ;; Get Object By ID
    push hl                                     ;; Save HL
    pop ix                                      ;; Recover HL into IX
    pop bc                                      ;; Recover BC
    push bc                                     ;; Save BC
    ld e , c                                    ;; E = Array Pos(C)
    call get_object_position_by_array_pos       ;; Object Array Pos
    push hl
    pop iy
    ld c  , 0(iy)
    ld b  , 3(iy)
    ld e  , 1(iy)
    ld d  , 4(iy)
    ld l  , 1(ix)
    ld h  , 2(ix)
    call draw_sprite_at_asm
    pop  bc                                     ;; Recover BC Values
    push bc
    ld a  , c
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld a  , (hl)
    or a
    jr z  , _draw_obj_no_price
    push hl
    ld ix , #Sentences_values
    ld a  , 0(iy)
    ld 0(ix) , a
    ld a  , 3(iy)
    add 4(iy)
    add #2
    ld 1(ix) , a
    ld 2(ix) , #0
    pop hl
    call int_to_string_asm
    call draw_sentence
_draw_obj_no_price:
    pop  bc
    pop  hl                                     ;; Recover HL Values
ret
;;=============================================================
;; FUNCTION RESTORE_SHOP_HUD_MSG_ASM
;; Restores the hovered shop item's sticky preview if still hovering an
;; active slot, otherwise restores the store banner (SR_LBL_SHOP or
;; SR_LBL_SHOP_SALE). Called on timed HUD message expiry in sr_mode == 4.
;; Input:  None
;; Output: None
;;=============================================================
restore_shop_hud_msg_asm::
    ld a  , (shop_hover_slot)
    cp #0xFF
    jr z  , _rshm_banner
    ld hl , #all_objects
    call get_indexed_ptr_asm
    ld a  , (hl)
    or a
    jr z  , _rshm_banner
    call get_item_pickup_msg_asm
    jp hud_show_sticky_msg_asm
_rshm_banner:
    jp show_store_banner_msg_asm

;;=============================================================
;; FUNCTION OBJECTS_COLLISION_ASM
;; Checks player_position against all active objects in actual_room.
;; Free items collect on contact; priced shop items preview on HUD row 2
;; while hovered and buy/deny only on a rising edge of actual_action bit 4.
;; Input:  None
;; Output: None
;;=============================================================
objects_collision_asm::
    ld hl , #shop_deny_cd
    ld a  , (hl)
    or a
    jr z  , _oc_cd_ok
    dec (hl)
_oc_cd_ok:
    ld a  , (actual_action)
    and #0x10
    ld b  , a
    ld hl , #shop_confirm_prev
    ld c  , (hl)
    ld (hl) , b
    xor a
    or b
    jr z  , _oc_store_edge
    ld a  , c
    or a
    ld a  , #0
    jr nz , _oc_store_edge
    inc a
_oc_store_edge:
    ld (_shop_confirm_edge) , a
    ld a  , #0xFF
    ld (_shop_frame_hover) , a
    ld ix , #collision_single_object
    call for_each_room_object
    ld a  , (_shop_frame_hover)
    cp #0xFF
    jr z  , _oc_no_hover
    ld hl , #shop_hover_slot
    cp (hl)
    ret z                           ;; Same hovered slot -> skip HUD redraw
    ld (hl) , a
    ld a  , (_shop_frame_id)
    call get_item_pickup_msg_asm
    jp hud_show_sticky_msg_asm
_oc_no_hover:
    ld hl , #shop_hover_slot
    ld a  , (hl)
    cp #0xFF
    ret z
    ld (hl) , #0xFF
    ld a  , (sr_mode)
    cp #4
    ret nz
    ld a  , (hud_msg_timer)
    or a
    jr z  , _oc_restore_banner
    cp #0xFF
    ret nz                          ;; Timed message active -> preserve until expiry
_oc_restore_banner:
    jp show_store_banner_msg_asm
;;=============================================================
;; FUNCTION COLLISION_SINGLE_OBJECT
;; Input Parameters : A = ID
;;                    C = Array Pos
;;=============================================================
collision_single_object:
    push hl                                     ;; Save HL Values
    push bc                                     ;; Save BC Values
    push af                                     ;; Save AF Values
    ld e , c                                    ;; E = Array Pos(C)
    call get_object_position_by_array_pos       ;; Get Object Pos
    push hl                                     ;; Save HL
    pop ix                                      ;; Recover HL Values into IX
    ld iy , #player_position                    ;; IY = Player Position
    pop de                                      ;; Recover Values AF into DE
    call collision_entities_asm                 ;; Collision A != 0
    or a                                        ;; Active Flags
    pop bc                                      ;; Recover BC Values
    jr z , _col_obj_done
    push hl
    push bc
    push de
    ld a  , c
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld a  , (hl)
    or a
    jr z  , _col_obj_free
    ld b  , a
    ld a  , (_shop_confirm_edge)
    or a
    jr z  , _col_obj_hover_only
    xor a
    ld (_shop_confirm_edge) , a
    ld de , #player_bag
    ld a  , (de)
    cp b
    jr nc , _col_obj_buy
    ld hl , #shop_deny_cd
    ld a  , (hl)
    or a
    jr nz , _col_obj_deny_hover
    ld (hl) , #25
    ld a  , #10                 ;; SFX_DENY
    call sfx_play_id_asm
    ld hl , #OBJ_MSG_NEED_BITS
    call hud_show_msg_asm
_col_obj_deny_hover:
    pop de
    pop bc
    pop hl
    ld a  , c
    ld (_shop_frame_hover) , a
    ld (shop_hover_slot) , a
    ld a  , d
    ld (_shop_frame_id) , a
    pop hl
ret
_col_obj_hover_only:
    pop de
    pop bc
    pop hl
    ld a  , c
    ld (_shop_frame_hover) , a
    ld a  , d
    ld (_shop_frame_id) , a
_col_obj_done:
    pop  hl
ret
_col_obj_buy:
    ld (hl) , #0
    ld a  , b
    neg
    ld e  , a
    xor a
    call player_add_consumables_values_asm
    pop de
    pop bc
    pop hl
    push hl
    pop iy
    push hl
    push bc
    push de
    call erase_object_price_tag
_col_obj_free:
    pop de
    pop bc
    pop hl
    push hl
    ld hl , #dirty_groups
    set 1 , (hl)
    pop hl
    push bc                                     ;; Save BC
    call use_object_asm                         ;; USE Object
    pop  bc                                     ;; Recover BC Values
    pop  hl                                     ;; Recover HL Values
ret

;;===============================================================================
;; MARK_OBJECTS_DIRTY_IF_OVERLAP_ASM
;; Input: HL = TEntity (x, w, lx, y, h, ly). Preserves AF, BC, DE, HL, IX, IY.
;;===============================================================================
mark_objects_dirty_if_overlap_asm::
    push af
    ld a  , (dirty_groups)
    bit 1 , a
    jr nz , _mod_ret
    ld a  , (active_objects_count)
    or a
    jr z  , _mod_ret
    push bc
    push de
    push hl
    push ix
    push iy
    call extract_entity_last_aabb_asm
    ld (_ovl_ent_lx2) , de
    ld (_ovl_ent_ly)  , hl
    call _mod_scan_aabb
    pop iy
    pop ix
    pop hl
    pop de
    pop bc
_mod_ret:
    pop af
ret

;;===============================================================================
;; MARK_OBJECTS_DIRTY_IF_OVERLAP_AABB_ASM
;; Fast-path reading precomputed AABB from _ovl_ent_lx2.._ovl_ent_ly2:
;;   0(ix) = lx + w, 1(ix) = lx, 2(ix) = ly, 3(ix) = ly + h.
;; Clobbers: AF, BC, DE, HL, IX, IY.
;;===============================================================================
mark_objects_dirty_if_overlap_aabb_asm::
    ld a  , (dirty_groups)
    bit 1 , a
    ret nz
    ld a  , (active_objects_count)
    or a
    ret z
_mod_scan_aabb:
    ld ix , #_ovl_ent_lx2       ;; IX -> [lx+w, lx, ly, ly+h]
    ld hl , #all_objects
    ld b  , #number_of_objects
    ld c  , #0
_mod_loop:
    ld a  , (hl)
    or a
    jr z  , _mod_next
    call is_slot_in_actual_room
    jr nz , _mod_next
    push hl
    push bc
    ld e  , c
    call get_object_position_by_array_pos
    push hl
    pop iy                      ;; IY = object TEntity
    ;; Check X overlap: lx < ox+ow && ox < lx+w (use at least 4 bytes wide if priced)
    ld e  , 1(iy)
    ld a  , c
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld a  , (hl)
    or a
    jr z  , _mod_x_chk
    ld a  , e
    cp #4
    jr nc , _mod_x_chk
    ld e  , #4
_mod_x_chk:
    ld a  , 0(iy)
    add e
    dec a
    cp 1(ix)
    jr c  , _mod_no_hit
    ld a  , 0(ix)
    dec a
    cp 0(iy)
    jr c  , _mod_no_hit
    ;; Check Y overlap (include +12 lines if priced for price tag below sprite)
    ld a  , c
    ld hl , #all_objects_price
    call get_indexed_ptr_asm
    ld d  , 4(iy)               ;; D = oh
    ld a  , (hl)
    or a
    jr z  , _mod_y_chk
    ld a  , d
    add #12
    ld d  , a
_mod_y_chk:
    ld a  , 3(iy)
    add d
    dec a
    cp 2(ix)
    jr c  , _mod_no_hit
    ld a  , 3(ix)
    dec a
    cp 3(iy)
    jr c  , _mod_no_hit
    pop bc
    pop hl
    ld hl , #dirty_groups
    set 1 , (hl)
    ret
_mod_no_hit:
    pop bc
    pop hl
_mod_next:
    inc hl
    inc c
    djnz _mod_loop
ret