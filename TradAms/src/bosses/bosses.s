;; ============================================================================
;; Module: bosses/bosses.s
;; Description:
;;   Boss room dispatcher and catalog-driven initialization for all four boss
;;   archetypes (Jumper, Burrower, Snake, and Mainframe Overlord).
;;
;; Data Layouts:
;;   - BOSS_CATALOG: 8-byte stride table per boss index (0..3):
;;       +0 base_hp, +1 hp_per_lvl, +2 max_hp, +3 base_dmg,
;;       +4 dmg_lvl_div, +5 trait_a, +6 trait_b, +7 trait_c.
;;   - Bosses always occupy enemy slot 0 (Snake also uses slots 1..5 for body).
;;
;; Engine Integration:
;;   - Decompresses the selected boss ZX7B sprite pack into 0x9D00+ high RAM.
;;   - Configures all_defined_enemies, positions, skills, boss_bar_max_hp,
;;     room_combat_locked, dirty flags, and calls rebuild_active_enemies_asm.
;; ============================================================================
.area _DATA

.globl all_defined_enemies
.globl JUMPER_SPRITE_NORMAL
.globl jumper_reset_asm
.globl jumper_max_jumps
.globl jumper_step_x
.globl jumper_step_y
.globl BURROWER_SPRITE_NORMAL
.globl burrower_reset_asm
.globl burrower_telegraph_len
.globl burrower_stun_len
.globl burrower_under_len
.globl burrower_dmg
.globl SNAKE_SPRITE_HEAD
.globl SNAKE_SPRITE_BODY
.globl SNAKE_SPRITE_TAIL
.globl snake_reset_asm
.globl snake_turn_base
.globl snake_total_hp
.globl OVERLORD_SPRITE_SHIELD
.globl OVERLORD_PACK_ZX7B_END
.globl overlord_reset_asm
.globl overlord_vuln_len
.globl overlord_barrage_cd
.globl cpct_zx7b_decrunch_s_asm
.globl JUMPER_PACK_ZX7B_END
.globl BURROWER_PACK_ZX7B_END
.globl SNAKE_PACK_ZX7B_END
.globl get_enemy_position
.globl get_enemy_def_ptr_asm
.globl get_enemy_skills
.globl clean_last_position_entity
.globl get_indexed_ptr_asm
.globl rebuild_active_enemies_asm
.globl actual_level
.globl room_combat_locked
.globl frame_redraw_dirty
.globl dirty_groups
.globl enemy_dirty_mask
.globl boss_bar_max_hp
.globl boss_bar_last_hp
.globl boss_bar_last_fill
.globl boss_bar_last_enrage

.include "src/entities/enemy_constants.inc"

JUMPER_WIDTH     = #12                   ;; 3x player width (4)
JUMPER_HEIGHT    = #48                   ;; 3x player height (16)

;; Asymmetric Boss Catalog (8 bytes per boss: Jumper=0, Burrower=1, Snake=2)
;; +0 base_hp, +1 hp_per_lvl, +2 max_hp, +3 base_dmg, +4 dmg_lvl_div,
;; +5 trait_a, +6 trait_b, +7 trait_c
BOSS_CAT_STRIDE = #8
BOSS_CATALOG::
	.db #17 , #4 , #125 , #2 , #4 , #3  , #2  , #8   ;; 0: Jumper (base_hp=17 +20%, jumps=3, step_x=2, step_y=8)
	.db #19 , #5 , #125 , #2 , #4 , #30 , #60 , #25  ;; 1: Burrower (base_hp=19 +20%, telegraph=30, stun=60, under=25)
	.db #6  , #2 , #42  , #2 , #5 , #12 , #2  , #4   ;; 2: Snake (seg_hp=6 +20% + 2*lvl, turn_base=12, spd 2x4)
	.db #48 , #5 , #125 , #2 , #4 , #65 , #14 , #2   ;; 3: Overlord (HP=48 +20% + 5*lvl, max=125, dmg=2+lvl/4)

.area _CODE

;; ============================================================================
;; set_boss_room_asm
;;   Selects and initializes the boss for the current actual_level. Milestone
;;   levels 8, 12, and 16 spawn Overlord; otherwise level % 3 selects Jumper
;;   (0 or 1), Burrower (2), or Snake (0 with level > 0).
;; Inputs: None (reads actual_level).
;; Outputs: Rebuilds active enemy tables and locks the room.
;; Preserves: None.
;; ============================================================================
set_boss_room_asm::
	ld a  , (actual_level)
	or a
	jr z  , set_jumper_boss_asm
	cp #8
	jp z  , set_overlord_boss_asm
	cp #12
	jp z  , set_overlord_boss_asm
	cp #16
	jp z  , set_overlord_boss_asm
_sbr_mod3:
	cp #3
	jr c  , _sbr_mod_done
	sub #3
	jr _sbr_mod3
_sbr_mod_done:
	cp #1
	jr z  , set_jumper_boss_asm
	cp #2
	jr z  , set_burrower_boss_asm
	jp set_snake_boss_asm

;; ============================================================================
;; set_jumper_boss_asm
;;   Decompresses Jumper sprites, initializes slot 0 from BOSS_CATALOG[0],
;;   resets Jumper state, and applies level-based scaling to max_jumps,
;;   step_x, and step_y.
;; Inputs: None (reads actual_level).
;; Outputs: None.
;; Preserves: None.
;; ============================================================================
set_jumper_boss_asm::
	ld hl , #JUMPER_PACK_ZX7B_END
	ld de , #0xA17F
	call cpct_zx7b_decrunch_s_asm
	ld hl , #JUMPER_SPRITE_NORMAL
	ld a  , #ENEMY_JUMPER
	ld b  , #0                      ;; catalog index 0 = Jumper
	call _setup_boss_common
	call jumper_reset_asm
	;; Jumper asymmetric level scaling: jumps (3..6), step_x (2..4), step_y (8..12)
	ld a  , (actual_level)
	ld b  , #3
	call _boss_div_u8
	add #3
	cp #7
	jr c  , _sjb_mj_ok
	ld a  , #6
_sjb_mj_ok:
	ld (jumper_max_jumps) , a
	ld a  , (actual_level)
	ld b  , #5
	call _boss_div_u8
	add #2
	cp #5
	jr c  , _sjb_sx_ok
	ld a  , #4
_sjb_sx_ok:
	ld (jumper_step_x) , a
	ld a  , (actual_level)
	srl a
	srl a                           ;; level / 4
	add #8
	cp #13
	jr c  , _sjb_sy_ok
	ld a  , #12
_sjb_sy_ok:
	ld (jumper_step_y) , a
ret

;; ============================================================================
;; set_burrower_boss_asm
;;   Decompresses Burrower sprites, initializes slot 0 from BOSS_CATALOG[1],
;;   resets Burrower state, and scales damage, telegraph, stun, and underground
;;   durations by actual_level.
;; Inputs: None (reads actual_level).
;; Outputs: None.
;; Preserves: None.
;; ============================================================================
set_burrower_boss_asm::
	ld hl , #BURROWER_PACK_ZX7B_END
	ld de , #0xA3BF
	call cpct_zx7b_decrunch_s_asm
	ld hl , #BURROWER_SPRITE_NORMAL
	ld a  , #ENEMY_BURROWER
	ld b  , #1                      ;; catalog index 1 = Burrower
	call _setup_boss_common
	call burrower_reset_asm
	;; Burrower asymmetric scaling: faster telegraph (30..18), shorter stun (60..36), faster dig (25..14)
	ld ix , #BOSS_CATALOG + BOSS_CAT_STRIDE
	call _boss_calc_scaled_dmg
	ld (burrower_dmg) , a
	ld a  , (actual_level)
	ld b  , a
	ld a  , #30
	sub b
	jr c  , _sbb_tel_min
	cp #18
	jr nc , _sbb_tel_ok
_sbb_tel_min:
	ld a  , #18
_sbb_tel_ok:
	ld (burrower_telegraph_len) , a
	ld a  , (actual_level)
	add a                           ;; level * 2
	ld b  , a
	ld a  , #60
	sub b
	jr c  , _sbb_stun_min
	cp #36
	jr nc , _sbb_stun_ok
_sbb_stun_min:
	ld a  , #36
_sbb_stun_ok:
	ld (burrower_stun_len) , a
	ld a  , (actual_level)
	ld b  , a
	ld a  , #25
	sub b
	jr c  , _sbb_und_min
	cp #14
	jr nc , _sbb_und_ok
_sbb_und_min:
	ld a  , #14
_sbb_und_ok:
	ld (burrower_under_len) , a
ret

;; ============================================================================
;; set_overlord_boss_asm
;;   Decompresses Overlord sprites, initializes slot 0 from BOSS_CATALOG[3]
;;   centered at (34, 76), resets Overlord state, and scales vulnerability
;;   duration and barrage cooldown by actual_level.
;; Inputs: None (reads actual_level).
;; Outputs: None.
;; Preserves: None.
;; ============================================================================
set_overlord_boss_asm::
	ld hl , #OVERLORD_PACK_ZX7B_END
	ld de , #0xA17F
	call cpct_zx7b_decrunch_s_asm
	ld hl , #OVERLORD_SPRITE_SHIELD
	ld a  , #ENEMY_OVERLORD
	ld b  , #3                      ;; catalog index 3 = Overlord
	call _setup_boss_common
	ld c  , #0
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , #34
	ld 2(iy) , #34
	ld 3(iy) , #76
	ld 5(iy) , #76
	call overlord_reset_asm
	;; vuln_len = max(36, 75 - level * 2)
	ld a  , (actual_level)
	add a
	ld b  , a
	ld a  , #75
	sub b
	jr c  , _sob_vl_min
	cp #36
	jr nc , _sob_vl_ok
_sob_vl_min:
	ld a  , #36
_sob_vl_ok:
	ld (overlord_vuln_len) , a
	;; barrage_cd = max(8, 18 - level / 2)
	ld a  , (actual_level)
	srl a
	ld b  , a
	ld a  , #18
	sub b
	cp #8
	jr nc , _sob_bc_ok
	ld a  , #8
_sob_bc_ok:
	ld (overlord_barrage_cd) , a
ret

;; ============================================================================
;; set_snake_boss_asm
;;   Decompresses Snake sprites and initializes the 6-slot boss: immune Head
;;   (6x16) in slot 0 at (36, 92) and 5 destructible body/tail segments (4x16)
;;   in slots 1..5, summing segment HP for boss_bar_max_hp.
;; Inputs: None (reads actual_level).
;; Outputs: Rebuilds active enemy tables and locks the room.
;; Preserves: None.
;; ============================================================================
set_snake_boss_asm::
	ld hl , #SNAKE_PACK_ZX7B_END
	ld de , #0x9DDF
	call cpct_zx7b_decrunch_s_asm

	;; Slot 0: Immune Head (6x16) at (36, 92)
	ld hl , #all_defined_enemies
	ld de , #SNAKE_SPRITE_HEAD
	ld (hl) , #1
	inc hl
	ld (hl) , d
	inc hl
	ld (hl) , e
	inc hl
	ld (hl) , #ENEMY_SNAKE_HEAD
	inc hl
	ld (hl) , #0

	ld c  , #0
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , #36
	ld 1(iy) , #6
	ld 2(iy) , #36
	ld 3(iy) , #92
	ld 4(iy) , #16
	ld 5(iy) , #92

	ld ix , #BOSS_CATALOG + (BOSS_CAT_STRIDE * 2)
	call _boss_calc_scaled_dmg
	ld e  , a                       ;; E = Snake contact damage
	ld c  , #0
	call get_enemy_skills
	push hl
	pop iy
	ld 0(iy) , #2
	ld 1(iy) , #4
	ld 2(iy) , #99
	ld 3(iy) , #99
	ld 4(iy) , e
	ld 5(iy) , #0
	ld 6(iy) , #0
	ld 7(iy) , #0

	;; Segment HP from catalog (5 + level * 2, max 35)
	ld ix , #BOSS_CATALOG + (BOSS_CAT_STRIDE * 2)
	call _boss_calc_scaled_hp
	ld d  , a                       ;; D = per-segment HP
	;; Snake turn_base = max(5, 12 - level / 3)
	ld a  , (actual_level)
	ld b  , #3
	call _boss_div_u8
	ld b  , a
	ld a  , #12
	sub b
	cp #5
	jr nc , _ssb_tb_ok
	ld a  , #5
_ssb_tb_ok:
	ld (snake_turn_base) , a

	;; Slots 1..5: Body segments (4x16), slot 5 uses SNAKE_SPRITE_TAIL
	ld b  , #5
	ld c  , #1
_ssb_seg_loop:
	push bc
	push de
	call get_enemy_def_ptr_asm
	ld de , #SNAKE_SPRITE_BODY
	ld a  , c
	cp #5
	jr nz , _ssb_spr_ok
	ld de , #SNAKE_SPRITE_TAIL
_ssb_spr_ok:
	ld (hl) , #1
	inc hl
	ld (hl) , d
	inc hl
	ld (hl) , e
	inc hl
	ld (hl) , #ENEMY_SNAKE_BODY
	inc hl
	ld (hl) , #0

	call get_enemy_position
	push hl
	pop iy
	;; Initial X = 36 - c * 6
	ld a  , c
	add a
	ld e  , a
	add a
	add e                           ;; A = c * 6
	ld e  , a
	ld a  , #36
	sub e
	ld 0(iy) , a
	ld 1(iy) , #4
	ld 2(iy) , a
	ld 3(iy) , #92
	ld 4(iy) , #16
	ld 5(iy) , #92

	call get_enemy_skills
	push hl
	pop iy
	pop de
	ld 0(iy) , #2
	ld 1(iy) , #4
	ld 2(iy) , d
	ld 3(iy) , d
	ld 4(iy) , #1
	ld 5(iy) , #0
	ld 6(iy) , #0
	ld 7(iy) , #0
	pop bc
	inc c
	djnz _ssb_seg_loop

	ld a  , d
	ld b  , #5
	xor a
_ssb_max_sum:
	add d
	jr nc , _ssb_ms_next
	ld a  , #255
	jr _ssb_ms_done
_ssb_ms_next:
	djnz _ssb_max_sum
_ssb_ms_done:
	ld (boss_bar_max_hp) , a
	ld (snake_total_hp) , a
	ld a  , #0xFF
	ld (boss_bar_last_hp) , a
	ld (boss_bar_last_fill) , a
	ld (boss_bar_last_enrage) , a
	ld hl , #room_combat_locked
	ld (hl) , #1
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	ld hl , #enemy_dirty_mask
	ld (hl) , #0x3F
	ld hl , #dirty_groups
	set 2 , (hl)
	call snake_reset_asm
	jp rebuild_active_enemies_asm

;; Input: HL = sprite ptr, A = boss enemy type, B = catalog index (0..2)
_setup_boss_common:
	push bc
	ex de , hl							;; DE = sprite ptr
	ld hl , #all_defined_enemies
	ld (hl) , #1						;; Active Boss
	inc hl
	ld (hl) , d
	inc hl
	ld (hl) , e
	inc hl
	ld (hl) , a
	inc hl
	ld (hl) , #0

	ld c , #0
	call get_enemy_position
	push hl
	pop iy
	ld 0(iy) , #34						;; X Pos (room centre)
	ld 1(iy) , #JUMPER_WIDTH			;; Width
	ld 2(iy) , #34						;; Last X
	ld 3(iy) , #76						;; Y Pos (clear of all 4 entry doors)
	ld 4(iy) , #JUMPER_HEIGHT			;; Height
	ld 5(iy) , #76						;; Last Y

	ld c , #0
	call get_enemy_skills
	push hl
	pop iy
	pop bc
	ld a  , b
	add a
	add a
	add a                               ;; A = B * 8
	ld hl , #BOSS_CATALOG
	call get_indexed_ptr_asm
	push hl
	pop ix
	call _boss_calc_scaled_hp
	ld 2(iy) , a						;; Life
	ld 3(iy) , a						;; Max Life
	ld (boss_bar_max_hp) , a
	ld a  , #0xFF
	ld (boss_bar_last_hp) , a
	ld (boss_bar_last_fill) , a
	ld (boss_bar_last_enrage) , a
	call _boss_calc_scaled_dmg
	ld 4(iy) , a						;; Damage
	ld 0(iy) , #2						;; X Speed
	ld 1(iy) , #3						;; Y Speed
	ld 5(iy) , #0						;; Fire Rate
	ld 6(iy) , #0						;; Bullet Speed
	ld 7(iy) , #0						;; Bullet Range

	ld hl , #room_combat_locked
	ld (hl) , #1
	ld hl , #frame_redraw_dirty
	ld (hl) , #1
	ld hl , #enemy_dirty_mask
	set 0 , (hl)
	ld hl , #dirty_groups
	set 2 , (hl)
	jp rebuild_active_enemies_asm

;; Input: IX = BOSS_CATALOG entry | Output: A = min(max_hp, base_hp + level * hp_per_lvl)
_boss_calc_scaled_hp:
	ld a  , (actual_level)
	ld b  , a
	ld a  , 0(ix)
	inc b
	dec b
	jr z  , _bcsh_clamp
_bcsh_loop:
	add 1(ix)
	jr c  , _bcsh_cap
	cp 2(ix)
	jr c  , _bcsh_next
_bcsh_cap:
	ld a  , 2(ix)
	ret
_bcsh_next:
	djnz _bcsh_loop
_bcsh_clamp:
	cp 2(ix)
	ret c
	ld a  , 2(ix)
ret

;; Input: IX = BOSS_CATALOG entry | Output: A = min(6, base_dmg + level / dmg_lvl_div)
_boss_calc_scaled_dmg:
	ld a  , (actual_level)
	ld b  , 4(ix)
	call _boss_div_u8
	add 3(ix)
	cp #7
	ret c
	ld a  , #6
ret

;; Input: A = dividend, B = divisor (>0) | Output: A = quotient
_boss_div_u8:
	ld c  , #0
_bdu_loop:
	cp b
	jr c  , _bdu_done
	sub b
	inc c
	jr _bdu_loop
_bdu_done:
	ld a  , c
ret

;; ============================================================================
;; boss_deactivate_enemy_slot_asm
;;   Deactivates enemy slot C if active: clears all_defined_enemies[C], zeroes
;;   HP at all_enemy_skills[C] + 2, and erases its VRAM sprite via
;;   clean_last_position_entity. Returns early if the slot is already inactive.
;; Inputs: C = enemy slot index (0..7).
;; Outputs: None.
;; Preserves: BC, IX, IY (clobbers A, DE, HL).
;; ============================================================================
boss_deactivate_enemy_slot_asm::
	call get_enemy_def_ptr_asm
	ld a  , (hl)
	or a
	ret z
	ld (hl) , #0
	call get_enemy_skills
	inc hl
	inc hl
	ld (hl) , #0
	call get_enemy_position
	push bc
	call clean_last_position_entity
	pop bc
ret

