"""Tests for procedural floor generation, door sprites/locks, floor healing, stores, stairs, and rooms."""

import pytest
from z80_harness import CPCKeyboardMatrix, TradAmsVM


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


def test_world_sprites_zx7b_decrunch_matches_original_bytes(vm: TradAmsVM) -> None:
    """Verify init_world_sprites_asm decrunches all 1,180 B at 0xB3C0..0xB85B identically to originals."""
    import hashlib

    world_start = vm.addr("TRADAMS_TILE_1")
    assert world_start == 0xB3C0
    vm.write_u8(vm.addr("world_sprites_ready"), 0)
    vm.write_bytes(world_start, b"\x00" * 1180)

    vm.call("init_world_sprites_asm")
    assert vm.read_u8(vm.addr("world_sprites_ready")) == 1

    unpacked = vm.read_bytes(world_start, 1180)
    assert (
        hashlib.sha256(unpacked).hexdigest()
        == "45fb295e4294a1b9bd143e6b27a7cc712f25adbd778a1111ba0582e00cd3cb02"
    )

    # Verify TRADAMS_TILE_SET pointers resolve to High-RAM TRADAMS_TILE_1..11
    tile_set_addr = vm.addr("TRADAMS_TILE_SET")
    for idx in range(11):
        lo = vm.read_u8(tile_set_addr + idx * 2)
        hi = vm.read_u8(tile_set_addr + idx * 2 + 1)
        ptr = lo | (hi << 8)
        assert ptr == vm.addr(f"TRADAMS_TILE_{idx + 1}") == 0xB3C0 + idx * 64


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
    """Verify store purchase requires confirm press, deducts bits, consumes the item, and marks dirty_groups bit 1."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)

    # Walking onto item without confirm press only hovers (spends 0 bits)
    vm.write_u8(vm.addr("player_bag"), 5)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects")) != 0
    assert vm.read_u8(vm.addr("player_bag")) == 5
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0

    # Insufficient bits (1 < 2) on confirm press
    vm.write_u8(vm.addr("player_bag"), 1)
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects")) != 0
    assert vm.read_u8(vm.addr("player_bag")) == 1

    # Release confirm, then press confirm with enough bits (5 >= 2)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    vm.write_u8(vm.addr("player_bag"), 5)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("actual_action"), 0x10)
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


def test_spikes_draw_and_reset_erase_vram(vm: TradAmsVM) -> None:
    """Verify draw_special_room_asm renders room spikes to VRAM and reset_special_room_asm clears VRAM and count."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_special_room_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])  # CONNECTOR_ROOM, room_id=1
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("setup_room_spikes_asm")

    count = vm.read_u8(vm.addr("room_spikes_count"))
    assert count == 2

    spikes_base = vm.addr("room_spikes_count") + 1
    spike_coords: list[tuple[int, int]] = []
    for i in range(count):
        entry = vm.read_bytes(spikes_base + i * 6, 6)
        sx, sy = entry[0], entry[3]
        spike_coords.append((sx, sy))
        for dy in range(12):
            vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=((sy + dy) << 8) | sx)
            vm.write_bytes(vm.cpu.hl, [0] * 4)

    # Draw spikes via draw_special_room_asm and verify non-zero pixels in VRAM
    vm.call("draw_special_room_asm")
    assert vm.read_u8(vm.addr("room_spikes_count")) == count
    for sx, sy in spike_coords:
        pixels = bytearray()
        for dy in range(12):
            vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=((sy + dy) << 8) | sx)
            pixels.extend(vm.read_bytes(vm.cpu.hl, 4))
        assert any(b != 0 for b in pixels), f"expected non-zero VRAM pixels for spike at ({sx}, {sy})"

    # Cooldown active: overlapping a spike must not deal damage
    sx0, sy0 = spike_coords[0]
    vm.write_entity(vm.addr("player_position"), x=sx0, w=4, y=sy0, h=16, lx=sx0, ly=sy0)
    vm.write_u8(vm.addr("last_damage_source"), 0)
    vm.write_u8(vm.addr("player_damage_cooldown"), 10)
    vm.call("update_special_room_asm")
    assert vm.read_u8(vm.addr("last_damage_source")) == 0

    # Erase spikes via reset_special_room_asm and verify VRAM + room_spikes_count cleared
    vm.call("reset_special_room_asm")
    assert vm.read_u8(vm.addr("room_spikes_count")) == 0
    for sx, sy in spike_coords:
        for dy in range(12):
            vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=((sy + dy) << 8) | sx)
            assert vm.read_bytes(vm.cpu.hl, 4) == b"\x00\x00\x00\x00"

    # With room_spikes_count == 0, draw/reset must early-exit without touching VRAM
    vm.write_u8(vm.addr("dirty_groups"), 1)
    vm.call("draw_special_room_asm")
    vm.call("reset_special_room_asm")
    assert vm.read_u8(vm.addr("room_spikes_count")) == 0
    for sx, sy in spike_coords:
        for dy in range(12):
            vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=((sy + dy) << 8) | sx)
            assert vm.read_bytes(vm.cpu.hl, 4) == b"\x00\x00\x00\x00"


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

    # find_room_by_id hit (initial room) & miss (room 250)
    initial_room_id = vm.read_u8(vm.addr("generated_rooms"))
    vm.call("find_room_by_id", a=initial_room_id)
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


def test_map_generation_all_256_seeds_all_tiers_clean(vm: TradAmsVM) -> None:
    """Sweep all 256 SEED values across level tiers (1, 3, 5, 9) with bounded T-states and zero dangling doors."""
    tier_expected_special = ((1, 4), (3, 6), (5, 7), (9, 8))
    for lvl, expected_special in tier_expected_special:
        vm.write_u8(vm.addr("actual_level"), lvl)
        for seed in range(256):
            vm.write_u8(vm.addr("SEED"), seed)
            ticks = vm.call("generate_new_level_asm", max_ticks=500_000)
            assert ticks < 500_000, f"seed={seed} lvl={lvl} took {ticks} T-states"
            assert vm.read_u8(vm.addr("NUMBER_OF_ROOMS")) == 0, (
                f"seed={seed} lvl={lvl} did not place all rooms"
            )
            assert vm.read_u8(vm.addr("secret_wall_room")) != 0xFF, (
                f"seed={seed} lvl={lvl} missing secret wall connector room"
            )
            n = vm.read_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"))
            assert expected_special + 1 <= n <= 25, (
                f"seed={seed} lvl={lvl} invalid room count {n}"
            )
            raw = vm.read_bytes(vm.addr("generated_rooms"), n * 4)
            ids = {raw[i * 4] for i in range(n)}
            assert len(ids) == n, f"seed={seed} lvl={lvl} duplicate room indices"
            rtypes = [raw[i * 4 + 2] for i in range(n)]
            assert raw[2] == 10, f"seed={seed} lvl={lvl} first entry is not INITIAL_ROOM"
            special_count = sum(1 for r in rtypes if 2 <= r <= 9)
            assert special_count == expected_special, (
                f"seed={seed} lvl={lvl} expected {expected_special} special rooms, got {special_count}"
            )
            for i in range(n):
                idx, conn, rtype = raw[i * 4], raw[i * 4 + 1], raw[i * 4 + 2]
                assert 0 <= idx <= 63
                assert 1 <= rtype <= 10
                for bit, delta in ((128, 8), (64, -8), (32, 1), (16, -1)):
                    if conn & bit:
                        assert ((idx + delta) & 0xFF) in ids, (
                            f"seed={seed} lvl={lvl} dangling door from {idx} delta {delta}"
                        )


def test_reset_matrix_clears_cell_63_and_downward_expansion_reaches_63(vm: TradAmsVM) -> None:
    """Verify LEVEL_MATRIX + 63 is zeroed by reset_matrix_value and reachable downward from cell 55."""
    matrix_addr = vm.addr("LEVEL_MATRIX")
    vm.write_u8(matrix_addr + 63, 0x5A)
    vm.call("reset_matrix_value")
    assert vm.read_u8(matrix_addr + 63) == 0

    vm.call("reset_constr_values")
    vm.write_u8(vm.addr("INDEX"), 55)
    vm.call("look_for_posibles_positions")
    # INDEX_HOLES[0] is the DOWN candidate (55 + 8 = 63)
    assert vm.read_u8(vm.addr("INDEX_HOLES")) == 63

    # Also verify generate_new_level_asm clears a sentinel at cell 63 unless occupied by a real room
    vm.write_u8(matrix_addr + 63, 0x5A)
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("SEED"), 0x08)
    vm.call("generate_new_level_asm")
    assert vm.read_u8(matrix_addr + 63) != 0x5A


def test_add_connector_rooms_bounded_when_boxed_in(vm: TradAmsVM) -> None:
    """Verify add_connector_rooms terminates within 500 T-states and signals failure when ROOM_HOLES is all zeros."""
    vm.write_u8(vm.addr("NUMBER_OF_ROOMS"), 3)
    vm.write_bytes(vm.addr("ROOM_HOLES"), [0, 0, 0, 0])
    ticks = vm.call("add_connector_rooms", max_ticks=500)
    assert ticks < 500
    assert (vm.cpu.f & 0x01) == 1  # CF = 1 (failure)
    assert vm.cpu.a != 0


def test_initial_room_placement_varies_across_seeds(vm: TradAmsVM) -> None:
    """Verify select_initial_position_and_include_initial_room places INITIAL_ROOM_ID at varied cells 0..63."""
    matrix_addr = vm.addr("LEVEL_MATRIX")
    placed_indices: set[int] = set()
    for seed in (0x01, 0x08, 0x2A, 0x55, 0x7F, 0xA3, 0xC4, 0xF1):
        vm.call("reset_matrix_value")
        vm.call("cpct_setSeed_lcg_u8_asm", l=seed)
        vm.call("select_initial_position_and_include_initial_room")
        idx = vm.read_u8(vm.addr("INDEX"))
        assert 0 <= idx <= 63
        assert vm.read_u8(matrix_addr + idx) == 10  # INITIAL_ROOM_ID
        placed_indices.add(idx)
    assert len(placed_indices) >= 4
    assert any(idx != 0 for idx in placed_indices)


def test_main_menu_wait_advances_entropy_into_seed() -> None:
    """Verify main_menu wait iterations advance entropy into SEED and differ across wait durations."""
    observed_seeds: list[int] = []
    for wait_frames in (1, 5, 17):
        vm_run = TradAmsVM()
        vm_run.write_u8(vm_run.addr("SEED"), 0x08)
        vm_run.write_u8(vm_run.addr("menu_entropy_tick"), 0)

        scan_count = 0
        trigger_scan: int | None = None
        tick_addr = vm_run.addr("menu_entropy_tick")

        def on_row_select(row: int) -> None:
            nonlocal scan_count
            if row == 0:
                scan_count += 1

        def on_row_read(
            row: int,
            kbd: CPCKeyboardMatrix,
            run_vm: TradAmsVM = vm_run,
            target_frames: int = wait_frames,
            entropy_addr: int = tick_addr,
        ) -> None:
            nonlocal trigger_scan
            # Press Key_Space (0x8005 -> row 5, bit 7 active-low) for a single scan
            # once menu_entropy_tick reaches wait_frames, then release for _mm_wait_release2.
            if row == 5:
                if run_vm.read_u8(entropy_addr) == target_frames:
                    if trigger_scan is None:
                        trigger_scan = scan_count
                    if scan_count == trigger_scan:
                        kbd.press(0x8005)
                    else:
                        kbd.release(0x8005)
                else:
                    kbd.release(0x8005)

        vm_run.attach_keyboard(on_row_select=on_row_select, on_row_read=on_row_read)

        vm_run.call("main_menu", max_ticks=5_000_000)
        assert vm_run.read_u8(vm_run.addr("menu_entropy_tick")) == wait_frames
        observed_seeds.append(vm_run.read_u8(vm_run.addr("SEED")))

    assert len(set(observed_seeds)) == len(observed_seeds), (
        f"Expected distinct SEEDs for different wait durations, got {observed_seeds}"
    )
    assert any(s != 0x08 for s in observed_seeds)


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
    def read_tile(x: int, y: int) -> list[bytes]:
        return vm.read_box_vram(x, y, 4, 16)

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


def test_locked_door_denial_banner_sfx_debounce_and_room_entry_reset(vm: TradAmsVM) -> None:
    """Verify locked door with 0 keys plays SFX_DENY (10), shows NEED KEY, debounces 25 ticks, and resets on room entry."""
    expected_row2 = TradAmsVM.render_hud_row2("DOOR_MSG_NEED_KEY")

    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("player_bag") + 1, 0)  # 0 keys
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("door_deny_cd"), 0)
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("actual_action"), 0x0F)
    vm.write_bytes(vm.addr("EXISTING_DOORS"), [0, 0xFF, 0xFF, 0xFF])  # locked left door
    lx = vm.read_u8(vm.addr("left_door_position"))
    ly = vm.read_u8(vm.addr("left_door_position") + 3)
    vm.write_entity(vm.addr("player_position"), x=lx, w=4, y=ly, h=16)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)

    vm.call("doors_collision_asm")

    assert vm.read_u8(vm.addr("EXISTING_DOORS")) == 0
    assert vm.read_u8(vm.addr("change_room")) == 0
    assert vm.read_u8(vm.addr("sfx_active")) == 10
    assert vm.read_u8(vm.addr("door_deny_cd")) == 25
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    row2 = vm.read_hud_row2()
    assert row2 == expected_row2

    # Next frame while still pushing into door: debounced (no SFX or banner spam)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("door_deny_cd")) == 24
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0

    # Tick down remaining 24 frames: on the 24th frame cd drops 1->0 and re-triggers denial
    for _ in range(23):
        vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("door_deny_cd")) == 1
    assert vm.read_u8(vm.addr("sfx_active")) == 0

    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 10
    assert vm.read_u8(vm.addr("door_deny_cd")) == 25

    # Room transition via update_actual_room resets door_deny_cd and shop_deny_cd to 0
    vm.write_u8(vm.addr("shop_deny_cd"), 20)
    vm.write_u8(vm.addr("change_room"), 1)  # CONNECT_RIGHT
    vm.write_bytes(0x9000, [2, 0x0F, 1, 1])  # finished connector room
    vm.call("update_actual_room", hl=0x9000, ix=vm.addr("actual_room"))
    assert vm.read_u8(vm.addr("door_deny_cd")) == 0
    assert vm.read_u8(vm.addr("shop_deny_cd")) == 0


@pytest.mark.parametrize(
    ("door_idx", "loop_b", "door_pos_sym", "open_bit", "initial_doors"),
    [
        (0, 4, "left_door_position", 0x01, [0, 1, 0, 1]),
        (1, 3, "right_door_position", 0x02, [1, 0, 1, 0]),
        (2, 2, "up_door_position", 0x04, [1, 0, 0, 1]),
    ],
    ids=["left", "right", "up"],
)
def test_locked_door_key_unlock_preserves_hl_and_isolates_collided_door(
    vm: TradAmsVM,
    door_idx: int,
    loop_b: int,
    door_pos_sym: str,
    open_bit: int,
    initial_doors: list[int],
) -> None:
    """Verify unlocking LEFT/RIGHT/UP doors preserves HL/BC and does not corrupt remaining door iterations."""
    # Direct check_door_changes contract: preserves HL and BC on the unlock path
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("player_bag") + 1, 2)
    vm.write_bytes(vm.addr("EXISTING_DOORS"), initial_doors)
    vm.write_u8(vm.addr("actual_room") + 1, 0xF0)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    expected_hl = vm.addr("entity_doors_asm") + (door_idx + 1) * 2
    expected_bc = (loop_b << 8) | 0x5A
    vm.call(
        "check_door_changes",
        ix=vm.addr("EXISTING_DOORS") + door_idx,
        bc=expected_bc,
        hl=expected_hl,
    )
    assert vm.cpu.hl == expected_hl
    assert vm.cpu.bc == expected_bc
    assert vm.read_u8(vm.addr("player_bag") + 1) == 1
    assert vm.read_u8(vm.addr("actual_room") + 1) == (0xF0 | open_bit)
    assert vm.read_u8(vm.addr("sfx_active")) == 7

    # End-to-end doors_collision_asm with all 4 doors active (mix of locked & open)
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("player_bag") + 1, 3)
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("door_deny_cd"), 0)
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("actual_action"), 0x0F)
    vm.write_u8(vm.addr("change_room"), 0)
    vm.write_u8(vm.addr("actual_room") + 1, 0xF0)
    vm.write_bytes(vm.addr("EXISTING_DOORS"), initial_doors)
    dx = vm.read_u8(vm.addr(door_pos_sym))
    dy = vm.read_u8(vm.addr(door_pos_sym) + 3)
    vm.write_entity(vm.addr("player_position"), x=dx, w=4, y=dy, h=16)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)

    vm.call("doors_collision_asm")

    expected_doors = list(initial_doors)
    expected_doors[door_idx] = 1
    assert list(vm.read_bytes(vm.addr("EXISTING_DOORS"), 4)) == expected_doors
    assert vm.read_u8(vm.addr("player_bag") + 1) == 2
    assert vm.read_u8(vm.addr("actual_room") + 1) == (0xF0 | open_bit)
    assert vm.read_u8(vm.addr("sfx_active")) == 7
    assert vm.read_u8(vm.addr("change_room")) == 0


def test_unaffordable_shop_item_denial_banner_sfx_debounce_and_reset(vm: TradAmsVM) -> None:
    """Verify confirming an unaffordable shop item plays SFX_DENY (10), shows NEED BITS, and debounces 25 ticks."""
    expected_row2 = TradAmsVM.render_hud_row2("OBJ_MSG_NEED_BITS")

    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)
    vm.write_u8(vm.addr("player_bag"), 1)  # < price 2
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)

    # Hovering without confirm press does not trigger deny SFX
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("shop_deny_cd")) == 0
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0

    # Pressing confirm (Space / Joy0 Fire 1) triggers SFX_DENY and NEED BITS
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")

    assert vm.read_u8(vm.addr("all_objects")) != 0
    assert vm.read_u8(vm.addr("player_bag")) == 1
    assert vm.read_u8(vm.addr("sfx_active")) == 10
    assert vm.read_u8(vm.addr("shop_deny_cd")) == 25
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    row2 = vm.read_hud_row2()
    assert row2 == expected_row2

    # Next frame (release + re-press while shop_deny_cd > 0): debounced
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_deny_cd")) == 24
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_deny_cd")) == 23
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0

    # Leaving the room (hide_room_objects_asm) clears shop_deny_cd, shop_hover_slot, and shop_confirm_prev
    vm.call("hide_room_objects_asm")
    assert vm.read_u8(vm.addr("shop_deny_cd")) == 0
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0xFF
    assert vm.read_u8(vm.addr("shop_confirm_prev")) == 0


def test_shop_hover_preview_no_flicker_and_zero_cost(vm: TradAmsVM) -> None:
    """Walking onto any priced store item shows ITEM_PICKUP_MSGS on row 2, spends 0 bits, and avoids redraw flicker."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.write_u8(vm.addr("object_room_variant"), 0)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_u8(vm.addr("player_bag"), 10)
    vm.write_u8(vm.addr("actual_action"), 0)

    obj_ids = vm.read_bytes(vm.addr("all_objects"), 3)
    slot_xs = (22, 38, 54)
    for slot, (item_id, sx) in enumerate(zip(obj_ids, slot_xs)):
        assert item_id != 0
        ref = TradAmsVM()
        ref.call("get_item_pickup_msg_asm", a=item_id)
        ref.call("hud_show_sticky_msg_asm", hl=ref.cpu.hl)
        expected_row2 = ref.read_hud_row2()

        vm.write_entity(vm.addr("player_position"), x=sx, w=4, y=92, h=16)
        vm.call("objects_collision_asm")

        assert vm.read_u8(vm.addr("shop_hover_slot")) == slot
        assert vm.read_u8(vm.addr("player_bag")) == 10
        assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
        row2 = vm.read_hud_row2()
        assert row2 == expected_row2

        # Subsequent frame on same slot must NOT redraw HUD row 2 (no flicker)
        sentinel_addr = vm.cpc_vram_addr(2, 12)
        vm.write_u8(sentinel_addr, 0xA5)
        vm.call("objects_collision_asm")
        assert vm.read_u8(sentinel_addr) == 0xA5


def test_shop_confirm_suppresses_player_shot_and_hold_does_not_autobuy(vm: TradAmsVM) -> None:
    """Confirming a shop purchase fires no projectile, and holding Space does not auto-buy adjacent items."""
    vm.call("initialize_player_asm")
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.write_u8(vm.addr("object_room_variant"), 0)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_u8(vm.addr("player_bag"), 10)
    vm.write_u8(vm.addr("aim_action"), 0)

    # Frame 1: walk onto slot 0 (price 2) -> enters hover
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16, lx=22, ly=92)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("player_update_asm")
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 0

    # Frame 2: press Space (bit 4) -> player_update_asm suppresses shot, objects_collision_asm buys slot 0
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("active_attack_count")) == 0
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("player_bag")) == 8
    assert vm.read_u8(vm.addr("all_objects")) == 0
    assert vm.read_u8(vm.addr("all_objects_price")) == 0
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0xFF

    # Frame 3: keep Space held (0x10) and move onto adjacent slot 1 (price 3) -> must NOT auto-buy
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16, lx=38, ly=92)
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects") + 1) != 0
    assert vm.read_u8(vm.addr("player_bag")) == 8
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 1

    # Frame 4: release Space -> still not bought
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects") + 1) != 0
    assert vm.read_u8(vm.addr("player_bag")) == 8

    # Frame 5: fresh Space press -> now buys slot 1 without firing a shot
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("active_attack_count")) == 0
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects") + 1) == 0
    assert vm.read_u8(vm.addr("player_bag")) == 5


def test_shop_leave_pedestal_restores_banner_and_free_pickup_still_instant(vm: TradAmsVM) -> None:
    """Leaving a pedestal restores SR_LBL_SHOP / SR_LBL_SHOP_SALE (respecting timed messages), and free pickups stay instant."""
    expected_shop = TradAmsVM.render_hud_row2("SR_LBL_SHOP", sticky=True)
    expected_sale = TradAmsVM.render_hud_row2("SR_LBL_SHOP_SALE", sticky=True)
    expected_need = TradAmsVM.render_hud_row2("OBJ_MSG_NEED_BITS", sticky=True)

    # 1. Normal store: hover -> leave -> immediately restores SR_LBL_SHOP
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.write_u8(vm.addr("object_room_variant"), 0)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_u8(vm.addr("actual_action"), 0)

    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0

    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=50, h=16)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0xFF
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert vm.read_hud_row2() == expected_shop

    # 2. Sale store (object_room_variant bit 1): hover -> leave -> restores SR_LBL_SHOP_SALE
    vm.write_u8(vm.addr("object_room_variant"), 0x02)
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0
    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=50, h=16)
    vm.call("objects_collision_asm")
    assert vm.read_hud_row2() == expected_sale

    # 3. Timed NEED BITS message preserved on leave, then SR_LBL_SHOP_SALE restored on timer expiry
    vm.write_u8(vm.addr("player_bag"), 0)
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50

    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=50, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0xFF
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_hud_row2() == expected_need

    for _ in range(49):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 1
    vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert vm.read_hud_row2() == expected_sale

    # 4. Free pickup (price == 0) still collects immediately on contact with actual_action == 0
    vm.call("reset_objects_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0xFF
    assert vm.read_u8(vm.addr("shop_confirm_prev")) == 0
    vm.write_u8(vm.addr("player_bag"), 2)
    vm.call("set_object_screen_asm", d=3, bc=(60 << 8) | 30)  # Free bit coin (+1)
    vm.write_entity(vm.addr("player_position"), x=30, w=4, y=60, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("player_bag")) == 3
    assert vm.read_u8(vm.addr("all_objects")) == 0





def _setup_two_room_floor(vm: TradAmsVM, room_type: int) -> None:
    """Configure a 2-room floor: room 10 (INITIAL_ROOM) connected RIGHT (+1) to room 11 (room_type)."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("breached_room_hard"), 0)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 2)
    gen = vm.addr("generated_rooms")
    # Room 10: INITIAL_ROOM (10), RIGHT open (0x20 | 0x02), finished=1
    # Room 11: target room_type, LEFT open (0x10 | 0x01), finished=0
    vm.write_bytes(gen, [10, 0x22, 10, 1, 11, 0x11, room_type, 0])
    vm.write_bytes(vm.addr("actual_room"), [10, 0x22, 10, 1])


@pytest.mark.parametrize(
    ("room_type", "expected_sr_mode"),
    [
        (2, 1),  # PUZZLE_ROOM -> sr_mode 1
        (3, 2),  # TEMPLE_ROOM -> sr_mode 2
        (7, 3),  # BET_ROOM    -> sr_mode 3
    ],
)
def test_unfinished_special_rooms_remain_interactive_across_exits(
    vm: TradAmsVM, room_type: int, expected_sr_mode: int
) -> None:
    """Verify untouched PUZZLE, TEMPLE, and BET rooms stay unfinished on exit and restore interactivity on re-entry."""
    _setup_two_room_floor(vm, room_type)

    # Enter special room (10 -> 11, delta +1)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0
    assert vm.read_u8(vm.addr("sr_mode")) == expected_sr_mode

    # Exit untouched special room back to room 10 (delta -1 = 0xFF)
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 10
    # Descriptor for room 11 in generated_rooms must still have finished == 0
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 0

    # Re-enter special room (10 -> 11) -> interactivity restored
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0
    assert vm.read_u8(vm.addr("sr_mode")) == expected_sr_mode


def test_completed_special_rooms_stay_finished_on_reentry(vm: TradAmsVM) -> None:
    """Verify completed PUZZLE, used TEMPLE, and exhausted BET rooms stay finished and non-interactive on re-entry."""
    # 1. Completed PUZZLE_ROOM
    _setup_two_room_floor(vm, 2)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 1
    # Mark all 4 plates pressed with 0 active enemies -> completes puzzle
    vm.write_u8(vm.addr("sr_mode") + 1, 0x0F)  # sr_plates = 0x0F
    vm.call("update_special_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    # Exit and re-enter -> stays finished & non-interactive
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 1
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("sr_mode")) == 0

    # 2. Used TEMPLE_ROOM altar
    _setup_two_room_floor(vm, 3)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 2
    vm.write_u8(vm.addr("player_life"), 4)
    vm.write_u8(vm.addr("sr_mode") + 3, 0)  # sr_cooldown = 0
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
    vm.call("update_special_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 1
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("sr_mode")) == 0

    # 3. Exhausted BET_ROOM (all 3 uses)
    _setup_two_room_floor(vm, 7)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 3
    vm.write_u8(vm.addr("player_bag"), 10)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
    for _ in range(3):
        vm.write_u8(vm.addr("sr_mode") + 3, 0)  # sr_cooldown = 0
        vm.call("update_special_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 1
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("sr_mode")) == 0


def test_bet_room_single_wager_prevents_infinite_gambling_on_reentry(vm: TradAmsVM) -> None:
    """Verify leaving BET_ROOM after 1 wager preserves 2 remaining uses on re-entry, marks finished on the 3rd wager, and resets on new level."""
    _setup_two_room_floor(vm, 7)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 3
    assert vm.read_u8(vm.addr("sr_mode") + 2) == 3  # sr_uses == 3
    assert vm.read_u8(vm.addr("sr_bet_uses_rem")) == 3

    vm.write_u8(vm.addr("player_bag"), 10)
    vm.write_u8(vm.addr("sr_mode") + 3, 0)  # sr_cooldown = 0
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
    vm.call("update_special_room_asm", max_ticks=500_000)

    # Still active with 2 uses remaining and room still unfinished
    assert vm.read_u8(vm.addr("sr_mode")) == 3
    assert vm.read_u8(vm.addr("sr_mode") + 2) == 2
    assert vm.read_u8(vm.addr("sr_bet_uses_rem")) == 2
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0

    # Exit and re-enter -> BET_ROOM restores with exactly 2 uses remaining (not 3)
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 0
    assert vm.read_u8(vm.addr("sr_bet_uses_rem")) == 2

    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0
    assert vm.read_u8(vm.addr("sr_mode")) == 3
    assert vm.read_u8(vm.addr("sr_mode") + 2) == 2

    # Spend 2nd wager -> 1 use remaining, still unfinished
    vm.write_u8(vm.addr("player_bag"), 10)
    vm.write_u8(vm.addr("sr_mode") + 3, 0)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
    vm.call("update_special_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 3
    assert vm.read_u8(vm.addr("sr_mode") + 2) == 1
    assert vm.read_u8(vm.addr("sr_bet_uses_rem")) == 1
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0

    # Spend 3rd wager -> exhausted and marked finished
    vm.write_u8(vm.addr("player_bag"), 10)
    vm.write_u8(vm.addr("sr_mode") + 3, 0)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
    vm.call("update_special_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    assert vm.read_u8(vm.addr("sr_mode") + 2) == 0
    assert vm.read_u8(vm.addr("sr_bet_uses_rem")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1

    # Exit and re-enter -> stays finished and non-interactive
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 1
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("sr_mode")) == 0

    # New level generation resets sr_bet_uses_rem back to 3 (both >0 and 0 rooms)
    vm.call("reset_generated_rooms_asm")
    assert vm.read_u8(vm.addr("sr_bet_uses_rem")) == 3
    vm.write_u8(vm.addr("sr_bet_uses_rem"), 1)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 0)
    vm.call("reset_generated_rooms_asm")
    assert vm.read_u8(vm.addr("sr_bet_uses_rem")) == 3


def test_puzzle_plate_press_sets_dirty_groups_and_plays_sfx(vm: TradAmsVM) -> None:
    """Verify stepping on a puzzle plate flags dirty_groups bit 0 for immediate redraw and plays SFX ID 7."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("setup_puzzle_room_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)

    # Step onto plate 0 at (18, 64)
    vm.write_entity(vm.addr("player_position"), x=18, w=4, y=64, h=16)
    vm.call("update_special_room_asm", max_ticks=500_000)

    assert vm.read_u8(vm.addr("sr_mode") + 1) == 0x01  # sr_plates bit 0 set
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0x01
    assert vm.read_u8(vm.addr("sfx_active")) == 7

    # draw_special_room_asm consumes dirty_groups bit 0 on the same frame
    vm.call("draw_special_room_asm", max_ticks=500_000)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) == 0


def test_special_room_success_sfx_cues(vm: TradAmsVM) -> None:
    """Verify Puzzle completion (8), Temple sacrifice (3), Bet wins (6), and Bet lose (10) trigger expected SFX IDs."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("audio_muted"), 0)

    # 1. Puzzle completion -> SFX ID 8
    vm.call("setup_puzzle_room_asm")
    vm.write_u8(vm.addr("sr_mode") + 1, 0x0F)  # all 4 plates pressed
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.call("update_special_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    assert vm.read_u8(vm.addr("sfx_active")) == 8

    # 2. Temple sacrifice -> SFX ID 3
    vm.call("setup_temple_room_asm")
    vm.write_u8(vm.addr("player_life"), 4)
    vm.write_u8(vm.addr("sr_cooldown"), 0)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.call("update_special_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == 0
    assert vm.read_u8(vm.addr("player_life")) == 3
    assert vm.read_u8(vm.addr("sfx_active")) == 3

    # 3. Bet Room outcomes -> win +4 bits (6), win item (6), lose (10)
    seen_win_bits = False
    seen_win_item = False
    seen_lose = False
    for seed in range(64):
        vm.call("reset_objects_asm")
        vm.call("cpct_setSeed_lcg_u8_asm", l=seed)
        vm.write_u8(vm.addr("sr_bet_uses_rem"), 3)
        vm.call("setup_bet_room_asm")
        vm.write_u8(vm.addr("player_bag"), 10)
        vm.write_u8(vm.addr("sr_cooldown"), 0)
        vm.write_u8(vm.addr("dirty_groups"), 0)
        vm.write_u8(vm.addr("sfx_active"), 0)
        vm.write_u8(vm.addr("sfx_prio"), 0)
        vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
        vm.call("update_special_room_asm", max_ticks=500_000)

        bits_after = vm.read_u8(vm.addr("player_bag"))
        obj_spawned = (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0
        sfx_id = vm.read_u8(vm.addr("sfx_active"))
        if bits_after == 12:
            assert sfx_id == 6
            seen_win_bits = True
        elif bits_after == 8 and obj_spawned:
            assert sfx_id == 6
            seen_win_item = True
        else:
            assert bits_after == 8 and not obj_spawned
            assert sfx_id == 10
            seen_lose = True

        if seen_win_bits and seen_win_item and seen_lose:
            break

    assert seen_win_bits, "Expected to observe Bet Room +4 bits win path"
    assert seen_win_item, "Expected to observe Bet Room win item path"
    assert seen_lose, "Expected to observe Bet Room lose path"


@pytest.mark.parametrize("room_type", [1, 5, 6, 8])
def test_non_gated_rooms_still_mark_finished_on_exit(vm: TradAmsVM, room_type: int) -> None:
    """Verify CONNECTOR, HIDDEN, STORE, and OBJECT rooms still mark finished on exit to prevent farming."""
    _setup_two_room_floor(vm, room_type)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11

    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 1


def _blast_locked_right_door(vm: TradAmsVM) -> None:
    """Blast the locked RIGHT door (DOORS_POSITIONS[2]) from the current room."""
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("draw_connection_room")
    assert vm.read_u8(vm.addr("EXISTING_DOORS") + 1) == 0  # RIGHT door locked
    dp_addr = vm.addr("DOORS_POSITIONS") + 2 * 2  # dir 2 = RIGHT
    door_x = vm.read_u8(dp_addr)
    door_y = vm.read_u8(dp_addr + 1)
    mine_ent = 0xB900
    vm.write_entity(mine_ent, x=door_x, w=4, y=door_y, h=12)
    vm.call("try_blast_locked_doors_asm", iy=mine_ent)


@pytest.mark.parametrize(
    ("dx", "dy", "expected_hit"),
    [
        (13, 0, True),
        (-13, 0, True),
        (14, 0, False),
        (-14, 0, False),
        (0, 25, True),
        (0, -25, True),
        (0, 26, False),
        (0, -26, False),
        (13, 25, True),
        (-13, -25, True),
        (13, 26, False),
        (14, 25, False),
    ],
)
def test_blast_locked_door_range_boundaries(
    vm: TradAmsVM, dx: int, dy: int, expected_hit: bool
) -> None:
    """Verify locked-door blast proximity enforces strict |dx| < 14 and |dy| < 26 bounds."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("secret_wall_room"), 0xFF)
    vm.write_u8(vm.addr("breached_room_hard"), 0)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 2)
    vm.write_bytes(vm.addr("generated_rooms"), [10, 0x20, 10, 1, 11, 0x11, 6, 0])
    vm.write_bytes(vm.addr("actual_room"), [10, 0x20, 10, 1])
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("draw_connection_room")
    assert vm.read_u8(vm.addr("EXISTING_DOORS") + 1) == 0  # RIGHT door locked

    dp_addr = vm.addr("DOORS_POSITIONS") + 2 * 2  # dir 2 = RIGHT (x=76, y=88)
    door_x = vm.read_u8(dp_addr)
    door_y = vm.read_u8(dp_addr + 1)
    mine_ent = 0xB900
    vm.write_entity(mine_ent, x=door_x + dx, w=4, y=door_y + dy, h=12)
    vm.call("try_blast_locked_doors_asm", iy=mine_ent)

    if expected_hit:
        assert vm.read_u8(vm.addr("EXISTING_DOORS") + 1) == 1
        assert (vm.read_u8(vm.addr("actual_room") + 1) & 0x02) != 0
        assert vm.read_u8(vm.addr("breached_room_id")) == 11
    else:
        assert vm.read_u8(vm.addr("EXISTING_DOORS") + 1) == 0
        assert (vm.read_u8(vm.addr("actual_room") + 1) & 0x02) == 0
        assert vm.read_u8(vm.addr("breached_room_id")) == 0xFF


def test_breach_ambush_scoped_to_target_room_only(vm: TradAmsVM) -> None:
    """Verify blasting a locked door triggers the ambush only once when entering that breached room."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("secret_wall_room"), 0xFF)
    vm.write_u8(vm.addr("breached_room_hard"), 0)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 3)
    gen = vm.addr("generated_rooms")
    # Room 10 (INITIAL_ROOM, fin=1): DOWN open (0x88) to room 18, RIGHT locked (0x20) to room 11
    # Room 11 (STORE_ROOM, fin=0):   LEFT open (0x11) to room 10
    # Room 18 (CONNECTOR_ROOM, fin=1): UP open (0x44) to room 10
    vm.write_bytes(gen, [10, 0xA8, 10, 1, 11, 0x11, 6, 0, 18, 0x44, 1, 1])
    vm.write_bytes(vm.addr("actual_room"), [10, 0xA8, 10, 1])

    _blast_locked_right_door(vm)
    assert vm.read_u8(vm.addr("breached_room_id")) == 11
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0

    # Entering unrelated cleared room 18 (DOWN = +8) must NOT trigger ambush or consume breach
    vm.write_u8(vm.addr("change_room"), 8)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 18
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0
    assert vm.read_u8(vm.addr("breached_room_id")) == 11

    # Return to room 10 (UP = -8 = 0xF8): still no ambush, breach remains armed for room 11
    vm.write_u8(vm.addr("change_room"), 0xF8)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 10
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("breached_room_id")) == 11

    # Entering the breached room 11 (RIGHT = +1) triggers the ambush and consumes breached_room_id
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("breached_room_id")) == 0xFF
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a > 0

    # Clear ambush, exit, and re-enter room 11: ambush must not fire a second time
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 10
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0


def test_breach_combat_room_and_puzzle_room_no_leak(vm: TradAmsVM) -> None:
    """Verify breached combat rooms spawn 4 EVAR_BREACHED enemies and breached puzzle rooms do not leak."""
    # 1. Breached unvisited CONNECTOR_ROOM (type 1)
    _setup_two_room_floor(vm, 1)
    vm.write_u8(vm.addr("secret_wall_room"), 0xFF)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("generated_rooms") + 1, 0x20)  # Room 10 RIGHT locked
    vm.write_u8(vm.addr("actual_room") + 1, 0x20)

    _blast_locked_right_door(vm)
    assert vm.read_u8(vm.addr("breached_room_id")) == 11

    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("breached_room_id")) == 0xFF
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 4
    variants = vm.read_bytes(vm.addr("enemy_variant_mask"), 4)
    assert all(v == 0x06 for v in variants)

    # 2. Breached unvisited PUZZLE_ROOM (type 2) must not leak breached_room_hard to the next room
    _setup_two_room_floor(vm, 2)
    vm.write_u8(vm.addr("secret_wall_room"), 0xFF)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("generated_rooms") + 1, 0x20)  # Room 10 RIGHT locked
    vm.write_u8(vm.addr("actual_room") + 1, 0x20)

    _blast_locked_right_door(vm)
    assert vm.read_u8(vm.addr("breached_room_id")) == 11

    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("breached_room_id")) == 0xFF

    # Leave puzzle room back to room 10: breached_room_hard must be cleared and no ambush spawned
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 10
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0


@pytest.mark.parametrize(
    ("room_type", "expected_sr_mode"),
    [
        (3, 2),  # TEMPLE_ROOM -> sr_mode 2
        (7, 3),  # BET_ROOM    -> sr_mode 3
    ],
)
def test_breach_clear_keeps_temple_and_bet_rooms_unfinished(
    vm: TradAmsVM, room_type: int, expected_sr_mode: int
) -> None:
    """Verify clearing a breach wave in TEMPLE_ROOM or BET_ROOM unlocks doors without marking the room finished."""
    _setup_two_room_floor(vm, room_type)
    vm.write_u8(vm.addr("secret_wall_room"), 0xFF)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("generated_rooms") + 1, 0x20)  # Room 10 RIGHT locked
    vm.write_u8(vm.addr("actual_room") + 1, 0x20)

    _blast_locked_right_door(vm)
    assert vm.read_u8(vm.addr("breached_room_id")) == 11

    # Enter breached special room -> breach wave spawns while special room is active
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0
    assert vm.read_u8(vm.addr("sr_mode")) == expected_sr_mode
    assert vm.read_u8(vm.addr("room_combat_locked")) != 0
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a > 0

    # Clear breach wave -> doors unlock, actual_room[3] stays 0
    vm.call("reset_enemies_room_asm")
    vm.call("check_room_clear_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("room_combat_locked")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0

    # Exit back to room 10 -> generated_rooms still records finished == 0
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 10
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 0

    # Re-enter room 11 -> sr_mode is restored and room remains unfinished
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("actual_room") + 3) == 0
    assert vm.read_u8(vm.addr("sr_mode")) == expected_sr_mode
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0


@pytest.mark.parametrize(
    ("room_type", "expected_sr_mode"),
    [
        (3, 2),  # TEMPLE_ROOM -> sr_mode 2
        (7, 3),  # BET_ROOM    -> sr_mode 3
    ],
)
def test_breach_clear_preserves_finished_temple_and_bet_rooms(
    vm: TradAmsVM, room_type: int, expected_sr_mode: int
) -> None:
    """Verify TEMPLE_ROOM and BET_ROOM completed during or before combat keep actual_room[3] == 1 after check_room_clear_asm."""
    _setup_two_room_floor(vm, room_type)
    vm.write_u8(vm.addr("secret_wall_room"), 0xFF)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("generated_rooms") + 1, 0x20)  # Room 10 RIGHT locked
    vm.write_u8(vm.addr("actual_room") + 1, 0x20)

    _blast_locked_right_door(vm)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("sr_mode")) == expected_sr_mode
    assert vm.read_u8(vm.addr("room_combat_locked")) != 0

    # Complete altar / exhaust all 3 wagers during breach combat
    if room_type == 3:
        vm.write_u8(vm.addr("player_life"), 4)
        vm.write_u8(vm.addr("sr_mode") + 3, 0)  # sr_cooldown = 0
        vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
        vm.call("update_special_room_asm", max_ticks=500_000)
    else:
        vm.write_u8(vm.addr("player_bag"), 10)
        vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
        for _ in range(3):
            vm.write_u8(vm.addr("sr_mode") + 3, 0)  # sr_cooldown = 0
            vm.call("update_special_room_asm", max_ticks=500_000)

    assert vm.read_u8(vm.addr("sr_mode")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1

    # Clearing the breach wave must unlock doors while preserving actual_room[3] == 1
    vm.call("reset_enemies_room_asm")
    vm.call("check_room_clear_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("room_combat_locked")) == 0
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1

    # Exit and re-enter -> stays finished & non-interactive
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 1

    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("sr_mode")) == 0


def test_breached_room_id_cleared_on_floor_and_game_reset(vm: TradAmsVM) -> None:
    """Verify reset_generated_rooms_asm (even when 0 rooms) and reset_room_state clear breached_room_id."""
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 0)
    vm.write_u8(vm.addr("breached_room_id"), 11)
    vm.call("reset_generated_rooms_asm")
    assert vm.read_u8(vm.addr("breached_room_id")) == 0xFF

    vm.write_u8(vm.addr("breached_room_id"), 19)
    vm.write_u8(vm.addr("breached_room_hard"), 1)
    vm.call("reset_room_state")
    assert vm.read_u8(vm.addr("breached_room_id")) == 0xFF
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0
    assert vm.cpu.a == 0


def test_store_room_reentry_preserves_discount_variant_and_sale_banner(vm: TradAmsVM) -> None:
    """Verify discounted STORE_ROOM recomputes OVAR_STORE_DISCOUNT on re-entry and keeps SR_LBL_SHOP_SALE across hover/toast restore."""
    expected_sale = TradAmsVM.render_hud_row2("SR_LBL_SHOP_SALE", sticky=True)
    expected_shop = TradAmsVM.render_hud_row2("SR_LBL_SHOP", sticky=True)

    # 1. Discounted store: room_id=11, actual_level=2 -> (11 + 2) & 1 == 1
    _setup_two_room_floor(vm, 6)  # STORE_ROOM
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)

    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("object_room_variant")) == 0x02
    assert vm.read_u8(vm.addr("active_objects_count")) == 3
    assert list(vm.read_bytes(vm.addr("all_objects_price"), 3)) == [1, 2, 4]
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert vm.read_hud_row2() == expected_sale

    # Exit to INITIAL_ROOM -> clears object_room_variant
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 10
    assert vm.read_u8(vm.addr("object_room_variant")) == 0

    # Re-enter visited STORE_ROOM -> recomputes bit 1, keeps prices [1, 2, 4] (no respawn/re-discount), shows SHOP SALE
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("object_room_variant")) == 0x02
    assert vm.read_u8(vm.addr("active_objects_count")) == 3
    assert list(vm.read_bytes(vm.addr("all_objects_price"), 3)) == [1, 2, 4]
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert vm.read_hud_row2() == expected_sale

    # Hover slot 0 then step off -> restores SR_LBL_SHOP_SALE
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0
    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=50, h=16)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0xFF
    assert vm.read_hud_row2() == expected_sale

    # Timed NEED BITS toast expiry calls restore_shop_hud_msg_asm -> restores SR_LBL_SHOP_SALE
    vm.write_u8(vm.addr("player_bag"), 0)
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=50, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert vm.read_hud_row2() == expected_sale

    # 2. Non-discounted store: room_id=11, actual_level=1 -> (11 + 1) & 1 == 0
    _setup_two_room_floor(vm, 6)  # STORE_ROOM
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("object_room_variant")) == 0
    assert list(vm.read_bytes(vm.addr("all_objects_price"), 3)) == [2, 3, 5]
    assert vm.read_hud_row2() == expected_shop

    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("object_room_variant")) == 0
    assert list(vm.read_bytes(vm.addr("all_objects_price"), 3)) == [2, 3, 5]
    assert vm.read_hud_row2() == expected_shop


def test_glitch_room_entry_and_reentry_keep_object_room_variant_zero(vm: TradAmsVM) -> None:
    """Verify glitch rooms (glitch_room_active != 0) leave object_room_variant == 0 even when parity is odd."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("glitch_room_active"), 1)
    vm.write_u8(vm.addr("glitch_room_cleared"), 0)

    # First entry into glitch room: room_id=0xFE + level=1 -> odd parity, HIDDEN_ROOM (5)
    vm.write_u8(vm.addr("object_room_variant"), 0x03)
    vm.write_bytes(vm.addr("actual_room"), [0xFE, 0x11, 5, 0])
    vm.call("set_specific_setting_room", max_ticks=500_000)
    assert vm.read_u8(vm.addr("object_room_variant")) == 0

    # Re-entry into cleared glitch room (actual_room[3] == 1)
    vm.write_u8(vm.addr("object_room_variant"), 0x03)
    vm.write_bytes(vm.addr("actual_room"), [0xFE, 0x11, 5, 1])
    vm.call("set_specific_setting_room", max_ticks=500_000)
    assert vm.read_u8(vm.addr("object_room_variant")) == 0




