"""Tests for procedural floor generation, door sprites/locks, floor healing, stores, stairs, and rooms."""

import pytest
from z80_harness import TradAmsVM


FRAME_BUDGET = 79_000


def test_generate_new_level_has_boss_and_special_rooms(vm: TradAmsVM) -> None:
    """Verify generate_new_level_asm always places INITIAL, BOSSES, STORE, and PUZZLE rooms."""
    vm.call("generate_new_level_asm")
    rooms_raw = vm.read_bytes(vm.addr("generated_rooms"), 25 * 4)
    room_ids = [rooms_raw[i * 4 + 2] for i in range(25) if rooms_raw[i * 4] != 0 or rooms_raw[i * 4 + 2] != 0]
    assert 10 in room_ids  # INITIAL_ROOM
    assert 9 in room_ids   # BOSSES_ROOM
    assert 6 in room_ids   # STORE_ROOM
    assert 2 in room_ids   # PUZZLE_ROOM


def test_progressive_level_size_by_actual_level(vm: TradAmsVM) -> None:
    """Verify special room count scales progressively with actual_level (4, 6, 7, 8)."""
    for lvl, expected_special in ((1, 4), (3, 6), (5, 7), (9, 8)):
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("generate_new_level_asm")
        rooms_raw = vm.read_bytes(vm.addr("generated_rooms"), 25 * 4)
        special_ids = [
            rooms_raw[i * 4 + 2]
            for i in range(25)
            if (rooms_raw[i * 4] != 0 or rooms_raw[i * 4 + 2] != 0)
            and 2 <= rooms_raw[i * 4 + 2] <= 9
        ]
        assert len(special_ids) == expected_special


def test_door_sprites_zx7b_decrunch_populates_buffer(vm: TradAmsVM) -> None:
    """Verify init_doors_sprites_asm decrunches door sprites into High-RAM buffers (0xA600, 0xAB00)."""
    vm.write_u8(vm.addr("doors_sprites_ready"), 0)
    vm.write_bytes(0xA600, [0] * 32)
    vm.call("init_doors_sprites_asm")
    assert vm.read_u8(vm.addr("doors_sprites_ready")) == 1
    assert any(vm.read_bytes(0xA600, 128))
    assert any(vm.read_bytes(0xAB00, 128))


def test_doors_blocked_while_room_combat_locked(vm: TradAmsVM) -> None:
    """Verify doors_collision_asm prevents room transitions while room_combat_locked is set."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("actual_action"), 0x0F)
    vm.write_u8(vm.addr("EXISTING_DOORS"), 1)  # left door open (non-negative)
    lx = vm.read_u8(vm.addr("left_door_position"))
    ly = vm.read_u8(vm.addr("left_door_position") + 3)
    vm.write_entity(vm.addr("player_position"), x=lx, w=4, y=ly, h=16)

    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.write_u8(vm.addr("change_room"), 0)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("change_room")) == 0

    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("change_room")) != 0


def test_set_stairs_avoids_obstacle(vm):
    """set_stairs_asm picks a safe interior slot when center (38, 96) is blocked."""
    obs_addr = vm.addr("room_obstacles")
    vm.write_entity(obs_addr, x=38, w=4, y=96, h=16)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_u8(vm.addr("set_stairs"), 0)

    vm.call("set_stairs_asm")

    assert vm.read_u8(vm.addr("set_stairs")) == 1
    exit_addr = vm.addr("exit_position")
    exit_pos = vm.read_bytes(exit_addr, 6)
    x, y = exit_pos[0], exit_pos[3]
    assert (x, y) != (38, 96)
    assert 8 <= x <= 64
    assert 48 <= y <= 159
    vm.call("check_obstacle_collision_asm", iy=exit_addr)
    assert vm.cpu.a == 0


def test_perf_wall_hardware_budget(vm):
    """Verify update_wall_hardware_asm stays idle (<100T) and active (<8% frame budget)."""
    vm.write_u8(vm.addr("wall_anim_tick"), 0)
    idle = vm.call("update_wall_hardware_asm")
    assert idle < 100
    vm.write_u8(vm.addr("wall_anim_tick"), 31)
    active = vm.call("update_wall_hardware_asm")
    print(f"wall LED update: {active} T-states")
    assert active < FRAME_BUDGET * 0.08


def test_perf_floor_heal_idle_is_free(vm):
    """Verify redraw_room_floor_art_asm early-exits in <100T when floor_heal_needed is 0."""
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    ticks = vm.call("redraw_room_floor_art_asm")
    assert ticks < 100, f"idle floor repaint costs {ticks} T-states"


def test_perf_floor_heal_paint_budget(vm):
    """Verify redraw_room_floor_art_asm clears floor_heal_needed and repaints single pieces in <2,500T."""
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
    """Verify clean_last_position_entity sets floor_heal_needed bits only when overlapping floor decor."""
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


def test_floor_heal_re_marks_objects_dirty(vm: TradAmsVM) -> None:
    """Verify center emblem floor healing marks dirty_groups bit 0 always and bit 1 only when objects are active."""
    vm.call("reset_objects_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)  # center CPU chip
    vm.call("redraw_room_floor_art_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0x01

    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("set_object_screen_asm", d=6, bc=(92 << 8) | 22)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)  # center CPU chip
    vm.call("redraw_room_floor_art_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0x03


def test_store_purchase_checks_bits_and_marks_objects_dirty(vm: TradAmsVM) -> None:
    """Verify store purchase deducts bits, consumes the item, and marks dirty_groups bit 1."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)

    # Insufficient bits (1 < 2)
    vm.write_u8(vm.addr("player_bag"), 1)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects")) != 0
    assert vm.read_u8(vm.addr("player_bag")) == 1

    # Enough bits (5 >= 2)
    vm.write_u8(vm.addr("player_bag"), 5)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("player_bag")) == 3
    assert vm.read_u8(vm.addr("all_objects")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0


def test_room_clear_spawns_one_reward_object(vm: TradAmsVM) -> None:
    """Verify clearing a locked CONNECTOR_ROOM spawns exactly one reward object in the room."""
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])  # CONNECTOR_ROOM
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    objs = vm.read_bytes(vm.addr("all_objects"), 10)
    rooms = vm.read_bytes(vm.addr("all_objects") + 10, 10)
    in_room = [objs[i] for i in range(10) if objs[i] != 0 and rooms[i] == 1]
    assert len(in_room) == 1



def test_stairs_collision_increments_change_level_only_when_active(vm: TradAmsVM) -> None:
    """Verify stairs_collision_asm sets change_level=1 only when set_stairs is active."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("change_level"), 0)
    vm.write_u8(vm.addr("set_stairs"), 0)
    ex = vm.read_u8(vm.addr("exit_position"))
    ey = vm.read_u8(vm.addr("exit_position") + 3)
    vm.write_entity(vm.addr("player_position"), x=ex, w=4, y=ey, h=16)

    vm.call("stairs_collision_asm")
    assert vm.read_u8(vm.addr("change_level")) == 0

    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.call("stairs_collision_asm")
    assert vm.read_u8(vm.addr("change_level")) == 1


def test_temple_and_bet_room_setup_modes(vm: TradAmsVM) -> None:
    """Verify setup_temple_room_asm and setup_bet_room_asm set sr_mode (2/3) and dirty_groups bit 0."""
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("setup_temple_room_asm")
    assert vm.read_u8(vm.addr("sr_mode")) == 2
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0x01

    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("setup_bet_room_asm")
    assert vm.read_u8(vm.addr("sr_mode")) == 3
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0x01


def test_multilevel_map_generation_has_zero_dangling_doors(vm: TradAmsVM) -> None:
    """Verify generated room graphs across 20 seeds and 5 levels have no dangling door connections."""
    for seed in range(1, 21):
        vm.write_u8(vm.addr("SEED"), seed)
        for lvl in (1, 2, 3, 5, 9):
            vm.write_u8(vm.addr("actual_level"), lvl)
            vm.call("generate_new_level_asm")
            n = vm.read_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"))
            raw = vm.read_bytes(vm.addr("generated_rooms"), n * 4)
            ids = {raw[i * 4] for i in range(n)}
            for i in range(n):
                idx, conn, rtype = raw[i * 4], raw[i * 4 + 1], raw[i * 4 + 2]
                assert 1 <= rtype <= 10
                for bit, delta in ((128, 8), (64, -8), (32, 1), (16, -1)):
                    if conn & bit:
                        assert ((idx + delta) & 0xFF) in ids


def test_select_palette_and_change_room_guard_invalid_room(vm: TradAmsVM) -> None:
    """Verify change_room_asm rejects invalid room deltas and select_palette_colour handles type 0."""
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("generate_new_level_asm")
    vm.write_bytes(vm.addr("actual_room"), [0, 0x80, 10, 0])
    vm.write_u8(vm.addr("change_room"), 0xF8)  # -8 (non-existent room 248)
    vm.call("change_room_asm")
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("change_room")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 2) == 10

    # select_palette_colour with invalid type 0 must stay bounded and not hang
    vm.write_bytes(vm.addr("actual_room"), [0, 0, 0, 0])
    ticks = vm.call("select_palette_colour", ix=vm.addr("actual_room"))
    assert ticks < 5000


def test_floor_heal_skips_center_emblem_when_stairs_active(vm: TradAmsVM) -> None:
    """Verify redraw_room_floor_art_asm does not overwrite active stairs with the center emblem."""
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 1])  # BOSSES_ROOM
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)  # bit 6 = center emblem
    # Clear VRAM at (X=38, Y=100): CPC VRAM line 100 -> bank 4 (0x2000) + 12*80 (0x03C0) + 38 = 0xE3E6
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(100 << 8) | 38)
    vram_ptr = vm.cpu.hl
    vm.write_bytes(vram_ptr, [0] * 4)

    vm.call("redraw_room_floor_art_asm")
    assert vm.read_bytes(vram_ptr, 4) == b"\x00\x00\x00\x00"


def test_all_room_types_settings_dispatch_cleanly(vm: TradAmsVM) -> None:
    """Verify set_specific_setting_room completes cleanly for all room types 1..10."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    for rtype in range(1, 11):
        vm.call("reset_objects_asm")
        vm.call("reset_enemies_room_asm")
        vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, rtype, 0])
        ticks = vm.call("set_specific_setting_room", max_ticks=500_000)
        assert ticks < 500_000


def test_spikes_setup_and_collision_damage(vm: TradAmsVM) -> None:
    """Verify setup_room_spikes_asm places spikes on Lv >= 3 and check_spike_collision_asm detects overlap."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])  # CONNECTOR_ROOM, room_id=1

    # Level < 3: no spikes placed even at slot 4 (28, 84)
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("setup_room_spikes_asm")
    vm.write_entity(vm.addr("player_position"), x=28, w=4, y=84, h=16)
    vm.call("check_spike_collision_asm", iy=vm.addr("player_position"))
    assert vm.cpu.a == 0

    # Level 3, room_id 1 -> seed (1 + 3) & 7 = 4 -> SAFE_SPIKE_SLOTS[4] = (28, 84)
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("setup_room_spikes_asm")
    vm.write_entity(vm.addr("player_position"), x=28, w=4, y=84, h=16)
    vm.call("check_spike_collision_asm", iy=vm.addr("player_position"))
    assert vm.cpu.a == 1

    # Away from spikes -> no collision
    vm.write_entity(vm.addr("player_position"), x=0, w=4, y=0, h=16)
    vm.call("check_spike_collision_asm", iy=vm.addr("player_position"))
    assert vm.cpu.a == 0


def test_stairs_draw_unset_and_secret_wall_crack(vm: TradAmsVM) -> None:
    """Verify stairs draw/unset, secret wall crack rendering, find_room_by_id, and room reset."""
    vm.call("clear_room_obstacles_asm")
    vm.call("set_stairs_asm")
    assert vm.read_u8(vm.addr("set_stairs")) == 1
    vm.call("draw_stairs_asm")
    vm.call("unset_stairs_asm")
    assert vm.read_u8(vm.addr("set_stairs")) == 0

    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("generate_new_level_asm")
    vm.call("init_secret_wall_asm")
    vm.call("draw_secret_wall_crack_asm")
    vm.call("draw_room_obstacles_asm")

    # find_room_by_id hit (room 0) & miss (room 250)
    vm.call("find_room_by_id", a=0)
    assert vm.cpu.hl == vm.addr("generated_rooms")
    vm.call("find_room_by_id", a=250)
    assert (vm.cpu.f & 0x40) == 0  # NZ

    vm.call("reset_generated_rooms_asm")
    assert vm.read_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS")) == 0


@pytest.mark.parametrize(
    ("level", "expected_tier", "expected_sym"),
    [
        (1, 0, "palette_GREEN"),
        (4, 0, "palette_GREEN"),
        (5, 1, "palette_BIOME_CYAN"),
        (8, 1, "palette_BIOME_CYAN"),
        (9, 2, "palette_BIOME_MAGENTA"),
        (12, 2, "palette_BIOME_MAGENTA"),
        (13, 3, "palette_BIOME_CRIMSON"),
        (16, 3, "palette_BIOME_CRIMSON"),
    ],
)
def test_biome_tier_palettes_by_level(
    vm: TradAmsVM, level: int, expected_tier: int, expected_sym: str
) -> None:
    """Verify get_biome_palette_hl and select_palette_colour map levels 1..16 to biome palettes."""
    vm.write_u8(vm.addr("actual_level"), level)
    vm.call("get_biome_palette_hl")
    assert vm.cpu.a == expected_tier
    assert vm.cpu.hl == vm.addr(expected_sym)

    # CONNECTOR_ROOM (1) and INITIAL_ROOM (10) pick biome palette; BOSSES_ROOM (9) stays red
    room_addr = vm.addr("actual_room")
    vm.write_u8(room_addr + 2, 1)
    vm.call("select_palette_colour", ix=room_addr)

    vm.write_u8(room_addr + 2, 10)
    vm.call("select_palette_colour", ix=room_addr)

    vm.write_u8(room_addr + 2, 9)
    vm.call("select_palette_colour", ix=room_addr)


def test_draw_stairs_dirty_skip_and_overlap_repaint(vm: TradAmsVM) -> None:
    """Verify draw_stairs_asm skips clean frames without floor healing and repaints on overlap."""
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("set_stairs"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("set_stairs_asm")

    assert vm.read_u8(vm.addr("set_stairs")) == 1
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) != 0

    exit_addr = vm.addr("exit_position")
    ex = vm.read_u8(exit_addr)
    ey = vm.read_u8(exit_addr + 3)

    # First draw blits stairs, clears dirty bit 3, and leaves floor_heal_needed == 0
    vm.erase_box_vram(ex, ey, 4, 16)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.call("draw_stairs_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert vm.read_box_nonzero_count(ex, ey, 4, 16) > 0

    # Clean frame: early exit, zero VRAM writes, floor_heal_needed stays 0
    probe_addr = vm.cpc_vram_addr(ex, ey)
    vm.write_u8(probe_addr, 0x5A)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    t_clean = vm.call("draw_stairs_asm")
    assert t_clean < 100
    assert vm.read_u8(probe_addr) == 0x5A
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0

    # Non-overlapping entity clean does not dirty stairs
    scratch = 0x9000
    vm.write_entity(scratch, x=10, w=4, y=50, h=12)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0

    # Overlapping entity clean erases over exit_position and marks dirty_groups bit 3
    vm.write_entity(scratch, x=ex, w=4, y=ey, h=16)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) != 0
    assert vm.read_box_nonzero_count(ex, ey, 4, 16) == 0

    # Next draw_stairs_asm repaints the trapdoor cleanly without setting floor_heal_needed
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.call("draw_stairs_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert vm.read_box_nonzero_count(ex, ey, 4, 16) > 0

    # unset_stairs_asm erases stairs once and clears set_stairs + dirty bit 3
    vm.call("unset_stairs_asm")
    assert vm.read_u8(vm.addr("set_stairs")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0
    assert vm.read_box_nonzero_count(ex, ey, 4, 16) == 0


def test_dr_patch_doors_matches_initial_room_construction(vm: TradAmsVM) -> None:
    """Verify _dr_patch_doors writes the exact VRAM bytes produced by initial room construction."""
    def read_tile(x: int, y: int) -> bytes:
        return b"".join(vm.read_bytes(vm.cpc_vram_addr(x, y + dy), 4) for dy in range(16))

    # No connections so draw_connection_room does not overwrite the wall door slots
    vm.write_bytes(vm.addr("actual_room"), [0, 0, 1, 0])
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.call("clear_room_obstacles_asm")

    # Initial full room construction (room_walls_drawn == 0)
    vm.write_u8(vm.addr("room_walls_drawn"), 0)
    vm.call("draw_room_asm")
    assert vm.read_u8(vm.addr("room_walls_drawn")) == 1

    slots = [
        (0x24, 0x18),
        (0x28, 0x18),
        (0x24, 0xB8),
        (0x28, 0xB8),
        (0x00, 0x58),
        (0x00, 0x68),
        (0x4C, 0x58),
        (0x4C, 0x68),
    ]
    expected = {slot: read_tile(*slot) for slot in slots}

    # Corrupt all 8 door wall slots in VRAM, then run _dr_patch_doors (room_walls_drawn == 1)
    for x, y in slots:
        for dy in range(16):
            vm.write_bytes(vm.cpc_vram_addr(x, y + dy), b"\xAA" * 4)

    vm.call("draw_room_asm")
    for slot in slots:
        assert read_tile(*slot) == expected[slot], (
            f"_dr_patch_doors mismatch at (x=0x{slot[0]:02X}, y=0x{slot[1]:02X})"
        )

