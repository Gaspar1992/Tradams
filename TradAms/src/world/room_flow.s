;; ============================================================================
;; room_flow.s - Room Transitions, Palettes, Room Setup & Combat Clear
;;
;; Responsibilities:
;;   - Executes room transitions (change_room_asm), including saving current
;;     room state, resetting transient entities, entering/exiting the hidden
;;     glitch room, and placing the player at the opposite entry door.
;;   - Selects 4-color CPC palettes by room type or biome tier
;;     (get_biome_palette_hl, select_palette_colour).
;;   - Dispatches room-specific initialization (set_specific_setting_room) and
;;     handles combat room-clear rewards, boss drops, and stairs spawning
;;     (check_room_clear_asm).
;;
;; Engine Integration:
;;   - Coordinates room.s, door.s, obstacles.s, special_rooms.s, exitlevel.s,
;;     enemies, projectiles, HUD, and music themes.
;; ============================================================================

.area _DATA

.include "src/constants.inc"
.include "src/world/room_constants.inc"

CONNECT_DOWN        = #8
CONNECT_UP          = #-8
CONNECT_RIGHT       = #1
CONNECT_LEFT        = #-1

left_initial_pos:   .db #0x08 , #0x58
right_initial_pos:  .db #0x44 , #0x58
room_env_variant::  .db #0
up_initial_pos:     .db #0x24 , #0x2F
down_initial_pos:   .db #0x24 , #0xA0

.globl actual_room
.globl actual_level
.globl breached_room_hard
.globl breached_room_id
.globl change_room
.globl find_room_by_id
.globl hide_room_objects_asm
.globl reset_enemy_hazards_asm
.globl reset_player_mines_asm
.globl reset_attacks_asm
.globl reset_blast_fx_asm
.globl clear_room_obstacles_asm
.globl clean_last_position_entity
.globl player_position
.globl CONNECTION_VALUES
.globl CONNECTIONS_OPENED
.globl CONNECTS_COMPARATOR
.globl CHANGE_ROOM_GLITCH
.globl glitch_room_active
.globl erase_glitch_bars_asm
.globl glitch_room_cleared
.globl glitch_return_room
.globl glitch_return_dir
.globl secret_wall_dir
.globl GLITCH_ROOM_BANNER
.globl get_indexed_ptr_asm
.globl cpct_setPalette_asm
.globl cpct_getRandom_xsp40_u8_asm
.globl cpct_waitVSYNC_asm
.globl palette_GREEN
.globl palette_BIOME_CYAN
.globl palette_BIOME_MAGENTA
.globl palette_BIOME_CRIMSON
.globl palette_MAUVE
.globl palette_WHITE
.globl palette_BLUEP
.globl palette_BLACK
.globl palette_ORANGE
.globl palette_YELLOW
.globl palette_RED
.globl draw_connection_room
.globl unset_stairs_asm
.globl set_stairs_asm
.globl reset_enemies_room_asm
.globl set_enemies_room_asm
.globl setup_room_obstacles
.globl set_boss_room_asm
.globl set_object_screen_asm
.globl ensure_active_enemies_asm
.globl room_combat_locked
.globl sfx_play_id_asm
.globl player_add_shot_flag_asm
.globl pick_unlocked_item_id_asm
.globl pick_boss_item_id_asm

.area _CODE

;;===============================================================================
;; FUNCTION CHANGE_ROOM_ASM
;; Executes a pending room transition when change_room != 0.
;; Resets transient room state (boss bar, objects, hazards, mines, attacks,
;; blast FX, obstacles), handles CHANGE_ROOM_GLITCH or normal room lookup
;; via find_room_by_id, and delegates to update_actual_room.
;; Output: NZ (A = 1) if transition occurred; Z (A = 0) if no transition
;;===============================================================================
change_room_asm::
	ld hl , #change_room			;; HL = Change Room Flag Pointer
    ld a , (hl)         			;; A = Flag Value
    or a 							;; Active CPU Flags
    ret z 							;; RETURN if A == 0
	call hud_reset_boss_bar_asm
	call hide_room_objects_asm
	call reset_enemy_hazards_asm
	call reset_player_mines_asm
	call reset_attacks_asm
	call reset_blast_fx_asm
	call clear_room_obstacles_asm
	ld a  , (change_room)
	cp #CHANGE_ROOM_GLITCH
	jp z  , _handle_glitch_transition
	ld ix , #actual_room			;; Pointer to Actual Room
	ld  a , 0(ix)					;; A = Index Room
	call find_room_by_id
	jr nz , _cr_skip_save
	push hl 						;; Save HL Values
	pop iy 							;; Recover HL into IY
	ld a , 1(ix)					;; Connection Value
	ld 1(iy) , a 					;; HL = New Connection Value
	ld a , 2(ix)					;; Room Type
	cp #PUZZLE_ROOM
	jr z , _cr_copy_fin
	cp #TEMPLE_ROOM
	jr z , _cr_copy_fin
	cp #BET_ROOM
	jr z , _cr_copy_fin
	ld 3(iy) , #1					;; Finished Room
	jr _cr_skip_save
_cr_copy_fin:
	ld a , 3(ix)					;; Preserve finished flag for special rooms
	ld 3(iy) , a
_cr_skip_save:
	ld a , 0(ix)					;; A = ID Room
	ld hl , #change_room			;; HL = Change Room 
	add (hl)						;;  A = ID Room + Change Room
	call find_room_by_id			;; Find New Room
	jr z  , update_actual_room
	xor a
	ld (change_room) , a
ret
;;===============================================================================
;; FUNCTION UPDATE_ACTUAL_ROOM
;; Copies the 4-byte room descriptor at HL into actual_room (IX), applies
;; its palette, positions the player at the entry door, and initializes
;; room-specific settings.
;; Input:  HL = pointer to 4-byte room descriptor, IX = &actual_room
;; Output: NZ (A = 1)
;;===============================================================================
update_actual_room::
	push hl 						;; Save HL Values
	pop iy 							;; Recover HL Values into IY
	ld a , 0(iy)					;; A = New Room Value (Index)
	ld 0(ix) , a 					;; Actual Room New Value
	ld a , 1(iy)					;; A = New Room Value (Connection)
	ld 1(ix) , a 					;; Actual Room New Value
	ld a , 2(iy)					;; A = New Room Value (Type Room)
	ld 2(ix) , a 					;; Actual Room New Value
	ld a , 3(iy)					;; A = New Room Value (Finished Room)
	ld 3(ix) , a 					;; Actual Room New Value
	call select_palette_colour
	call set_next_initial_pos
	call set_specific_setting_room
	ld a , #1
	or a 
ret

_handle_glitch_transition:
	ld ix , #actual_room
	ld a  , (glitch_room_active)
	or a
	jr nz , _exit_glitch_room
	;; Enter hidden glitch room
	ld hl , #actual_room
	ld de , #glitch_return_room
	ld bc , #4
	ldir
	ld a  , (secret_wall_dir)
	ld (glitch_return_dir) , a
	ld b  , a
	ld a  , #1
	ld (glitch_room_active) , a
	ld a  , b
	xor #1							;; opposite direction = return exit door
	ld c  , a
	ld hl , #CONNECTION_VALUES
	call get_indexed_ptr_asm
	ld d  , (hl)
	ld a  , c
	ld hl , #CONNECTIONS_OPENED
	call get_indexed_ptr_asm
	ld a  , (hl)
	or d							;; open connection + open door state
	ld 1(ix) , a
	ld 0(ix) , #0xFE
	ld 2(ix) , #HIDDEN_ROOM
	ld a  , (glitch_room_cleared)
	ld 3(ix) , a
	ld a  , b
	ld hl , #CONNECTS_COMPARATOR
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld (change_room) , a
	call select_palette_colour
	call set_next_initial_pos
	call set_specific_setting_room
	ld a  , #1
	or a
ret

_exit_glitch_room:
	xor a
	ld (glitch_room_active) , a
	call erase_glitch_bars_asm
	ld hl , #glitch_return_room
	ld de , #actual_room
	ld bc , #4
	ldir
	ld a  , (glitch_return_dir)
	xor #1
	ld hl , #CONNECTS_COMPARATOR
	call get_indexed_ptr_asm
	ld a  , (hl)
	ld (change_room) , a
	call hud_clear_msg_asm
	call select_palette_colour
	call set_next_initial_pos
	call set_specific_setting_room
	ld a  , #1
	or a
ret
;;===============================================================================
;; FUNCTION SET_NEXT_INITIAL_POS
;;===============================================================================
set_next_initial_pos:
	ld hl , #change_room			;; HL = Change Room
	ld a , (hl)						;; A = (HL)
	cp #CONNECT_DOWN
	jr z , up_initial_pos_update
	cp #CONNECT_UP
	jr z , down_initial_pos_update
	cp #CONNECT_LEFT
	jr z , right_initial_pos_update
	ld iy , #left_initial_pos
	jr set_new_initial_pos
right_initial_pos_update:
	ld iy , #right_initial_pos
	jr set_new_initial_pos
up_initial_pos_update:
	ld iy , #up_initial_pos
	jr set_new_initial_pos
down_initial_pos_update:
	ld iy , #down_initial_pos
set_new_initial_pos:
	ld (hl) ,#0						;; Reset Flag
	push iy
	ld hl , #player_position
	call clean_last_position_entity
	pop iy
	ld ix , #player_position 
	ld a , 0(iy)
	ld 0(ix) , a
	ld 2(ix) , a
	ld a , 1(iy)
	ld 3(ix) , a
	ld 5(ix) , a
	xor a
	ld hl , #actual_action
	ld (hl) , a
	ld (door_deny_cd) , a
	ld (shop_deny_cd) , a
	ld hl , #door_entry_cd
	ld (hl) , #15
ret
;;===============================================================================
;; FUNCTION SELECT_PALETTE_COLOUR
;;===============================================================================
ALL_ID_ROOMS: 	.db CONNECTOR_ROOM , PUZZLE_ROOM , TEMPLE_ROOM , SURVIVE_ROOM
				.db HIDDEN_ROOM	   , STORE_ROOM  , BET_ROOM  , OBJECT_ROOM
				.db BOSSES_ROOM    , INITIAL_ROOM

ALL_PALETTES:	.dw palette_GREEN  , palette_MAUVE , palette_WHITE , palette_BLUEP
				.dw palette_BLACK  , palette_ORANGE, palette_GREEN , palette_YELLOW
				.dw palette_RED	   , palette_GREEN

BIOME_TIER_PALETTES::
	.dw palette_GREEN
	.dw palette_BIOME_CYAN
	.dw palette_BIOME_MAGENTA
	.dw palette_BIOME_CRIMSON

;;===============================================================================
;; FUNCTION GET_BIOME_PALETTE_HL
;; Maps actual_level to a biome tier (1-4->0, 5-8->1, 9-12->2, 13+->3)
;; and looks up the palette pointer in BIOME_TIER_PALETTES.
;; Output: HL = biome palette pointer, A = tier (0..3)
;;===============================================================================
get_biome_palette_hl::
	ld a  , (actual_level)
	cp #5
	jr c  , _gbp_t0
	cp #9
	jr c  , _gbp_t1
	cp #13
	jr c  , _gbp_t2
	ld a  , #3
	jr _gbp_lookup
_gbp_t0:
	xor a
	jr _gbp_lookup
_gbp_t1:
	ld a  , #1
	jr _gbp_lookup
_gbp_t2:
	ld a  , #2
_gbp_lookup:
	push af
	add a
	ld hl , #BIOME_TIER_PALETTES
	call get_indexed_ptr_asm
	ld e  , (hl)
	inc hl
	ld d  , (hl)
	ex de , hl
	pop af
ret

;;===============================================================================
;; FUNCTION SELECT_PALETTE_COLOUR
;; Sets the 4-color CPC palette via cpct_setPalette_asm for room IX.
;; Uses get_biome_palette_hl for CONNECTOR_ROOM / INITIAL_ROOM, or
;; ALL_ID_ROOMS -> ALL_PALETTES for special rooms.
;; Input:  IX = pointer to 4-byte room descriptor
;;===============================================================================
select_palette_colour::
	ld a  , 2(ix)
	cp #CONNECTOR_ROOM
	jr z  , _spc_biome
	cp #INITIAL_ROOM
	jr nz , _spc_table
_spc_biome:
	call get_biome_palette_hl
	jr _set_palette
_spc_table:
	ld hl , #ALL_ID_ROOMS
	ld iy , #ALL_PALETTES
	dec iy 
	dec iy 
	ld a , 2(ix)					;; A = Type Room
	ld b , #10
_loop_palette_colour:
	inc iy 
	inc iy 
	cp (hl)							;; COMPARE
	inc hl 							;; Increment HL Pos
	jr z  , _spc_found
	djnz _loop_palette_colour
	ld hl , #palette_GREEN
	jr _set_palette
_spc_found:
	ld h , 1(iy)					;; Set First Pointer Part
	ld l , 0(iy)					;; Set Second Pointer Part
_set_palette:
	ld de , #palette_size			;; DE = Palette Size
	call cpct_setPalette_asm		;; Set Palette
ret
;;===============================================================================

;;===============================================================================
;; FUNCTION set_specific_setting_room
;;===============================================================================


.globl reset_special_room_asm
.globl setup_store_room_asm
.globl setup_puzzle_room_asm
.globl setup_temple_room_asm
.globl setup_bet_room_asm
.globl enter_store_banner_asm
.globl setup_room_spikes_asm
.globl door_entry_cd
.globl door_deny_cd
.globl shop_deny_cd
.globl actual_action
.globl spawn_puzzle_wave_asm
.globl music_room_theme_asm
.globl music_fade_to_theme_asm
.globl hud_show_msg_asm
.globl hud_show_sticky_msg_asm
.globl hud_reset_boss_bar_asm
.globl hud_clear_msg_asm
.globl trigger_border_flash_asm
.globl run_rooms_cleared
.globl object_room_variant

VAR_MSG_FAST::  .db #6, #1, #19, #20, #0, #6, #15, #5, #19, #99 ;; "FAST FOES"
VAR_MSG_ARMOR:: .db #1, #18, #13, #15, #18, #5, #4, #0, #6, #15, #5, #19, #99 ;; "ARMORED FOES"
VAR_MSG_OVER::  .db #15, #22, #5, #18, #4, #18, #9, #22, #5, #99 ;; "OVERDRIVE"
VAR_MSG_DBL::   .db #29, #24, #0, #9, #20, #5, #13, #99 ;; "2X ITEM"

ALL_ROOM_SETTINGS:	.dw	connector_room_settings , puzzle_room_settings , temple_room_settings
					.dw survive_room_settings   , hidden_room_settings , store_room_settings
					.dw bet_room_settings		, object_room_settings , bosses_room_settings
					.dw initial_room_settings

;;===============================================================================
;; FUNCTION SET_SPECIFIC_SETTING_ROOM
;; Initializes a newly entered room: sets music theme, clears stairs/enemies,
;; sets up obstacles, special rooms, and spikes. If actual_room[3] (finished)
;; is non-zero, restores stairs (boss), store banner (store), or spawns a
;; breach wave if breached_room_hard != 0; otherwise dispatches by room type.
;;===============================================================================
set_specific_setting_room::
	xor a
	ld (room_env_variant) , a
	ld (object_room_variant) , a
	ld (breached_room_hard) , a
	ld hl , #breached_room_id
	ld a  , (actual_room)
	cp (hl)
	jr nz , _sssr_no_breach
	ld (hl) , #0xFF
	ld a  , #1
	ld (breached_room_hard) , a
_sssr_no_breach:
	call music_room_theme_asm
	call unset_stairs_asm
	call reset_enemies_room_asm
	call setup_room_obstacles
	call reset_special_room_asm
	call setup_room_spikes_asm
	call _sync_object_room_variant
	ld b  , #INITIAL_ROOM
	ld hl , #actual_room			;; Actual Room
	inc hl							;; Next Pointer Position(Connect Values)
	inc hl							;; Next Pointer Position(ID ROOM)
	inc hl 							;; Next Pointer Position(FINISHED ROOM)
	ld a , (hl)						;; A = FINISHED ROOM
	or a 							;; Active Flags
	jr z , _room_not_finished
	dec hl
	ld a , (hl)
	cp #BOSSES_ROOM
	jr nz , _chk_fin_store
	call set_stairs_asm
	ret
_chk_fin_store:
	cp #STORE_ROOM
	jr nz , _chk_fin_hidden
	call enter_store_banner_asm
	jr _chk_fin_breach
_chk_fin_hidden:
	cp #HIDDEN_ROOM
	jr nz , _chk_fin_breach
	ld a  , (glitch_room_active)
	or a
	jp nz , hidden_room_settings
_chk_fin_breach:
	ld hl , #breached_room_hard
	ld a  , (hl)
	or a
	ret z
	ld (hl) , #0
	ld bc , #0x6426
	call spawn_puzzle_wave_asm
	ret
_room_not_finished:
	dec hl 							;; Previous Pointer Position(ID ROOM)
	ld a , (hl)						;; A = ID ROOM
	ld hl , #ALL_ID_ROOMS			;; HL = ALL ID ROOMS Pointer
	ld ix , #ALL_ROOM_SETTINGS
_loop_set_setting:
	cp (hl)							;; COMPARE
	jr z , set_function_setting
	inc ix							;; Next Pointer Position
	inc ix							;; Next Pointer Position
	inc hl							;; Next Pointer Position
	djnz _loop_set_setting
ret

set_function_setting::	
	ld e , 0(ix)		;; First Part of Function Array Pointer
	ld d , 1(ix)		;; Secong Part of Function Array Pointer
	push de 			;; PUSH DE
	ret					;; RET DE
;;===============================================================================
;; _APPLY_COMBAT_ROOM_VARIANT
;; Deterministically activates room_env_variant on combat rooms (actual_level >= 2)
;; and shows a short row-2 HUD badge via hud_show_msg_asm.
;;===============================================================================
_apply_combat_room_variant:
	ld a  , (actual_level)
	cp #2
	ret c
	ld b  , a
	ld a  , (actual_room)
	add b
	and #7
	cp #1
	jr z  , _acrv_fast
	cp #2
	jr z  , _acrv_armor
	cp #3
	ret nz
	ld a  , b
	cp #5
	ret c
	ld a  , #0x04
	ld (room_env_variant) , a
	ld hl , #VAR_MSG_OVER
	jp hud_show_msg_asm
_acrv_fast:
	ld a  , #0x01
	ld (room_env_variant) , a
	ld hl , #VAR_MSG_FAST
	jp hud_show_msg_asm
_acrv_armor:
	ld a  , #0x02
	ld (room_env_variant) , a
	ld hl , #VAR_MSG_ARMOR
	jp hud_show_msg_asm

;;===============================================================================
;; _SYNC_OBJECT_ROOM_VARIANT
;; Deterministically recomputes object_room_variant on every room entry before
;; checking actual_room[3]: bit 0 (OVAR_DOUBLE_EFFECT) for OBJECT_ROOM and
;; non-glitch HIDDEN_ROOM, bit 1 (OVAR_STORE_DISCOUNT) for STORE_ROOM, and 0
;; for glitch rooms or all other room types.
;;===============================================================================
_sync_object_room_variant:
	ld a  , (glitch_room_active)
	or a
	ret nz
	ld a  , (actual_room)
	ld hl , #actual_level
	add (hl)
	rrca
	ret nc
	ld a  , (actual_room + 2)
	cp #OBJECT_ROOM
	jr z  , _sorv_double
	cp #HIDDEN_ROOM
	jr z  , _sorv_double
	cp #STORE_ROOM
	ret nz
	ld a  , #0x02
	jr _sorv_store
_sorv_double:
	ld a  , #0x01
_sorv_store:
	ld (object_room_variant) , a
ret

;;===============================================================================
;; _APPLY_DOUBLE_ITEM_VARIANT
;; Shows the "2X ITEM" row-2 HUD badge via hud_show_msg_asm on first entry
;; when OVAR_DOUBLE_EFFECT (object_room_variant bit 0) is active.
;;===============================================================================
_apply_double_item_variant:
	ld a  , (object_room_variant)
	rrca
	ret nc
	ld hl , #VAR_MSG_DBL
	jp hud_show_msg_asm

connector_room_settings::
	call _apply_combat_room_variant
	call set_enemies_room_asm
ret
puzzle_room_settings::
	call setup_puzzle_room_asm
ret
temple_room_settings::
	call setup_temple_room_asm
	jp _chk_fin_breach
survive_room_settings::
	call _apply_combat_room_variant
	call set_enemies_room_asm
	call pick_unlocked_item_id_asm
    ld bc , #0x4828						;; Object Position
    call set_object_screen_asm			;; Set Object
ret
hidden_room_settings::
	ld a  , (glitch_room_active)
	or a
	jr z  , _hrs_normal
	ld a  , (glitch_room_cleared)
	or a
	jr nz , _hrs_banner
	ld a  , #1
	ld (glitch_room_cleared) , a
	ld a  , (actual_level)
_hrs_mod3:
	cp #3
	jr c  , _hrs_flag_sel
	sub #3
	jr _hrs_mod3
_hrs_flag_sel:
	ld b  , #1						;; SHOT_PIERCE
	or a
	jr z  , _hrs_grant_flag
	ld b  , #2						;; SHOT_PARABOLIC
	dec a
	jr z  , _hrs_grant_flag
	ld b  , #4						;; SHOT_BOUNCE
_hrs_grant_flag:
	ld a  , b
	call player_add_shot_flag_asm
	call pick_unlocked_item_id_asm
	ld bc , #0x4828
	call set_object_screen_asm
_hrs_banner:
	ld hl , #GLITCH_ROOM_BANNER
	call hud_show_sticky_msg_asm
	jp _chk_fin_breach
_hrs_normal:
	call _apply_double_item_variant
	call pick_unlocked_item_id_asm
    ld bc , #0x4828						;; Object Position
    call set_object_screen_asm			;; Set Object
	jp _chk_fin_breach
store_room_settings::
	call setup_store_room_asm
	jp _chk_fin_breach
bet_room_settings::
	call setup_bet_room_asm
	jp _chk_fin_breach
object_room_settings::
	call _apply_double_item_variant
	call pick_unlocked_item_id_asm
    ld bc , #0x4828						;; Object Position
    call set_object_screen_asm			;; Set Object
	jp _chk_fin_breach
bosses_room_settings::
	call set_boss_room_asm
ret
initial_room_settings::
ret

;;===============================================================================
;; FUNCTION CHECK_ROOM_CLEAR_ASM
;;===============================================================================
ROOM_CLEAR_DROP_TABLE:
	.db #1 , #2 , #3 , #4 , #5 , #2 , #3 , #4

;;===============================================================================
;; FUNCTION CHECK_ROOM_CLEAR_ASM
;; Polls combat completion when room_combat_locked != 0 (excluding PUZZLE_ROOM).
;; When active enemies == 0: unlocks doors, marks room finished (except
;; TEMPLE_ROOM and BET_ROOM, which stay unfinished until their altar/wagers
;; complete), increments run_rooms_cleared (cap 99), redraws doors on VSYNC,
;; spawns a boss item or random drop from ROOM_CLEAR_DROP_TABLE, and for
;; BOSSES_ROOM resets the boss bar, spawns stairs, and fades music to the
;; normal theme.
;;===============================================================================
check_room_clear_asm::
	ld hl , #actual_room
	inc hl
	inc hl
	ld a  , (hl)
	cp #PUZZLE_ROOM
	ret z
	ld hl , #room_combat_locked
	ld a  , (hl)
	or a
	ret z
	call ensure_active_enemies_asm
	ret nz
	ld hl , #room_combat_locked
	ld (hl) , #0
	ld hl , #actual_room
	inc hl
	inc hl
	ld a  , (hl)
	cp #TEMPLE_ROOM
	jr z  , _crc_skip_fin
	cp #BET_ROOM
	jr z  , _crc_skip_fin
	inc hl
	ld (hl) , #1
	dec hl
_crc_skip_fin:
	ld a  , (run_rooms_cleared)
	cp #99
	jr nc , _crc_rc_ok
	inc a
	ld (run_rooms_cleared) , a
_crc_rc_ok:
	ld a  , #0x12
	call trigger_border_flash_asm
	ld a  , (hl)
	push af
	call cpct_waitVSYNC_asm
	call draw_connection_room
	ld a  , #8
	call sfx_play_id_asm
	pop af
	push af
	cp #BOSSES_ROOM
	jr nz , _crc_normal_drop
	call pick_boss_item_id_asm
	ld bc , #0x6018
	jr _crc_drop_pos_ok
_crc_normal_drop:
	call cpct_getRandom_xsp40_u8_asm
	and #7
	ld hl , #ROOM_CLEAR_DROP_TABLE
	call get_indexed_ptr_asm
	ld d  , (hl)
	ld bc , #0x6026
_crc_drop_pos_ok:
	call set_object_screen_asm
	pop af
	cp #BOSSES_ROOM
	ret nz
	call hud_reset_boss_bar_asm
	call hud_clear_msg_asm
	call set_stairs_asm
	xor a							;; MUSIC_THEME_NORMAL = 0
	call music_fade_to_theme_asm
ret

