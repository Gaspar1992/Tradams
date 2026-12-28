;; ============================================================================
;; hud.s - Top HUD Bar, Event Message Banner & Boss HP Bar
;;
;; Responsibilities:
;;   - Stores HUD icon sprites (hearts, coin, key, mine, DMG, fire rate, SPD)
;;     and dirty-flag array (hud_changes[0..5]).
;;   - Renders row-1 player life hearts, consumable counts (coins, keys, mines),
;;     and stats (DMG, fire rate, speed, level) via draw_player_hud_asm.
;;   - Manages row-2 timed/sticky event banners (hud_show_msg_asm,
;;     hud_show_sticky_msg_asm, hud_update_msg_asm, hud_clear_msg_asm) and
;;     the boss HP / enrage bar (hud_reset_boss_bar_asm, hud_draw_boss_bar_asm).
;; ============================================================================

.area _DATA

;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

player_life_1::
	.db #0x06, #0x06
	.db #0x09, #0x09
	.db #0x08, #0x01
	.db #0x04, #0x02
	.db #0x04, #0x02
	.db #0x02, #0x04
	.db #0x02, #0x04
	.db #0x01, #0x08

player_life_2::
	.db #0x66, #0x06
	.db #0x9f, #0x09
	.db #0x8f, #0x01
	.db #0x46, #0x02
	.db #0x47, #0x02
	.db #0x23, #0x04
	.db #0x23, #0x04
	.db #0x11, #0x08

player_life_3::
	.db #0x66, #0x66
	.db #0x9f, #0x9f
	.db #0x8f, #0x1f
	.db #0x47, #0x2e
	.db #0x47, #0x2e
	.db #0x23, #0x4c
	.db #0x23, #0x4c
	.db #0x11, #0x88

player_lifes_sprites:
	.dw player_life_1 , player_life_2
	.dw player_life_3

player_life_size   = #0x0802
player_life_width  = #2

bit_coin::
	.db #0xff, #0xff, #0xff
	.db #0x8f, #0x00, #0x1f
	.db #0x8c, #0x0a, #0x15
	.db #0x8f, #0x00, #0x15
	.db #0x8d, #0x02, #0x15
	.db #0x8c, #0x0a, #0x15
	.db #0x8f, #0x03, #0x15
	.db #0xff, #0xff, #0xff

bit_coin_size = #0x0803
bit_coin_pos  = #10 * player_life_width

TradamsKeys::
	.db #0x11, #0x00
	.db #0x32, #0x88
	.db #0x65, #0xc4
	.db #0xf8, #0x6a
	.db #0xf8, #0xb5
	.db #0x74, #0xe2
	.db #0x32, #0xc4
	.db #0x11, #0x88

keys_size = #0x0802
keys_position = bit_coin_pos + string_separator*2

TradamsMina_0::
	.db #0x00, #0x00
	.db #0x11, #0x88
	.db #0x23, #0x4c
	.db #0x57, #0x26
	.db #0x57, #0xae
	.db #0x23, #0x4c
	.db #0x11, #0x88
	.db #0x00, #0x00

mina_size = keys_size
mina_position = keys_position + string_separator*2

TradamsDMG::
	.db #0x00, #0x33
	.db #0x00, #0x57
	.db #0x00, #0xae
	.db #0x11, #0x4c
	.db #0xab, #0x88
	.db #0xd7, #0x00
	.db #0xe6, #0x00
	.db #0xf9, #0x00

TradamsFireRate::
	.db #0x00, #0x20
	.db #0x50, #0x72
	.db #0xf5, #0xd7
	.db #0xaf, #0xdf
	.db #0xaf, #0xdf
	.db #0xaf, #0xdf
	.db #0xaf, #0xff
	.db #0xff, #0xf8

TradamsSPD:
	.db #0x00, #0x44
	.db #0x00, #0x66
	.db #0x00, #0x33
	.db #0xff, #0xff
	.db #0xff, #0xff
	.db #0x00, #0x33
	.db #0x00, #0x66
	.db #0x00, #0x44

HUD_LBL_LV:    .db #12, #22, #99       ;; "LV"
HUD_LBL_BOSS:  .db #2, #15, #19, #19, #99   ;; "BOSS"
HUD_LBL_RAGE:  .db #18, #1, #7, #5, #99     ;; "RAGE"
HUD_LBL_Q:     .db #17, #99                 ;; "Q" (dash ready)
HUD_LBL_P:     .db #16, #99                 ;; "P" (SHOT_PIERCE)
HUD_LBL_A:     .db #1, #99                  ;; "A" (SHOT_PARABOLIC)
HUD_LBL_B:     .db #2, #99                  ;; "B" (SHOT_BOUNCE)
HUD_LBL_M:          .db #13, #99                 ;; "M" (audio_muted)
HUD_MSG_AUDIO_OFF:: .db #1, #21, #4, #9, #15, #0, #15, #6, #6, #99 ;; "AUDIO OFF"
HUD_MSG_AUDIO_ON::  .db #1, #21, #4, #9, #15, #0, #15, #14, #99    ;; "AUDIO ON"
boss_bar_max_hp::     .db #0
boss_bar_last_fill::   .db #0xFF
boss_bar_last_hp::    .db #0xFF
boss_bar_last_enrage:: .db #0xFF
hud_last_dash_ready::  .db #0xFF
hud_last_shot_flags::  .db #0xFF
hud_last_audio_muted:: .db #0xFF
hud_msg_timer:: .db #0
hud_tmp_val:   .db #0

string_separator = #3
player_bag_it:: .db #0
player_bag_value:: .db #0
X_hud_position: .db 0

hud_dirty_mask:: .db #1
hud_changes::.db #1	;; Life Change
			 .db #1 ;; Bits
			 .db #1 ;; Keys
			 .db #1 ;; Bombs
			 .db #1 ;; Skills Damage
			 .db #1 ;; Skills Fire Rate

number_of_hud_flags = #6

number_consumable_obj = #3

objects: .dw #bit_coin , #TradamsKeys , #TradamsMina_0 
objects_size	: .dw #bit_coin_size , #keys_size , #mina_size
objects_position: .db #bit_coin_pos , #keys_position , #mina_position

.globl cpct_drawSprite_asm
.globl cpct_getScreenPtr_asm
.globl cpct_drawSolidBox_asm
.globl actual_level
.globl actual_room
.globl room_combat_locked
.globl all_defined_enemies
.globl all_enemy_skills
.globl get_enemy_skills
.globl overlord_enraged

.globl player_skills
.globl player_bag
.globl player_dash_cd
.globl player_shot_flags
.globl audio_muted

.globl int_to_string_asm
.globl draw_sentence
.globl Sentences_values
.globl audio_mute_hud_pending
.globl sr_mode
.globl restore_shop_hud_msg_asm

.area _CODE 

;;===============================================================================
;; FUNCTION INITIALIZE_PLAYER_HUD_ASM
;; Marks all 6 hud_changes flags dirty (= 1) so the full HUD redraws.
;; Input:  None
;; Output: None
;;===============================================================================
initialize_player_hud_asm::
	ld hl , #hud_changes
	ld b  , #number_of_hud_flags
_init_hud_loop:
	ld (hl) , #1
	inc hl
	djnz _init_hud_loop
	ld a  , #0xFF
	ld (hud_dirty_mask) , a
	ld (hud_last_dash_ready) , a
	ld (hud_last_shot_flags) , a
	ld (hud_last_audio_muted) , a
	xor a
	ld (audio_mute_hud_pending) , a
ret
;;===============================================================================
;; FUNCTION DRAW_PLAYER_HUD_ASM
;; Redraws dirty HUD elements on row 1 (Y=0): life hearts, consumable counts
;; (coins, keys, mines), and player stats (DMG, FireRate, SPD, LV).
;; Input:  None
;; Output: None
;;===============================================================================
draw_player_hud_asm::
	ld a  , (hud_dirty_mask)
	or a
	jp z  , draw_player_combat_cues_hud
	ld hl , #hud_changes			;; HL = Pointer to HUD Changes
	push hl 						;; Save Pointer to HUD Changes
	call draw_player_life_hud
	ld de , #player_bag				;; Get Player Bag Pointer
	ld  a , (de)					;; A = Player bag First Value
	ld bc , #player_bag_value		;; BC = Pointer a Aux Player Bag Value
	ld (bc) , a 					;; BC = A
	pop  hl 						;; Recover Pointer to HUD Changes
	xor a 							;; A = 0
	ld (hl) , a						;; HUD LIFE CHANGES = 0
	inc hl 							;; Next Pointer Position (Bit Change)
	ld ix , #Sentences_values
	ld 1(ix) , #0
	ld 2(ix) , #0
	ld ix , #objects				;; Pointer to Objects Sprite
	ld iy , #objects_size			;; Pointer to Objects Size
	ld de , #objects_position		;; Pointer to Objects Position
	ld b , #number_consumable_obj	;; B = Number of Consumbles Objects
	call consumable_objects_hud
	call draw_player_combat_cues_hud
	call draw_player_stats_hud
	xor a
	ld (X_hud_position) , a
	ld (hud_dirty_mask) , a
ret

;;===============================================================================
;; DRAW_PLAYER_STATS_HUD (Row 1 right: DMG, FireRate, SPD, LV at Y=0)
;;===============================================================================
draw_player_stats_hud::
	ld hl , #hud_changes + 4
	ld a  , (hl)
	or a
	ret z
	ld (hl) , #0
	;; DMG: icon at (50,0), val at (53,0)
	ld c  , #50
	ld hl , #TradamsDMG
	call _hud_draw_icon
	ld hl , #player_skills + 4
	ld a  , (hl)
	ld c  , #53
	call _hud_draw_2dig
	;; FireRate: icon at (58,0), val at (61,0)
	ld c  , #58
	ld hl , #TradamsFireRate
	call _hud_draw_icon
	ld hl , #player_skills + 5
	ld a  , (hl)
	ld c  , #61
	call _hud_draw_2dig
	;; SPD: icon at (66,0), val at (69,0)
	ld c  , #66
	ld hl , #TradamsSPD
	call _hud_draw_icon
	ld hl , #player_skills
	ld a  , (hl)
	ld c  , #69
	call _hud_draw_2dig
	;; LV: "LV" at (74,0), val at (76,0)
	ld ix , #Sentences_values
	ld 0(ix) , #74
	ld 1(ix) , #0
	ld 2(ix) , #0
	ld hl , #HUD_LBL_LV
	call draw_sentence
	ld hl , #actual_level
	ld a  , (hl)
	ld c  , #76
	call _hud_draw_2dig
ret

_hud_draw_icon:
	push hl
	ld b  , #0
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	pop hl
	ld bc , #0x0802
	call cpct_drawSprite_asm
ret

_hud_draw_2dig:
	ld hl , #hud_tmp_val
	ld (hl) , a
	ld ix , #Sentences_values
	ld 0(ix) , c
	ld 1(ix) , #0
	ld 2(ix) , #0
	call int_to_string_asm
	call draw_sentence
ret

;;===============================================================================
;; DRAW_PLAYER_COMBAT_CUES_HUD (Row 1 unused gap X=40..48, Y=0..7)
;; Dirty-tracked dash readiness (X=40..41), shot modifiers (X=43..47), and
;; audio mute indicator (X=48).
;;===============================================================================
draw_player_combat_cues_hud:
	;; 1. Dash readiness: 1 if player_dash_cd == 0, else 0
	;; Load both cached bytes at once: L = hud_last_dash_ready, H = hud_last_shot_flags
	ld hl , (hud_last_dash_ready)
	ld a  , (player_dash_cd)
	or a
	jr nz , _hd_dash_cooling
	dec l                           ;; Z iff hud_last_dash_ready == 1
	jr z  , _hd_chk_shots_h
	ld a  , #1
	jr _hd_dash_redraw
_hd_dash_cooling:
	ld a  , l
	or a                            ;; Z iff hud_last_dash_ready == 0
	jr z  , _hd_chk_shots_h
	xor a
_hd_dash_redraw:
	ld (hud_last_dash_ready) , a
	push af
	;; Clear dash slot (40, 0, w=2, h=8)
	ld c  , #40
	ld b  , #0
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	xor a
	ld bc , #0x0802
	call cpct_drawSolidBox_asm
	pop af
	or a
	jr z  , _hd_dash_cool
	;; Ready: draw "Q" at (40, 1) and bright pip at (41, 1)
	ld c  , #40
	ld hl , #HUD_LBL_Q
	call _hd_draw_cue_char
	ld c  , #41
	ld b  , #1
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	ld a  , #0xFF
	ld bc , #0x0601
	call cpct_drawSolidBox_asm
	jr _hd_chk_shots
_hd_dash_cool:
	;; Cooling: dim bar (2x2) at (40, 3)
	ld c  , #40
	ld b  , #3
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	ld a  , #0x0F
	ld bc , #0x0202
	call cpct_drawSolidBox_asm

_hd_chk_shots:
	;; Reload H = hud_last_shot_flags after dash redraw clobbered HL
	ld a  , (hud_last_shot_flags)
	ld h  , a
_hd_chk_shots_h:
	;; 2. Active shot modifiers: bits 0..2 of player_shot_flags
	ld a  , (player_shot_flags)
	and #0x07
	cp h
	jr z  , _hd_chk_mute
	ld (hud_last_shot_flags) , a
	push af
	;; Clear shot-modifier slots (43, 0, w=5, h=8)
	ld c  , #43
	ld b  , #0
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	xor a
	ld bc , #0x0805
	call cpct_drawSolidBox_asm
	pop af
	bit 0 , a
	jr z  , _hd_chk_arc
	push af
	ld c  , #43
	ld hl , #HUD_LBL_P
	call _hd_draw_cue_char
	pop af
_hd_chk_arc:
	bit 1 , a
	jr z  , _hd_chk_bnc
	push af
	ld c  , #45
	ld hl , #HUD_LBL_A
	call _hd_draw_cue_char
	pop af
_hd_chk_bnc:
	bit 2 , a
	jr z  , _hd_chk_mute
	ld c  , #47
	ld hl , #HUD_LBL_B
	call _hd_draw_cue_char
_hd_chk_mute:
	;; 3. Audio mute indicator (X=48, Y=0..7)
	ld a  , (audio_muted)
	or a
	jr z  , _hd_mute_val
	ld a  , #1
_hd_mute_val:
	ld hl , #hud_last_audio_muted
	cp (hl)
	ret z
	ld (hl) , a
	push af
	ld c  , #48
	ld b  , #0
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	xor a
	ld bc , #0x0801
	call cpct_drawSolidBox_asm
	pop af
	or a
	ret z
	ld c  , #48
	ld hl , #HUD_LBL_M
_hd_draw_cue_char:
	ld ix , #Sentences_values
	ld 0(ix) , c
	ld 1(ix) , #1
	ld 2(ix) , #0
	jp draw_sentence

;;===============================================================================
;; ROW 2 EVENT MESSAGE BANNER (centered at Y=12)
;;===============================================================================
;;===============================================================================
;; HUD_SHOW_MSG_ASM
;; Clears row 2, centers a 99-terminated sentence at Y=12, and sets
;; hud_msg_timer to 50 ticks (1s at 50Hz).
;; Input:  HL = pointer to 99-terminated character-index string
;; Output: None
;;===============================================================================
hud_show_msg_asm::
	push hl
	call hud_clear_msg_asm
	pop hl
	push hl
	ld c  , #0
_hsm_len_loop:
	ld a  , (hl)
	cp #99
	jr z  , _hsm_len_done
	inc hl
	inc c
	ld a  , c
	cp #76
	jr c  , _hsm_len_loop
_hsm_len_done:
	ld a  , #80
	sub c
	srl a
	ld ix , #Sentences_values
	ld 0(ix) , a
	ld 1(ix) , #12
	ld 2(ix) , #0
	pop hl
	call draw_sentence
	ld hl , #hud_msg_timer
	ld (hl) , #50
ret

;;===============================================================================
;; HUD_SHOW_STICKY_MSG_ASM
;; Displays a centered row-2 message that remains visible until explicitly
;; cleared (hud_msg_timer = 0xFF).
;; Input:  HL = pointer to 99-terminated character-index string
;; Output: None
;;===============================================================================
hud_show_sticky_msg_asm::
	call hud_show_msg_asm
	ld hl , #hud_msg_timer
	ld (hl) , #0xFF
ret

;;===============================================================================
;; HUD_UPDATE_MSG_ASM
;; Ticks hud_msg_timer (ignoring 0 and 0xFF) and clears the row-2 banner when
;; it reaches 0.
;; Input:  None
;; Output: None
;;===============================================================================
hud_update_msg_asm::
	ld a  , (audio_mute_hud_pending)
	or a
	jr z  , _hum_tick_timer
	xor a
	ld (audio_mute_hud_pending) , a
	ld a  , (audio_muted)
	or a
	ld hl , #HUD_MSG_AUDIO_ON
	jr z  , _hum_show_audio_msg
	ld hl , #HUD_MSG_AUDIO_OFF
_hum_show_audio_msg:
	jp hud_show_msg_asm
_hum_tick_timer:
	ld a  , (hud_msg_timer)
	or a
	ret z
	cp #0xFF
	ret z
	dec a
	ld (hud_msg_timer) , a
	ret nz
	ld a  , (sr_mode)
	cp #4
	jp z  , restore_shop_hud_msg_asm
;;===============================================================================
;; HUD_CLEAR_MSG_ASM
;; Resets hud_msg_timer to 0 and erases the row-2 banner (Y=12, height=6).
;; Input:  None
;; Output: None
;;===============================================================================
hud_clear_msg_asm::
	ld hl , #hud_msg_timer
	ld (hl) , #0
	ld a  , #0xFF
	ld (boss_bar_last_hp) , a
	ld (boss_bar_last_fill) , a
	ld (boss_bar_last_enrage) , a
	ld c  , #2
	ld b  , #12
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	xor a
	ld c  , #38
	ld b  , #6
	call cpct_drawSolidBox_asm
	ld c  , #40
	ld b  , #12
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	xor a
	ld c  , #38
	ld b  , #6
	call cpct_drawSolidBox_asm
ret

;;===============================================================================
;; BOSS 3x1 HP BAR & ENRAGE INDICATOR (Row 2 at Y=12..16)
;;===============================================================================
;;===============================================================================
;; HUD_RESET_BOSS_BAR_ASM
;; Resets cached boss HP bar state (boss_bar_max_hp = 0, last_fill/enrage = 0xFF).
;; Input:  None
;; Output: None
;;===============================================================================
hud_reset_boss_bar_asm::
	xor a
	ld (boss_bar_max_hp) , a
	ld a  , #0xFF
	ld (boss_bar_last_hp) , a
	ld (boss_bar_last_fill) , a
	ld (boss_bar_last_enrage) , a
ret

;;===============================================================================
;; HUD_DRAW_BOSS_BAR_ASM
;; Draws or updates the boss HP bar and RAGE indicator on row 2 (Y=12..16)
;; while in a locked BOSSES_ROOM, or clears it when inactive.
;; Input:  None
;; Output: None
;;===============================================================================
hud_draw_boss_bar_asm::
	;; Load both bytes at once: L = boss_bar_max_hp, H = boss_bar_last_fill
	ld hl , (boss_bar_max_hp)
	ld a  , l
	or a
	jr nz , _hdb_chk_room
_hdb_inactive_h:
	inc h                           ;; Z iff boss_bar_last_fill == 0xFF
	ret z
	ld a  , (hud_msg_timer)
	or a
	jp z  , hud_clear_msg_asm
	ld a  , #0xFF
	ld (boss_bar_last_hp) , a
	ld (boss_bar_last_fill) , a
	ld (boss_bar_last_enrage) , a
	ret
_hdb_chk_room:
	ld a  , (actual_room + 2)
	cp #9                           ;; BOSSES_ROOM
	jr nz , _hdb_inactive_h
	ld a  , (room_combat_locked)
	or a
	jr z  , _hdb_inactive_h
_hdb_active:
	ld a  , (hud_msg_timer)
	or a
	ret nz
	;; Check slot 0 enemy type (offset +3 in all_defined_enemies)
	ld a  , (all_defined_enemies + 3)
	cp #5                           ;; ENEMY_SNAKE_HEAD
	jr nz , _hdb_single_boss
	;; Sum HP across Snake body slots 1..5
	ld d  , #0
	ld b  , #5
	ld c  , #1
_hdb_snake_loop:
	push bc
	push de
	ld a  , c
	add a
	add a
	add c                           ;; A = c * 5
	ld hl , #all_defined_enemies
	ld e  , a
	ld d  , #0
	add hl , de
	ld a  , (hl)                    ;; active?
	or a
	jr z  , _hdb_snake_next
	call get_enemy_skills
	inc hl
	inc hl                          ;; +2 = HP
	ld a  , (hl)
	pop de
	add d
	jr nc , _hdb_sn_nocap
	ld a  , #255
_hdb_sn_nocap:
	ld d  , a
	push de
_hdb_snake_next:
	pop de
	pop bc
	inc c
	djnz _hdb_snake_loop
	ld a  , d
	xor a
	ld e  , #0                      ;; Snake never enrages
	ld a  , d
	jr _hdb_have_hp

_hdb_single_boss:
	ld e  , #0
	cp #7                           ;; ENEMY_OVERLORD
	jr nz , _hdb_no_enr
	ld a  , (overlord_enraged)
	or a
	jr z  , _hdb_no_enr
	ld e  , #1
_hdb_no_enr:
	ld a  , (all_enemy_skills + 2)  ;; slot 0 cur_hp

_hdb_have_hp:
	;; A = cur_hp, E = enrage (0/1). Clamp cur_hp <= max_hp
	ld hl , #boss_bar_max_hp
	ld b  , (hl)                    ;; B = max_hp (> 0)
	cp b
	jr c  , _hdb_chk_raw_cache
	ld a  , b
_hdb_chk_raw_cache:
	;; Early exit before _hdb_div_loop when raw HP and enrage are unchanged
	ld hl , #boss_bar_last_hp
	cp (hl)
	jr nz , _hdb_raw_changed
	ld hl , #boss_bar_last_enrage
	ld d  , a
	ld a  , e
	cp (hl)
	ret z
	ld a  , d
_hdb_raw_changed:
	ld (boss_bar_last_hp) , a
_hdb_calc_fill:
	or a
	jr z  , _hdb_fill_zero
	;; HL = cur_hp * 32
	ld l  , a
	ld h  , #0
	add hl , hl
	add hl , hl
	add hl , hl
	add hl , hl
	add hl , hl
	push de                         ;; save E = enrage
	ld e  , b                       ;; E = max_hp
	ld d  , #0                      ;; DE = max_hp (constant divisor)
	ld b  , #0                      ;; B = quotient
_hdb_div_loop::
	or a
	sbc hl , de
	jr c  , _hdb_div_done
	inc b
	jr _hdb_div_loop
_hdb_div_done:
	ld a  , b
	pop de                          ;; restore E = enrage
	or a
	jr nz , _hdb_clamp32
	ld a  , #1                      ;; minimum 1-byte sliver while cur_hp > 0
_hdb_clamp32:
	cp #33
	jr c  , _hdb_dirty_chk
	ld a  , #32
	jr _hdb_dirty_chk
_hdb_fill_zero:
	xor a

_hdb_dirty_chk:
	;; A = fill (0..32), E = enrage (0/1)
	ld hl , #boss_bar_last_fill
	cp (hl)
	jr nz , _hdb_redraw
	ld hl , #boss_bar_last_enrage
	ld d  , a
	ld a  , e
	cp (hl)
	ret z
	ld a  , d
_hdb_redraw:
	ld (boss_bar_last_fill) , a
	ld d  , a                       ;; D = fill
	ld a  , e
	ld (boss_bar_last_enrage) , a
	push de                         ;; D = fill, E = enrage
	;; Draw label ("BOSS" or "RAGE") at (18, 12)
	ld ix , #Sentences_values
	ld 0(ix) , #18
	ld 1(ix) , #12
	ld 2(ix) , #0
	ld hl , #HUD_LBL_BOSS
	ld a  , e
	or a
	jr z  , _hdb_lbl_ok
	ld hl , #HUD_LBL_RAGE
_hdb_lbl_ok:
	call draw_sentence
	pop de
	ld a  , d
	or a
	jr z  , _hdb_draw_track
	push de
	ld c  , #24
	ld b  , #13
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	pop bc                          ;; B = fill (was D)
	push bc
	ld c  , b                       ;; C = width = fill
	ld b  , #4                      ;; B = height = 4
	ld a  , #0xFF                   ;; bright pen 3
	call cpct_drawSolidBox_asm
	pop de                          ;; D = fill
_hdb_draw_track:
	ld a  , #32
	sub d                           ;; A = 32 - fill
	ret z
	ld c  , a                       ;; C = remaining width
	push bc
	ld a  , #24
	add d                           ;; A = 24 + fill
	ld c  , a
	ld b  , #13
	ld de , #0xC000
	call cpct_getScreenPtr_asm
	ex de , hl
	pop bc                          ;; C = remaining width
	ld b  , #4                      ;; B = height = 4
	ld a  , #0x0F                   ;; dark track pen 1
	call cpct_drawSolidBox_asm
ret
;;===============================================================================
;; FUNCTION GET_SCREEN_HUD_POINTER
;;===============================================================================
get_screen_hud_pointer:
	ld hl , #X_hud_position				;; HL = Pointer to X HUD Position
	ld c , (hl)							;; C = Initial X
	ld b , #0							;; B = Initial Y
	ld de , #0xC000						;; Memory Screen Pointer
	call cpct_getScreenPtr_asm
ret
;;===============================================================================
;; FUNCTION DRAW_PLAYER_LIFES_HUD
;; 	Input Parameters HL = HUD Changes
;;===============================================================================
draw_player_life_hud::
	ld  a , (hl)						;; A = Hud Changes(1 - Life)
	or a 								;; Active Flags
	ret z 								;; Return IF A == 0
	ld hl , #X_hud_position
	ld (hl) , #0
	ld hl , #player_skills				;; Pointer to Player Skills
	inc hl 								;; Next Pointer Position Speed Y
	inc hl 								;; Next Pointer Position Life
	ld c , (hl) 						;; C = Actual Player Life
	inc hl 								;; Next Pointer Position MaxLife
	ld b , (hl)							;; B = Max Life Value
_loop_draw_player_hud:
	push bc 							;; Save Iterator Value(B) and Actual Player Life (C)
	call get_screen_hud_pointer
	ex de , hl
	pop bc 								;; Recover Iterator Value(B) and Actual Player Life (C)
	ld a  , c 							;; A = Actual Player Life(C)
	ld hl , #player_lifes_sprites		;; HL = Player Life Sprites Pointer
	or a 								;; Active Flags
	jr z , _draw_life_sprite			;; IF A == 0 THEN JUMP
	inc hl 								;; Next Pointer Position
	inc hl 								;; Next Pointer Position
	dec a 								;; A--
	jr z , _draw_life_sprite			;; IF A == 0 THEN JUMP
	inc hl 								;; Next Pointer Position
	inc hl 								;; Next Pointer Position
	dec a 								;; A--	
_draw_life_sprite:
	ld c , a 							;; C = A
	push de 							;; Save DE Values
	ld e , (hl)							;; First Part of Sprite Pointer
	inc hl 								;; Next Pointer Position
	ld d , (hl)							;; Second Part of Sprite Pointer
	ex de , hl							;; Exchange DE<->HL
	pop de 								;; Recover DE Values
	push bc 							;; Save BC
	ld bc , #player_life_size			;; Player Life Size
	call cpct_drawSprite_asm			;; Draw Sprite
	ld hl , #X_hud_position				;; HL = Pointer to X Hud Position
	ld  a , (hl)						;; A  = X Hud Position
	add #player_life_width				;; A  = X HUD Position + Player Life Width
	ld (hl) , a 						;; (HL) = X HUD Position + Player Life Width
	pop bc 								;; Recover BC
	ld a , c 							;; A = C
	dec b 								;; Decrement B
	djnz _loop_draw_player_hud
ret


;;===============================================================================
;; FUNCTION CONSUMABLE_OBJECTS_HUD
;;
;;	Input Parameters : HL = HUD changes
;;					   IX = Pointer to Skills Array
;;					   IY = Pointer to Skills Size Array
;;					   DE = Pointer to Skills Position Array
;;						B = Number of Skills
;;===============================================================================
consumable_objects_hud::
	push bc								;; Save Iterator B
	push hl 							;; Save Pointer to HUD Changes
	push ix 							;; Save Pointer to Objects Array
	push iy 							;; Save Pointer to Objects Size Array
	push de 							;; Save Pointer to Objects Position Array
	ld  a , (hl)						;; A = Hud Changes(2 - Bit)
	or a 								;; Active Flags
	jr z , _next_iteration_1			;; Jump IF A == 0
	ld hl , #X_hud_position				;; HUD Position
	ld a , (de)							;; A = Actual Object X Position
	ld (hl) , a							;; New HUD Position
	call get_screen_hud_pointer			
	ex de , hl 							;; Exchange DE<->HL
	ld  l , 0(ix)						;; First Part of Object Pointer
	ld  h , 1(ix)						;; Second Part of Object Pointer
	ld  c , 0(iy) 						;; First Part of Size Pointer
	ld  b , 1(iy) 						;; Second Part of Size Pointer
	call cpct_drawSprite_asm			;; Draw Sprite
	pop de 								;; Recover DE
	push de 							;; Save Pointer to Objects Position Array
	ld a , (de)							;; A = Actual Object X Position
	add #string_separator				;; String Separator
	ld hl , #X_hud_position				;; Get HUD Pos
	ld (hl) , a							;; Update HUD Position
	ld hl , #Sentences_values			;; Sentence Value
	ld (hl) , a							;; Update Sentence Position
	ld hl , #player_bag_value			;; Pointer to Player Bag
	call int_to_string_asm				;; Int to String
	call draw_sentence
_next_iteration_1:
	pop de 								;; Recover DE
	pop iy 								;; Recover IY
	pop ix 								;; Recover IX
	pop hl 								;; Recover HL
	pop bc								;; Recover Iterator
	inc de 								;; Next DE Value
	inc ix								;; -
	inc ix								;; -
	inc iy								;; -
	inc iy								;; Next Position in IX , IY
	xor a 								;; A = 0
	ld (hl) , a							;; HUD CHANGES = 0
	inc hl								;; Next Pointer Position (Next Change)
	dec b
	jr z , _coh_done
	push hl
	push de
	ld hl , #player_bag_it				;; Player Bag Iterator
	inc (hl)							;; Player Bag Iterator++
	ld e  , (hl)						;; E = PB Iterator (1..2)
	ld d  , #0
	ld hl , #player_bag					;; Player Bag Base
	add hl , de							;; HL = &player_bag[it]
	ld a  , (hl)
	ld (player_bag_value) , a
	pop de
	pop hl
	jp consumable_objects_hud
_coh_done:
	xor a
	ld (player_bag_it) , a
	ld (player_bag_value) , a
ret