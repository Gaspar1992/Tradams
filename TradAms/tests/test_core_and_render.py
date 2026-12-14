import pytest
from z80_harness import TradAmsVM


@pytest.fixture()
def vm() -> TradAmsVM:
    return TradAmsVM()


def test_get_indexed_ptr_handles_carry_and_preserves_bc(vm: TradAmsVM) -> None:
    vm.call("get_indexed_ptr_asm", hl=0x80F0, a=0x20, bc=0x1234, de=0x5678)
    assert vm.cpu.hl == 0x8110
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678


def test_player_add_skills_clamps_life_and_sets_hud_dirty(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    max_life = vm.read_u8(vm.addr("player_skills") + 3)
    # Damage by 1, then heal by 20 -> must clamp to max_life
    vm.call("player_add_skills_values_asm", a=2, e=0xFF)
    assert vm.read_u8(vm.addr("player_life")) == max_life - 1

    vm.call("player_add_skills_values_asm", a=2, e=20)
    assert vm.read_u8(vm.addr("player_life")) == max_life

    # Increasing Attack Damage (skill 4) marks hud_changes + 4 dirty
    vm.write_u8(vm.addr("hud_changes") + 4, 0)
    vm.call("player_add_skills_values_asm", a=4, e=1)
    assert vm.read_u8(vm.addr("hud_changes") + 4) > 0


def test_draw_sprite_masked_transparent_black(vm: TradAmsVM) -> None:
    # Pre-fill screen at (X=10, Y=40) with 0xFF; draw a 1x1 sprite of [0x00] -> must stay 0xFF
    vm.call("cpct_getScreenPtr_asm", de=0xC000, c=10, b=40)
    scr_addr = vm.cpu.hl
    vm.write_u8(scr_addr, 0xAA)

    spr_addr = 0x9100
    vm.write_u8(spr_addr, 0x00)
    vm.call("draw_sprite_masked_at_asm", c=10, b=40, e=1, d=1, hl=spr_addr)
    assert vm.read_u8(scr_addr) == 0xAA

    # Non-zero pixel 0 (0x08) overwrites only pixel 0 of 0xAA -> (0xAA & ~0x88) | 0x08 = 0x2A
    vm.write_u8(spr_addr, 0x08)
    vm.call("draw_sprite_masked_at_asm", c=10, b=40, e=1, d=1, hl=spr_addr)
    assert vm.read_u8(scr_addr) == 0x2A


def test_reset_attacks_stack_and_bounds(vm: TradAmsVM) -> None:
    # Guard memory immediately after all_attacks against the old BC-clobber 256-loop bug
    guard_addr = vm.addr("all_attacks") + 10 * 5 + 10  # past max_attack_into_screen + aux
    vm.write_bytes(guard_addr, [0x5A] * 16)
    vm.call("reset_attacks_asm")
    assert vm.read_bytes(guard_addr, 16) == bytes([0x5A] * 16)


def test_perf_floor_heal_idle_is_free(vm):
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    ticks = vm.call("redraw_room_floor_art_asm")
    assert ticks < 100, f"idle floor repaint costs {ticks} T-states"


def test_perf_floor_heal_paint_budget(vm):
    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    worst = vm.call("redraw_room_floor_art_asm")
    print(f"floor heal ALL pieces: {worst} T-states")
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    vm.write_u8(vm.addr("floor_heal_needed"), 1)
    one = vm.call("redraw_room_floor_art_asm")
    print(f"floor heal one corner: {one} T-states")
    assert one < 2_500, f"single piece repaint costs {one} T-states"
    assert one * 3 < worst


def test_clean_marks_floor_heal_only_near_decor(vm):
    ent = 0x9000
    flag = vm.addr("floor_heal_needed")
    # Far from any decor (x=20, y=70) -> no heal
    vm.write_u8(flag, 0)
    vm.write_entity(ent, x=20, w=4, y=70, h=12)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 0
    # Over the center emblem (x=38, y=100) -> heal
    vm.write_entity(ent, x=38, w=4, y=100, h=12)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 0x40


def test_player_walking_top_row_does_not_trigger_heal(vm):
    """Regression for top-of-screen flicker: only touched pieces are repainted."""
    ent = 0x9000
    flag = vm.addr("floor_heal_needed")
    vm.write_u8(flag, 0)
    vm.write_entity(ent, x=20, w=4, y=48, h=16)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 0
    # Touching only the top-left corner bracket sets only its bit
    vm.write_entity(ent, x=7, w=4, y=48, h=16)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 0b0000001


def test_redraw_player_only_when_enemy_overlaps(vm):
    vm.call("initialize_player_asm")
    flag = vm.addr("frame_redraw_dirty")
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("spawn_puzzle_wave_asm", bc=0x6426)
    ppos = vm.addr("player_position")
    vm.write_entity(ppos, x=12, w=4, y=50, h=16)
    vm.write_u8(flag, 1)
    far = vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(flag) == 0
    epos = vm.addr("all_enemy_position")
    vm.write_bytes(epos, vm.read_bytes(ppos, 6))
    vm.write_u8(flag, 1)
    near = vm.call("redraw_player_if_enemy_overlap_asm")
    assert near > far + 1000, "player must be repainted when an enemy overlaps it"


def test_dirty_groups_skip_special_and_objects_when_clean(vm: TradAmsVM) -> None:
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
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")

    scratch = 0x9000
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


def test_hud_sticky_msg_persists_until_cleared(vm: TradAmsVM) -> None:
    # Write a short #99-terminated message ("SHOP BITS" = 9 chars) in scratch RAM
    msg_addr = 0x9000
    vm.write_bytes(msg_addr, [19, 8, 15, 16, 0, 2, 9, 20, 19, 99])
    vm.call("hud_show_sticky_msg_asm", hl=msg_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    x_pos = vm.read_u8(vm.addr("Sentences_values"))
    assert 20 < x_pos < 50

    for _ in range(100):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF

    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0


def test_mask_lut_matches_mode1_formula(vm: TradAmsVM) -> None:
    vm.call("init_mask_lut_asm")
    assert vm.read_u8(vm.addr("mask_lut_ready")) == 1
    lut = vm.read_bytes(0x7F00, 256)
    for b in range(256):
        expected = (~(b | ((b >> 4) | ((b & 0x0F) << 4)))) & 0xFF
        assert lut[b] == expected, f"LUT mismatch at {b:#04x}"


def test_main_menu_keycaps_draw_and_clear_cleanly(vm: TradAmsVM) -> None:
    vm.call("draw_main_senteces_menu")
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(118 << 8) | 14)
    vram_w = vm.cpu.hl
    assert vm.read_u8(vram_w) != 0

    vm2 = TradAmsVM()
    vm2.write_u8(vram_w, 0xAA)
    vm2.call("clear_main_menu_sentences")
    assert vm2.read_u8(vram_w) == 0


def test_hud_clear_msg_clears_full_banner_safely(vm: TradAmsVM) -> None:
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(12 << 8) | 2)
    vram_left = vm.cpu.hl
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(17 << 8) | 77)
    vram_right = vm.cpu.hl
    vm.write_u8(vram_left, 0xAA)
    vm.write_u8(vram_right, 0xAA)
    vm.write_u8(vm.addr("hud_msg_timer"), 50)

    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_u8(vram_left) == 0
    assert vm.read_u8(vram_right) == 0


def test_floor_heal_re_marks_objects_dirty(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)  # center CPU chip
    vm.call("redraw_room_floor_art_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0x03

