;; ============================================================================
;; Module: core/game.s
;; Description:
;;   Top-level game state machine, level/tier progression, secret code entry
;;   menu, pause loop, and VSYNC-synchronized 3-pass frame rendering loop.
;;
;; Data Layouts:
;;   - TIER_LEVEL_CAPS: 5-byte table [2, 4, 8, 12, 16] indexed by
;;     max_unlocked_tier (0..4).
;;   - SECRET_CODES_TABLE: 4 entries of (4 CharSet indices + 1 tier byte).
;;   - CODE_KEY_MAP: (cpctelera keycode dw, CharSet index db) terminated by 0.
;;
;; Engine Integration:
;;   - Installs interruption_function at 300Hz via cpct_setInterruptHandler_asm.
;;   - Frame loop runs entity/collision updates, waits VSYNC, then executes
;;     Pass 1 (player), Pass 2 (static/floor), Pass 3 (enemies/attacks/HUD).
;; ============================================================================
.include "src/build_mode.inc"

.area _DATA
;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

;; CPCTELERA
.globl cpct_isAnyKeyPressed_asm
.globl cpct_isKeyPressed_asm
.globl cpct_setInterruptHandler_asm
.globl music_set_theme_asm
.globl music_room_theme_asm
.globl music_stop_asm
.globl music_pause_duck
.globl sfx_stop_asm
.globl cpct_waitVSYNC_asm
.globl cpct_scanKeyboard_asm
.globl cpct_setPALColour_asm
.globl cpct_setPalette_asm
.globl cpct_setSeed_xsp40_u8_asm
.globl palette_GREEN
;; GENERAL
.globl interruption_function
.globl keyboard_function
.globl actual_action
.globl key_m_mute_disabled
.globl clear_screen_asm
.globl change_level
.globl stairs_collision_asm
.globl unset_stairs_asm
.globl actual_level
.globl get_indexed_ptr_asm
.globl dirty_groups
.globl enemy_dirty_mask
.globl floor_heal_needed
.globl raster_zone
;; MAIN MENU
.globl draw_main_menu
.globl clear_main_menu
.globl draw_pause_screen
.globl draw_pause_confirm_asm
.globl clear_pause_confirm_asm
.globl clear_pause_screen
.globl draw_game_over_screen
.globl draw_victory_screen
.globl draw_codes_screen_asm
.globl draw_codes_input_asm
.globl draw_codes_status_asm
.globl draw_level_screen
;; ATTACK
.globl update_attacks_asm
.globl draw_attack_asm
.globl update_enemy_hazards_asm
.globl draw_enemy_hazards_asm
.globl reset_enemy_hazards_asm
.globl update_player_mines_asm
.globl draw_player_mines_asm
.globl draw_front_mines_asm
.globl mark_all_mines_dirty_asm
.globl reset_player_mines_asm
.globl reset_attacks_asm
.globl reset_blast_fx_asm
.globl update_blast_fx_asm
;; OBJECTS
.globl draw_objects_asm
.globl objects_collision_asm
.globl reset_objects_asm
.globl reset_special_room_asm
.globl update_special_room_asm
.globl draw_special_room_asm
.globl hud_update_msg_asm
.globl hud_draw_boss_bar_asm
.globl hud_reset_boss_bar_asm
.globl run_rooms_cleared
.globl run_items_collected
.globl hud_clear_msg_asm
.globl room_walls_drawn
.globl breached_room_hard
.globl breached_room_id
.globl redraw_room_floor_art_asm
.globl update_wall_hardware_asm
.globl draw_player_early_asm
.globl redraw_player_if_enemy_overlap_asm
;; PLAYER
.globl player_life
.globl initialize_player_asm
.globl reset_player_position_asm
.globl initialize_player_hud_asm
.globl player_update_asm
.globl draw_player_asm
.globl clean_moved_player_asm
.globl draw_player_hud_asm
.globl clear_player_asm
;; ENEMIES
.globl enemies_update_asm
.globl enemies_bullet_collision_asm
.globl draw_all_enemies_asm
.globl clean_moved_enemies_asm
.globl reset_enemies_room_asm
.globl player_enemies_collision_asm
;;LEVEL && ROOMS
.globl change_room_asm
.globl generate_new_level_asm
.globl SEED
.globl draw_room_asm
.globl draw_room_obstacles_asm
.globl draw_dirty_obstacles_asm
.globl frame_redraw_dirty
.globl doors_collision_asm
.globl draw_stairs_asm
.globl check_room_clear_asm
.globl clear_room_obstacles_asm
.ifne DEBUG_BUILD
.globl debug_update_asm
.globl debug_draw_hud_asm
.globl debug_menu_draw_asm
.globl debug_menu_input_asm
.endif
;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _DATA

max_unlocked_tier:: .db #0           ;; 0..4, persists across runs in RAM
tier_just_unlocked:: .db #0          ;; 1 only when max_unlocked_tier incremented
TIER_LEVEL_CAPS::   .db #2 , #4 , #8 , #12 , #16
victory_flag:       .db #0
menu_entropy_tick:: .db #0
run_seed::          .db #0           ;; Initial Level 1 seed for current run
seed_locked::       .db #0           ;; 1 when player entered SDXX custom seed

BORDER_HW_BLACK    = #0x14
BORDER_FLASH_TICKS = #6

border_flash_timer::  .db #0
border_flash_colour:: .db #BORDER_HW_BLACK

code_input_buf::    .db #0 , #0 , #0 , #0 , #99
code_input_len::    .db #0

;; 4 secret tier codes (CharSet indices: A=1..Z=26, 0=27..9=36)
SECRET_CODES_TABLE::
    .db #20 , #28 , #18 , #31 , #1      ;; T1R4 -> Tier 1
    .db #20 , #29 , #18 , #35 , #2      ;; T2R8 -> Tier 2
    .db #20 , #30 , #28 , #29 , #3      ;; T312 -> Tier 3
    .db #20 , #31 , #28 , #33 , #4      ;; T416 -> Tier 4

;; CPCtelera Key_* (dw) + CharSet index (db), terminated by .dw #0
CODE_KEY_MAP:
    .dw #0x2008
    .db #1
    .dw #0x4006
    .db #2
    .dw #0x4007
    .db #3
    .dw #0x2007
    .db #4
    .dw #0x0407
    .db #5
    .dw #0x2006
    .db #6
    .dw #0x1006
    .db #7
    .dw #0x1005
    .db #8
    .dw #0x0804
    .db #9
    .dw #0x2005
    .db #10
    .dw #0x2004
    .db #11
    .dw #0x1004
    .db #12
    .dw #0x4004
    .db #13
    .dw #0x4005
    .db #14
    .dw #0x0404
    .db #15
    .dw #0x0803
    .db #16
    .dw #0x0808
    .db #17
    .dw #0x0406
    .db #18
    .dw #0x1007
    .db #19
    .dw #0x0806
    .db #20
    .dw #0x0405
    .db #21
    .dw #0x8006
    .db #22
    .dw #0x0807
    .db #23
    .dw #0x8007
    .db #24
    .dw #0x0805
    .db #25
    .dw #0x8008
    .db #26
    .dw #0x0104
    .db #27
    .dw #0x0108
    .db #28
    .dw #0x0208
    .db #29
    .dw #0x0207
    .db #30
    .dw #0x0107
    .db #31
    .dw #0x0206
    .db #32
    .dw #0x0106
    .db #33
    .dw #0x0205
    .db #34
    .dw #0x0105
    .db #35
    .dw #0x0204
    .db #36
    .dw #0x0000

.area _CODE 

;; ============================================================================
;; main_game_bucle
;;   Installs the 300Hz interrupt handler and loops indefinitely between
;;   main_menu and game_bucle across runs.
;; Inputs: None.
;; Outputs: None (infinite loop).
;; Preserves: None.
;; ============================================================================
main_game_bucle::
    ld hl , #interruption_function	 ;; Set Interruption Function
	call cpct_setInterruptHandler_asm;; |
come_back:
    call main_menu
    call game_bucle
    jp come_back

;; ============================================================================
;; get_max_level_cap_asm
;;   Looks up the level cap for max_unlocked_tier (clamped to index 4).
;; Inputs: None (reads max_unlocked_tier).
;; Outputs: A = current level cap (2, 4, 8, 12, or 16).
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
get_max_level_cap_asm::
    ld a  , (max_unlocked_tier)
    cp #5
    jr c  , _gmlc_ok
    ld a  , #4
_gmlc_ok:
    ld hl , #TIER_LEVEL_CAPS
    call get_indexed_ptr_asm
    ld a  , (hl)
ret

;; ============================================================================
;; check_level_milestone_asm
;;   Compares actual_level against the current tier cap. If reached, unlocks
;;   the next tier (up to 4) and signals run completion.
;; Inputs: None (reads actual_level, max_unlocked_tier).
;; Outputs: A = 1 (NZ) if milestone reached, 0 (Z) otherwise.
;; Preserves: DE, IX, IY (clobbers A, B, HL).
;; ============================================================================
check_level_milestone_asm::
    xor a
    ld (tier_just_unlocked) , a
    call get_max_level_cap_asm
    ld b  , a                       ;; B = cap
    ld a  , (actual_level)
    cp b
    jr c  , _clm_not_reached
    ld a  , (max_unlocked_tier)
    cp #4
    jr nc , _clm_done
    inc a
    ld (max_unlocked_tier) , a
    ld a  , #1
    ld (tier_just_unlocked) , a
_clm_done:
    ld a  , #1
    or a
ret
_clm_not_reached:
    xor a
ret

;; ============================================================================
;; is_any_key_or_joy0_fire_asm
;;   Returns non-zero (NZ) if Joy0_Fire1 (0x1009), Joy0_Fire2 (0x2009), or any
;;   keyboard key is pressed in the scanned CPC matrix buffer.
;; Inputs: None (reads cpct_keyboardStatusBuffer refreshed by ISR).
;; Outputs: A != 0 (NZ) if pressed, A == 0 (Z) if released.
;; Preserves: IX, IY (clobbers A, BC, D, HL).
;; ============================================================================
is_any_key_or_joy0_fire_asm:
    ld hl , #0x1009                 ;; Joy0_Fire1
    call cpct_isKeyPressed_asm
    or a
    ret nz
    ld hl , #0x2009                 ;; Joy0_Fire2
    call cpct_isKeyPressed_asm
    or a
    ret nz
    jp cpct_isAnyKeyPressed_asm

;; ============================================================================
;; _wait_input_release
;;   Polls VSYNC and keyboard/Joy0 fire state until all keys and Joystick 0
;;   fire buttons are released.
;; Inputs: None.
;; Outputs: A = 0 (Z set); raster_zone = 0.
;; Preserves: IX, IY (clobbers AF, BC, DE, HL).
;; ============================================================================
_wait_input_release:
    call wait_vsync_reset_raster
    call cpct_scanKeyboard_asm
    call is_any_key_or_joy0_fire_asm
    jr nz , _wait_input_release
ret

;; ============================================================================
;; main_menu
;;   Stops music, draws the main menu (plus dev tier banner in DEBUG_BUILD),
;;   handles 'C' to open the secret codes screen, and starts a run on any key
;;   or Joystick 0 fire press-and-release.
;; Inputs: None.
;; Outputs: Initializes player state before returning to game_bucle.
;; Preserves: None.
;; ============================================================================
main_menu::
    ld a  , #3                      ;; Title theme
    call music_set_theme_asm
    call wait_vsync_reset_raster
    call draw_main_menu
.ifne DEBUG_BUILD
    call debug_menu_draw_asm
.endif
    call _wait_input_release
menu_bucle:
    call wait_vsync_reset_raster
    ld hl , #menu_entropy_tick
    inc (hl)
    call cpct_scanKeyboard_asm
    ld hl , #0x4007                 ;; Key_C -> enter secret codes screen
    call cpct_isKeyPressed_asm
    jr nz , _mm_open_codes
    ld hl , #0x4004                 ;; Key_M -> let 50Hz ISR toggle audio mute without starting
    call cpct_isKeyPressed_asm
    jr nz , menu_bucle
.ifne DEBUG_BUILD
    call debug_menu_input_asm
    or a
    jp nz , menu_bucle
.endif
    call is_any_key_or_joy0_fire_asm
    jp z , menu_bucle
    ld a  , (seed_locked)
    or a
    jr nz , _mm_seed_ready
    ld a  , r
    rlca
    ld hl , #menu_entropy_tick
    add a , (hl)
    ld hl , #SEED
    xor (hl)
    ld (hl) , a
_mm_seed_ready:
    xor a
    ld (seed_locked) , a
    call seed_run_rng_from_seed_asm
    call _wait_input_release
    call wait_vsync_reset_raster
    call clear_main_menu
    call initialize_player_asm
ret
_mm_open_codes:
    call codes_menu_bucle
    jp main_menu

;; ============================================================================
;; seed_run_rng_from_seed_asm
;;   Snapshots SEED into run_seed and expands the 8-bit seed into a guaranteed-
;;   nonzero 32-bit state (DE:HL) + odd 8-bit Weyl seed (A) for xsp40.
;; Inputs: None (reads SEED).
;; Outputs: run_seed = SEED; xsp40 state initialized deterministically.
;; Preserves: IX, IY (clobbers AF, BC, DE, HL).
;; ============================================================================
seed_run_rng_from_seed_asm::
    ld a  , (SEED)
    ld (run_seed) , a
    ld c  , a
    xor #0xA5
    ld l  , a
    ld a  , c
    add a , #0x5A
    ld h  , a
    ld a  , c
    xor #0x3C
    ld e  , a
    ld a  , c
    add a , #0xC3
    ld d  , a
    ld a  , c
    xor #0x55
    or #0x01
    jp cpct_setSeed_xsp40_u8_asm

;; ============================================================================
;; _parse_hex_nibble
;;   Converts a CharSet index into a 4-bit hex nibble (0..15).
;; Inputs: A = CharSet index ('A'..'F' = 1..6, '0'..'9' = 27..36).
;; Outputs: Carry clear and A = 0..15 if valid; Carry set if invalid.
;; Preserves: BC, DE, HL, IX, IY.
;; ============================================================================
_parse_hex_nibble:
    or a
    jr z  , _phn_bad
    cp #7
    jr c  , _phn_alpha
    cp #27
    jr c  , _phn_bad
    cp #37
    jr nc , _phn_bad
    sub #27
    ret
_phn_alpha:
    add a , #9
    ret
_phn_bad:
    scf
    ret

;; ============================================================================
;; apply_secret_code_asm
;;   Validates the 4-byte code_input_buf against SECRET_CODES_TABLE (tier codes)
;;   or SDXX hex seed codes (locking SEED/run_seed and setting seed_locked = 1).
;; Inputs: None (reads code_input_buf).
;; Outputs: A = 1 (NZ) if valid code matched, 0 (Z) if invalid.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
apply_secret_code_asm::
    ld hl , #SECRET_CODES_TABLE
    ld b  , #4
_asc_outer:
    push bc
    push hl
    ld de , #code_input_buf
    ld b  , #4
_asc_cmp:
    ld a  , (de)
    cp (hl)
    jr nz , _asc_next
    inc hl
    inc de
    djnz _asc_cmp
    ld a  , (hl)                    ;; A = tier (1..4)
    ld hl , #max_unlocked_tier
    cp (hl)
    jr c  , _asc_ok
    ld (hl) , a
_asc_ok:
    pop hl
    pop bc
    ld a  , #1
    or a
ret
_asc_next:
    pop hl
    ld de , #5
    add hl , de
    pop bc
    djnz _asc_outer
    ;; Check for SDXX hex seed code ('S' = 19, 'D' = 4)
    ld hl , #code_input_buf
    ld a  , (hl)
    cp #19
    jr nz , _asc_invalid
    inc hl
    ld a  , (hl)
    cp #4
    jr nz , _asc_invalid
    inc hl
    ld a  , (hl)
    call _parse_hex_nibble
    jr c  , _asc_invalid
    add a
    add a
    add a
    add a
    ld b  , a
    inc hl
    ld a  , (hl)
    call _parse_hex_nibble
    jr c  , _asc_invalid
    or b
    ld (SEED) , a
    ld (run_seed) , a
    ld a  , #1
    ld (seed_locked) , a
    or a
ret
_asc_invalid:
    xor a
ret

codes_menu_bucle::
    ld a  , #1
    ld (key_m_mute_disabled) , a
    xor a
    ld (code_input_len) , a
    ld hl , #code_input_buf
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    inc hl
    ld (hl) , a
    call wait_vsync_reset_raster
    call clear_screen_asm
    call draw_codes_screen_asm
    ld hl , #code_input_buf
    call draw_codes_input_asm
    call _wait_input_release
_cmb_loop:
    call wait_vsync_reset_raster
    call cpct_scanKeyboard_asm
    ld hl , #0x0408                 ;; Key_Esc
    call cpct_isKeyPressed_asm
    jp nz , _cmb_exit
    ld hl , #0x1009                 ;; Joy0_Fire1 -> exit to main_menu
    call cpct_isKeyPressed_asm
    jp nz , _cmb_exit
    ld hl , #0x2009                 ;; Joy0_Fire2 -> exit to main_menu
    call cpct_isKeyPressed_asm
    jp nz , _cmb_exit
    ld hl , #0x0402                 ;; Key_Return
    call cpct_isKeyPressed_asm
    jp nz , _cmb_submit
    ld hl , #0x4000                 ;; Key_Enter (numeric keypad)
    call cpct_isKeyPressed_asm
    jp nz , _cmb_submit
    ld hl , #0x8009                 ;; Key_Del
    call cpct_isKeyPressed_asm
    jr nz , _cmb_del
    ;; Scan alphanumeric table
    ld hl , #CODE_KEY_MAP
_cmb_scan_alpha:
    ld e  , (hl)
    inc hl
    ld d  , (hl)
    inc hl
    ld a  , d
    or e
    jr z  , _cmb_loop
    ld c  , (hl)                    ;; C = CharSet index
    inc hl
    push hl
    push bc
    ex de , hl
    call cpct_isKeyPressed_asm
    pop bc
    pop hl
    or a
    jr z  , _cmb_scan_alpha
    ld a  , (code_input_len)
    cp #4
    jr nc , _cmb_wait_rel
    ld hl , #code_input_buf
    ld e  , a
    ld d  , #0
    add hl , de
    ld (hl) , c
    inc a
    ld (code_input_len) , a
    ld hl , #code_input_buf
    call draw_codes_input_asm
    jr _cmb_wait_rel
_cmb_del:
    ld a  , (code_input_len)
    or a
    jr z  , _cmb_wait_rel
    dec a
    ld (code_input_len) , a
    ld hl , #code_input_buf
    ld e  , a
    ld d  , #0
    add hl , de
    ld (hl) , #0
    ld hl , #code_input_buf
    call draw_codes_input_asm
_cmb_wait_rel:
    call _wait_input_release
    jp _cmb_loop
_cmb_submit:
    call apply_secret_code_asm
    call draw_codes_status_asm
    ld b  , #45
    call _wait_vsync_frames
_cmb_exit:
    call _wait_input_release
    call wait_vsync_reset_raster
    call clear_screen_asm
    xor a
    ld (key_m_mute_disabled) , a
ret

    
game_bucle:
    ld hl , #actual_level
    ld a  , (hl)
    or a
    jr nz , _gb_next_lvl
    xor a
    ld (run_rooms_cleared) , a
    ld (run_items_collected) , a
    call hud_reset_boss_bar_asm
_gb_next_lvl:
    inc (hl)
    ld hl , #change_level
    ld (hl) , #0
    call reset_room_state
    call level_transition_screen
    call reset_player_position_asm
    call initialize_player_hud_asm
    call generate_new_level_asm
    call music_room_theme_asm
_change_actual_room:
    call reset_border_flash_asm
    ld hl , #dirty_groups
    ld (hl) , #0xFF
    ld hl , #enemy_dirty_mask
    ld (hl) , #0xFF
    call wait_vsync_reset_raster
    call draw_room_asm
    call draw_special_room_asm
    call draw_objects_asm
    call draw_all_enemies_asm
    call draw_player_asm
_loop_game_bucle:
    ld hl , #player_life
    ld  a , (hl)
    or  a
    jp z , _game_over
    jp m , _game_over
    ld hl , #change_level
    ld  a , (hl)
    or  a 
    jr z , continue_game_bucle
    call clear_player_asm
    call unset_stairs_asm
    call check_level_milestone_asm
    jp z , game_bucle
    jp _run_victory
continue_game_bucle:
    ld hl , #actual_action
    ld a  , (hl)
    bit 5 , a
    jr z  , _cgb_no_pause
    call pause_bucle
    or a
    jr z  , _cgb_no_pause
    dec a
    jp nz , pause_exit_to_title_asm
    call pause_restart_prepare_asm
    jp game_bucle
_cgb_no_pause:
    ;; Updates
    call update_attacks_asm
    call update_enemy_hazards_asm
    call update_player_mines_asm
    call update_blast_fx_asm
    call enemies_update_asm
    call player_update_asm
.ifne DEBUG_BUILD
    call debug_update_asm
.endif
    ;; Collisions
    call stairs_collision_asm
    call enemies_bullet_collision_asm
    call doors_collision_asm
    call objects_collision_asm
    call update_special_room_asm
    call player_enemies_collision_asm
    call check_room_clear_asm
    
    ;; Room Changer
    call change_room_asm
    jp nz , _change_actual_room
    ;; Wait VSYNC
    call wait_vsync_reset_raster
    ;; PASS 1: Clean & draw player immediately after VSYNC (zero player flicker)
    call clean_moved_player_asm
    call redraw_room_floor_art_asm
    call draw_player_early_asm
    ;; PASS 2: Static / floor layers (skipped in <30T when clean)
    call draw_dirty_obstacles_asm
    call draw_stairs_asm
    call draw_special_room_asm
    call draw_objects_asm
    call draw_enemy_hazards_asm
    call draw_player_mines_asm
    ;; PASS 3: Clean & immediately redraw enemies (tight erase->draw gap)
    call clean_moved_enemies_asm
    call redraw_room_floor_art_asm
    call draw_objects_asm
    call draw_all_enemies_asm
    call draw_front_mines_asm
    call draw_attack_asm
    call redraw_player_if_enemy_overlap_asm
    call hud_update_msg_asm
    call draw_player_hud_asm
    call hud_draw_boss_bar_asm
    call update_wall_hardware_asm
    call update_border_flash_asm
.ifne DEBUG_BUILD
    call debug_draw_hud_asm
.endif
    jp _loop_game_bucle
_run_victory:
    ld a  , #1
    ld (victory_flag) , a
    jr _end_run_common
_game_over:
    xor a
    ld (victory_flag) , a
_end_run_common:
    ld a  , (victory_flag)
    or a
    ld a  , #4                      ;; Game-over stinger
    jr z  , _erc_play_stinger
    inc a                           ;; 5 = Victory stinger
_erc_play_stinger:
    call music_set_theme_asm
    ;; Wait VSYNC
    call wait_vsync_reset_raster
    call reset_room_state
    call clear_screen_asm
    call game_over_bucle
    or a
    jr z  , _erc_to_menu
    call pause_restart_prepare_asm
    jp game_bucle
_erc_to_menu:
    ld hl , #actual_level
    ld (hl) , #0
ret

_set_default_palette:
    ld hl , #palette_GREEN
    ld de , #4
    jp cpct_setPalette_asm

level_transition_screen::
    call wait_vsync_reset_raster
    call reset_border_flash_asm
    call clear_screen_asm
    call wait_vsync_reset_raster
    call _set_default_palette
    call draw_level_screen
    ld b  , #60
    call _wait_vsync_frames
    call wait_vsync_reset_raster
    call clear_screen_asm
ret

;; ============================================================================
;; pause_bucle
;;   Ducks audio, renders the pause screen, and waits for resume (P/ESC/Joy0 -> A=0),
;;   confirmed restart (R then Y -> A=1), or confirmed title exit (X then Y -> A=2).
;;   Pressing M while paused toggles audio mute via keyboard_function without exiting.
;; Inputs: None.
;; Outputs: A = 0 (resume, music_pause_duck = 0), 1 (restart run), or
;;          2 (return to main_menu); music_pause_duck stays set on confirm
;;          until _pause_teardown_common stops audio.
;; Preserves: None (clobbers AF, BC, DE, HL, IX, IY).
;; ============================================================================
_pause_poll_frame:
    call wait_vsync_reset_raster
    di
    call keyboard_function
    ei
    push af
    call hud_update_msg_asm
    call draw_player_hud_asm
    pop af
ret

_pause_wait_all_rel:
    call _pause_poll_frame
    call cpct_isAnyKeyPressed_asm
    jr nz , _pause_wait_all_rel
ret

;; ============================================================================
;; is_pause_resume_input_asm
;;   Returns non-zero (NZ) if actual_action bit 5 (KEY_P/KEY_ESC/chord hold)
;;   or either Joystick 0 fire button (0x1009 / 0x2009) is currently pressed.
;; Inputs: None.
;; Outputs: A != 0 (NZ) if active, A == 0 (Z) if released.
;; Preserves: IX, IY (clobbers A, BC, D, HL).
;; ============================================================================
is_pause_resume_input_asm:
    ld a  , (actual_action)
    bit 5 , a
    ret nz
    ld hl , #0x1009                 ;; Joy0_Fire1
    call cpct_isKeyPressed_asm
    or a
    ret nz
    ld hl , #0x2009                 ;; Joy0_Fire2
    call cpct_isKeyPressed_asm
    or a
ret

pause_bucle::
    ld a  , #6
    ld (music_pause_duck) , a
    call wait_vsync_reset_raster
    call reset_border_flash_asm
    call draw_pause_screen
_pause_wait_rel1:
    call _pause_poll_frame
    call is_pause_resume_input_asm
    jr nz , _pause_wait_rel1
_pause_wait_press:
    call _pause_poll_frame
    call is_pause_resume_input_asm
    jr nz , _pause_wait_rel2
    ld hl , #0x0406                 ;; Key_R -> confirm restart
    call cpct_isKeyPressed_asm
    ld c  , #1
    jr nz , _pause_confirm_start
    ld hl , #0x8007                 ;; Key_X -> confirm title exit
    call cpct_isKeyPressed_asm
    ld c  , #2
    jr z  , _pause_wait_press
_pause_confirm_start:
    push bc
    call wait_vsync_reset_raster
    pop bc
    push bc
    ld a  , c
    call draw_pause_confirm_asm
    call _pause_wait_all_rel
_pause_confirm_wait:
    call _pause_poll_frame
    bit 5 , a                       ;; P / ESC -> cancel
    jr nz , _pause_confirm_cancel
    ld hl , #0x4005                 ;; Key_N -> cancel
    call cpct_isKeyPressed_asm
    jr nz , _pause_confirm_cancel
    ld hl , #0x0805                 ;; Key_Y -> confirm
    call cpct_isKeyPressed_asm
    jr z  , _pause_confirm_wait
    call _pause_wait_all_rel
    pop bc
    ld a  , c                       ;; Return 1 (restart) or 2 (title); keep duck until teardown
ret
_pause_confirm_cancel:
    pop bc                          ;; Balance stack from _pause_confirm_start
    call wait_vsync_reset_raster
    call clear_pause_confirm_asm
    call _pause_wait_all_rel
    jr _pause_wait_press
_pause_wait_rel2:
    call _pause_poll_frame
    call is_pause_resume_input_asm
    jr nz , _pause_wait_rel2
    call wait_vsync_reset_raster
    call pause_restore_room_asm
    xor a
    ld (music_pause_duck) , a
ret

pause_restore_room_asm::
    call clear_pause_screen
    ld a  , #0x7F
    ld (floor_heal_needed) , a
    call redraw_room_floor_art_asm
    ld a  , #1
    ld (frame_redraw_dirty) , a
    ld a  , #0x0F
    ld (dirty_groups) , a
    ld a  , #0xFF
    ld (enemy_dirty_mask) , a
    call draw_room_obstacles_asm
    call draw_stairs_asm
    call draw_special_room_asm
    call draw_objects_asm
    call mark_all_mines_dirty_asm
    call draw_enemy_hazards_asm
    call draw_player_mines_asm
    call draw_all_enemies_asm
    call draw_front_mines_asm
    call draw_player_asm
ret

;; ============================================================================
;; _pause_teardown_common
;;   Shared cleanup for pause restart and title exit: stops music and active
;;   SFX, restores music_pause_duck, resets room/stairs state, zeroes
;;   actual_level and change_level, and restores palette_GREEN without
;;   modifying max_unlocked_tier.
;; ============================================================================
_pause_teardown_common:
    call music_stop_asm
    call sfx_stop_asm
    xor a
    ld (actual_action) , a
    ld (music_pause_duck) , a
    ld (actual_level) , a
    ld (change_level) , a
    call wait_vsync_reset_raster
    call reset_room_state
    jp _set_default_palette

;; ============================================================================
;; pause_restart_prepare_asm
;;   Prepares a fresh Level 1 run after confirmed pause restart without
;;   modifying max_unlocked_tier.
;; ============================================================================
pause_restart_prepare_asm::
    call _pause_teardown_common
    ld a  , r
    add a , #0x37
    ld hl , #SEED
    xor (hl)
    ld (hl) , a
    call seed_run_rng_from_seed_asm
    jp initialize_player_asm

;; ============================================================================
;; pause_exit_to_title_asm
;;   Cleans up room state, clears VRAM, restores palette_GREEN, and returns
;;   from game_bucle to main_game_bucle without modifying max_unlocked_tier.
;; ============================================================================
pause_exit_to_title_asm::
    call _pause_teardown_common
    jp clear_screen_asm

game_over_bucle::
    call wait_vsync_reset_raster
    call _set_default_palette
    ld a  , (victory_flag)
    or a
    jr nz , _gob_victory
    call draw_game_over_screen
    jr _go_wait_release1
_gob_victory:
    call draw_victory_screen
_go_wait_release1:
    call _wait_input_release
_go_wait_press:
    call wait_vsync_reset_raster
    call cpct_scanKeyboard_asm
    ld hl , #0x0406                 ;; Key_R -> quick restart
    call cpct_isKeyPressed_asm
    or a
    jr nz , _go_retry_pressed
    call is_any_key_or_joy0_fire_asm
    jr z  , _go_wait_press
    ld c  , #0                      ;; Return 0 -> main_menu
    jr _go_wait_release2
_go_retry_pressed:
    ld c  , #1                      ;; Return 1 -> quick restart
_go_wait_release2:
    push bc
    call _wait_input_release
    pop bc
    push bc
    call wait_vsync_reset_raster
    call clear_screen_asm
    pop bc
    ld a  , c
    or a
ret

;; ============================================================================
;; reset_room_state
;;   Resets all room entities, hazards, attacks, obstacles, special-room state,
;;   HUD boss bar/message banners, and exit stairs state (set_stairs = 0,
;;   dirty_groups bit 3 cleared), then clears room_walls_drawn and
;;   breached_room_hard.
;; Inputs: None.
;; Outputs: A = 0 (Z set); set_stairs = 0; room_walls_drawn = 0;
;;          breached_room_hard = 0.
;; Preserves: None (clobbers AF, BC, DE, HL, IX, IY).
;; ============================================================================
reset_room_state::
    call reset_objects_asm
    call reset_enemies_room_asm
    call reset_enemy_hazards_asm
    call reset_player_mines_asm
    call reset_attacks_asm
    call reset_blast_fx_asm
    call clear_room_obstacles_asm
    call reset_special_room_asm
    call hud_reset_boss_bar_asm
    call hud_clear_msg_asm
    call reset_border_flash_asm
    call unset_stairs_asm
    ld hl , #breached_room_id
    ld (hl) , #0xFF
    xor a
    ld hl , #room_walls_drawn
    ld (hl) , a
    ld hl , #breached_room_hard
    ld (hl) , a
ret

;; ============================================================================
;; wait_vsync_reset_raster
;;   Waits for hardware VSYNC and resets the 300Hz interrupt raster_zone
;;   counter back to 0.
;; Inputs: None.
;; Outputs: A = 0 (Z set); raster_zone = 0.
;; Preserves: DE, HL, IX, IY (clobbers AF, BC).
;; ============================================================================
wait_vsync_reset_raster:
    call cpct_waitVSYNC_asm
    xor a
    ld (raster_zone) , a
ret

;; ============================================================================
;; _wait_vsync_frames
;;   Waits for B hardware VSYNC frames (1..255), resetting raster_zone each frame.
;; Inputs: B = number of VSYNC frames to wait (1..255).
;; Outputs: A = 0 (Z set); B = 0; raster_zone = 0.
;; Preserves: C, DE, HL, IX, IY (clobbers AF, B).
;; ============================================================================
_wait_vsync_frames:
    push bc
    call wait_vsync_reset_raster
    pop bc
    djnz _wait_vsync_frames
ret

;; ============================================================================
;; trigger_border_flash_asm
;;   Arms a timed 50Hz Gate Array border flash without writing hardware inside
;;   the 300Hz ISR.
;; Inputs: A = CPC hardware colour index (0x00..0x1F, e.g. 0x0C red, 0x0A yellow, 0x12 green).
;; Outputs: border_flash_colour = A, border_flash_timer = BORDER_FLASH_TICKS.
;; Preserves: BC, DE, HL, IX, IY (clobbers AF).
;; ============================================================================
trigger_border_flash_asm::
    ld (border_flash_colour) , a
    ld a  , #BORDER_FLASH_TICKS
    ld (border_flash_timer) , a
ret

;; ============================================================================
;; update_border_flash_asm
;;   Per-frame 50Hz border flash driver. Returns immediately when inactive;
;;   applies border_flash_colour while active and restores black (#0x1410)
;;   when border_flash_timer reaches 0.
;; Inputs: None.
;; Outputs: Updates Gate Array border register 0x10 when timer > 0.
;; Preserves: DE, IX, IY (clobbers AF, BC, HL).
;; ============================================================================
update_border_flash_asm::
    ld hl , #border_flash_timer
    ld a  , (hl)
    or a
    ret z
    dec (hl)
    jr z  , reset_border_flash_asm
    ld a  , (border_flash_colour)
    ld h  , a
    ld l  , #0x10
    jp cpct_setPALColour_asm

;; ============================================================================
;; reset_border_flash_asm
;;   Cancels any active border flash and immediately restores black (#0x1410).
;; Inputs: None.
;; Outputs: border_flash_timer = 0, border_flash_colour = 0x14, border = black.
;; Preserves: DE, IX, IY (clobbers AF, BC, HL).
;; ============================================================================
reset_border_flash_asm::
    xor a
    ld (border_flash_timer) , a
    ld a  , #BORDER_HW_BLACK
    ld (border_flash_colour) , a
    ld hl , #0x1410
    jp cpct_setPALColour_asm

