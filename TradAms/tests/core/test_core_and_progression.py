"""Core engine utilities, Mode 1 rendering primitives, dirty-group observers, and tier progression tests."""

from z80_harness import CPCKeyboardMatrix, TradAmsVM


def test_get_indexed_ptr_handles_carry_and_preserves_bc(vm: TradAmsVM) -> None:
    """Verify get_indexed_ptr_asm adds A to HL with carry without clobbering BC or DE."""
    vm.call("get_indexed_ptr_asm", hl=0x80F0, a=0x20, bc=0x1234, de=0x5678)
    assert vm.cpu.hl == 0x8110
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678


def test_get_indexed_word_handles_index_carry_and_preserves_regs(vm: TradAmsVM) -> None:
    """Verify get_indexed_word_asm loads table[A] across 256-byte boundaries and preserves BC, DE, IX, IY."""
    base = 0x80F8
    words = [0x1122, 0x3344, 0x5566, 0x7788, 0x99AA, 0xBBCC]
    for i, word in enumerate(words):
        vm.write_bytes(base + 2 * i, word.to_bytes(2, "little"))

    for idx in (0, 1, 3, 4, 5):
        vm.call(
            "get_indexed_word_asm",
            hl=base,
            a=idx,
            bc=0x1234,
            de=0x5678,
            ix=0x4321,
            iy=0x8765,
        )
        assert vm.cpu.hl == words[idx], f"idx={idx}: expected {words[idx]:#06x}, got {vm.cpu.hl:#06x}"
        assert vm.cpu.bc == 0x1234
        assert vm.cpu.de == 0x5678
        assert vm.cpu.ix == 0x4321
        assert vm.cpu.iy == 0x8765

    # Also verify a word straddling a 256-byte page boundary (0x80FF / 0x8100).
    straddle_base = 0x80FF
    vm.write_bytes(straddle_base, (0xDEAD).to_bytes(2, "little"))
    vm.call(
        "get_indexed_word_asm",
        hl=straddle_base,
        a=0,
        bc=0x1234,
        de=0x5678,
        ix=0x4321,
        iy=0x8765,
    )
    assert vm.cpu.hl == 0xDEAD
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678
    assert vm.cpu.ix == 0x4321
    assert vm.cpu.iy == 0x8765


def test_get_level_tier_asm_boundaries_and_register_preservation(vm: TradAmsVM) -> None:
    """Verify get_level_tier_asm maps boundary actual_level values to tiers 0..4 and preserves registers."""
    expected_tiers = [
        (0, 0),
        (1, 0),
        (2, 0),
        (3, 1),
        (4, 1),
        (5, 2),
        (8, 2),
        (9, 3),
        (12, 3),
        (13, 4),
        (16, 4),
        (255, 4),
    ]
    level_addr = vm.addr("actual_level")
    for level, expected_tier in expected_tiers:
        vm.write_u8(level_addr, level)
        vm.call(
            "get_level_tier_asm",
            bc=0x1234,
            de=0x5678,
            hl=0x9ABC,
            ix=0x4321,
            iy=0x8765,
        )
        assert vm.cpu.a == expected_tier, f"level={level}: expected tier {expected_tier}, got {vm.cpu.a}"
        assert vm.cpu.bc == 0x1234
        assert vm.cpu.de == 0x5678
        assert vm.cpu.hl == 0x9ABC
        assert vm.cpu.ix == 0x4321
        assert vm.cpu.iy == 0x8765


def test_draw_sprite_masked_transparent_black(vm: TradAmsVM) -> None:
    """Verify draw_sprite_masked_at_asm treats pen 0 (black) as transparent in Mode 1 VRAM."""
    # Pre-fill screen at (X=10, Y=40) with 0xFF; draw a 1x1 sprite of [0x00] -> must stay 0xFF
    vm.call("cpct_getScreenPtr_asm", de=0xC000, c=10, b=40)
    scr_addr = vm.cpu.hl
    vm.write_u8(scr_addr, 0xAA)

    spr_addr = 0x9000
    vm.write_u8(spr_addr, 0x00)
    vm.call("draw_sprite_masked_at_asm", c=10, b=40, e=1, d=1, hl=spr_addr)
    assert vm.read_u8(scr_addr) == 0xAA

    # Non-zero pixel 0 (0x08) overwrites only pixel 0 of 0xAA -> (0xAA & ~0x88) | 0x08 = 0x2A
    vm.write_u8(spr_addr, 0x08)
    vm.call("draw_sprite_masked_at_asm", c=10, b=40, e=1, d=1, hl=spr_addr)
    assert vm.read_u8(scr_addr) == 0x2A


def test_mask_lut_matches_mode1_formula(vm: TradAmsVM) -> None:
    """Verify init_mask_lut_asm populates the 256-byte Mode 1 transparency LUT at 0x9700."""
    vm.call("init_mask_lut_asm")
    assert vm.read_u8(vm.addr("mask_lut_ready")) == 1
    lut = vm.read_bytes(0x9700, 256)
    for b in range(256):
        expected = (~(b | ((b >> 4) | ((b & 0x0F) << 4)))) & 0xFF
        assert lut[b] == expected, f"LUT mismatch at {b:#04x}"


def test_dirty_groups_skip_special_and_objects_when_clean(vm: TradAmsVM) -> None:
    """Verify clean dirty_groups bits cause draw_special_room_asm and draw_objects_asm to early-exit."""
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.call("draw_special_room_asm")
    vm.call("draw_objects_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0

    t_sr = vm.call("draw_special_room_asm")
    t_obj = vm.call("draw_objects_asm")
    assert t_sr < 100
    assert t_obj < 100

    # Cleaning player at top of store room (Y=42, h=12 -> 42..53? Use Y=40, h=12 -> 40..51)
    player_pos = vm.addr("player_position")
    vm.write_entity(player_pos, x=10, w=4, y=40, h=12, lx=10, ly=40)
    vm.call("clean_last_position_entity", hl=player_pos)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0


def test_dirty_groups_re_marks_when_clean_overlaps_store_item_or_banner(vm: TradAmsVM) -> None:
    """Verify erasing an entity overlapping store banners or items re-sets the corresponding dirty_groups bits."""
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")

    scratch = 0x9600
    # Overlaps store counter bar at (30, 74)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_entity(scratch, x=30, w=4, y=68, h=12)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) != 0

    # Overlaps store item 1 at (22, 92)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_entity(scratch, x=22, w=4, y=92, h=16)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0

    # Overlaps price tag under item 1 at (22, 110)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_entity(scratch, x=22, w=4, y=110, h=8)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0


def test_collision_entities_hit_and_miss(vm: TradAmsVM) -> None:
    """Verify collision_entities_asm returns non-zero on AABB overlap and 0 on separation."""
    ent_a = 0x9000
    ent_b = 0x9010
    # Overlapping boxes: (10, 50, 4x12) vs (12, 56, 4x12)
    vm.write_entity(ent_a, x=10, w=4, y=50, h=12)
    vm.write_entity(ent_b, x=12, w=4, y=56, h=12)
    vm.call("collision_entities_asm", ix=ent_a, iy=ent_b)
    assert vm.cpu.a == 1
    assert vm.cpu.ix == ent_a
    assert vm.cpu.iy == ent_b

    # Non-overlapping boxes: (10, 50, 4x12) vs (20, 50, 4x12)
    vm.write_entity(ent_b, x=20, w=4, y=50, h=12)
    vm.call("collision_entities_asm", ix=ent_a, iy=ent_b)
    assert vm.cpu.a == 0
    assert vm.cpu.ix == ent_a
    assert vm.cpu.iy == ent_b


def test_draw_merged_box_preserves_map_pixels(vm: TradAmsVM) -> None:
    """Verify draw_merged_box_asm only paints background pixels (pen 0) and preserves foreground pens."""
    # Mode 1 byte: pixel 0 occupied (0x88), pixels 1-3 black -> mask = 0x88 | 0x88 = 0x88
    # Wait: ror4(0x88) = 0x88, so pixel 0 keeps 0x88 and pixels 1-3 (0x77) get FX (0xFF) -> 0xFF!
    # With pixel 0 = pen 1 (0x08) + pixels 1-3 black: ror4(0x08)=0x80 -> mask=0x88;
    # ~mask & 0xF2 = 0x77 & 0xF2 = 0x72 -> result = 0x08 | 0x72 = 0x7A (pen 1 untouched!)
    vram = 0xC000
    vm.write_u8(vram, 0x08)
    vm.write_u8(vram + 1, 0x00)
    vm.call("draw_merged_box_asm", de=vram, a=0xF2, c=2, b=1)
    assert vm.read_u8(vram) == 0x7A
    assert vm.read_u8(vram + 1) == 0xF2


def test_progression_milestones_unlock_and_cap(vm: TradAmsVM) -> None:
    """Verify tier level caps (2/4/8/12/16) and check_level_milestone_asm progression."""
    expected_caps = [2, 4, 8, 12, 16]
    for tier, cap in enumerate(expected_caps):
        vm.write_u8(vm.addr("max_unlocked_tier"), tier)
        vm.call("get_max_level_cap_asm")
        assert vm.cpu.a == cap

    vm.write_u8(vm.addr("max_unlocked_tier"), 0)
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 0

    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1

    vm.write_u8(vm.addr("actual_level"), 4)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 2

    vm.write_u8(vm.addr("max_unlocked_tier"), 4)
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 4  # capped at 4


def test_run_victory_preserves_unlocked_tier_across_new_run(vm: TradAmsVM) -> None:
    """Verify initialize_player_asm resets run-scoped shot flags while preserving max_unlocked_tier."""
    vm.write_u8(vm.addr("max_unlocked_tier"), 0)
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1

    vm.call("player_add_shot_flag_asm", a=0x07)
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0x07

    # Start a new run: shot flags reset, unlocked tier persists
    vm.call("initialize_player_asm")
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1



def test_int_to_string_formats_two_digits(vm: TradAmsVM) -> None:
    """Verify int_to_string_asm formats 0..99 into two-byte tile-index strings (27='0')."""
    in_addr = 0x7000
    for val, expected in ((0, (27, 27)), (7, (27, 34)), (42, (31, 29)), (99, (36, 36))):
        vm.write_u8(in_addr, val)
        vm.call("int_to_string_asm", hl=in_addr)
        out_ptr = vm.cpu.hl
        assert (vm.read_u8(out_ptr), vm.read_u8(out_ptr + 1)) == expected


def test_tools_move_entity_safe_and_core_helpers(vm: TradAmsVM) -> None:
    """Verify move_entity_safe_asm, get_indexed_ptr_asm, floor decor overlap, and draw helpers."""
    vm.call("clear_room_obstacles_asm")
    ent = 0x7000
    vm.write_entity(ent, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("move_entity_safe_asm", hl=ent, bc=(2 << 8) | 0)
    assert vm.read_u8(ent) == 38

    # Blocked by obstacle -> reverts to lx=38
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=40, w=4, y=92, h=16)
    vm.write_entity(ent, x=38, w=4, y=92, h=16, lx=38, ly=92)
    vm.call("move_entity_safe_asm", hl=ent, bc=(2 << 8) | 0)
    assert vm.read_u8(ent) == 38

    # get_indexed_ptr_asm (non-carry addition)
    vm.call("get_indexed_ptr_asm", hl=0x7000, a=5)
    assert vm.cpu.hl == 0x7005

    # check_floor_decor_overlap_asm on center CPU chip
    vm.write_entity(ent, x=38, w=4, y=100, h=12)
    vm.call("check_floor_decor_overlap_asm", hl=ent)
    assert vm.cpu.a != 0

    # draw_entity_asm, draw_sprite_at_asm, clear_screen_asm, interruption_function
    vm.call("draw_entity_asm", hl=ent, de=vm.addr("TradamsMina_0"))
    vm.call("draw_sprite_at_asm", hl=vm.addr("TradamsMina_0"), bc=(60 << 8) | 20, de=(8 << 8) | 2)
    vm.call("clear_screen_asm")
    vm.write_u8(vm.addr("raster_zone"), 0)
    vm.call("interruption_function")
    assert vm.read_u8(vm.addr("raster_zone")) == 1


def test_secret_codes_unlock_tiers_and_reject_invalid(vm: TradAmsVM) -> None:
    """Verify apply_secret_code_asm accepts T1R4..T416 tile codes and rejects invalid codes."""
    codes = [
        ([20, 28, 18, 31], 1),  # T1R4
        ([20, 29, 18, 35], 2),  # T2R8
        ([20, 30, 28, 29], 3),  # T312
        ([20, 31, 28, 33], 4),  # T416
    ]
    for buf, expected_tier in codes:
        vm.write_u8(vm.addr("max_unlocked_tier"), 0)
        vm.write_bytes(vm.addr("code_input_buf"), buf)
        vm.call("apply_secret_code_asm")
        assert vm.cpu.a == 1
        assert vm.read_u8(vm.addr("max_unlocked_tier")) == expected_tier

    # Invalid code leaves tier unchanged and returns 0
    vm.write_u8(vm.addr("max_unlocked_tier"), 1)
    vm.write_bytes(vm.addr("code_input_buf"), [1, 1, 1, 1])  # AAAA
    vm.call("apply_secret_code_asm")
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1


def test_fast_erase_and_sprite_blit_exact_vram_match_all_alignments(vm: TradAmsVM) -> None:
    """Verify unrolled VRAM erase/blit (w=2,3,4,6) across all 8 scanline alignments and bank wraps."""
    vm.call("init_mask_lut_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_objects_asm")

    sprite_buf = 0x8E00
    ent_buf = 0x8F00

    # Test widths 2, 3, 4 (fast unrolled) + 6 (fallback), all 8 scanlines, plus right-edge x=75/y=183 wrap
    cases = [(2, 8, 10, 64 + s) for s in range(8)]
    cases += [(3, 12, 20, 64 + s) for s in range(8)]
    cases += [(4, 16, 40, 64 + s) for s in range(8)]
    cases += [(4, 16, 75, 183), (6, 8, 30, 71)]

    for w, h, x, y in cases:
        sprite_data = bytes(((i * 37 + 0x13) & 0xFF) for i in range(w * h))
        vm.write_bytes(sprite_buf, sprite_data)

        # Paint 0xAA sentinel guard around the target box [x-1..x+w+1, y-1..y+h+1]
        for yy in range(y - 1, y + h + 1):
            vm.write_bytes(vm.cpc_vram_addr(x - 1, yy), b"\xAA" * (w + 2))

        t_blit = vm.call(
            "draw_sprite_at_asm",
            bc=(y << 8) | x,
            de=(h << 8) | w,
            hl=sprite_buf,
            ix=0x1357,
            iy=0x2468,
        )
        assert vm.cpu.ix == 0x1357 and vm.cpu.iy == 0x2468
        if (w, h, x, y) == (4, 16, 40, 64):
            assert t_blit < 2_250, f"draw_sprite_at_asm 4x16 too slow: {t_blit}T"

        # Every byte inside [x..x+w, y..y+h) must match sprite_data; sentinels must remain 0xAA
        for row in range(h):
            assert vm.read_bytes(vm.cpc_vram_addr(x, y + row), w) == sprite_data[row * w : (row + 1) * w]
            assert vm.read_u8(vm.cpc_vram_addr(x - 1, y + row)) == 0xAA
            assert vm.read_u8(vm.cpc_vram_addr(x + w, y + row)) == 0xAA
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, y - 1), w + 2) == b"\xAA" * (w + 2)
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, y + h), w + 2) == b"\xAA" * (w + 2)

        # Erase via clean_last_position_entity and verify exact 0x00 + untouched 0xAA sentinels
        vm.write_entity(ent_buf, x=x, w=w, y=y, h=h, lx=x, ly=y)
        t_erase = vm.call("clean_last_position_entity", hl=ent_buf, ix=0xABCD, iy=0xEF01)
        assert vm.cpu.ix == 0xABCD and vm.cpu.iy == 0xEF01
        if (w, h, x, y) == (4, 16, 40, 64):
            assert t_erase < 4_200, f"clean_last_position_entity 4x16 too slow: {t_erase}T"

        for row in range(h):
            assert vm.read_bytes(vm.cpc_vram_addr(x, y + row), w) == b"\x00" * w
            assert vm.read_u8(vm.cpc_vram_addr(x - 1, y + row)) == 0xAA
            assert vm.read_u8(vm.cpc_vram_addr(x + w, y + row)) == 0xAA
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, y - 1), w + 2) == b"\xAA" * (w + 2)
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, y + h), w + 2) == b"\xAA" * (w + 2)


def test_keyboard_function_binds_key_p_and_key_esc_to_pause_bit5(vm: TradAmsVM) -> None:
    """Verify keyboard_function sets action bit 5 for both KEY_P (0x0803) and KEY_ESC (0x0408)."""
    kbd = vm.attach_keyboard()

    # 1. No keys pressed -> actual_action == 0
    kbd.reset()
    vm.call("keyboard_function", ix=0x1234, iy=0x5678)
    assert vm.read_u8(vm.addr("actual_action")) == 0x00
    assert vm.cpu.a == 0x00
    assert vm.cpu.ix == 0x1234 and vm.cpu.iy == 0x5678

    # 2. KEY_P (0x0803) alone -> bit 5 (0x20)
    kbd.reset()
    kbd.press(0x0803)
    vm.call("keyboard_function", ix=0x1234, iy=0x5678)
    assert vm.read_u8(vm.addr("actual_action")) == 0x20
    assert vm.cpu.a == 0x20
    assert vm.cpu.ix == 0x1234 and vm.cpu.iy == 0x5678

    # 3. KEY_ESC (0x0408) alone -> bit 5 (0x20)
    kbd.reset()
    kbd.press(0x0408)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x20

    # 4. Both KEY_P and KEY_ESC pressed -> bit 5 (0x20)
    kbd.reset()
    kbd.press(0x0803)
    kbd.press(0x0408)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x20

    # 5. KEY_P combined with KEY_W (0x0807, bit 1) -> 0x22
    kbd.reset()
    kbd.press(0x0803)
    kbd.press(0x0807)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x22


def test_main_relocates_stack_pointer_to_0xc000(vm: TradAmsVM) -> None:
    """Verify _main starts with ld sp, #0xC000 and relocates SP before calling initialize."""
    main_addr = vm.addr("_main")
    assert vm.read_bytes(main_addr, 3) == bytes([0x31, 0x00, 0xC0])

    # Execute the first instruction of _main from a different SP and confirm SP becomes 0xC000
    vm.cpu.sp = 0x8000
    vm.cpu.pc = main_addr
    vm.cpu.set_breakpoint(main_addr + 3)
    vm.cpu.ticks_to_stop = 100
    vm.cpu.run()
    assert vm.cpu.pc == main_addr + 3
    assert vm.cpu.sp == 0xC000


def test_border_flash_triggers_decrement_to_black_and_reset_on_transitions(vm: TradAmsVM) -> None:
    """Verify border-flash triggers set timer, emit Gate Array colour, and restore black (#0x1410)."""
    ga = vm.attach_gate_array()

    # 1. Player damage trigger (set_damage_cooldown -> red 0x0C, hw byte 0x4C)
    vm.call("set_damage_cooldown")
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 150
    assert vm.read_u8(vm.addr("border_flash_timer")) == 6
    assert vm.read_u8(vm.addr("border_flash_colour")) == 0x0C

    ga.clear()
    for expected_timer in range(5, 0, -1):
        vm.call("update_border_flash_asm")
        assert vm.read_u8(vm.addr("border_flash_timer")) == expected_timer
        assert ga.writes[-1] == (0x10, 0x4C)

    # Expiry frame restores black (#0x1410 -> pen 0x10, hw ink 0x54)
    vm.call("update_border_flash_asm")
    assert vm.read_u8(vm.addr("border_flash_timer")) == 0
    assert vm.read_u8(vm.addr("border_flash_colour")) == 0x14
    assert ga.writes[-1] == (0x10, 0x54)

    # Subsequent idle frame performs no Gate Array writes
    ga.clear()
    vm.call("update_border_flash_asm")
    assert ga.writes == []

    # 2. Overlord enrage trigger (<= 50% HP -> bright red 0x0C, hw byte 0x4C)
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")
    vm.call("get_enemy_skills", c=0)
    skills_ptr = vm.cpu.hl
    max_hp = vm.read_u8(skills_ptr + 3)
    vm.write_u8(skills_ptr + 2, max_hp // 2)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("overlord_enraged")) == 1
    assert vm.read_u8(vm.addr("border_flash_timer")) == 6
    assert vm.read_u8(vm.addr("border_flash_colour")) == 0x0C
    vm.call("update_border_flash_asm")
    assert ga.writes[-1] == (0x10, 0x4C)

    # 3. Room clear trigger (check_room_clear_asm -> green 0x12, hw byte 0x52)
    vm.call("reset_border_flash_asm")
    assert ga.writes[-1] == (0x10, 0x54)
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("border_flash_timer")) == 6
    assert vm.read_u8(vm.addr("border_flash_colour")) == 0x12
    vm.call("update_border_flash_asm")
    assert ga.writes[-1] == (0x10, 0x52)

    # 4. Transition reset (reset_room_state) cancels active flash and restores black (#0x1410)
    ga.clear()
    vm.call("reset_room_state")
    assert vm.read_u8(vm.addr("border_flash_timer")) == 0
    assert vm.read_u8(vm.addr("border_flash_colour")) == 0x14
    assert (0x10, 0x54) in ga.writes


def test_keyboard_function_maps_joy0_inputs_and_preserves_ix_iy(vm: TradAmsVM) -> None:
    """Verify keyboard_function maps CPC Joystick 0 row-9 inputs into actual_action while preserving IX/IY."""
    kbd = vm.attach_keyboard()

    joy0_cases = [
        (0x0109, 0x02),  # Joy0_Up    -> bit 1
        (0x0209, 0x01),  # Joy0_Down  -> bit 0
        (0x0409, 0x08),  # Joy0_Left  -> bit 3
        (0x0809, 0x04),  # Joy0_Right -> bit 2
        (0x1009, 0x10),  # Joy0_Fire1 -> bit 4
        (0x2009, 0x80),  # Joy0_Fire2 -> bit 7
    ]
    for keycode, expected_bit in joy0_cases:
        kbd.reset()
        kbd.press(keycode)
        vm.call("keyboard_function", ix=0x1357, iy=0x2468)
        assert vm.read_u8(vm.addr("actual_action")) == expected_bit
        assert vm.cpu.a == expected_bit
        assert vm.cpu.ix == 0x1357 and vm.cpu.iy == 0x2468

    # Diagonal Joy0 + Fire1 + keyboard Mine (KEY_E 0x0407, bit 6) OR together cleanly
    kbd.reset()
    kbd.press(0x0809)  # Joy0_Right -> bit 2 (0x04)
    kbd.press(0x0209)  # Joy0_Down  -> bit 0 (0x01)
    kbd.press(0x1009)  # Joy0_Fire1 -> bit 4 (0x10)
    kbd.press(0x0407)  # KEY_E      -> bit 6 (0x40)
    vm.call("keyboard_function", ix=0xABCD, iy=0xEF01)
    assert vm.read_u8(vm.addr("actual_action")) == (0x04 | 0x01 | 0x10 | 0x40)
    assert vm.cpu.ix == 0xABCD and vm.cpu.iy == 0xEF01


def test_keyboard_function_all_bindings_flags_and_tstate_budget(vm: TradAmsVM) -> None:
    """Verify all 16 bound inputs, multi-key/Joy0 masks, Z/NZ flags, IX/IY, and post-scan T-state budget."""
    kbd = vm.attach_keyboard()

    # 1. Idle frame: actual_action == 0, A == C == 0, Z flag set (F & 0x40), IX/IY preserved
    kbd.reset()
    t_scan = vm.call("cpct_scanKeyboard_asm")
    t_idle = vm.call("keyboard_function", ix=0x1357, iy=0x2468)
    assert vm.read_u8(vm.addr("actual_action")) == 0x00
    assert vm.cpu.a == 0x00 and vm.cpu.c == 0x00
    assert (vm.cpu.f & 0x40) != 0, "Expected Z flag set when no bound key is pressed"
    assert vm.cpu.ix == 0x1357 and vm.cpu.iy == 0x2468
    assert vm.read_u8(vm.addr("audio_muted")) == 0
    assert vm.read_u8(vm.addr("key_m_prev")) == 0

    # 2. All 15 action-mapped inputs individually
    action_bindings = [
        (0x0803, 0x20),  # KEY_P      (row 3, bit 3) -> bit 5
        (0x8005, 0x10),  # KEY_SPACE  (row 5, bit 7) -> bit 4
        (0x0407, 0x40),  # KEY_E      (row 7, bit 2) -> bit 6
        (0x0807, 0x02),  # KEY_W      (row 7, bit 3) -> bit 1
        (0x1007, 0x01),  # KEY_S      (row 7, bit 4) -> bit 0
        (0x2007, 0x04),  # KEY_D      (row 7, bit 5) -> bit 2
        (0x0408, 0x20),  # KEY_ESC    (row 8, bit 2) -> bit 5
        (0x0808, 0x80),  # KEY_Q      (row 8, bit 3) -> bit 7
        (0x2008, 0x08),  # KEY_A      (row 8, bit 5) -> bit 3
        (0x0109, 0x02),  # Joy0_Up    (row 9, bit 0) -> bit 1
        (0x0209, 0x01),  # Joy0_Down  (row 9, bit 1) -> bit 0
        (0x0409, 0x08),  # Joy0_Left  (row 9, bit 2) -> bit 3
        (0x0809, 0x04),  # Joy0_Right (row 9, bit 3) -> bit 2
        (0x1009, 0x10),  # Joy0_Fire1 (row 9, bit 4) -> bit 4
        (0x2009, 0x80),  # Joy0_Fire2 (row 9, bit 5) -> bit 7
    ]
    for keycode, expected_mask in action_bindings:
        kbd.reset()
        kbd.press(keycode)
        vm.call("keyboard_function", ix=0xBEEF, iy=0xCAFE)
        assert vm.read_u8(vm.addr("actual_action")) == expected_mask, (
            f"Keycode 0x{keycode:04X}: expected 0x{expected_mask:02X}, got 0x{vm.read_u8(vm.addr('actual_action')):02X}"
        )
        assert vm.cpu.a == expected_mask and vm.cpu.c == expected_mask
        assert (vm.cpu.f & 0x40) == 0, f"Expected NZ flag for keycode 0x{keycode:04X}"
        assert vm.cpu.ix == 0xBEEF and vm.cpu.iy == 0xCAFE
        assert vm.read_u8(vm.addr("audio_muted")) == 0

    # 3. 16th bound input: KEY_M (0x4004) toggles audio_muted without setting actual_action
    kbd.reset()
    kbd.press(0x4004)
    vm.call("keyboard_function", ix=0x1111, iy=0x2222)
    assert vm.read_u8(vm.addr("actual_action")) == 0x00
    assert vm.cpu.a == 0x00 and vm.cpu.c == 0x00
    assert (vm.cpu.f & 0x40) != 0
    assert vm.read_u8(vm.addr("audio_muted")) == 1
    assert vm.read_u8(vm.addr("key_m_prev")) == 1
    assert vm.cpu.ix == 0x1111 and vm.cpu.iy == 0x2222

    # Release KEY_M to reset key_m_prev
    kbd.reset()
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 1
    assert vm.read_u8(vm.addr("key_m_prev")) == 0

    # 4. Unbound keys across all rows must not set any action bit or toggle audio_muted
    kbd.reset()
    kbd.matrix[0] = 0x00
    kbd.matrix[1] = 0x00
    kbd.matrix[2] = 0x00
    kbd.matrix[3] = 0x08  # all bits pressed except bit 3 (KEY_P)
    kbd.matrix[4] = 0x40  # all bits pressed except bit 6 (KEY_M)
    kbd.matrix[5] = 0x80  # all bits pressed except bit 7 (KEY_SPACE)
    kbd.matrix[6] = 0x00
    kbd.matrix[7] = 0x3C  # all bits pressed except bits 2..5 (E/W/S/D)
    kbd.matrix[8] = 0x2C  # all bits pressed except bits 2,3,5 (ESC/Q/A)
    kbd.matrix[9] = 0x3F  # all bits pressed except bits 0..5 (Joy0)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x00
    assert (vm.cpu.f & 0x40) != 0
    assert vm.read_u8(vm.addr("audio_muted")) == 1

    # 5. Combined multi-key + Joy0 masks OR cleanly (overlapping keyboard + Joy0 + pause aliases)
    kbd.reset()
    kbd.press(0x0803, 0x0408, 0x0807, 0x0109, 0x2008, 0x0409, 0x1009, 0x0808)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == (0x20 | 0x02 | 0x08 | 0x10 | 0x80)
    assert (vm.cpu.f & 0x40) == 0

    # 6. All 16 bound inputs pressed simultaneously -> 0xFF, audio_muted toggles 1 -> 0, tight T-state budget
    kbd.reset()
    for kc, _ in action_bindings:
        kbd.press(kc)
    kbd.press(0x4004)
    t_all = vm.call("keyboard_function", ix=0xABCD, iy=0xEF01)
    assert vm.read_u8(vm.addr("actual_action")) == 0xFF
    assert vm.cpu.a == 0xFF and vm.cpu.c == 0xFF
    assert (vm.cpu.f & 0x40) == 0
    assert vm.read_u8(vm.addr("audio_muted")) == 0
    assert vm.cpu.ix == 0xABCD and vm.cpu.iy == 0xEF01

    post_scan_idle = t_idle - t_scan
    post_scan_all = t_all - t_scan
    assert post_scan_idle < 520, f"Idle post-scan overhead too high: {post_scan_idle} T-states"
    assert post_scan_all < 960, f"All-pressed post-scan overhead too high: {post_scan_all} T-states"


def test_keyboard_function_polls_cpc_cursor_keys_into_aim_action(vm: TradAmsVM) -> None:
    """Verify keyboard_function maps the 4 CPC cursor keys into aim_action without mutating actual_action."""
    kbd = vm.attach_keyboard()

    cursor_cases = [
        (0x0400, 0x01),  # Key_CursorDown  -> bit 0
        (0x0100, 0x02),  # Key_CursorUp    -> bit 1
        (0x0200, 0x04),  # Key_CursorRight -> bit 2
        (0x0101, 0x08),  # Key_CursorLeft  -> bit 3
    ]
    for keycode, expected_aim in cursor_cases:
        kbd.reset()
        kbd.press(keycode)
        vm.call("keyboard_function", ix=0x1122, iy=0x3344)
        assert vm.read_u8(vm.addr("aim_action")) == expected_aim
        assert vm.read_u8(vm.addr("actual_action")) == 0x00
        assert vm.cpu.a == 0x00
        assert vm.cpu.ix == 0x1122 and vm.cpu.iy == 0x3344

    # Simultaneous WASD movement (KEY_A = 0x2008, bit 3) + Key_CursorRight (0x0200, bit 2)
    kbd.reset()
    kbd.press(0x2008, 0x0200)  # KEY_A + Key_CursorRight
    vm.call("keyboard_function", ix=0x5566, iy=0x7788)
    assert vm.read_u8(vm.addr("actual_action")) == 0x08
    assert vm.read_u8(vm.addr("aim_action")) == 0x04
    assert vm.cpu.a == 0x08
    assert vm.cpu.ix == 0x5566 and vm.cpu.iy == 0x7788


def test_main_menu_and_game_over_advance_on_joy0_fire_with_debounce(vm: TradAmsVM) -> None:
    """Verify main_menu and game_over_bucle debounce held Joy0_Fire1/Fire2 and advance with rows 0..8 idle."""
    for entry_symbol, fire_keycode in (
        ("main_menu", 0x1009),        # Joy0_Fire1
        ("game_over_bucle", 0x1009),  # Joy0_Fire1
        ("main_menu", 0x2009),        # Joy0_Fire2
        ("game_over_bucle", 0x2009),  # Joy0_Fire2
    ):
        vsync_ticks = 0

        # Scripted frames across VSYNC ticks (rows 0..8 remain 0xFF throughout):
        #   ticks 1..3: Fire held on entry (must wait in release1 debounce)
        #   ticks 4..5: Fire released (enters wait-for-press)
        #   ticks 6..7: Fire pressed (triggers start/restart, enters release2 debounce)
        #   ticks 8+  : Fire released (exits menu / game-over loop)
        def handle_vsync(kbd: CPCKeyboardMatrix, code: int = fire_keycode) -> None:
            nonlocal vsync_ticks
            vsync_ticks += 1
            kbd.reset()
            if vsync_ticks in (1, 2, 3, 6, 7):
                kbd.press(code)

        kbd = vm.attach_keyboard(on_vsync=handle_vsync)
        vm.call(entry_symbol, max_ticks=5_000_000)

        # Must have waited through initial held-fire debounce, press, and post-press release
        assert vsync_ticks >= 8, (
            f"{entry_symbol} returned too early on 0x{fire_keycode:04X} (ticks={vsync_ticks})"
        )
        # Rows 0..8 were never pressed
        assert kbd.matrix[:9] == [0xFF] * 9


def test_clear_screen_fast_vram_wipe_preserves_dirty_flags(vm: TradAmsVM) -> None:
    """Verify clear_screen_asm zeroes 0xC000..0xFFFF fast without mutating dirty_groups or floor_heal_needed."""
    vm.write_bytes(0xC000, b"\xA5" * 0x4000)
    vm.write_u8(vm.addr("dirty_groups"), 0x05)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x12)

    ticks = vm.call("clear_screen_asm")
    assert ticks < 400_000, f"clear_screen_asm too slow: {ticks} T-states"
    assert vm.read_bytes(0xC000, 0x4000) == b"\x00" * 0x4000
    assert vm.read_u8(vm.addr("dirty_groups")) == 0x05
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0x12


def test_tier_just_unlocked_tracks_only_tier_increment(vm: TradAmsVM) -> None:
    """Verify check_level_milestone_asm sets tier_just_unlocked=1 only when max_unlocked_tier increments."""
    # Milestone not reached -> 0
    vm.write_u8(vm.addr("max_unlocked_tier"), 0)
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("tier_just_unlocked"), 1)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("tier_just_unlocked")) == 0

    # Milestone reached and tier increments 0 -> 1 -> tier_just_unlocked = 1
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1
    assert vm.read_u8(vm.addr("tier_just_unlocked")) == 1

    # Already at max tier 4, reaching level 16 -> milestone reached, but tier_just_unlocked = 0
    vm.write_u8(vm.addr("max_unlocked_tier"), 4)
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.write_u8(vm.addr("tier_just_unlocked"), 1)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 4
    assert vm.read_u8(vm.addr("tier_just_unlocked")) == 0


def test_mark_special_dirty_covers_lower_spikes_and_plates(vm: TradAmsVM) -> None:
    """Verify mark_special_dirty_if_overlap_aabb_asm sets dirty_groups bit 0 for Y=124..148."""
    # Puzzle room (plates at Y=64 and Y=140)
    vm.write_u8(vm.addr("sr_mode"), 1)
    for ly in (124, 136, 140, 148):
        vm.write_u8(vm.addr("dirty_groups"), 0)
        vm.call("mark_special_dirty_if_overlap_aabb_asm", c=ly, b=(ly + 12) & 0xFF)
        assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) != 0, (
            f"Expected dirty_groups bit 0 set for puzzle plate/hazard at ly={ly}"
        )

    # Below lower cutoff (ly >= 156) and above upper cutoff (ly + h <= 52) remain clean
    for ly in (40, 156):
        vm.write_u8(vm.addr("dirty_groups"), 0)
        vm.call("mark_special_dirty_if_overlap_aabb_asm", c=ly, b=(ly + 12) & 0xFF)
        assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0, (
            f"Expected dirty_groups bit 0 clean outside hazard zone at ly={ly}"
        )

    # Floor spikes in CONNECTOR_ROOM (level >= 3, sr_mode == 0)
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM
    vm.call("setup_room_spikes_asm")
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    for ly in (124, 136, 148):
        vm.write_u8(vm.addr("dirty_groups"), 0)
        vm.call("mark_special_dirty_if_overlap_aabb_asm", c=ly, b=(ly + 12) & 0xFF)
        assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) != 0, (
            f"Expected dirty_groups bit 0 set for floor spikes at ly={ly}"
        )


def test_pause_restore_heals_floor_art_under_pause_overlay(vm: TradAmsVM) -> None:
    """Verify pause_restore_room_asm heals top PCB trace and center emblem erased by clear_pause_screen."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM (CPU socket emblem at X=37..42, Y=100..111)
    vm.write_u8(vm.addr("set_stairs"), 0)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 0)
    vm.call("clear_screen_asm")
    vm.call("draw_room_floor_art")

    # Sanity check: top vertical PCB trace (X=39, Y=46..59) and center emblem (X=37..42, Y=100..111) drawn
    assert vm.read_box_nonzero_count(39, 46, 1, 14) > 0
    assert vm.read_box_nonzero_count(37, 100, 6, 12) > 0

    # Drawing and clearing the pause overlay alone punches black holes through both regions
    vm.call("draw_pause_screen")
    vm.call("clear_pause_screen")
    assert vm.read_box_nonzero_count(39, 46, 1, 6) == 0
    assert vm.read_box_nonzero_count(37, 100, 6, 12) == 0

    # Full unpause restore heals floor art via floor_heal_needed = 0x7F + redraw_room_floor_art_asm
    # and runs draw_special_room_asm immediately (clearing dirty_groups bit 0)
    vm.call("draw_pause_screen")
    vm.call("pause_restore_room_asm")
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0
    assert vm.read_box_nonzero_count(39, 46, 1, 14) > 0
    assert vm.read_box_nonzero_count(37, 100, 6, 12) > 0


def test_mark_all_mines_dirty_early_exit_and_selective_marking(vm: TradAmsVM) -> None:
    """Verify mark_all_mines_dirty_asm early-exits when idle and marks only active mine slots."""
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")

    # Idle early-exit: zero active mines -> fast return and dirty mask stays 0
    t_idle = vm.call("mark_all_mines_dirty_asm")
    assert t_idle < 100, f"mark_all_mines_dirty_asm idle early-exit too slow: {t_idle}T"
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0

    # Mix of an enemy bullet (slot 0, type=1, vx=2) and an enemy mine (slot 1, type=2, dirty=0)
    shooter = 0xBC00
    vm.write_entity(shooter, x=30, w=4, y=80, h=16, lx=30, ly=80)
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=2)  # direction RIGHT -> 1(ix) = vx = 2
    miner = 0xBC10
    vm.write_entity(miner, x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.call("spawn_enemy_mine_asm", iy=miner)

    hz = vm.addr("enemy_hazards")
    assert vm.read_u8(hz + 0) == 1
    assert vm.read_u8(hz + 1) == 2
    assert vm.read_u8(hz + 10) == 2
    vm.write_u8(hz + 11, 0)  # simulate already-drawn enemy mine

    # Also spawn one player mine and clear its dirty mask
    vm.write_entity(vm.addr("player_position"), x=32, w=4, y=110, h=16, lx=32, ly=110)
    vm.call("spawn_player_mine_asm")
    vm.write_u8(vm.addr("player_mine_dirty_mask"), 0)

    vm.call("mark_all_mines_dirty_asm")

    # Enemy bullet vx must remain untouched; enemy mine dirty byte set to 1; inactive slot untouched
    assert vm.read_u8(hz + 1) == 2
    assert vm.read_u8(hz + 11) == 1
    assert vm.read_u8(hz + 21) == 0
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0x07


def test_pause_restore_repaints_active_player_and_enemy_mines(vm: TradAmsVM) -> None:
    """Verify active player and enemy mines inside pause overlay bounds survive pause/resume."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM
    vm.write_u8(vm.addr("set_stairs"), 0)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 0)
    vm.call("clear_screen_asm")

    # Spawn a player mine inside X=24..55, Y=58..171 (mine at X=31, Y=114)
    vm.write_entity(vm.addr("player_position"), x=30, w=4, y=110, h=16, lx=30, ly=110)
    vm.call("spawn_player_mine_asm")
    pm = vm.addr("player_mines")
    pm_x, pm_y = vm.read_u8(pm + 2), vm.read_u8(pm + 5)
    assert 24 <= pm_x <= 53 and 58 <= pm_y <= 163

    # Move player away so player sprite does not cover the mine
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=140, h=16, lx=12, ly=140)

    # Spawn an enemy mine inside X=24..55, Y=58..171 (mine at X=44, Y=120)
    miner = 0xBC00
    vm.write_entity(miner, x=44, w=4, y=120, h=16, lx=44, ly=120)
    vm.call("spawn_enemy_mine_asm", iy=miner)
    hz = vm.addr("enemy_hazards")
    em_x, em_y = vm.read_u8(hz + 4), vm.read_u8(hz + 7)
    assert 24 <= em_x <= 53 and 58 <= em_y <= 163

    # Initial draw clears both dirty flags (simulating steady-state gameplay before pausing)
    vm.call("draw_player_mines_asm")
    vm.call("draw_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0
    assert vm.read_u8(hz + 1) == 0
    assert vm.read_box_nonzero_count(pm_x, pm_y, 2, 8) > 0
    assert vm.read_box_nonzero_count(em_x, em_y, 2, 8) > 0

    # Pause and resume: clear_pause_screen blanks X=24..55, Y=58..171; restore must repaint both mines
    vm.call("draw_pause_screen")
    vm.call("pause_restore_room_asm")
    assert vm.read_box_nonzero_count(pm_x, pm_y, 2, 8) > 0, "Player mine missing after pause restore"
    assert vm.read_box_nonzero_count(em_x, em_y, 2, 8) > 0, "Enemy mine missing after pause restore"
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0
    assert vm.read_u8(hz + 1) == 0

    # Also verify an overlapping enemy does not obscure the mine (draw_front_mines_asm runs after draw_all_enemies_asm)
    vm.call("init_mask_lut_asm")
    mask_lut = vm.read_bytes(0x9700, 256)
    solid_enemy_spr = 0xBC20
    vm.write_bytes(solid_enemy_spr, b"\xFF" * (4 * 16))
    vm.call("set_enemy_skills", bc=0)
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, (solid_enemy_spr >> 8) & 0xFF, solid_enemy_spr & 0xFF, 1, 0],
    )
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=30, w=4, y=104, h=16, lx=30, ly=104)  # overlaps mine at (31, 114)
    vm.call("rebuild_active_enemies_asm")
    vm.call("draw_pause_screen")
    vm.call("pause_restore_room_asm")
    mine_sprite = vm.read_bytes(vm.addr("TradamsMina_0"), 16)
    for row in range(6):  # rows 0..5 (Y=114..119) overlap the enemy (Y=104..119)
        vram_row = vm.read_bytes(vm.cpc_vram_addr(pm_x, pm_y + row), 2)
        for col in range(2):
            sb = mine_sprite[row * 2 + col]
            expected = (0xFF & mask_lut[sb]) | sb
            assert vram_row[col] == expected, (
                f"Mine pixel at row={row}, col={col} not painted in front of enemy "
                f"(got 0x{vram_row[col]:02X}, expected 0x{expected:02X})"
            )


def test_pause_restore_repaints_special_room_props_and_spikes(vm: TradAmsVM) -> None:
    """Verify pause_restore_room_asm immediately restores special room props and floor spikes."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.write_u8(vm.addr("set_stairs"), 0)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 0)
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=140, h=16, lx=12, ly=140)

    # 1. Temple room (sr_mode = 2): altar sprite at (38, 92, 4, 12) + label at (36, 82)
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("actual_room") + 2, 1)
    vm.write_u8(vm.addr("sr_mode"), 2)
    vm.call("clear_screen_asm")
    vm.call("draw_pause_screen")
    vm.call("pause_restore_room_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0
    assert vm.read_box_nonzero_count(38, 92, 4, 12) > 0, "Temple altar missing after pause restore"
    assert vm.read_box_nonzero_count(36, 82, 8, 6) > 0, "Temple label missing after pause restore"

    # 2. Bet room (sr_mode = 3): framed pad at (38, 92, 4, 12) + label at (36, 82)
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("sr_mode"), 3)
    vm.call("clear_screen_asm")
    vm.call("draw_pause_screen")
    vm.call("pause_restore_room_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0
    assert vm.read_box_nonzero_count(38, 92, 4, 12) > 0, "Bet pad missing after pause restore"

    # 3. Level 3+ floor spikes in CONNECTOR_ROOM (sr_mode = 0)
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM
    vm.call("setup_room_spikes_asm")
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    vm.call("clear_screen_asm")
    vm.call("draw_pause_screen")
    vm.call("pause_restore_room_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0
    # Verify at least one of the SAFE_SPIKE_SLOTS drew non-zero pixels
    spike_slots = [(16, 68), (60, 68), (16, 136), (60, 136), (28, 84), (48, 84), (28, 124), (48, 124)]
    assert any(vm.read_box_nonzero_count(sx, sy, 4, 12) > 0 for sx, sy in spike_slots), (
        "Floor spikes missing after pause restore"
    )


def test_fast_masked_sprite_blit_exact_vram_all_widths(vm: TradAmsVM) -> None:
    """Verify masked Mode-1 blit (w=2,3,4,6) preserves ink-0 transparency, sentinels, and fast budgets."""
    vm.call("init_mask_lut_asm")
    mask_lut = vm.read_bytes(0x9700, 256)
    sprite_buf = 0x8E00

    cases = [(2, 8, 10, 64 + s) for s in range(8)]
    cases += [(3, 12, 20, 64 + s) for s in range(8)]
    cases += [(4, 16, 40, 64 + s) for s in range(8)]
    cases += [(4, 16, 75, 183), (6, 8, 30, 71)]

    for w, h, x, y in cases:
        # Mix 0x00 transparent bytes with non-zero Mode-1 pixel patterns
        sprite_data = bytes(0x00 if (i % 3 == 0) else ((i * 53 + 0x11) & 0xFF) for i in range(w * h))
        vm.write_bytes(sprite_buf, sprite_data)

        for yy in range(y - 1, y + h + 1):
            vm.write_bytes(vm.cpc_vram_addr(x - 1, yy), b"\xAA" + b"\x55" * w + b"\xAA")
        vm.write_bytes(vm.cpc_vram_addr(x - 1, y - 1), b"\xAA" * (w + 2))
        vm.write_bytes(vm.cpc_vram_addr(x - 1, y + h), b"\xAA" * (w + 2))

        t_masked = vm.call(
            "draw_sprite_masked_at_asm",
            bc=(y << 8) | x,
            de=(h << 8) | w,
            hl=sprite_buf,
            ix=0x1111,
            iy=0x2222,
        )
        assert vm.cpu.ix == 0x1111 and vm.cpu.iy == 0x2222
        if (w, h, x, y) == (3, 12, 20, 64):
            assert t_masked < 3_500, f"draw_sprite_masked_at_asm 3x12 too slow: {t_masked}T"
        if (w, h, x, y) == (4, 16, 40, 64):
            assert t_masked < 4_950, f"draw_sprite_masked_at_asm 4x16 too slow: {t_masked}T"

        for row in range(h):
            actual_row = vm.read_bytes(vm.cpc_vram_addr(x, y + row), w)
            for col in range(w):
                sb = sprite_data[row * w + col]
                expected_b = (0x55 & mask_lut[sb]) | sb
                assert actual_row[col] == expected_b
            assert vm.read_u8(vm.cpc_vram_addr(x - 1, y + row)) == 0xAA
            assert vm.read_u8(vm.cpc_vram_addr(x + w, y + row)) == 0xAA
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, y - 1), w + 2) == b"\xAA" * (w + 2)
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, y + h), w + 2) == b"\xAA" * (w + 2)


def _run_pause_script(vm: TradAmsVM, key_schedule: dict[int, list[int]]) -> tuple[int, int]:
    """Run pause_bucle with a per-VSYNC-tick scripted CPC keyboard matrix; return (A, vsync_ticks)."""
    vsync_ticks = 0

    def handle_vsync(kbd: CPCKeyboardMatrix) -> None:
        nonlocal vsync_ticks
        vsync_ticks += 1
        kbd.reset()
        kbd.press(*key_schedule.get(vsync_ticks, ()))

    vm.attach_keyboard(on_vsync=handle_vsync)
    vm.call("pause_bucle", max_ticks=10_000_000)
    return vm.cpu.a, vsync_ticks


def test_pause_bucle_resume_cancel_confirm_and_mute_toggle() -> None:
    """Verify pause_bucle handles P/ESC resume, R/X confirmation, N/ESC cancel, and M mute toggle."""
    KEY_P = 0x0803
    KEY_ESC = 0x0408
    KEY_R = 0x0406
    KEY_X = 0x8007
    KEY_Y = 0x0805
    KEY_N = 0x4005
    KEY_M = 0x4004

    # 1. Resume via P (held on entry -> released -> pressed -> released) -> A = 0
    vm1 = TradAmsVM()
    vm1.call("initialize_player_asm")
    ret_a, ticks = _run_pause_script(vm1, {1: [KEY_P], 2: [KEY_P], 5: [KEY_P]})
    assert ret_a == 0
    assert ticks >= 6
    assert vm1.read_u8(vm1.addr("music_pause_duck")) == 0

    # 2. Press R -> cancel with N -> press R -> cancel with ESC -> resume with P -> A = 0
    vm2 = TradAmsVM()
    vm2.call("initialize_player_asm")
    ret_a, ticks = _run_pause_script(
        vm2,
        {
            1: [KEY_P],      # Initial pause key held
            4: [KEY_R],      # Trigger restart confirmation
            8: [KEY_N],      # Cancel with N
            13: [KEY_R],     # Trigger restart confirmation again
            17: [KEY_ESC],   # Cancel with ESC (must NOT resume)
            22: [KEY_P],     # Now resume cleanly with P
        },
    )
    assert ret_a == 0
    assert ticks >= 23
    assert vm2.read_u8(vm2.addr("music_pause_duck")) == 0

    # 3. Confirmed restart: R -> Y -> returns A = 1, keeps music_pause_duck until teardown
    vm3 = TradAmsVM()
    vm3.call("initialize_player_asm")
    ret_a, ticks = _run_pause_script(vm3, {1: [KEY_P], 4: [KEY_R], 8: [KEY_Y]})
    assert ret_a == 1
    assert ticks >= 9
    assert vm3.read_u8(vm3.addr("music_pause_duck")) == 6

    # 4. Confirmed title exit: X -> Y -> returns A = 2, keeps music_pause_duck until teardown
    vm4 = TradAmsVM()
    vm4.call("initialize_player_asm")
    ret_a, ticks = _run_pause_script(vm4, {1: [KEY_P], 4: [KEY_X], 8: [KEY_Y]})
    assert ret_a == 2
    assert ticks >= 9
    assert vm4.read_u8(vm4.addr("music_pause_duck")) == 6

    # 5. Pressing M while paused toggles audio_muted, refreshes row-1 M badge, and renders row-2 banner
    vm5 = TradAmsVM()
    vm5.call("initialize_player_asm")
    vm5.call("initialize_player_hud_asm")
    vm5.call("draw_player_hud_asm")
    vm5.write_u8(vm5.addr("audio_muted"), 0)
    vm5.write_u8(vm5.addr("key_m_prev"), 0)
    vm5.write_u8(vm5.addr("audio_mute_hud_pending"), 0)
    assert vm5.read_u8(vm5.addr("hud_last_audio_muted")) == 0
    assert vm5.read_box_nonzero_count(48, 0, 1, 8) == 0
    assert vm5.read_box_nonzero_count(30, 12, 20, 6) == 0
    ret_a, ticks = _run_pause_script(vm5, {1: [KEY_P], 4: [KEY_M], 8: [KEY_P]})
    assert ret_a == 0
    assert vm5.read_u8(vm5.addr("audio_muted")) == 1
    assert vm5.read_u8(vm5.addr("audio_mute_hud_pending")) == 0
    assert vm5.read_u8(vm5.addr("hud_last_audio_muted")) == 1
    assert vm5.read_u8(vm5.addr("hud_msg_timer")) > 0
    assert vm5.read_box_nonzero_count(48, 1, 1, 6) > 0
    assert vm5.read_box_nonzero_count(30, 12, 20, 6) > 0


def test_main_menu_ignores_key_m_until_another_key_or_joy0_fire_starts() -> None:
    """Verify main_menu filters Key_M (0x4004) in menu_bucle until another key or Joy0 fire starts."""
    KEY_M = 0x4004
    KEY_SPACE = 0x8005
    JOY0_FIRE1 = 0x1009

    for start_keycode in (KEY_SPACE, JOY0_FIRE1):
        vm_run = TradAmsVM()
        vsync_ticks = 0

        # Scripted frames across VSYNC ticks:
        #   ticks 1..2: idle (exits _mm_wait_release1, enters menu_bucle)
        #   ticks 3..5: Key_M held (must stay inside menu_bucle)
        #   ticks 6..7: Key_M released
        #   ticks 8..9: Key_M pressed again (must still stay inside menu_bucle)
        #   tick 10:    Key_M released
        #   ticks 11..12: start key/fire pressed (starts Level 1 -> _mm_wait_release2)
        #   ticks 13+:  all released (returns from main_menu)
        def handle_vsync(kbd: CPCKeyboardMatrix, code: int = start_keycode) -> None:
            nonlocal vsync_ticks
            vsync_ticks += 1
            kbd.reset()
            if vsync_ticks in (3, 4, 5, 8, 9):
                kbd.press(KEY_M)
            elif vsync_ticks in (11, 12):
                kbd.press(code)

        vm_run.attach_keyboard(on_vsync=handle_vsync)
        vm_run.call("main_menu", max_ticks=5_000_000)

        assert vsync_ticks >= 13, (
            f"main_menu exited early during Key_M before 0x{start_keycode:04X} (ticks={vsync_ticks})"
        )


def test_pause_restart_and_title_exit_transitions_preserve_max_unlocked_tier(vm: TradAmsVM) -> None:
    """Verify pause_restart_prepare_asm and pause_exit_to_title_asm reset run state and keep max_unlocked_tier."""
    # 1. Restart preparation (A = 1 path)
    ga = vm.attach_gate_array()
    vm.call("initialize_player_asm")
    init_life = vm.read_u8(vm.addr("player_life"))
    vm.write_u8(vm.addr("max_unlocked_tier"), 3)
    vm.write_u8(vm.addr("actual_level"), 6)
    vm.write_u8(vm.addr("change_level"), 1)
    vm.write_u8(vm.addr("music_pause_duck"), 6)
    vm.write_u8(vm.addr("SEED"), 0x42)
    vm.write_u8(vm.addr("player_life"), 1)
    vm.call("player_add_shot_flag_asm", a=0x07)
    ga.clear()

    vm.call("pause_restart_prepare_asm")
    assert vm.read_u8(vm.addr("music_pause_duck")) == 0
    assert vm.read_u8(vm.addr("actual_level")) == 0
    assert vm.read_u8(vm.addr("change_level")) == 0
    assert vm.read_u8(vm.addr("SEED")) != 0x42
    assert vm.read_u8(vm.addr("player_life")) == init_life
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 3
    # palette_GREEN inks written: (0, 0x54), (1, 0x44), (2, 0x52), (3, 0x40)
    for pen, hw_color in ((0, 0x54), (1, 0x44), (2, 0x52), (3, 0x40)):
        assert (pen, hw_color) in ga.writes

    # 2. Title exit preparation (A = 2 path)
    vm2 = TradAmsVM()
    ga2 = vm2.attach_gate_array()
    vm2.write_u8(vm2.addr("max_unlocked_tier"), 4)
    vm2.write_u8(vm2.addr("actual_level"), 9)
    vm2.write_u8(vm2.addr("change_level"), 1)
    vm2.write_u8(vm2.addr("music_pause_duck"), 6)
    vm2.write_bytes(0xC000, b"\x55" * 0x4000)

    vm2.call("pause_exit_to_title_asm")
    assert vm2.read_u8(vm2.addr("music_pause_duck")) == 0
    assert vm2.read_u8(vm2.addr("actual_level")) == 0
    assert vm2.read_u8(vm2.addr("change_level")) == 0
    assert vm2.read_u8(vm2.addr("max_unlocked_tier")) == 4
    assert vm2.read_bytes(0xC000, 0x4000) == b"\x00" * 0x4000
    for pen, hw_color in ((0, 0x54), (1, 0x44), (2, 0x52), (3, 0x40)):
        assert (pen, hw_color) in ga2.writes


def test_pause_teardown_stops_music_stingers_and_active_sfx(vm: TradAmsVM) -> None:
    """Verify pause_restart_prepare_asm and pause_exit_to_title_asm stop music/stingers and active SFX."""
    # 1. Pause restart (pause_restart_prepare_asm): active room music + active SFX + ducked
    vm.call("initialize_player_asm")
    vm.call("music_set_theme_asm", a=2)
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 1
    vm.call("sfx_play_id_asm", a=2)
    assert vm.read_u8(vm.addr("sfx_active")) == 2
    vm.write_u8(vm.addr("music_pause_duck"), 6)

    vm.call("pause_restart_prepare_asm")
    assert vm.read_u8(vm.addr("music_theme")) == 0xFF
    assert vm.read_u8(vm.addr("music_on")) == 2
    assert vm.read_u8(vm.addr("music_pause_duck")) == 0

    writes = vm.attach_ay_capture()
    vm.call("music_update_asm")
    vm.call("sfx_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 0
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("sfx_prio")) == 0
    assert (8, 0) in writes
    assert (9, 0) in writes
    assert (10, 0) in writes

    # 2. Quick-retry after Game Over (4) or Victory (5) stinger: stinger is silenced before transition
    for stinger in (4, 5):
        vm_st = TradAmsVM()
        vm_st.call("initialize_player_asm")
        vm_st.call("music_set_theme_asm", a=stinger)
        vm_st.call("music_update_asm")
        assert vm_st.read_u8(vm_st.addr("music_on")) == 1

        vm_st.call("pause_restart_prepare_asm")
        assert vm_st.read_u8(vm_st.addr("music_theme")) == 0xFF
        assert vm_st.read_u8(vm_st.addr("music_on")) == 2
        assert vm_st.read_u8(vm_st.addr("music_pause_duck")) == 0

        st_writes = vm_st.attach_ay_capture()
        vm_st.call("music_update_asm")
        assert vm_st.read_u8(vm_st.addr("music_on")) == 0
        assert (9, 0) in st_writes
        assert (10, 0) in st_writes

    # 3. Pause exit to title (pause_exit_to_title_asm): silences music/SFX and allows Title theme 3 to start
    vm_title = TradAmsVM()
    vm_title.call("music_set_theme_asm", a=0)
    vm_title.call("music_update_asm")
    vm_title.call("sfx_play_id_asm", a=8)
    vm_title.write_u8(vm_title.addr("music_pause_duck"), 6)

    vm_title.call("pause_exit_to_title_asm")
    assert vm_title.read_u8(vm_title.addr("music_theme")) == 0xFF
    assert vm_title.read_u8(vm_title.addr("music_on")) == 2
    assert vm_title.read_u8(vm_title.addr("music_pause_duck")) == 0

    title_writes = vm_title.attach_ay_capture()
    vm_title.call("music_update_asm")
    vm_title.call("sfx_update_asm")
    assert vm_title.read_u8(vm_title.addr("music_on")) == 0
    assert vm_title.read_u8(vm_title.addr("sfx_active")) == 0
    assert (8, 0) in title_writes
    assert (9, 0) in title_writes
    assert (10, 0) in title_writes

    # main_menu starts Title theme 3 cleanly after music_theme was reset to 0xFF
    vm_title.call("music_set_theme_asm", a=3)
    assert vm_title.read_u8(vm_title.addr("music_theme")) == 3
    assert vm_title.read_u8(vm_title.addr("music_on")) == 3




def test_joy0_short_chord_places_mine_and_suppresses_shoot_dash(vm: TradAmsVM) -> None:
    """Short Joy0 Fire1+Fire2 chord suppresses Joy0 shoot/dash and pulses mine bit 6 on release."""
    kbd = vm.attach_keyboard()
    vm.call("initialize_player_asm")
    vm.call("reset_player_mines_asm")
    mine_bag_addr = vm.addr("player_bag") + 2
    vm.write_u8(mine_bag_addr, 3)
    vm.write_u8(vm.addr("player_mine_cooldown"), 0)

    # Single-button Fire1 (shoot) and Fire2 (dash) still trigger on first scan with zero latency
    kbd.reset()
    kbd.press(0x1009)
    vm.call("keyboard_function", ix=0x1122, iy=0x3344)
    assert vm.read_u8(vm.addr("actual_action")) == 0x10
    assert vm.cpu.ix == 0x1122 and vm.cpu.iy == 0x3344

    kbd.reset()
    kbd.press(0x2009)
    vm.call("keyboard_function", ix=0x1122, iy=0x3344)
    assert vm.read_u8(vm.addr("actual_action")) == 0x80
    assert vm.cpu.ix == 0x1122 and vm.cpu.iy == 0x3344

    # Hold Fire1 + Fire2 for 10 ticks (< 25): Joy0 shoot (bit 4) and dash (bit 7) suppressed
    for _ in range(10):
        kbd.reset()
        kbd.press(0x1009, 0x2009)
        vm.call("keyboard_function", ix=0x5566, iy=0x7788)
        assert vm.read_u8(vm.addr("actual_action")) == 0x00
        assert vm.cpu.ix == 0x5566 and vm.cpu.iy == 0x7788

    # Keyboard SPACE (0x8005) and Q (0x0808) still pass through during Joy0 chord
    kbd.reset()
    kbd.press(0x1009, 0x2009, 0x8005, 0x0808)
    vm.call("keyboard_function", ix=0x5566, iy=0x7788)
    assert vm.read_u8(vm.addr("actual_action")) == (0x10 | 0x80)
    assert vm.cpu.ix == 0x5566 and vm.cpu.iy == 0x7788

    # Release both Fire1 & Fire2 -> single-scan bit 6 pulse spawns exactly one mine
    kbd.reset()
    vm.call("keyboard_function", ix=0x5566, iy=0x7788)
    assert vm.read_u8(vm.addr("actual_action")) == 0x40
    assert vm.cpu.ix == 0x5566 and vm.cpu.iy == 0x7788
    vm.call("player_update_asm")
    assert vm.read_u8(mine_bag_addr) == 2

    # Next idle scan clears bit 6
    kbd.reset()
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x00

    # Staggered release (Fire1 released before Fire2): pulses mine once, suppresses stray dash
    for _ in range(4):
        kbd.reset()
        kbd.press(0x1009, 0x2009)
        vm.call("keyboard_function")
        assert vm.read_u8(vm.addr("actual_action")) == 0x00

    kbd.reset()
    kbd.press(0x2009)  # Fire2 still held for 1 frame
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x40

    kbd.reset()
    kbd.press(0x2009)  # Still lingering -> suppressed, no second mine, no dash
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x00

    kbd.reset()  # Both released -> returns to idle
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x00
    assert vm.read_u8(vm.addr("joy0_chord_state")) == 0


def test_joy0_long_hold_chord_triggers_pause_without_mine(vm: TradAmsVM) -> None:
    """Holding Joy0 Fire1+Fire2 for 25 ticks asserts bit 5 (pause) and consumes zero mines on release."""
    kbd = vm.attach_keyboard()
    vm.call("initialize_player_asm")
    vm.call("reset_player_mines_asm")
    mine_bag_addr = vm.addr("player_bag") + 2
    vm.write_u8(mine_bag_addr, 3)
    vm.write_u8(vm.addr("player_mine_cooldown"), 0)

    # First 24 ticks: neither pause nor mine nor shoot/dash
    for tick in range(1, 25):
        kbd.reset()
        kbd.press(0x1009, 0x2009)
        vm.call("keyboard_function", ix=0xCAFE, iy=0xBEEF)
        assert vm.read_u8(vm.addr("actual_action")) == 0x00, f"Unexpected action on tick {tick}"
        assert vm.cpu.ix == 0xCAFE and vm.cpu.iy == 0xBEEF

    # Tick 25 (0.5s at 50Hz): asserts bit 5 (pause) and marks chord consumed
    kbd.reset()
    kbd.press(0x1009, 0x2009)
    vm.call("keyboard_function", ix=0xCAFE, iy=0xBEEF)
    assert vm.read_u8(vm.addr("actual_action")) == 0x20
    assert vm.read_u8(vm.addr("joy0_chord_state")) == 2
    assert vm.cpu.ix == 0xCAFE and vm.cpu.iy == 0xBEEF

    # Tick 26 (still held): bit 5 remains asserted
    kbd.reset()
    kbd.press(0x1009, 0x2009)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("actual_action")) == 0x20

    # Staggered release then full release: zero mines emitted or consumed
    for held in ((0x2009,), ()):
        kbd.reset()
        if held:
            kbd.press(*held)
        vm.call("keyboard_function")
        assert (vm.read_u8(vm.addr("actual_action")) & 0x40) == 0
        assert vm.read_u8(vm.addr("actual_action")) == 0x00
        vm.call("player_update_asm")
        assert vm.read_u8(mine_bag_addr) == 3


def test_pause_bucle_resumes_on_joy0_fire_and_actual_action_bit5(vm: TradAmsVM) -> None:
    """Verify pause_bucle debounces entry and resumes cleanly on Joy0_Fire1, Joy0_Fire2, or bit 5."""
    vm.call("initialize_player_asm")
    vm.call("generate_new_level_asm")

    for mode in ("fire1", "fire2", "bit5"):
        vsync_ticks = 0

        def handle_vsync(kbd: CPCKeyboardMatrix, m: str = mode) -> None:
            nonlocal vsync_ticks
            vsync_ticks += 1
            kbd.reset()
            # ticks 1..2: held entry pause (bit 5 + Joy0 chord)
            # ticks 3..4: all released (enters _pause_wait_press)
            # ticks 5..6: resume input pressed (enters _pause_wait_rel2)
            # ticks 7+:   all released (resumes gameplay)
            if vsync_ticks in (1, 2):
                vm.write_u8(vm.addr("actual_action"), 0x20)
                if m in ("fire1", "fire2"):
                    kbd.press(0x1009, 0x2009)  # Fire1 + Fire2 held on entry
                else:
                    kbd.press(0x0803)  # KEY_P held on entry
            elif vsync_ticks in (3, 4):
                vm.write_u8(vm.addr("actual_action"), 0x00)
            elif vsync_ticks in (5, 6):
                if m == "fire1":
                    vm.write_u8(vm.addr("actual_action"), 0x00)
                    kbd.press(0x1009)
                elif m == "fire2":
                    vm.write_u8(vm.addr("actual_action"), 0x00)
                    kbd.press(0x2009)
                else:
                    vm.write_u8(vm.addr("actual_action"), 0x20)
                    kbd.press(0x0803)  # KEY_P pressed to resume
            else:
                vm.write_u8(vm.addr("actual_action"), 0x00)

        vm.write_u8(vm.addr("actual_action"), 0x20)
        vm.attach_keyboard(on_vsync=handle_vsync)
        vm.call("pause_bucle", max_ticks=5_000_000)

        assert vsync_ticks >= 7, f"pause_bucle returned too early for {mode} (ticks={vsync_ticks})"
        assert vm.read_u8(vm.addr("music_pause_duck")) == 0
        assert vm.read_u8(vm.addr("actual_action")) == 0


def test_codes_menu_key_enter_submits_and_joy0_fire_exits(vm: TradAmsVM) -> None:
    """Verify codes_menu_bucle submits with Key_Enter (0x4000) and debounces/exits on Joy0 fire."""
    # Part 1: Joy0_Fire1 and Joy0_Fire2 debounce on entry and exit cleanly without changing tier
    for fire_keycode in (0x1009, 0x2009):
        vsync_ticks = 0
        vm.write_u8(vm.addr("max_unlocked_tier"), 0)

        def handle_exit_vsync(kbd: CPCKeyboardMatrix, code: int = fire_keycode) -> None:
            nonlocal vsync_ticks
            vsync_ticks += 1
            kbd.reset()
            # ticks 1..2: fire held on entry (must wait in _cmb_wait_rel0)
            # ticks 3..4: released (enters _cmb_loop)
            # ticks 5..6: fire pressed (triggers _cmb_exit, waits in _cmb_exit_wait_rel)
            # ticks 7+:   released (returns to caller)
            if vsync_ticks in (1, 2, 5, 6):
                kbd.press(code)

        vm.attach_keyboard(on_vsync=handle_exit_vsync)
        vm.call("codes_menu_bucle", max_ticks=5_000_000)

        assert vsync_ticks >= 7, (
            f"codes_menu_bucle returned too early on 0x{fire_keycode:04X} (ticks={vsync_ticks})"
        )
        assert vm.read_u8(vm.addr("max_unlocked_tier")) == 0

    # Part 2: Type "T1R4" and submit with numeric-keypad Key_Enter (0x4000) -> unlocks Tier 1
    vsync_ticks = 0
    vm.write_u8(vm.addr("max_unlocked_tier"), 0)

    # Tick schedule: entry release on tick 2, then press/release T, 1, R, 4, then Key_Enter (0x4000)
    key_schedule = {
        3: 0x0806,  # T (20)
        5: 0x0108,  # 1 (28)
        7: 0x0406,  # R (18)
        9: 0x0107,  # 4 (31)
        11: 0x4000,  # Key_Enter (numeric keypad)
    }

    def handle_enter_vsync(kbd: CPCKeyboardMatrix) -> None:
        nonlocal vsync_ticks
        vsync_ticks += 1
        kbd.reset()
        code = key_schedule.get(vsync_ticks)
        if code is not None:
            kbd.press(code)

    vm.attach_keyboard(on_vsync=handle_enter_vsync)
    vm.call("codes_menu_bucle", max_ticks=10_000_000)

    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1


def test_secret_seed_codes_parse_hex_and_reject_invalid(vm: TradAmsVM) -> None:
    """Verify apply_secret_code_asm parses SD00/SD7A/SDFF hex codes and rejects invalid entries."""
    # CharSet: S=19, D=4, A..F=1..6, 0..9=27..36
    valid_cases = [
        ([19, 4, 27, 27], 0x00),  # SD00
        ([19, 4, 34, 1], 0x7A),   # SD7A
        ([19, 4, 6, 6], 0xFF),    # SDFF
        ([19, 4, 28, 36], 0x19),  # SD19
        ([19, 4, 2, 5], 0xBE),    # SDBE
    ]
    for buf, expected_seed in valid_cases:
        vm.write_u8(vm.addr("max_unlocked_tier"), 2)
        vm.write_u8(vm.addr("SEED"), 0x42)
        vm.write_u8(vm.addr("run_seed"), 0x42)
        vm.write_u8(vm.addr("seed_locked"), 0)
        vm.write_bytes(vm.addr("code_input_buf"), buf)
        vm.call("apply_secret_code_asm", ix=0x1234, iy=0x5678)
        assert vm.cpu.a == 1
        assert vm.cpu.ix == 0x1234 and vm.cpu.iy == 0x5678
        assert vm.read_u8(vm.addr("SEED")) == expected_seed
        assert vm.read_u8(vm.addr("run_seed")) == expected_seed
        assert vm.read_u8(vm.addr("seed_locked")) == 1
        assert vm.read_u8(vm.addr("max_unlocked_tier")) == 2

    # Invalid hex / partial / wrong prefix must return 0 without mutating SEED, run_seed, or seed_locked
    invalid_cases = [
        [19, 4, 26, 26],  # SDZZ
        [19, 4, 7, 27],   # SDG0
        [19, 4, 34, 0],   # SD7<empty>
        [19, 4, 0, 0],    # SD<empty><empty>
        [19, 4, 37, 27],  # SD.0
        [19, 1, 34, 1],   # SA7A (wrong prefix)
    ]
    for buf in invalid_cases:
        vm.write_u8(vm.addr("SEED"), 0x55)
        vm.write_u8(vm.addr("run_seed"), 0x66)
        vm.write_u8(vm.addr("seed_locked"), 0)
        vm.write_bytes(vm.addr("code_input_buf"), buf)
        vm.call("apply_secret_code_asm", ix=0x1111, iy=0x2222)
        assert vm.cpu.a == 0
        assert vm.cpu.ix == 0x1111 and vm.cpu.iy == 0x2222
        assert vm.read_u8(vm.addr("SEED")) == 0x55
        assert vm.read_u8(vm.addr("run_seed")) == 0x66
        assert vm.read_u8(vm.addr("seed_locked")) == 0


def test_seed_code_produces_deterministic_level_and_boss_pool_and_nonzero_xsp40_for_zero(vm: TradAmsVM) -> None:
    """Verify SD00/SD7A deterministically reproduce level layout and boss pool and never lock up xsp40."""
    def run_from_code(buf: list[int]) -> tuple[bytes, bytes, list[int]]:
        m = TradAmsVM()
        m.write_bytes(m.addr("code_input_buf"), buf)
        m.call("apply_secret_code_asm")
        assert m.cpu.a == 1
        assert m.read_u8(m.addr("seed_locked")) == 1
        m.call("seed_run_rng_from_seed_asm")
        m.call("initialize_player_asm")
        boss_pool = m.read_bytes(m.addr("run_boss_pool"), 12)
        m.write_u8(m.addr("actual_level"), 1)
        m.call("generate_new_level_asm")
        level_matrix = m.read_bytes(m.addr("LEVEL_MATRIX"), 64)
        # Draw 8 xsp40 samples to verify non-degenerate stream even for SD00
        samples = []
        for _ in range(8):
            m.call("cpct_getRandom_xsp40_u8_asm")
            samples.append(m.cpu.a)
        return level_matrix, boss_pool, samples

    # SD7A is reproducible across fresh VMs
    m1_mat, m1_boss, m1_rng = run_from_code([19, 4, 34, 1])
    m2_mat, m2_boss, m2_rng = run_from_code([19, 4, 34, 1])
    assert m1_mat == m2_mat
    assert m1_boss == m2_boss
    assert m1_rng == m2_rng

    # SD00 is reproducible and expands to a nonzero xsp40 state (no constant/degenerate sequence)
    z1_mat, z1_boss, z1_rng = run_from_code([19, 4, 27, 27])
    z2_mat, z2_boss, z2_rng = run_from_code([19, 4, 27, 27])
    assert z1_mat == z2_mat
    assert z1_boss == z2_boss
    assert z1_rng == z2_rng
    assert len(set(z1_rng)) >= 4, f"Expected non-degenerate xsp40 outputs for SD00, got {z1_rng}"
    assert (z1_mat, z1_boss) != (m1_mat, m1_boss)

    # Verify run_seed persists across multi-floor generation while SEED mutates
    vm.write_bytes(vm.addr("code_input_buf"), [19, 4, 34, 1])  # SD7A
    vm.call("apply_secret_code_asm")
    vm.call("seed_run_rng_from_seed_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("generate_new_level_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("generate_new_level_asm")
    assert vm.read_u8(vm.addr("run_seed")) == 0x7A
    assert vm.read_u8(vm.addr("SEED")) != 0x7A


def test_pause_restart_prepare_updates_run_seed_and_reseeds_xsp40(vm: TradAmsVM) -> None:
    """Verify pause_restart_prepare_asm snapshots the new SEED into run_seed and seeds xsp40."""
    vm.write_u8(vm.addr("SEED"), 0x42)
    vm.write_u8(vm.addr("run_seed"), 0x42)
    vm.call("pause_restart_prepare_asm")
    new_seed = vm.read_u8(vm.addr("SEED"))
    assert new_seed != 0x42
    assert vm.read_u8(vm.addr("run_seed")) == new_seed
    boss_pool_after_restart = vm.read_bytes(vm.addr("run_boss_pool"), 12)

    # Seeding a fresh VM with the exact same new_seed must reproduce the exact same boss pool
    vm2 = TradAmsVM()
    vm2.write_u8(vm2.addr("SEED"), new_seed)
    vm2.call("seed_run_rng_from_seed_asm")
    vm2.call("initialize_player_asm")
    assert vm2.read_bytes(vm2.addr("run_boss_pool"), 12) == boss_pool_after_restart


def test_main_menu_honors_seed_locked_clears_lock_and_seeds_xsp40() -> None:
    """Verify main_menu skips SEED randomization when seed_locked=1, clears lock, and seeds xsp40."""
    def run_main_menu(wait_frames: int, locked_code: list[int] | None) -> tuple[int, int, int, bytes]:
        m = TradAmsVM()
        m.write_u8(m.addr("menu_entropy_tick"), 0)
        if locked_code is not None:
            m.write_bytes(m.addr("code_input_buf"), locked_code)
            m.call("apply_secret_code_asm")
            assert m.cpu.a == 1
        else:
            m.write_u8(m.addr("SEED"), 0x08)
            m.write_u8(m.addr("seed_locked"), 0)

        scan_count = 0
        trigger_scan: int | None = None
        tick_addr = m.addr("menu_entropy_tick")

        def on_row_select(row: int) -> None:
            nonlocal scan_count
            if row == 0:
                scan_count += 1

        def on_row_read(row: int, kbd: CPCKeyboardMatrix) -> None:
            nonlocal trigger_scan
            if row == 5:
                if m.read_u8(tick_addr) == wait_frames:
                    if trigger_scan is None:
                        trigger_scan = scan_count
                    if scan_count == trigger_scan:
                        kbd.press(0x8005)
                    else:
                        kbd.release(0x8005)
                else:
                    kbd.release(0x8005)

        m.attach_keyboard(on_row_select=on_row_select, on_row_read=on_row_read)
        m.call("main_menu", max_ticks=5_000_000)
        return (
            m.read_u8(m.addr("SEED")),
            m.read_u8(m.addr("run_seed")),
            m.read_u8(m.addr("seed_locked")),
            m.read_bytes(m.addr("run_boss_pool"), 12),
        )

    # Locked SD7A produces identical SEED, run_seed, and boss pool regardless of wait_frames, and clears seed_locked
    s1, rs1, lock1, bp1 = run_main_menu(2, [19, 4, 34, 1])
    s2, rs2, lock2, bp2 = run_main_menu(13, [19, 4, 34, 1])
    assert (s1, rs1, lock1) == (0x7A, 0x7A, 0)
    assert (s2, rs2, lock2) == (0x7A, 0x7A, 0)
    assert bp1 == bp2

    # Unlocked run randomizes SEED and snapshots it into run_seed
    su, rsu, locku, _ = run_main_menu(7, None)
    assert rsu == su
    assert locku == 0


def test_game_over_bucle_quick_restart_and_menu_exit(vm: TradAmsVM) -> None:
    """Verify game_over_bucle returns 1 on Key_R (with entry debounce) and 0 on Joy0_Fire1 or non-R keys."""
    cases = [
        (0x0406, 0x0406, 1),  # Held R on entry -> debounced -> fresh R -> retry (A=1)
        (0x1009, 0x1009, 0),  # Joy0_Fire1 -> menu exit (A=0)
        (0x8005, 0x8005, 0),  # Key_Space -> menu exit (A=0)
    ]
    for entry_code, press_code, expected_ret in cases:
        matrix = [0xFF] * 10
        selected_row = 0
        vsync_ticks = 0

        def set_matrix_for_tick(
            tick: int, ec: int = entry_code, pc: int = press_code
        ) -> None:
            for i in range(10):
                matrix[i] = 0xFF
            # ticks 1..2: held key on entry (must wait in _go_wait_release1)
            # ticks 3..4: all released (enters _go_wait_press)
            # ticks 5..6: target key pressed (enters _go_wait_release2)
            # ticks 7+:   all released (clears screen and returns A)
            if tick in (1, 2):
                matrix[ec & 0xFF] &= (~((ec >> 8) & 0xFF)) & 0xFF
            elif tick in (5, 6):
                matrix[pc & 0xFF] &= (~((pc >> 8) & 0xFF)) & 0xFF

        def on_out(port: int, val: int) -> None:
            nonlocal selected_row
            if (port >> 8) == 0xF6 and (val & 0xC0) == 0x40:
                selected_row = val & 0x0F

        def on_in(port: int) -> int:
            nonlocal vsync_ticks
            hi = port >> 8
            if hi == 0xF5:
                vsync_ticks += 1
                set_matrix_for_tick(vsync_ticks)
                return 0xFF
            if hi == 0xF4 and 0 <= selected_row < 10:
                return matrix[selected_row]
            return 0xFF

        vm.write_u8(vm.addr("last_damage_source"), 2)  # ROBOT
        vm.cpu.set_output_callback(on_out)
        vm.cpu.set_input_callback(on_in)
        vm.call("game_over_bucle", max_ticks=5_000_000)

        assert vsync_ticks >= 7, (
            f"game_over_bucle returned too early for 0x{press_code:04X} (ticks={vsync_ticks})"
        )
        assert vm.cpu.a == expected_ret, (
            f"Expected A={expected_ret} for 0x{press_code:04X}, got {vm.cpu.a}"
        )


def test_pause_restart_prepare_preserves_tier_and_clears_damage_source(vm: TradAmsVM) -> None:
    """Verify pause_restart_prepare_asm keeps max_unlocked_tier while resetting run state and last_damage_source."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("max_unlocked_tier"), 3)
    vm.write_u8(vm.addr("actual_level"), 7)
    vm.write_u8(vm.addr("last_damage_source"), 8)  # OVERLORD

    vm.call("pause_restart_prepare_asm")
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 3
    assert vm.read_u8(vm.addr("actual_level")) == 0
    assert vm.read_u8(vm.addr("last_damage_source")) == 0


def test_last_damage_source_tracks_contact_burrower_bullet_mine_and_spikes(vm: TradAmsVM) -> None:
    """Verify all five fatal damage sites record the expected last_damage_source ID."""
    # 1. Enemy contact: Robot (type 1 -> ID 2) and Mole (type 11 -> ID 12)
    for enemy_type, expected_src in ((1, 2), (11, 12)):
        vm.call("initialize_player_asm")
        assert vm.read_u8(vm.addr("last_damage_source")) == 0
        vm.call("reset_enemies_room_asm")
        vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, enemy_type, 0])
        vm.write_u8(vm.addr("enemy_phase"), 0)
        vm.call("get_enemy_position", bc=0)
        vm.write_entity(vm.cpu.hl, x=40, w=4, y=92, h=16)
        vm.call("get_enemy_skills", bc=0)
        vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])
        vm.write_entity(vm.addr("player_position"), x=40, w=4, y=92, h=16)
        vm.write_u8(vm.addr("player_damage_cooldown"), 0)
        vm.call("player_enemies_collision_asm")
        assert vm.read_u8(vm.addr("last_damage_source")) == expected_src

    # 2. Burrower emerge strike (_bs_telegraph -> ID 5)
    vm.call("initialize_player_asm")
    vm.call("set_burrower_boss_asm")
    vm.call("get_enemy_position", bc=0)
    boss_pos = vm.cpu.hl
    vm.write_entity(boss_pos, x=36, w=12, y=80, h=48, lx=36, ly=80)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16, lx=38, ly=92)
    vm.write_u8(vm.addr("burrower_phase"), 3)  # BURROWER_PHASE_TELEGRAPH
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.call("burrower_state_machine", bc=0)
    assert vm.read_u8(vm.addr("last_damage_source")) == 5

    # 3. Enemy bullet hit (update_enemy_hazards_asm -> ID 13)
    vm.call("initialize_player_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=92, h=16, lx=40, ly=92)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    hz = vm.addr("enemy_hazards")
    # [0]=type(1=bullet), [1]=vx(1), [2]=vy(0), [3]=ttl(20), [4..9]=TEntity(x,w,lx,y,h,ly)
    vm.write_bytes(hz, [1, 1, 0, 20, 39, 2, 39, 94, 4, 94])
    vm.write_u8(vm.addr("enemy_hazards_active"), 1)
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("last_damage_source")) == 13

    # 4. Mine blast hit (detonate_mine_at_asm via update_player_mines_asm -> ID 14)
    vm.call("initialize_player_asm")
    vm.call("reset_player_mines_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=92, h=16, lx=40, ly=92)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    pm = vm.addr("player_mines")
    # [0]=active(1), [1]=timer(1), [2..7]=TEntity(x,w,lx,y,h,ly)
    vm.write_bytes(pm, [1, 1, 40, 2, 40, 96, 8, 96])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    vm.call("update_player_mines_asm")
    assert vm.read_u8(vm.addr("last_damage_source")) == 14

    # 5. Room spikes hit (_spk_hit_player via update_special_room_asm -> ID 15)
    vm.call("initialize_player_asm")
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM
    vm.call("setup_room_spikes_asm")
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    safe_slots = (
        (16, 68), (60, 68), (16, 136), (60, 136),
        (28, 84), (48, 84), (28, 124), (48, 124),
    )
    for sx, sy in safe_slots:
        vm.write_entity(vm.addr("player_position"), x=sx, w=4, y=sy, h=16, lx=sx, ly=sy)
        vm.call("update_special_room_asm")
        if vm.read_u8(vm.addr("last_damage_source")) == 15:
            break
    assert vm.read_u8(vm.addr("last_damage_source")) == 15


def test_reset_room_state_clears_stairs_and_prevents_frame1_level_skip(vm: TradAmsVM) -> None:
    """Verify reset_room_state clears set_stairs and dirty_groups bit 3, preserves A=0/Z,
    and prevents stale boss-room stairs from triggering change_level on Level 1 Frame 1."""
    # Simulate clearing a boss room so set_stairs = 1, dirty_groups bit 3 = 1,
    # and exit_position lands on default slot (38, 96) overlapping player spawn (40, 100).
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0x05)  # other bits set alongside bit 3
    vm.call("set_stairs_asm")
    assert vm.read_u8(vm.addr("set_stairs")) == 1
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) != 0

    # Simulate Game Over -> Main Menu teardown + Level 1 start reset via reset_room_state
    vm.write_u8(vm.addr("change_level"), 0)
    vm.call("reset_room_state")
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0, "Expected Z flag set on reset_room_state return"
    assert vm.read_u8(vm.addr("set_stairs")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0
    assert vm.read_u8(vm.addr("room_walls_drawn")) == 0
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0
    assert vm.read_u8(vm.addr("breached_room_id")) == 0xFF

    # Spawn player at Level 1 default position (40, 100) and run Frame 1 stairs collision
    vm.call("reset_player_position_asm")
    vm.call("stairs_collision_asm")
    assert vm.read_u8(vm.addr("change_level")) == 0

    # Calling reset_room_state when set_stairs is already 0 stays safe and preserves A=0/Z
    vm.write_u8(vm.addr("dirty_groups"), 0x08)
    vm.call("reset_room_state")
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0
    assert vm.read_u8(vm.addr("set_stairs")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0


def test_pause_teardown_paths_still_clear_exit_stairs(vm: TradAmsVM) -> None:
    """Verify pause_restart_prepare_asm and pause_exit_to_title_asm still clear set_stairs
    and dirty_groups bit 3 via reset_room_state after removing the duplicate call."""
    # 1. pause_restart_prepare_asm
    vm.call("clear_room_obstacles_asm")
    vm.call("set_stairs_asm")
    assert vm.read_u8(vm.addr("set_stairs")) == 1
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) != 0

    vm.call("pause_restart_prepare_asm")
    assert vm.read_u8(vm.addr("set_stairs")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0

    # 2. pause_exit_to_title_asm
    vm2 = TradAmsVM()
    vm2.call("clear_room_obstacles_asm")
    vm2.call("set_stairs_asm")
    assert vm2.read_u8(vm2.addr("set_stairs")) == 1
    assert (vm2.read_u8(vm2.addr("dirty_groups")) & 0x08) != 0

    vm2.call("pause_exit_to_title_asm")
    assert vm2.read_u8(vm2.addr("set_stairs")) == 0
    assert (vm2.read_u8(vm2.addr("dirty_groups")) & 0x08) == 0


