;; ============================================================================
;; special_rooms.s - Interactive Special Rooms & Floor Spike Hazards
;;
;; Responsibilities:
;;   - Implements interactive room mechanics controlled by sr_mode:
;;       0 = none, 1 = puzzle (4 plates), 2 = temple (HP sacrifice altar),
;;       3 = bet (2-bit gamble, up to 3 uses), 4 = store (3 priced items).
;;   - Manages up to MAX_ROOM_SPIKES (2) floor spike hazards in
;;     CONNECTOR_ROOM / SURVIVE_ROOM from actual_level >= 3.
;;   - Handles dirty-flag redraws (dirty_groups bit 0) and player overlap.
;;
;; Key Data Layouts:
;;   - room_spikes: 2 x 6-byte TEntity records [X, W, LastX, Y, H, LastY].
;;   - sr_box_ent: 6-byte scratch TEntity used for AABB collision checks.
;;   - sr_plates: 4-bit mask of pressed puzzle plates (0x0F = solved).
;;
;; Engine Integration:
;;   - Initialized/reset by room_flow.s; updated and drawn each frame via
;;     update_special_room_asm and draw_special_room_asm.
;; ============================================================================

.area _DATA

;;===============================================================================
;; SPECIAL ROOMS STATE (STORE, PUZZLE, TEMPLE, BET)
;;===============================================================================

sr_mode::       .db #0          ;; 0 = none, 1 = puzzle, 2 = temple, 3 = bet
sr_plates:      .db #0          ;; 4-bit mask of pressed puzzle plates
sr_uses:        .db #0          ;; remaining uses for bet room
sr_cooldown::   .db #0          ;; interaction cooldown in frames
sr_bet_uses_rem:: .db #3        ;; floor-scoped remaining bet room uses

;; Scratch TEntity (x, w, lx, y, h, ly)
sr_box_ent:     .db #0, #4, #0, #0, #8, #0

PUZZLE_PLATES:
    .db #18, #64
    .db #58, #64
    .db #18, #140
    .db #58, #140

PUZZLE_OPPOSITE_SPAWN:
    .db #56, #132
    .db #18, #132
    .db #56, #68
    .db #18, #68

SR_LBL_HP:      .db #16, #1, #25, #0, #28, #8, #16, #99 ;; "PAY 1HP"
SR_LBL_BET:     .db #2, #5, #20, #0, #29, #2, #9, #20, #99 ;; "BET 2BIT"
SR_LBL_SHOP:      .db #19, #8, #15, #16, #0, #2, #9, #20, #19, #99 ;; "SHOP BITS"
SR_LBL_SHOP_SALE:: .db #19, #8, #15, #16, #0, #19, #1, #12, #5, #99 ;; "SHOP SALE"
SR_MSG_WIN4:    .db #23, #9, #14, #0, #31, #0, #2, #9, #20, #19, #99 ;; "WIN 4 BITS"
SR_MSG_WINI:    .db #23, #9, #14, #0, #9, #20, #5, #13, #99 ;; "WIN ITEM"
SR_MSG_LOSE:    .db #14, #15, #0, #12, #21, #3, #11, #99 ;; "NO LUCK"
SR_MSG_PUZ:     .db #16, #21, #26, #26, #12, #5, #0, #15, #11, #99 ;; "PUZZLE OK"
SR_MSG_SAC:     .db #19, #1, #3, #18, #9, #6, #9, #3, #5, #0, #15, #11, #99 ;; "SACRIFICE OK"
SR_MSG_WAVE:      .db #3, #12, #5, #1, #18, #0, #5, #14, #5, #13, #9, #5, #19, #99 ;; "CLEAR ENEMIES"
SR_MSG_NEED_HP::  .db #14, #5, #5, #4, #0, #29, #8, #16, #99 ;; "NEED 2HP"
SR_MSG_NEED_BITS:: .db #14, #5, #5, #4, #0, #2, #9, #20, #19, #99 ;; "NEED BITS"

;; Reusable Mode 1 Spikes sprite (4 bytes wide x 12 lines tall)
Tradams_Spikes::
    .db #0x11, #0x00, #0x11, #0x00
    .db #0x11, #0x00, #0x11, #0x00
    .db #0x11, #0x88, #0x11, #0x88
    .db #0x11, #0x88, #0x11, #0x88
    .db #0x33, #0x80, #0x33, #0x80
    .db #0x33, #0x80, #0x33, #0x80
    .db #0x33, #0xC8, #0x33, #0xC8
    .db #0x33, #0xC8, #0x33, #0xC8
    .db #0x77, #0xC0, #0x77, #0xC0
    .db #0x37, #0xE0, #0x37, #0xE0
    .db #0xFF, #0xFF, #0xFF, #0xFF
    .db #0x0F, #0x0F, #0x0F, #0x0F

MAX_ROOM_SPIKES   = #2
room_spikes_count: .db #0
room_spikes:       .ds MAX_ROOM_SPIKES * 6

SAFE_SPIKE_SLOTS:
    .db #16, #68
    .db #60, #68
    .db #16, #136
    .db #60, #136
    .db #28, #84
    .db #48, #84
    .db #28, #124
    .db #48, #124

;;===============================================================================
;; EXTERNAL SYMBOLS
;;===============================================================================
.globl cpct_getScreenPtr_asm
.globl cpct_drawSolidBox_asm
.globl cpct_getRandom_lcg_u8_asm
.globl collision_entities_asm
.globl set_object_screen_asm
.globl set_priced_object_screen_asm
.globl player_add_skills_values_asm
.globl player_add_consumables_values_asm
.globl set_damage_cooldown
.globl player_position
.globl dirty_groups
.globl player_life
.globl player_bag
.globl actual_room
.globl Sentences_values
.globl draw_sentence
.globl draw_sprite_masked_at_asm
.globl actual_level
.globl player_damage_cooldown
.globl check_obstacle_collision_asm
.globl get_indexed_ptr_asm
.globl hud_show_msg_asm
.globl hud_show_sticky_msg_asm
.globl hud_clear_msg_asm
.globl count_active_enemies_asm
.globl spawn_puzzle_wave_asm
.globl player_skills
.globl room_combat_locked
.globl draw_connection_room
.globl cpct_waitVSYNC_asm
.globl sfx_play_id_asm
.globl pick_unlocked_item_id_asm
.globl object_room_variant

.area _CODE

;;===============================================================================
;; RESET_SPECIAL_ROOM_ASM
;; Erases active special-room visuals (puzzle plates, center pad, or store
;; banner/HUD message) per sr_mode, zeroes sr_mode/sr_plates/sr_uses/
;; sr_cooldown, and erases all room_spikes.
;;===============================================================================
reset_special_room_asm::
    ld hl , #sr_mode
    ld a  , (hl)
    or a
    jr z  , _rsr_zero
    cp #1
    jr nz , _rsr_chk_pad
    call _sr_erase_puzzle_plates
    jr _rsr_zero
_rsr_chk_pad:
    cp #4
    jr z  , _rsr_erase_shop
    call _sr_erase_center_pad
    jr _rsr_zero
_rsr_erase_shop:
    call _sr_erase_store_banner
    call hud_clear_msg_asm
_rsr_zero:
    xor a
    ld hl , #sr_mode
    ld (hl) , a
    ld hl , #sr_plates
    ld (hl) , a
    ld hl , #sr_uses
    ld (hl) , a
    ld hl , #sr_cooldown
    ld (hl) , a
    call _sr_erase_room_spikes
ret

;;===============================================================================
;; SETUP_ROOM_SPIKES_ASM
;; Spawns up to MAX_ROOM_SPIKES (2) floor spikes in CONNECTOR_ROOM (1) or
;; SURVIVE_ROOM (4) when actual_level >= 3, picking deterministic slots from
;; SAFE_SPIKE_SLOTS that clear obstacles (check_obstacle_collision_asm).
;; Sets dirty_groups bit 0.
;;===============================================================================
setup_room_spikes_asm::
    ld hl , #room_spikes_count
    ld (hl) , #0
    ld hl , #actual_level
    ld a  , (hl)
    cp #3
    ret c                       ;; Only after Level 2 (Level >= 3)
    ld hl , #actual_room
    inc hl
    inc hl
    ld a  , (hl)
    cp #1                       ;; CONNECTOR_ROOM
    jr z  , _srs_allowed
    cp #4                       ;; SURVIVE_ROOM
    ret nz
_srs_allowed:
    ld hl , #actual_room
    ld a  , (hl)
    ld hl , #actual_level
    add (hl)
    ld c  , a                   ;; C = room_id + level seed
    ld b  , #MAX_ROOM_SPIKES
_srs_loop:
    push bc
    ld a  , c
    and #7
    add a
    ld hl , #SAFE_SPIKE_SLOTS
    call get_indexed_ptr_asm
    ld c  , (hl)
    inc hl
    ld b  , (hl)
    ld e  , #4
    ld d  , #12
    call _sr_set_box
    ld iy , #sr_box_ent
    call check_obstacle_collision_asm
    or a
    jr nz , _srs_next
    ld hl , #room_spikes_count
    ld a  , (hl)
    cp #MAX_ROOM_SPIKES
    jr nc , _srs_next
    inc (hl)
    ld d  , a
    add a
    ld e  , a
    add a
    add e                       ;; A = index * 6
    ld hl , #room_spikes
    call get_indexed_ptr_asm
    ex de , hl
    ld hl , #sr_box_ent
    ld bc , #6
    ldir
_srs_next:
    pop bc
    ld a  , c
    add #3
    ld c  , a
    djnz _srs_loop
    ld hl , #dirty_groups
    set 0 , (hl)
ret

;;===============================================================================
;; ENTER_STORE_BANNER_ASM
;; Sets sr_mode = 4, marks dirty_groups bit 0, and shows sticky "SHOP BITS".
;;===============================================================================
enter_store_banner_asm::
    ld hl , #sr_mode
    ld (hl) , #4
    ld hl , #dirty_groups
    set 0 , (hl)
    ld hl , #object_room_variant
    bit 1 , (hl)
    ld hl , #SR_LBL_SHOP
    jr z  , _esb_show
    ld hl , #SR_LBL_SHOP_SALE
_esb_show:
    call hud_show_sticky_msg_asm
ret

;;===============================================================================
;; SETUP_STORE_ROOM_ASM
;; Marks the room finished, activates the store banner, and spawns 3 priced
;; items (Life for 2 bits, Key/Mine for 3 bits, random stat upgrade for 5 bits).
;;===============================================================================
setup_store_room_asm::
    call _sr_mark_finished
    call enter_store_banner_asm
    ;; Slot 1: Life (ID = 2) at (22, 92), price = 2 bits
    ld d  , #2
    ld bc , #0x5C16             ;; B=92 (0x5C), C=22 (0x16)
    ld a  , #2
    call set_priced_object_screen_asm
    ;; Slot 2: Key (4) or Mine (5) at (38, 92), price = 3 bits
    call cpct_getRandom_lcg_u8_asm
    and #1
    add #4
    ld d  , a
    ld bc , #0x5C26             ;; B=92 (0x5C), C=38 (0x26)
    ld a  , #3
    call set_priced_object_screen_asm
    ;; Slot 3: Tier-unlocked item at (54, 92), price = 5 bits
    call pick_unlocked_item_id_asm
    ld bc , #0x5C36             ;; B=92 (0x5C), C=54 (0x36)
    ld a  , #5
    call set_priced_object_screen_asm
ret

;;===============================================================================
;; SETUP_PUZZLE_ROOM_ASM
;; Initializes puzzle mode (sr_mode = 1, sr_plates = 0, sr_cooldown = 0)
;; and marks dirty_groups bit 0.
;;===============================================================================
setup_puzzle_room_asm::
    ld hl , #sr_mode
    ld (hl) , #1
    xor a
    ld hl , #sr_plates
    ld (hl) , a
    ld hl , #sr_cooldown
    ld (hl) , a
    ld hl , #dirty_groups
    set 0 , (hl)
ret

;;===============================================================================
;; SETUP_TEMPLE_ROOM_ASM
;; Initializes temple sacrifice altar (sr_mode = 2, sr_cooldown = 15)
;; and marks dirty_groups bit 0.
;;===============================================================================
setup_temple_room_asm::
    ld hl , #sr_mode
    ld (hl) , #2
    ld hl , #sr_cooldown
    ld (hl) , #15
    ld hl , #dirty_groups
    set 0 , (hl)
ret

;;===============================================================================
;; SETUP_BET_ROOM_ASM
;; Initializes bet room (sr_mode = 3, sr_uses = sr_bet_uses_rem,
;; sr_cooldown = 15) and marks dirty_groups bit 0.
;;===============================================================================
setup_bet_room_asm::
    ld a  , (sr_bet_uses_rem)
    or a
    ret z
    ld hl , #sr_uses
    ld (hl) , a
    ld hl , #sr_mode
    ld (hl) , #3
    ld hl , #sr_cooldown
    ld (hl) , #15
    ld hl , #dirty_groups
    set 0 , (hl)
ret

;;===============================================================================
;; UPDATE_SPECIAL_ROOM_ASM
;; Updates floor spike damage, then runs per-frame logic for active sr_mode:
;;   1 = puzzle (plate collision, wave spawn, completion rewards)
;;   2 = temple (1 HP sacrifice for random stat upgrade if HP >= 2)
;;   3 = bet (2-bit gamble for +4 bits / item / lose, up to 3 uses)
;; Modes 2 and 3 are gated by sr_cooldown.
;;===============================================================================
update_special_room_asm::
    call _sr_update_room_spikes
    ld hl , #sr_mode
    ld a  , (hl)
    or a
    ret z
    cp #4
    ret z
    cp #1
    jr z , _upd_puzzle
    ld hl , #sr_cooldown
    ld b  , a
    ld a  , (hl)
    or a
    jr z  , _upd_cd_ok
    dec (hl)
    ret
_upd_cd_ok:
    ld a  , b
    cp #2
    jp z , _upd_temple
    jp _upd_bet

_upd_puzzle:
    call count_active_enemies_asm
    ret nz                      ;; Plates locked while wave enemies remain
    ld hl , #sr_plates
    ld a  , (hl)
    cp #0x0F
    jr nz , _upd_puz_scan
    call _sr_erase_puzzle_plates
    xor a
    ld hl , #sr_mode
    ld (hl) , a
    ld hl , #room_combat_locked
    ld (hl) , a
    call _sr_mark_finished
    call cpct_waitVSYNC_asm
    call draw_connection_room
    ;; Reward 1: Tier-unlocked item at (34, 96)
    call pick_unlocked_item_id_asm
    ld bc , #0x6022             ;; B=96, C=34
    call set_object_screen_asm
    ;; Reward 2: need-based consumable at (44, 96)
    ld hl , #player_skills + 3  ;; max_life
    ld a  , (hl)
    dec a
    ld hl , #player_life
    cp (hl)                     ;; (max_life - 1) > life -> low HP
    jr z  , _puz_chk_keys
    jr c  , _puz_chk_keys
    ld d  , #2                  ;; Full Heart
    jr _puz_spawn_r2
_puz_chk_keys:
    ld hl , #player_bag + 1
    ld a  , (hl)
    or a
    jr nz , _puz_rnd_cons
    ld d  , #4                  ;; Key
    jr _puz_spawn_r2
_puz_rnd_cons:
    call cpct_getRandom_lcg_u8_asm
    and #1
    or a
    ld d  , #5                  ;; Mine
    jr z  , _puz_spawn_r2
    ld d  , #3                  ;; Bits
_puz_spawn_r2:
    ld bc , #0x602C             ;; B=96, C=44
    call set_object_screen_asm
    ld a  , #8                  ;; SFX_ROOM_CLEAR
    call sfx_play_id_asm
    ld hl , #SR_MSG_PUZ
    call hud_show_msg_asm
ret
_upd_puz_scan:
    ld hl , #PUZZLE_PLATES
    ld b  , #4
    ld e  , #1
_loop_upd_puz:
    push bc
    push de
    push hl
    ld a  , (hl)
    inc hl
    ld d  , (hl)                ;; A = X, D = Y
    ld hl , #sr_plates
    ld c  , (hl)
    ld h  , a
    ld a  , c
    and e
    jr nz , _next_upd_puz
    ld c  , h                   ;; C = X
    ld b  , d                   ;; B = Y
    ld e  , #4                  ;; w = 4
    ld d  , #8                  ;; h = 8
    call _sr_set_box
    ld ix , #sr_box_ent
    ld iy , #player_position
    call collision_entities_asm
    or a
    jr z , _next_upd_puz
    pop hl
    pop de
    pop bc                      ;; B = remaining (4..1), so plate idx = 4 - B
    ld hl , #sr_plates
    ld a  , (hl)
    or e
    ld (hl) , a
    ld hl , #dirty_groups
    set 0 , (hl)
    ld a  , #7                  ;; SFX_DOOR_UNLOCK
    call sfx_play_id_asm
    ld a  , #4
    sub b
    add a
    ld hl , #PUZZLE_OPPOSITE_SPAWN
    call get_indexed_ptr_asm
    ld c  , (hl)
    inc hl
    ld b  , (hl)
    call spawn_puzzle_wave_asm
    ld hl , #SR_MSG_WAVE
    call hud_show_msg_asm
ret
_next_upd_puz:
    pop hl
    inc hl
    inc hl
    pop de
    sla e
    pop bc
    djnz _loop_upd_puz
ret

_upd_temple:
    ld c  , #38
    ld b  , #92
    ld e  , #4
    ld d  , #12
    call _sr_set_box
    ld ix , #sr_box_ent
    ld iy , #player_position
    call collision_entities_asm
    or a
    ret z
    ld hl , #player_life
    ld a  , (hl)
    cp #2
    jr nc , _upd_temple_ok
    ld hl , #sr_cooldown
    ld (hl) , #25
    ld a  , #10                 ;; SFX_DENY
    call sfx_play_id_asm
    ld hl , #SR_MSG_NEED_HP
    jp hud_show_msg_asm
_upd_temple_ok:
    ld a  , #2
    ld e  , #-1
    call player_add_skills_values_asm
    call set_damage_cooldown
    ld a  , #3                  ;; SFX_HURT
    call sfx_play_id_asm
    ;; Spawn tier-unlocked item at (38, 114)
    call pick_unlocked_item_id_asm
    ld bc , #0x7226             ;; B=114, C=38
    call set_object_screen_asm
    ;; Erase altar & label
    call _sr_erase_center_pad
    xor a
    ld hl , #sr_mode
    ld (hl) , a
    call _sr_mark_finished
    ld hl , #SR_MSG_SAC
    call hud_show_msg_asm
ret

_upd_bet:
    ld c  , #38
    ld b  , #92
    ld e  , #4
    ld d  , #12
    call _sr_set_box
    ld ix , #sr_box_ent
    ld iy , #player_position
    call collision_entities_asm
    or a
    ret z
    ld hl , #player_bag
    ld a  , (hl)
    cp #2
    jr nc , _upd_bet_ok
    ld hl , #sr_cooldown
    ld (hl) , #25
    ld a  , #10                 ;; SFX_DENY
    call sfx_play_id_asm
    ld hl , #SR_MSG_NEED_BITS
    jp hud_show_msg_asm
_upd_bet_ok:
    xor a
    ld e  , #-2
    call player_add_consumables_values_asm
    ld hl , #sr_cooldown
    ld (hl) , #35
    ld hl , #sr_uses
    dec (hl)
    ld hl , #sr_bet_uses_rem
    dec (hl)
    call cpct_getRandom_lcg_u8_asm
    bit 0 , a
    jr nz , _bet_lose           ;; 50% lose
    bit 1 , a
    jr nz , _bet_win_item
    ;; Win +4 bits
    xor a
    ld e  , #4
    call player_add_consumables_values_asm
    ld a  , #6                  ;; SFX_PICKUP
    call sfx_play_id_asm
    ld hl , #SR_MSG_WIN4
    call hud_show_msg_asm
    jr _bet_check_done
_bet_lose:
    ld a  , #10                 ;; SFX_DENY
    call sfx_play_id_asm
    ld hl , #SR_MSG_LOSE
    call hud_show_msg_asm
    jr _bet_check_done
_bet_win_item:
    call cpct_getRandom_lcg_u8_asm
    and #3
    add #4                      ;; ID 4..7 (Key, Mine, +Life, +DMG)
    ld d  , a
    ld bc , #0x7226             ;; B=114, C=38
    call set_object_screen_asm
    ld a  , #6                  ;; SFX_PICKUP
    call sfx_play_id_asm
    ld hl , #SR_MSG_WINI
    call hud_show_msg_asm
_bet_check_done:
    ld hl , #sr_uses
    ld a  , (hl)
    or a
    ret nz
    call _sr_erase_center_pad
    xor a
    ld hl , #sr_mode
    ld (hl) , a
    call _sr_mark_finished
ret

;;===============================================================================
;; DRAW_SPECIAL_ROOM_ASM
;; When dirty_groups bit 0 is set, clears bit 0, draws room_spikes, and
;; renders the active sr_mode visual (puzzle plates, temple altar+label,
;; store divider, or bet pad+label).
;;===============================================================================
draw_special_room_asm::
    ld hl , #dirty_groups
    bit 0 , (hl)
    ret z
    res 0 , (hl)
    call _sr_draw_room_spikes
    ld hl , #sr_mode
    ld a  , (hl)
    or a
    ret z
    cp #1
    jr z , _draw_puzzle
    cp #2
    jr z , _draw_temple
    cp #4
    jr z , _draw_store
_draw_bet:
    ld c  , #38
    ld b  , #92
    ld e  , #4
    ld d  , #12
    ld a  , #0xF0
    call _sr_draw_framed_pad
    ld c  , #36
    ld b  , #82
    ld hl , #SR_LBL_BET
    call _sr_draw_label
ret
_draw_store:
    ld c  , #20
    ld b  , #74
    ld e  , #40
    ld d  , #2
    ld a  , #0xF2
    call _sr_draw_box
ret
_draw_temple:
    ld c  , #38
    ld b  , #92
    ld e  , #4
    ld d  , #12
    ld hl , #Tradams_Spikes
    call draw_sprite_masked_at_asm
    ld c  , #36
    ld b  , #82
    ld hl , #SR_LBL_HP
    call _sr_draw_label
ret
_draw_puzzle:
    call count_active_enemies_asm
    ld d  , a                   ;; D != 0 -> plates locked
    ld hl , #PUZZLE_PLATES
    ld b  , #4
    ld e  , #1
_loop_draw_puz:
    push bc
    push de
    ld c  , (hl)
    inc hl
    ld b  , (hl)
    inc hl
    push hl
    ld hl , #sr_plates
    ld a  , (hl)
    and e
    jr nz , _puz_draw_lit
    ld a  , d
    or a
    jr nz , _puz_draw_locked
    ld e  , #4
    ld d  , #8
    xor a
    call _sr_draw_framed_pad
    jr _puz_draw_next
_puz_draw_locked:
    push bc
    ld e  , #4
    ld d  , #8
    ld a  , #0xF0               ;; Dim blue locked border
    call _sr_draw_box
    pop bc
    inc c
    inc b
    inc b
    ld e  , #2
    ld d  , #4
    ld a  , #0xF2               ;; Hatched locked core
    call _sr_draw_box
    jr _puz_draw_next
_puz_draw_lit:
    ld e  , #4
    ld d  , #8
    ld a  , #0x0F
    call _sr_draw_framed_pad
_puz_draw_next:
    pop hl
    pop de
    sla e
    pop bc
    djnz _loop_draw_puz
ret

;;===============================================================================
;; INTERNAL HELPERS
;;===============================================================================
_sr_mark_finished:
    ld hl , #actual_room
    inc hl
    inc hl
    inc hl
    ld (hl) , #1
ret

;; Input: C = x, B = y, E = w, D = h
_sr_set_box:
    ld hl , #sr_box_ent
    ld (hl) , c
    inc hl
    ld (hl) , e
    inc hl
    ld (hl) , c
    inc hl
    ld (hl) , b
    inc hl
    ld (hl) , d
    inc hl
    ld (hl) , b
ret

;; Input: C = x, B = y, E = w, D = h, A = fill
_sr_draw_box:
    push af
    push de
    ld de , #0xC000
    call cpct_getScreenPtr_asm
    ex de , hl
    pop bc                      ;; B = h, C = w
    pop af
    call cpct_drawSolidBox_asm
ret

;; Input: C = x, B = y, HL = string ptr
_sr_draw_label:
    push hl
    ld ix , #Sentences_values
    ld 0(ix) , c
    ld 1(ix) , b
    ld 2(ix) , #0
    pop hl
    call draw_sentence
ret

_sr_erase_center_pad:
    ld c  , #38
    ld b  , #92
    ld e  , #4
    ld d  , #12
    xor a
    call _sr_draw_box
    ld c  , #36
    ld b  , #82
    ld e  , #8
    ld d  , #6
    xor a
    call _sr_draw_box
ret

;; Input: C = x, B = y, E = w, D = h, A = inner color
_sr_draw_framed_pad:
    push af
    push bc
    push de
    ld a  , #0xFF
    call _sr_draw_box
    pop de
    pop bc
    pop af
    inc c
    inc b
    inc b
    dec e
    dec e
    dec d
    dec d
    dec d
    dec d
    call _sr_draw_box
ret

_sr_erase_puzzle_plates:
    ld hl , #PUZZLE_PLATES
    ld b  , #4
_loop_erase_puz:
    push bc
    ld c  , (hl)
    inc hl
    ld b  , (hl)
    inc hl
    push hl
    ld e  , #4
    ld d  , #8
    xor a
    call _sr_draw_box
    pop hl
    pop bc
    djnz _loop_erase_puz
ret

_sr_erase_store_banner:
    ld c  , #20
    ld b  , #74
    ld e  , #40
    ld d  , #2
    xor a
    call _sr_draw_box
ret

_sr_erase_room_spikes:
    ld hl , #room_spikes_count
    ld a  , (hl)
    or a
    ret z
    ld b  , a
    ld (hl) , #0
    ld ix , #room_spikes
_loop_ers_spk:
    push bc
    push ix
    ld c  , 0(ix)
    ld b  , 3(ix)
    ld e  , #4
    ld d  , #12
    xor a
    call _sr_draw_box
    pop ix
    ld de , #6
    add ix , de
    pop bc
    djnz _loop_ers_spk
ret

_sr_update_room_spikes:
    ld hl , #room_spikes_count
    ld a  , (hl)
    or a
    ret z
    ld hl , #player_damage_cooldown
    ld a  , (hl)
    or a
    ret nz
    ld hl , #room_spikes_count
    ld b  , (hl)
    ld ix , #room_spikes
_loop_upd_spk:
    push bc
    push ix
    ld iy , #player_position
    call collision_entities_asm
    pop ix
    pop bc
    or a
    jr nz , _spk_hit_player
    ld de , #6
    add ix , de
    djnz _loop_upd_spk
ret
_spk_hit_player:
    ld a  , #2
    ld e  , #-1
    call player_add_skills_values_asm
    call set_damage_cooldown
ret

_sr_draw_room_spikes:
    ld hl , #room_spikes_count
    ld a  , (hl)
    or a
    ret z
    ld b  , a
    ld ix , #room_spikes
_loop_drw_spk:
    push bc
    push ix
    ld c  , 0(ix)
    ld b  , 3(ix)
    ld e  , #4
    ld d  , #12
    ld hl , #Tradams_Spikes
    call draw_sprite_masked_at_asm
    pop ix
    ld de , #6
    add ix , de
    pop bc
    djnz _loop_drw_spk
ret

;;===============================================================================
;; CHECK_SPIKE_COLLISION_ASM
;; Input: IY = entity TEntity | Output: A = 1 (NZ) if touching spike, 0 (Z)
;; Preserves: BC, DE, HL, IX, IY
;;===============================================================================
check_spike_collision_asm::
    push bc
    push de
    push hl
    push ix
    push iy
    ld hl , #room_spikes_count
    ld a  , (hl)
    or a
    jr z  , _spk_no_col
    ld b  , a
    ld ix , #room_spikes
_loop_chk_spk:
    push bc
    push ix
    push iy
    call collision_entities_asm
    pop iy
    pop ix
    pop bc
    or a
    jr nz , _spk_col_hit
    ld de , #6
    add ix , de
    djnz _loop_chk_spk
_spk_no_col:
    xor a
    jr _spk_chk_done
_spk_col_hit:
    ld a  , #1
    or a
_spk_chk_done:
    pop iy
    pop ix
    pop hl
    pop de
    pop bc
ret

;;===============================================================================
;; MARK_SPECIAL_DIRTY_IF_OVERLAP_ASM
;; Input: HL = TEntity (x, w, lx, y, h, ly). Preserves AF, BC, DE, HL, IX, IY.
;;===============================================================================
mark_special_dirty_if_overlap_asm::
    push af
    ld a  , (dirty_groups)
    bit 0 , a
    jr nz , _msd_ret
    ld a  , (sr_mode)
    or a
    jr nz , _msd_chk
    ld a  , (room_spikes_count)
    or a
    jr z  , _msd_ret
_msd_chk:
    push hl
    push bc
    inc hl
    inc hl
    inc hl
    inc hl                  ;; HL = &h
    ld b  , (hl)            ;; B = h
    inc hl                  ;; HL = &ly
    ld a  , (hl)            ;; A = ly
    cp #156
    jr nc , _msd_done       ;; ly >= 156 -> below special room & lower spike/plate zone
    add b                   ;; A = ly + h
    jr c  , _msd_hit
    cp #53
    jr c  , _msd_done       ;; ly + h <= 52 -> above special room zone
_msd_hit:
    ld hl , #dirty_groups
    set 0 , (hl)
_msd_done:
    pop bc
    pop hl
_msd_ret:
    pop af
ret

;;===============================================================================
;; MARK_SPECIAL_DIRTY_IF_OVERLAP_AABB_ASM
;; Fast-path using precomputed Y bounds: C = ly, B = (ly + h) & 0xFF.
;; Preserves: BC, DE, IX, IY (clobbers AF, HL).
;;===============================================================================
mark_special_dirty_if_overlap_aabb_asm::
    ld a  , (dirty_groups)
    bit 0 , a
    ret nz
    ld a  , (sr_mode)
    or a
    jr nz , _msd_aabb_chk
    ld a  , (room_spikes_count)
    or a
    ret z
_msd_aabb_chk:
    ld a  , c               ;; A = ly
    cp #156
    ret nc                  ;; ly >= 156 -> below special room & lower spike/plate zone
    ld a  , b               ;; A = (ly + h) & 0xFF
    cp c                    ;; 8-bit wrap (ly + h >= 256) iff ((ly + h) & 0xFF) < ly
    jr c  , _msd_aabb_hit
    cp #53
    ret c                   ;; ly + h <= 52 -> above special room zone
_msd_aabb_hit:
    ld hl , #dirty_groups
    set 0 , (hl)
ret
