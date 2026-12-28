"""Tests for the 40-item catalog, High-RAM ZX7B sprite decrunch, tier pools, and boss relics."""

import pytest
from z80_harness import TradAmsVM


def test_extra_object_sprites_decompress_all_24_distinct(vm: TradAmsVM) -> None:
    """Verify init_extra_objects_sprites_asm decrunches 24 unique 64-byte sprites at SPR_CPU_OVERCLOCK."""
    base = vm.addr("SPR_CPU_OVERCLOCK")
    vm.write_u8(vm.addr("ext_obj_sprites_ready"), 0)
    vm.write_bytes(base, [0] * 1536)
    vm.call("init_extra_objects_sprites_asm")
    assert vm.read_u8(vm.addr("ext_obj_sprites_ready")) == 1

    sprites = [vm.read_bytes(base + i * 64, 64) for i in range(24)]
    for spr in sprites:
        assert any(spr)
    assert len(set(sprites)) == 24


def test_get_object_by_id_o1_lookup_for_all_tiers(vm: TradAmsVM) -> None:
    """Verify get_object_by_id indexes defined_objects_id in O(1) across all item tiers."""
    base = vm.addr("defined_objects_id")
    for obj_id in (1, 16, 17, 25, 32, 33, 36, 37, 40):
        vm.call("get_object_by_id", de=(obj_id << 8))
        assert vm.cpu.hl == base + (obj_id - 1) * 8
        assert vm.read_u8(vm.cpu.hl) == obj_id


def test_run_boss_pool_shuffles_without_duplicates(vm: TradAmsVM) -> None:
    """Verify init_run_boss_pool_asm deals all 12 boss relics (25..36) without repeats."""
    vm.call("init_run_boss_pool_asm")
    picked = []
    for _ in range(12):
        vm.call("pick_boss_item_id_asm")
        picked.append(vm.cpu.d)
    assert sorted(picked) == list(range(25, 37))


def test_boss_shot_relics_stack_player_shot_flags(vm: TradAmsVM) -> None:
    """Verify collecting boss shot relics 25, 26, 27 accumulates player_shot_flags bits."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0

    for obj_id, expected_flags in ((25, 0x01), (26, 0x03), (27, 0x07)):
        vm.call("set_object_screen_asm", de=(obj_id << 8), bc=0x5028)
        pos_hl = vm.addr("all_position_objects")
        vm.call("use_object_asm", de=(obj_id << 8), bc=0, hl=pos_hl)
        assert vm.read_u8(vm.addr("player_shot_flags")) == expected_flags


def test_boss_room_clear_drops_exclusive_boss_relic(vm: TradAmsVM) -> None:
    """Verify clearing a locked boss room spawns a boss-exclusive relic (IDs 25..36)."""
    vm.call("initialize_player_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 0])  # BOSSES_ROOM
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    dropped_id = vm.read_u8(vm.addr("all_objects"))
    assert 25 <= dropped_id <= 36


def test_new_boss_relics_35_36_grant_combo_shot_flags(vm: TradAmsVM) -> None:
    """Verify boss relics 35 and 36 grant multi-flag shot combinations (0x06 and 0x07)."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(35 << 8), bc=0x5028)
    pos_hl = vm.addr("all_position_objects")
    vm.call("use_object_asm", de=(35 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0x06

    vm.write_u8(vm.addr("player_shot_flags"), 0)
    vm.call("set_object_screen_asm", de=(36 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(36 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0x07


def test_pick_unlocked_item_id_all_five_tiers_0_to_4(vm: TradAmsVM) -> None:
    """Verify pick_unlocked_item_id_asm matches the exact item pool for tiers 0..4."""
    expected_pools = {
        0: set(range(6, 17)),
        1: set(range(6, 20)),
        2: set(range(6, 23)),
        3: set(range(6, 25)) | {37},
        4: set(range(6, 25)) | {37, 38, 39, 40},
    }
    for tier, allowed in expected_pools.items():
        vm.write_u8(vm.addr("max_unlocked_tier"), tier)
        seen = set()
        for _ in range(300):
            vm.call("pick_unlocked_item_id_asm")
            item_id = vm.cpu.d
            assert item_id in allowed, f"Tier {tier} returned unexpected {item_id}"
            seen.add(item_id)
        assert len(seen) >= 4
        if tier >= 1:
            assert any(i >= 17 for i in seen)
        if tier >= 4:
            assert any(i >= 37 for i in seen)


def test_all_new_items_33_to_40_apply_expected_effects(vm: TradAmsVM) -> None:
    """Verify items 33..40 apply their expected stat, resource, and heal effects."""
    pos_hl = vm.addr("all_position_objects")
    skills = vm.addr("player_skills")

    # 33: omega_cap (Max Life +10)
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    max_hp0 = vm.read_u8(skills + 3)
    vm.call("set_object_screen_asm", de=(33 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(33 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(skills + 3) == min(20, max_hp0 + 10)

    # 34: nova_driver (DMG +4)
    dmg0 = vm.read_u8(skills + 4)
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(34 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(34 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(skills + 4) == dmg0 + 4

    # 37: sync_crystal (Fire Rate -4, min 2)
    vm.write_u8(skills + 5, 12)
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(37 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(37 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(skills + 5) == 8

    # 38: surge_cell (Bullet Speed +2)
    vm.write_u8(skills + 6, 2)
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(38 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(38 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(skills + 6) == 4

    # 39: hex_cache (Bits +12)
    bits0 = vm.read_u8(vm.addr("player_bag"))
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(39 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(39 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("player_bag")) == bits0 + 12

    # 40: apex_shield (Heal +20 clamped to max_life)
    vm.write_u8(vm.addr("player_life"), 2)
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(40 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(40 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("player_life")) == vm.read_u8(skills + 3)


def test_hide_room_objects_and_overlap_dirty_marking(vm: TradAmsVM) -> None:
    """Verify mark_objects_dirty_if_overlap_aabb_asm sets dirty_groups bit 1 and hide_room_objects_asm finishes cleanly."""
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(6 << 8), bc=0x5028)
    vm.write_u8(vm.addr("dirty_groups"), 0)

    vm.set_overlap_aabb(40, 4, 80, 16)
    vm.call("mark_objects_dirty_if_overlap_aabb_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0

    ticks = vm.call("hide_room_objects_asm")
    assert ticks < 50_000


def test_lazy_ext_sprites_decompress_only_for_extended_ids(vm: TradAmsVM) -> None:
    """Verify draw_objects_asm skips ZX7B decrunch for IDs 1..16 and decrunches on first ID 17..40."""
    vm.call("init_mask_lut_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.call("reset_objects_asm")
    base = vm.addr("SPR_CPU_OVERCLOCK")
    vm.write_u8(vm.addr("ext_obj_sprites_ready"), 0)
    vm.write_bytes(base, [0] * 1536)

    # Spawn basic item (ID 16 = symbol_a, boundary of built-in _DATA sprites)
    vm.call("set_object_screen_asm", d=16, bc=(80 << 8) | 20)
    vm.call("draw_objects_asm")
    assert vm.read_u8(vm.addr("ext_obj_sprites_ready")) == 0
    assert vm.read_bytes(base, 1536) == bytes(1536)

    # Spawn extended item (ID 17 = cpu_overclock, first extended sprite)
    vm.call("set_object_screen_asm", d=17, bc=(80 << 8) | 40)
    vm.call("draw_objects_asm")
    assert vm.read_u8(vm.addr("ext_obj_sprites_ready")) == 1
    decompressed = vm.read_bytes(base, 1536)
    assert any(decompressed)
    sprites = [decompressed[i * 64 : (i + 1) * 64] for i in range(24)]
    assert all(any(spr) for spr in sprites)
    assert len(set(sprites)) == 24


def test_active_objects_count_invariant_and_empty_redraw_fast_path(vm: TradAmsVM) -> None:
    """Verify active_objects_count tracks spawn/consume/reset and empty draw_objects_asm skips decrunch."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.write_u8(vm.addr("ext_obj_sprites_ready"), 0)

    # Reset zeroes counter and clears dirty_groups bit 1
    vm.write_u8(vm.addr("dirty_groups"), 0x02)
    vm.call("reset_objects_asm")
    assert vm.read_u8(vm.addr("active_objects_count")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) == 0

    # Empty pool with dirty bit set must return early (<100T) without calling init_extra_objects_sprites_asm
    vm.write_u8(vm.addr("dirty_groups"), 0x02)
    t_empty = vm.call("draw_objects_asm")
    assert t_empty < 100
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) == 0
    assert vm.read_u8(vm.addr("ext_obj_sprites_ready")) == 0

    # Spawn two objects (free + priced) -> count increments to 2
    vm.call("set_object_screen_asm", d=6, bc=(80 << 8) | 20)
    assert vm.read_u8(vm.addr("active_objects_count")) == 1
    vm.call("set_priced_object_screen_asm", d=7, bc=(80 << 8) | 40, a=3)
    assert vm.read_u8(vm.addr("active_objects_count")) == 2

    # Consume both objects -> count decrements back to 0
    pos_hl = vm.addr("all_position_objects")
    vm.call("use_object_asm", d=6, c=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("active_objects_count")) == 1
    vm.call("use_object_asm", d=7, c=1, hl=pos_hl + 6)
    assert vm.read_u8(vm.addr("active_objects_count")) == 0

    # Spawn again then reset -> count returns to 0
    vm.call("set_object_screen_asm", d=17, bc=(80 << 8) | 30)
    assert vm.read_u8(vm.addr("active_objects_count")) == 1
    vm.call("reset_objects_asm")
    assert vm.read_u8(vm.addr("active_objects_count")) == 0


def test_priced_object_price_tag_vram_erase_exact_4x8_box(vm: TradAmsVM) -> None:
    """Verify both hide_room_objects_asm and store purchase zero the exact 4x8 VRAM box at (x, y + h + 2)."""
    def fill_enclosing_box(x: int, tag_y: int, sentinel: int) -> None:
        row = bytes([sentinel] * 6)
        for yy in range(tag_y - 1, tag_y + 9):
            vm.write_bytes(vm.cpc_vram_addr(x - 1, yy), row)

    def assert_exact_4x8_erased(x: int, tag_y: int, sentinel: int) -> None:
        assert vm.read_box_nonzero_count(x, tag_y, 4, 8) == 0
        # 1-byte / 1-scanline perimeter around (x..x+3, tag_y..tag_y+7) must remain untouched
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, tag_y - 1), 6) == bytes([sentinel] * 6)
        assert vm.read_bytes(vm.cpc_vram_addr(x - 1, tag_y + 8), 6) == bytes([sentinel] * 6)
        for yy in range(tag_y, tag_y + 8):
            assert vm.read_u8(vm.cpc_vram_addr(x - 1, yy)) == sentinel
            assert vm.read_u8(vm.cpc_vram_addr(x + 4, yy)) == sentinel

    vm.call("initialize_player_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.call("reset_objects_asm")

    # 1. hide_room_objects_asm erases the exact 4x8 price-tag box at (x, y + h + 2)
    vm.call("set_priced_object_screen_asm", d=6, bc=(80 << 8) | 30, a=3)
    obj_ent = vm.read_bytes(vm.addr("all_position_objects"), 6)
    ox, ow, oy, oh = obj_ent[0], obj_ent[1], obj_ent[3], obj_ent[4]
    tag_y = oy + oh + 2

    fill_enclosing_box(ox, tag_y, 0xAA)
    vm.call("hide_room_objects_asm")
    assert_exact_4x8_erased(ox, tag_y, 0xAA)
    assert vm.read_u8(vm.addr("all_objects")) == 6

    # 2. Store purchase in objects_collision_asm erases the exact 4x8 price-tag box at (x, y + h + 2)
    vm.write_u8(vm.addr("player_bag"), 5)
    vm.write_entity(vm.addr("player_position"), x=ox, w=ow, y=oy, h=oh)
    fill_enclosing_box(ox, tag_y, 0x55)
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects")) == 0
    assert vm.read_u8(vm.addr("player_bag")) == 2
    assert_exact_4x8_erased(ox, tag_y, 0x55)





def test_all_five_special_room_reward_paths_use_unlocked_item_pool(vm: TradAmsVM) -> None:
    """Verify Survive, Hidden (normal+glitch), Store slot 3, Puzzle reward 1, and Temple use pick_unlocked_item_id_asm."""
    tier4_pool = set(range(6, 25)) | {37, 38, 39, 40}
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("max_unlocked_tier"), 4)
    vm.write_u8(vm.addr("actual_level"), 10)
    vm.call("clear_room_obstacles_asm")

    # 1. Survive room reward
    seen_survive = set()
    for _ in range(80):
        vm.call("reset_objects_asm")
        vm.call("reset_enemies_room_asm")
        vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 4, 0])  # SURVIVE_ROOM
        vm.call("survive_room_settings")
        obj_id = vm.read_u8(vm.addr("all_objects"))
        assert obj_id in tier4_pool
        seen_survive.add(obj_id)
    assert any(i >= 17 for i in seen_survive)

    # 2a. Hidden room (normal)
    seen_hidden = set()
    for _ in range(80):
        vm.call("reset_objects_asm")
        vm.write_u8(vm.addr("glitch_room_active"), 0)
        vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 5, 0])  # HIDDEN_ROOM
        vm.call("hidden_room_settings")
        obj_id = vm.read_u8(vm.addr("all_objects"))
        assert obj_id in tier4_pool
        seen_hidden.add(obj_id)
    assert any(i >= 17 for i in seen_hidden)

    # 2b. Hidden room (glitch)
    seen_glitch = set()
    for _ in range(80):
        vm.call("reset_objects_asm")
        vm.write_u8(vm.addr("glitch_room_active"), 1)
        vm.write_u8(vm.addr("glitch_room_cleared"), 0)
        vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 5, 0])
        vm.call("hidden_room_settings")
        obj_id = vm.read_u8(vm.addr("all_objects"))
        assert obj_id in tier4_pool
        seen_glitch.add(obj_id)
    assert any(i >= 17 for i in seen_glitch)
    vm.write_u8(vm.addr("glitch_room_active"), 0)

    # 3. Store slot 3
    seen_store = set()
    for _ in range(80):
        vm.call("reset_objects_asm")
        vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 6, 0])  # STORE_ROOM
        vm.call("setup_store_room_asm")
        obj_id = vm.read_u8(vm.addr("all_objects") + 2)
        assert obj_id in tier4_pool
        seen_store.add(obj_id)
    assert any(i >= 17 for i in seen_store)

    # 4. Puzzle reward 1
    seen_puzzle = set()
    for _ in range(80):
        vm.call("reset_objects_asm")
        vm.call("reset_enemies_room_asm")
        vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 2, 0])  # PUZZLE_ROOM
        vm.write_u8(vm.addr("sr_mode"), 1)
        vm.write_u8(vm.addr("sr_mode") + 1, 0x0F)  # sr_plates = 0x0F (all 4 pressed)
        vm.call("update_special_room_asm")
        obj_id = vm.read_u8(vm.addr("all_objects"))
        assert obj_id in tier4_pool
        seen_puzzle.add(obj_id)
    assert any(i >= 17 for i in seen_puzzle)

    # 5. Temple sacrifice reward
    seen_temple = set()
    for _ in range(80):
        vm.call("reset_objects_asm")
        vm.write_u8(vm.addr("player_life"), 10)
        vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 3, 0])  # TEMPLE_ROOM
        vm.write_u8(vm.addr("sr_mode"), 2)
        vm.write_u8(vm.addr("sr_mode") + 3, 0)  # sr_cooldown = 0
        vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
        vm.call("update_special_room_asm")
        obj_id = vm.read_u8(vm.addr("all_objects"))
        assert obj_id in tier4_pool
        seen_temple.add(obj_id)
    assert any(i >= 17 for i in seen_temple)





def test_boss_relic_evicts_offroom_consumable_when_pool_full(vm: TradAmsVM) -> None:
    """Verify clearing a boss room evicts an off-room drop when all 10 slots are full and spawns a pickupable boss relic."""
    vm.call("initialize_player_asm")
    vm.call("init_run_boss_pool_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("clear_room_obstacles_asm")

    # Fill all 10 slots with uncollected room-clear common drops (IDs 1..5) in earlier rooms 1..10
    for i in range(10):
        vm.write_bytes(vm.addr("actual_room"), [i + 1, 0x0F, 1, 0])
        vm.call("set_object_screen_asm", d=(i % 5) + 1, bc=(80 << 8) | 24)
    assert vm.read_u8(vm.addr("active_objects_count")) == 10

    # Enter boss room (room 20, BOSSES_ROOM = 9) and clear it
    vm.write_bytes(vm.addr("actual_room"), [20, 0x0F, 9, 0])
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    objs = vm.read_bytes(vm.addr("all_objects"), 10)
    rooms = vm.read_bytes(vm.addr("all_objects") + 10, 10)
    prices = vm.read_bytes(vm.addr("all_objects_price"), 10)
    boss_slots = [i for i in range(10) if rooms[i] == 20 and 25 <= objs[i] <= 36]
    assert len(boss_slots) == 1
    slot = boss_slots[0]
    assert prices[slot] == 0
    assert vm.read_u8(vm.addr("active_objects_count")) == 10

    # Verify the spawned boss relic can be picked up via objects_collision_asm
    pos_addr = vm.addr("all_position_objects") + slot * 6
    ox = vm.read_u8(pos_addr)
    oy = vm.read_u8(pos_addr + 3)
    vm.write_entity(vm.addr("player_position"), x=ox, w=4, y=oy, h=16)
    items_before = vm.read_u8(vm.addr("run_items_collected"))
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects") + slot) == 0
    assert vm.read_u8(vm.addr("active_objects_count")) == 9
    assert vm.read_u8(vm.addr("run_items_collected")) == items_before + 1


def test_pool_eviction_priority_and_low_priority_skip(vm: TradAmsVM) -> None:
    """Verify eviction prefers off-room free consumables > off-room free upgrades > off-room priced > in-room, and skips low-priority drops into high-value pools."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")

    # 1. Mix of in-room, off-room priced, off-room upgrades, and 1 off-room free consumable (slot 7)
    vm.call("reset_objects_asm")
    for i in range(10):
        if i in (0, 1):
            # In-room free items (room 20)
            vm.write_bytes(vm.addr("actual_room"), [20, 0x0F, 1, 0])
            vm.call("set_object_screen_asm", d=2, bc=(80 << 8) | (20 + i * 8))
        elif i in (2, 3):
            # Off-room priced store items (room 5)
            vm.write_bytes(vm.addr("actual_room"), [5, 0x0F, 6, 0])
            vm.call("set_priced_object_screen_asm", d=6, bc=(80 << 8) | (20 + i * 4), a=5)
        elif i == 7:
            # Off-room free common consumable (room 3, ID=3 bits)
            vm.write_bytes(vm.addr("actual_room"), [3, 0x0F, 1, 0])
            vm.call("set_object_screen_asm", d=3, bc=(80 << 8) | 30)
        else:
            # Off-room free upgrades (room 4, ID=7)
            vm.write_bytes(vm.addr("actual_room"), [4, 0x0F, 8, 0])
            vm.call("set_object_screen_asm", d=7, bc=(80 << 8) | 30)

    vm.write_bytes(vm.addr("actual_room"), [20, 0x0F, 9, 0])
    assert vm.read_u8(vm.addr("active_objects_count")) == 10

    # Spawning boss relic (ID 25) must evict slot 7 (off-room free common consumable)
    vm.call("set_object_screen_asm", d=25, bc=(96 << 8) | 40)
    assert vm.read_u8(vm.addr("all_objects") + 7) == 25
    assert vm.read_u8(vm.addr("all_objects") + 10 + 7) == 20
    assert vm.read_u8(vm.addr("all_objects_price") + 7) == 0
    assert vm.read_u8(vm.addr("active_objects_count")) == 10

    # 2. Now no off-room free consumables remain; low-priority drop (ID 3) must be skipped
    objs_before = vm.read_bytes(vm.addr("all_objects"), 10)
    vm.call("set_object_screen_asm", d=3, bc=(96 << 8) | 48)
    assert vm.read_bytes(vm.addr("all_objects"), 10) == objs_before
    assert vm.read_u8(vm.addr("active_objects_count")) == 10

    # 3. High-priority spawn (ID 26) must evict an off-room free upgrade (slot 4) before priced (2,3) or in-room (0,1,7)
    vm.call("set_object_screen_asm", d=26, bc=(96 << 8) | 48)
    assert vm.read_u8(vm.addr("all_objects") + 4) == 26
    assert vm.read_u8(vm.addr("all_objects") + 10 + 4) == 20
    assert vm.read_u8(vm.addr("active_objects_count")) == 10

    # 4. When only off-room priced items and in-room items remain, high-priority spawn evicts off-room priced and clears price
    vm.call("reset_objects_asm")
    for i in range(10):
        if i == 6:
            vm.write_bytes(vm.addr("actual_room"), [5, 0x0F, 6, 0])
            vm.call("set_priced_object_screen_asm", d=8, bc=(80 << 8) | 30, a=5)
        else:
            vm.write_bytes(vm.addr("actual_room"), [20, 0x0F, 1, 0])
            vm.call("set_object_screen_asm", d=6, bc=(80 << 8) | (16 + (i % 5) * 8))

    vm.write_bytes(vm.addr("actual_room"), [20, 0x0F, 9, 0])
    assert vm.read_u8(vm.addr("all_objects_price") + 6) == 5
    vm.call("set_object_screen_asm", d=27, bc=(96 << 8) | 36)
    assert vm.read_u8(vm.addr("all_objects") + 6) == 27
    assert vm.read_u8(vm.addr("all_objects") + 10 + 6) == 20
    assert vm.read_u8(vm.addr("all_objects_price") + 6) == 0
    assert vm.read_u8(vm.addr("active_objects_count")) == 10





def test_item_pickup_msg_table_covers_all_40_items_with_valid_charset(vm: TradAmsVM) -> None:
    """Verify get_item_pickup_msg_asm maps all 40 IDs to valid #99-terminated CharSet strings."""
    decoded = []
    for obj_id in range(1, 41):
        vm.call("get_item_pickup_msg_asm", a=obj_id)
        ptr = vm.cpu.hl
        glyphs = []
        for offset in range(32):
            val = vm.read_u8(ptr + offset)
            if val == 99:
                break
            assert 0 <= val <= 39, f"Item {obj_id} has invalid CharSet glyph {val}"
            glyphs.append(val)
        assert 1 <= len(glyphs) <= 20, f"Item {obj_id} banner length out of range: {len(glyphs)}"
        assert vm.read_u8(ptr + len(glyphs)) == 99
        decoded.append(tuple(glyphs))

    # Every item ID has a distinct, meaningful message
    assert len(set(decoded)) == 40

    # Verify out-of-range IDs (0 and 41) safely clamp to ID 1
    first_ptr = vm.addr("ITEM_PICKUP_MSGS")
    for invalid_id in (0, 41):
        vm.call("get_item_pickup_msg_asm", a=invalid_id)
        assert vm.cpu.hl == first_ptr


def test_use_object_displays_and_clears_row2_banner_for_all_40_items(vm: TradAmsVM) -> None:
    """Verify collecting any of the 40 items displays a centered 1s row-2 banner and clears it cleanly."""
    vm.call("initialize_player_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])  # CONNECTOR_ROOM
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    pos_hl = vm.addr("all_position_objects")

    for obj_id in range(1, 41):
        vm.call("reset_objects_asm")
        vm.call("hud_clear_msg_asm")
        vm.call("set_object_screen_asm", de=(obj_id << 8), bc=0x5028)
        vm.call("use_object_asm", de=(obj_id << 8), bc=0, hl=pos_hl)

        assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
        assert vm.read_box_nonzero_count(2, 12, 76, 6) > 0, f"Item {obj_id} drew no row-2 pixels"

    # Tick 50 frames -> timer reaches 0 and row-2 VRAM clears completely
    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_box_nonzero_count(2, 12, 76, 6) == 0


def test_shop_purchase_triggers_pickup_banner(vm: TradAmsVM) -> None:
    """Verify buying a priced shop item via objects_collision_asm displays its row-2 banner."""
    vm.call("initialize_player_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 6, 0])  # STORE_ROOM
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("player_bag"), 10)  # 10 coins
    vm.call("reset_objects_asm")
    vm.call("hud_clear_msg_asm")

    # Place Turbo Bus (ID 18) at player's position with price 5
    px = vm.read_u8(vm.addr("player_position"))
    py = vm.read_u8(vm.addr("player_position") + 3)
    vm.call("set_priced_object_screen_asm", d=18, bc=(py << 8) | px, a=5)

    # Hovering previews the item on row 2 without spending bits
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("player_bag")) == 10
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert vm.read_box_nonzero_count(2, 12, 76, 6) > 0

    # Confirm press (bit 4) buys the item and triggers timed pickup banner
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("player_bag")) == 5
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_box_nonzero_count(2, 12, 76, 6) > 0


def test_locked_boss_room_skips_pickup_banner_and_cleared_boss_room_shows_relic(vm: TradAmsVM) -> None:
    """Verify pickup banners do not overwrite the active boss HP bar, but boss relics show once cleared."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 0])  # BOSSES_ROOM
    vm.call("set_overlord_boss_asm")
    vm.call("hud_clear_msg_asm")
    vm.call("hud_draw_boss_bar_asm")

    # Snapshot row-2 boss HP bar VRAM while room_combat_locked == 1
    assert vm.read_u8(vm.addr("room_combat_locked")) == 1
    boss_bar_before = b"".join(vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18))
    assert any(boss_bar_before)

    # Picking up an item while boss fight is locked must skip the banner and preserve the boss HP bar
    pos_hl = vm.addr("all_position_objects")
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", de=(2 << 8), bc=0x5028)
    vm.call("use_object_asm", de=(2 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    boss_bar_after = b"".join(vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18))
    assert boss_bar_after == boss_bar_before

    # Once the boss is defeated (room_combat_locked == 0), picking up a boss relic shows its banner
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("hud_draw_boss_bar_asm")  # clears boss bar
    vm.call("set_object_screen_asm", de=(25 << 8), bc=0x5028)  # Railgun Core
    vm.call("use_object_asm", de=(25 << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_box_nonzero_count(2, 12, 76, 6) > 0


@pytest.mark.parametrize("room_type", [8, 5])  # OBJECT_ROOM, normal HIDDEN_ROOM
def test_reward_room_reentry_preserves_double_item_bonus_without_respawn(
    vm: TradAmsVM, room_type: int
) -> None:
    """Verify leaving and re-entering a 2X OBJECT_ROOM or normal HIDDEN_ROOM restores bit 0 without respawning and awards 2X on pickup."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 2)  # room 11 + level 2 = 13 (odd -> 2X)
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("breached_room_hard"), 0)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 2)
    vm.write_bytes(vm.addr("generated_rooms"), [10, 0x22, 10, 1, 11, 0x11, room_type, 0])
    vm.write_bytes(vm.addr("actual_room"), [10, 0x22, 10, 1])

    # First entry into 2X reward room
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("object_room_variant")) == 0x01
    assert vm.read_u8(vm.addr("active_objects_count")) == 1

    # Replace spawned item in slot 0 with ID 7 (+1 DMG) to assert deterministic 2X (+2) effect
    vm.write_u8(vm.addr("all_objects"), 7)
    dmg_before = vm.read_u8(vm.addr("player_skills") + 4)

    # Exit without picking up the item -> room 11 marked finished, variant cleared
    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 10
    assert vm.read_u8(vm.addr("generated_rooms") + 4 + 3) == 1
    assert vm.read_u8(vm.addr("object_room_variant")) == 0

    # Re-enter finished reward room -> bit 0 recomputed, item not respawned
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("actual_room")) == 11
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1
    assert vm.read_u8(vm.addr("object_room_variant")) == 0x01
    assert vm.read_u8(vm.addr("active_objects_count")) == 1
    assert vm.read_u8(vm.addr("all_objects")) == 7

    # Collect the waiting item via objects_collision_asm -> receives 2X (+2 DMG)
    pos_addr = vm.addr("all_position_objects")
    ox = vm.read_u8(pos_addr)
    oy = vm.read_u8(pos_addr + 3)
    vm.write_entity(vm.addr("player_position"), x=ox, w=4, y=oy, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects")) == 0
    assert vm.read_u8(vm.addr("active_objects_count")) == 0
    assert vm.read_u8(vm.addr("player_skills") + 4) == dmg_before + 2


@pytest.mark.parametrize("room_type", [8, 5])  # OBJECT_ROOM, normal HIDDEN_ROOM
def test_non_2x_reward_room_keeps_variant_zero_and_1x_value_on_reentry(
    vm: TradAmsVM, room_type: int
) -> None:
    """Verify non-2X OBJECT_ROOM and normal HIDDEN_ROOM keep object_room_variant == 0 and 1X pickup value on first entry and re-entry."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 1)  # room 11 + level 1 = 12 (even -> 1X)
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("breached_room_hard"), 0)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 2)
    vm.write_bytes(vm.addr("generated_rooms"), [10, 0x22, 10, 1, 11, 0x11, room_type, 0])
    vm.write_bytes(vm.addr("actual_room"), [10, 0x22, 10, 1])

    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("object_room_variant")) == 0
    assert vm.read_u8(vm.addr("active_objects_count")) == 1

    vm.write_u8(vm.addr("all_objects"), 7)  # +1 DMG
    dmg_before = vm.read_u8(vm.addr("player_skills") + 4)

    vm.write_u8(vm.addr("change_room"), 0xFF)
    vm.call("change_room_asm", max_ticks=500_000)
    vm.write_u8(vm.addr("change_room"), 1)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.read_u8(vm.addr("object_room_variant")) == 0
    assert vm.read_u8(vm.addr("active_objects_count")) == 1

    pos_addr = vm.addr("all_position_objects")
    ox = vm.read_u8(pos_addr)
    oy = vm.read_u8(pos_addr + 3)
    vm.write_entity(vm.addr("player_position"), x=ox, w=4, y=oy, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects")) == 0
    assert vm.read_u8(vm.addr("player_skills") + 4) == dmg_before + 1




