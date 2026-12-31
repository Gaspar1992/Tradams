"""Tests for enemy spawning, flyweight archetypes, dirty-mask rendering, and combat hazards."""

from z80_harness import TradAmsVM


def test_puzzle_wave_positions_every_enemy(vm):
    """Regression: the RNG call used to clobber the slot index, leaving enemies with zero-size boxes."""
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("spawn_puzzle_wave_asm", bc=0x6426)
    pos = vm.addr("all_enemy_position")
    active = vm.addr("all_defined_enemies")
    for i in range(3):
        assert vm.read_u8(active + i * 5) == 1
        ent = vm.read_bytes(pos + i * 6, 6)
        assert ent[1] > 0 and ent[4] > 0, f"enemy {i} has empty box {ent.hex(' ')}"
        assert ent[0] == ent[2] and ent[3] == ent[5]


def test_enemy_spawn_avoids_duplicate_positions(vm: TradAmsVM) -> None:
    """Verify spawn_puzzle_wave_asm separates enemy boxes even when clamped near a corner."""
    vm.call("reset_enemies_room_asm")
    # Corner (x=8, y=44) where puzzle wave offsets (-8, 0) and (0, -16) clamp to the same coords
    vm.call("spawn_puzzle_wave_asm", bc=(44 << 8) | 8)

    boxes = []
    pos_base = vm.addr("all_enemy_position")
    for i in range(3):
        x = vm.read_u8(pos_base + i * 6)
        w = vm.read_u8(pos_base + i * 6 + 1)
        y = vm.read_u8(pos_base + i * 6 + 3)
        h = vm.read_u8(pos_base + i * 6 + 4)
        boxes.append((x, x + w, y, y + h))

    for i in range(3):
        for j in range(i + 1, 3):
            ax0, ax1, ay0, ay1 = boxes[i]
            bx0, bx1, by0, by1 = boxes[j]
            overlap = (ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1)
            assert not overlap, f"enemies {i} and {j} overlap: {boxes}"


def test_set_enemies_room_never_spawns_overlapping_enemies() -> None:
    """Verify set_enemies_room_asm spawns non-overlapping enemies within room bounds across seeds."""
    for seed_adv in range(4):
        vm = TradAmsVM()
        vm.write_u8(vm.addr("actual_level"), 3)
        vm.call("clear_room_obstacles_asm")
        for _ in range(seed_adv):
            vm.call("cpct_getRandom_lcg_u8_asm")
        vm.call("reset_enemies_room_asm")
        vm.call("set_enemies_room_asm")
        pos_base = vm.addr("all_enemy_position")
        boxes = []
        for i in range(8):
            if vm.read_u8(vm.addr("all_defined_enemies") + i * 5) == 0:
                continue
            x = vm.read_u8(pos_base + i * 6)
            w = vm.read_u8(pos_base + i * 6 + 1)
            y = vm.read_u8(pos_base + i * 6 + 3)
            h = vm.read_u8(pos_base + i * 6 + 4)
            assert 4 <= x and x + w <= 76
            assert 40 <= y and y + h <= 183
            boxes.append((x, x + w, y, y + h))
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                ax0, ax1, ay0, ay1 = boxes[i]
                bx0, bx1, by0, by1 = boxes[j]
                overlap = (ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1)
                assert not overlap, f"spawned enemies overlap: {boxes}"


def test_enemy_dirty_mask_skips_stationary_enemies(vm: TradAmsVM) -> None:
    """Verify draw_all_enemies_asm early-exits when clean and re-marks overlapping dirty bits."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("all_defined_enemies"), 1)
    vm.write_u8(vm.addr("all_defined_enemies") + 5, 1)
    pos_base = vm.addr("all_enemy_position")
    vm.write_entity(pos_base, x=10, w=4, y=60, h=16)
    vm.write_entity(pos_base + 6, x=50, w=4, y=120, h=16)

    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    t_skip = vm.call("draw_all_enemies_asm")
    assert t_skip < 100

    scratch = 0x9000
    vm.write_entity(scratch, x=10, w=4, y=60, h=16)
    vm.call("clean_last_position_entity", hl=scratch)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x01
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0


def test_eight_enemies_supported_and_drawn_within_budget(vm: TradAmsVM) -> None:
    """Verify drawing 8 dirty enemies or 4 staggered enemies stays within T-state budgets."""
    vm.call("init_mask_lut_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("sr_mode"), 0)
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16)
    spr = vm.addr("Tradams_Robot_0")
    hi, lo = (spr >> 8) & 0xFF, spr & 0xFF
    coords = [(12, 60), (20, 60), (28, 60), (36, 60), (12, 100), (20, 100), (28, 100), (36, 100)]
    for i, (x, y) in enumerate(coords):
        vm.write_bytes(vm.addr("all_defined_enemies") + i * 5, [1, hi, lo, 1, 0])
        vm.write_entity(vm.addr("all_enemy_position") + i * 6, x=x, w=4, y=y, h=16)

    # All 8 dirty (room entry)
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    t_all = vm.call("draw_all_enemies_asm")
    assert t_all < 90_000

    # 4 dirty (in-frame staggered movement) on a fresh VM
    vm2 = TradAmsVM()
    vm2.call("init_mask_lut_asm")
    vm2.call("reset_enemies_room_asm")
    vm2.write_u8(vm2.addr("sr_mode"), 0)
    vm2.write_entity(vm2.addr("player_position"), x=68, w=4, y=160, h=16)
    for i, (x, y) in enumerate(coords):
        vm2.write_bytes(vm2.addr("all_defined_enemies") + i * 5, [1, hi, lo, 1, 0])
        vm2.write_entity(vm2.addr("all_enemy_position") + i * 6, x=x, w=4, y=y, h=16)
    vm2.write_u8(vm2.addr("dirty_groups"), 0xFF)
    vm2.write_u8(vm2.addr("enemy_dirty_mask"), 0x0F)
    t_half = vm2.call("draw_all_enemies_asm")
    assert t_half < 45_000


def test_get_enemy_skills_o1_all_eight_slots(vm: TradAmsVM) -> None:
    """Verify get_enemy_skills computes slot * 8 in O(1) (<100T) for all 8 enemy slots."""
    base = vm.addr("all_enemy_skills")
    for c in range(8):
        t = vm.call("get_enemy_skills", c=c)
        assert vm.cpu.hl == base + c * 8
        assert t < 100


def test_enemy_flyweight_archetypes_and_variants(vm: TradAmsVM) -> None:
    """Verify flyweight archetype dimensions/flags and apply_enemy_variant_asm stat modifiers."""
    expected = [
        (0, 2, 8, 0x02),   # ENEMY_BOMBER: solid
        (1, 4, 16, 0x01),  # ENEMY_ROBOT: contact dmg
        (2, 3, 12, 0x02),  # ENEMY_TURRET: solid (compact 3x12)
        (3, 12, 48, 0x0D), # ENEMY_JUMPER: contact + no_knockback + armored_tired
        (8, 4, 12, 0x01),  # ENEMY_CHARGER: contact dmg
        (9, 4, 12, 0x01),  # ENEMY_SENTINEL: contact dmg
    ]
    for etype, w, h, flags in expected:
        vm.call("get_enemy_archetype_asm", a=etype)
        row = vm.read_bytes(vm.cpu.hl, 8)
        assert row[0] == w and row[1] == h and row[4] == flags

    vm.call("reset_enemies_room_asm")
    vm.write_bytes(vm.addr("all_enemy_skills"), [1, 1, 8, 8, 1, 0, 0, 0])
    vm.call("apply_enemy_variant_asm", c=0, a=0x07)  # OVERCLOCK | ARMORED | OVERDRIVE
    skills = vm.read_bytes(vm.addr("all_enemy_skills"), 8)
    assert skills[0] == 2 and skills[1] == 2   # speed +1
    assert skills[2] == 12 and skills[3] == 12 # HP/MaxHP +4
    assert skills[4] == 2                      # damage +1
    assert vm.read_u8(vm.addr("enemy_variant_mask")) == 0x07


def test_object_variants_discount_and_double_effect(vm: TradAmsVM) -> None:
    """Verify OVAR_STORE_DISCOUNT (clamped >= 1) and OVAR_DOUBLE_EFFECT stat doubling."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.write_u8(vm.addr("object_room_variant"), 0x02)  # OVAR_STORE_DISCOUNT
    vm.call("set_priced_object_screen_asm", d=6, bc=(92 << 8) | 22, a=5)
    assert vm.read_u8(vm.addr("all_objects_price")) == 4

    # Price 1 must never discount to 0 (free)
    vm.call("set_priced_object_screen_asm", d=2, bc=(92 << 8) | 38, a=1)
    assert vm.read_u8(vm.addr("all_objects_price") + 1) == 1

    # OVAR_DOUBLE_EFFECT doubles positive stat upgrade (ID 7 = +1 damage -> +2 damage)
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", d=7, bc=(92 << 8) | 22)
    dmg_before = vm.read_u8(vm.addr("player_skills") + 4)
    vm.write_u8(vm.addr("object_room_variant"), 0x01)  # OVAR_DOUBLE_EFFECT
    vm.call("use_object_asm", d=7, c=0, hl=vm.addr("all_position_objects"))
    assert vm.read_u8(vm.addr("player_skills") + 4) == dmg_before + 2

    # OVAR_DOUBLE_EFFECT also doubles negative fire-rate cooldown deltas
    # (more_frrt -3 -> -6, turbo_bus -4 -> -8, zerowait_bus -5 -> -10, sync_crystal -4 -> -8)
    frrt_addr = vm.addr("player_skills") + 5
    pos_hl = vm.addr("all_position_objects")
    for obj_id, expected_drop in ((8, 6), (18, 8), (30, 10), (37, 8)):
        vm.call("reset_objects_asm")
        vm.write_u8(frrt_addr, 20)
        vm.write_u8(vm.addr("object_room_variant"), 0x01)  # OVAR_DOUBLE_EFFECT
        vm.call("set_object_screen_asm", d=obj_id, bc=(92 << 8) | 22)
        vm.call("use_object_asm", d=obj_id, c=0, hl=pos_hl)
        assert vm.read_u8(frrt_addr) == 20 - expected_drop

    # Doubled negative deltas must clamp safely to minimum cooldown 2 (both underflow and < 2)
    for start_cd, obj_id in ((8, 30), (7, 8)):
        vm.call("reset_objects_asm")
        vm.write_u8(frrt_addr, start_cd)
        vm.write_u8(vm.addr("object_room_variant"), 0x01)  # OVAR_DOUBLE_EFFECT
        vm.call("set_object_screen_asm", d=obj_id, bc=(92 << 8) | 22)
        vm.call("use_object_asm", d=obj_id, c=0, hl=pos_hl)
        assert vm.read_u8(frrt_addr) == 2


def test_rebuild_active_enemies_tracks_count(vm: TradAmsVM) -> None:
    """Verify rebuild_active_enemies_asm updates active_enemy_count when enemies are added/removed."""
    vm.call("reset_enemies_room_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 0

    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 6

    vm.write_u8(vm.addr("all_defined_enemies") + 5 * 5, 0)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 5


def test_enemy_helpers_overlap_dirty_clean_and_collision(vm: TradAmsVM) -> None:
    """Verify check_other_enemy_collision_asm, mark_enemies_dirty_if_overlap_aabb_asm, and clean_moved_enemies_asm."""
    vm.call("reset_enemies_room_asm")
    vm.call("reset_player_mines_asm")

    # Spawn 2 robots in slots 0 and 1
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0, 1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    p0 = vm.cpu.hl
    vm.write_entity(p0, x=30, w=4, y=90, h=16, lx=28, ly=90)
    vm.call("get_enemy_position", bc=1)
    p1 = vm.cpu.hl
    vm.write_entity(p1, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.call("rebuild_active_enemies_asm")

    # check_other_enemy_collision_asm: slot 0 overlaps slot 1
    vm.call("check_other_enemy_collision_asm", iy=p0, c=0)
    assert vm.cpu.a != 0

    # mark_enemies_dirty_if_overlap_aabb_asm sets dirty_groups bit 2 and enemy_dirty_mask
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.set_overlap_aabb(28, 4, 90, 16)
    vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x03) == 0x03

    # clean_moved_enemies_asm executes cleanly
    ticks = vm.call("clean_moved_enemies_asm")
    assert ticks < 30_000


def test_precalculated_enemy_spawns_never_overlap_each_other(vm: TradAmsVM) -> None:
    """Verify precalculated enemy spawn patterns never produce overlapping bounding boxes."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 4)
    for seed in range(1, 11):
        vm.write_u8(vm.addr("SEED"), seed)
        vm.call("clear_room_obstacles_asm")
        vm.call("reset_enemies_room_asm")
        vm.call("set_enemies_room_asm")
        n = vm.read_u8(vm.addr("active_enemy_count"))
        assert n >= 2
        rects = []
        for slot in range(n):
            vm.call("get_enemy_position", bc=slot)
            p = vm.cpu.hl
            rects.append((vm.read_u8(p), vm.read_u8(p + 1), vm.read_u8(p + 3), vm.read_u8(p + 4)))
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                x1, w1, y1, h1 = rects[i]
                x2, w2, y2, h2 = rects[j]
                overlap = (x1 < x2 + w2) and (x1 + w1 > x2) and (y1 < y2 + h2) and (y1 + h1 > y2)
                assert not overlap, f"Seed {seed} slots {i},{j} overlapped: {rects[i]} vs {rects[j]}"


def test_reset_enemies_room_clears_all_8_slot_timers(vm: TradAmsVM) -> None:
    """Verify reset_enemies_room_asm zeroes all 8-slot flash, AI, stun, attack, and variant arrays."""
    for sym in ("enemy_hit_flash", "enemy_ai_timer", "enemy_stun_timer", "enemy_variant_mask"):
        vm.write_bytes(vm.addr(sym), [0x55] * 8)
    vm.write_bytes(vm.addr("enemy_stun_timer") + 8, [0x55] * 8)  # enemy_attack_timer
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    vm.call("reset_enemies_room_asm")
    for sym in ("enemy_hit_flash", "enemy_ai_timer", "enemy_stun_timer", "enemy_variant_mask"):
        assert vm.read_bytes(vm.addr(sym), 8) == b"\x00" * 8
    assert vm.read_bytes(vm.addr("enemy_stun_timer") + 8, 8) == b"\x00" * 8
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0


def test_stationary_robot_sprite_change_cleans_vram_and_marks_dirty(vm: TradAmsVM) -> None:
    """Verify stationary sprite toggle defers VRAM clean to PASS 3 without pre-VSYNC flicker."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    # Place Robot at (36, 92) with x==lx, y==ly, initial sprite Tradams_Robot_1, blocked below
    spr1 = vm.addr("Tradams_Robot_1")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr1 >> 8) & 0xFF, spr1 & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=36, w=4, y=94, h=16)
    vm.call("rebuild_active_enemies_asm")

    # Write ghost pixels at (36, 92) and clear dirty flags
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(92 << 8) | 36)
    vram_e = vm.cpu.hl
    vm.write_bytes(vram_e, [0xAA, 0x55, 0xAA, 0x55])
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)

    # Tick enemies_update_asm twice -> sprite toggles Tradams_Robot_1 -> Tradams_Robot_0,
    # defers VRAM clean until PASS 3 (no pre-VSYNC flicker!)
    vm.call("enemies_update_asm")
    vm.call("enemies_update_asm")
    assert vm.read_bytes(vram_e, 4) == b"\xaa\x55\xaa\x55"
    assert (vm.read_u8(vm.addr("enemy_clean_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0

    # PASS 3: clean_moved_enemies_asm + draw_all_enemies_asm cleans ghost bytes & draws Robot_0
    vm.call("clean_moved_enemies_asm")
    vm.call("draw_all_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_clean_mask")) & 0x01) == 0
    assert vm.read_bytes(vram_e, 4) == vm.read_bytes(vm.addr("Tradams_Robot_0"), 4)


def test_glitch_base_enemy_aliases_and_2frame_toggle(vm: TradAmsVM) -> None:
    """Verify Robot 2/3 sprite aliases and 2-frame animation toggling during AI updates."""
    assert vm.addr("Tradams_Robot_2") == vm.addr("Tradams_Robot_0")
    assert vm.addr("Tradams_Robot_3") == vm.addr("Tradams_Robot_1")

    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    spr0 = vm.addr("Tradams_Robot_0")
    spr1 = vm.addr("Tradams_Robot_1")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=96, h=16, lx=40, ly=96)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.call("rebuild_active_enemies_asm")

    # Tick enough frames for enemy_ai_tick & 4 to flip and toggle sprite to Tradams_Robot_1
    seen_sprites = set()
    for _ in range(10):
        vm.call("enemies_update_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        seen_sprites.add((row[1] << 8) | row[2])
    assert spr0 in seen_sprites and spr1 in seen_sprites


def test_turret_rotates_toward_player_in_all_four_directions(vm: TradAmsVM) -> None:
    """Verify Turret selects the sprite facing the player across all 4 cardinal directions."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    turret_sprites = [
        vm.addr("Tradams_Turret_0"),  # 0 = Down
        vm.addr("Tradams_Turret_1"),  # 1 = Up
        vm.addr("Tradams_Turret_2"),  # 2 = Right
        vm.addr("Tradams_Turret_3"),  # 3 = Left
    ]
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, (turret_sprites[0] >> 8) & 0xFF, turret_sprites[0] & 0xFF, 2, 0],
    )
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=3, y=100, h=12, lx=40, ly=100)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [0, 0, 10, 10, 1, 0, 0, 0])
    vm.call("rebuild_active_enemies_asm")

    # Place player in each cardinal direction relative to turret (40, 100)
    cases = [
        (40, 150, 0),  # Down
        (40, 50, 1),   # Up
        (64, 100, 2),  # Right
        (16, 100, 3),  # Left
    ]
    for px, py, expected_dir in cases:
        vm.write_entity(vm.addr("player_position"), x=px, w=4, y=py, h=16, lx=px, ly=py)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
        vm.call("enemies_update_asm")
        vm.call("enemies_update_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        assert row[4] == expected_dir
        assert ((row[1] << 8) | row[2]) == turret_sprites[expected_dir]


def test_charger_dashes_and_dies_normally(vm: TradAmsVM) -> None:
    """Verify Charger dashes toward the player and dies normally when hit by a bullet."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    spr0 = vm.addr("Tradams_Charger_0")
    spr1 = vm.addr("Tradams_Charger_1")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 8, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=20, w=4, y=100, h=12, lx=20, ly=100)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 4, 4, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=100, h=16, lx=60, ly=100)
    vm.call("rebuild_active_enemies_asm")

    # Run AI until Charger enters dash phase (Tradams_Charger_1) and moves RIGHT (+x)
    dashed = False
    for _ in range(180):
        vm.call("enemies_update_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        vm.call("get_enemy_position", bc=0)
        ex = vm.read_u8(vm.cpu.hl)
        if ((row[1] << 8) | row[2]) == spr1 and ex > 20:
            dashed = True
            break
    assert dashed

    # Hit Charger with player bullet -> dies normally (not treated as boss)
    vm.call("get_enemy_position", bc=0)
    cur_x = vm.read_u8(vm.cpu.hl)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 10, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_entity(vm.addr("all_attack_position"), x=cur_x, w=2, y=100, h=4, lx=cur_x, ly=100)
    vm.call("enemies_bullet_collision_asm")
    vm.call("enemies_update_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 0


def test_all_common_enemy_types_spawn_with_valid_hp_and_survive(vm: TradAmsVM) -> None:
    """Verify all common enemy types spawn with valid stats and Lv16 Overlord caps at 125 HP."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("active_room_enemy_cap"), 0)

    seen_types = set()
    for i in range(120):
        vm.call("reset_enemies_room_asm")
        vm.call("cpct_getRandom_lcg_u8_asm", hl=i)
        vm.call("set_enemies_room_asm")
        vm.call("rebuild_active_enemies_asm")
        active_before = []
        for slot in range(8):
            row = vm.read_bytes(vm.addr("all_defined_enemies") + slot * 5, 5)
            if row[0] == 1:
                seen_types.add(row[3])
                vm.call("get_enemy_skills", bc=slot)
                sk = vm.read_bytes(vm.cpu.hl, 8)
                assert sk[0] <= 2 and sk[1] <= 4
                assert sk[2] >= 6 and sk[3] >= 6
                active_before.append(slot)
        for _ in range(5):
            vm.call("enemies_update_asm")
        for slot in active_before:
            assert vm.read_u8(vm.addr("all_defined_enemies") + slot * 5) == 1
    assert {0, 1, 2, 8, 9, 10, 11}.issubset(seen_types)

    # Verify Lv16 Overlord caps at 125 HP (<= 127 signed 8-bit max) and survives update
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    assert vm.read_u8(vm.addr("all_enemy_skills") + 2) == 125
    vm.call("enemies_update_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 1


def test_enemy_sprites_zx7b_decompress_to_high_ram(vm: TradAmsVM) -> None:
    """Verify init_enemy_sprites_asm decrunches all enemy sprites into 0x9A00..0x9CA3 once."""
    vm.write_u8(vm.addr("enemy_sprites_ready"), 0)
    t_decrunch = vm.call("init_enemy_sprites_asm")
    assert vm.read_u8(vm.addr("enemy_sprites_ready")) == 1
    assert t_decrunch < 100_000

    # Verify all 14 sprite High-RAM addresses are populated with non-zero bytes
    for sym, size in (
        ("Tradams_miner_0", 16),
        ("Tradams_miner_1", 16),
        ("Tradams_Robot_0", 64),
        ("Tradams_Robot_1", 64),
        ("Tradams_Turret_0", 36),
        ("Tradams_Turret_1", 36),
        ("Tradams_Turret_2", 36),
        ("Tradams_Turret_3", 36),
        ("Tradams_Charger_0", 48),
        ("Tradams_Charger_1", 48),
        ("Tradams_Sentinel_0", 48),
        ("Tradams_Sentinel_1", 48),
        ("Tradams_Hopper_0", 36),
        ("Tradams_Hopper_1", 36),
        ("Tradams_Mole_0", 36),
        ("Tradams_Mole_1", 36),
        ("Tradams_Mole_2", 36),
    ):
        addr = vm.addr(sym)
        assert 0x9A00 <= addr <= 0x9CA3
        assert any(b != 0 for b in vm.read_bytes(addr, size))

    # Second call is a fast no-op
    assert vm.call("init_enemy_sprites_asm") < 100


def test_sentinel_patrols_and_fires_bullet(vm: TradAmsVM) -> None:
    """Verify Sentinel patrols and spawns an enemy hazard bullet toward the player."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    spr0 = vm.addr("Tradams_Sentinel_0")
    spr1 = vm.addr("Tradams_Sentinel_1")
    def0 = vm.addr("all_defined_enemies")
    vm.write_bytes(def0, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 9, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=12, lx=40, ly=100)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=140, h=16, lx=40, ly=140)
    vm.call("rebuild_active_enemies_asm")

    # Tick up to 520 frames until Sentinel fires an enemy hazard bullet
    fired_slot = None
    haz_addr = vm.addr("enemy_hazards")
    for _ in range(520):
        vm.call("enemies_update_asm")
        for i in range(6):
            if vm.read_u8(haz_addr + i * 10) == 1:
                fired_slot = haz_addr + i * 10
                break
        if fired_slot is not None:
            break
    assert fired_slot is not None

    # Bullet velocity must remain a valid cardinal velocity (not clobbered by Sentinel sprite bytes)
    vx_u8 = vm.read_u8(fired_slot + 1)
    vy_u8 = vm.read_u8(fired_slot + 2)
    valid_velocities = {(0, 4), (0, 0xFC), (2, 0), (0xFE, 0)}
    assert (vx_u8, vy_u8) in valid_velocities, f"corrupted bullet velocity: {(vx_u8, vy_u8)}"

    # Sentinel sprite pointer in all_defined_enemies[0] must remain a valid Sentinel sprite
    sentinel_spr = (vm.read_u8(def0 + 1) << 8) | vm.read_u8(def0 + 2)
    assert sentinel_spr in (spr0, spr1), f"unexpected Sentinel sprite pointer: {sentinel_spr:#06x}"

    # Bullet must survive and move by (vx, vy) on update_enemy_hazards_asm
    bx_before = vm.read_u8(fired_slot + 4)
    by_before = vm.read_u8(fired_slot + 7)
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(fired_slot) == 1, "bullet expired immediately on first hazard update"
    vx = vx_u8 - 256 if vx_u8 >= 128 else vx_u8
    vy = vy_u8 - 256 if vy_u8 >= 128 else vy_u8
    assert (vm.read_u8(fired_slot + 4), vm.read_u8(fired_slot + 7)) == (bx_before + vx, by_before + vy)


def test_sentinel_unstucks_when_obstacle_blocks_path_toward_player(vm: TradAmsVM) -> None:
    """Verify Sentinel changes direction when an interior obstacle blocks its direct path to the player."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("setup_room_spikes_asm")

    def0 = vm.addr("all_defined_enemies")
    sspr = vm.addr("Tradams_Sentinel_0")
    vm.call("get_enemy_position", bc=0)
    pos0 = vm.cpu.hl
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])

    # Sentinel at (24, 84) moving RIGHT (state 3), player directly to the right at (60, 84),
    # and an interior obstacle directly blocking RIGHT movement at (28, 84).
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=84, h=16, lx=60, ly=84)
    vm.write_bytes(def0, [1, (sspr >> 8) & 0xFF, sspr & 0xFF, 9, 3])  # SENTINEL, RIGHT
    vm.write_entity(pos0, x=24, w=4, y=84, h=12, lx=24, ly=84)
    vm.write_u8(vm.addr("enemy_stun_timer"), 0)
    vm.write_u8(vm.addr("enemy_attack_timer"), 50)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=28, w=4, y=84, h=12)

    vm.call("sentinel_state_machine", ix=def0, bc=0)
    assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (24, 84)
    new_dir = vm.read_u8(def0 + 4)
    assert new_dir != 3, "Sentinel stayed on blocked RIGHT direction toward player"
    assert new_dir in (0, 1, 2), f"Sentinel picked invalid state: {new_dir}"


def test_set_enemies_room_spawns_new_common_archetypes(vm: TradAmsVM) -> None:
    """Verify set_enemies_room_asm spawns Charger (8), Sentinel (9), Hopper (10), and Mole (11)."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("active_room_enemy_cap"), 0)

    seen_types = set()
    for i in range(120):
        vm.call("reset_enemies_room_asm")
        vm.call("cpct_getRandom_lcg_u8_asm", hl=i)
        vm.call("set_enemies_room_asm")
        for slot in range(8):
            row = vm.read_bytes(vm.addr("all_defined_enemies") + slot * 5, 5)
            if row[0] == 1:
                seen_types.add(row[3])
    assert 8 in seen_types and 9 in seen_types and 10 in seen_types and 11 in seen_types


def test_shared_ai_primitives(vm: TradAmsVM) -> None:
    """Verify ai_axis_step_asm, ai_burst_exhaust_advance_asm, and ai_clamp_target_to_room_asm."""
    # ai_axis_step_asm: target=50, current=40, max_step=3 -> +3
    vm.call("ai_axis_step_asm", a=50, de=(40 << 8) | 3)
    assert vm.cpu.a == 3
    # target=30, current=40, max_step=3 -> -3 (0xFD)
    vm.call("ai_axis_step_asm", a=30, de=(40 << 8) | 3)
    assert vm.cpu.a == 0xFD
    # target=40, current=40 -> 0
    vm.call("ai_axis_step_asm", a=40, de=(40 << 8) | 3)
    assert vm.cpu.a == 0

    # ai_burst_exhaust_advance_asm: max_attacks = 3
    cnt_addr = vm.addr("enemy_subcount")
    vm.write_u8(cnt_addr, 0)
    vm.call("ai_burst_exhaust_advance_asm", hl=cnt_addr, bc=3 << 8)
    assert (vm.cpu.f & 0x40) == 0 and vm.read_u8(cnt_addr) == 1  # NZ
    vm.call("ai_burst_exhaust_advance_asm", hl=cnt_addr, bc=3 << 8)
    assert (vm.cpu.f & 0x40) == 0 and vm.read_u8(cnt_addr) == 2  # NZ
    vm.call("ai_burst_exhaust_advance_asm", hl=cnt_addr, bc=3 << 8)
    assert (vm.cpu.f & 0x40) != 0 and vm.read_u8(cnt_addr) == 0  # Z (exhausted)

    # ai_clamp_target_to_room_asm: player at (2, 180) clamped to [4..64, 40..135]
    vm.write_entity(vm.addr("player_position"), x=2, w=4, y=180, h=16, lx=2, ly=180)
    vm.call("ai_clamp_target_to_room_asm", bc=(4 << 8) | 16, de=(64 << 8) | 135)
    assert vm.cpu.d == 4 and vm.cpu.e == 135


def test_hopper_three_leaps_then_tired_cycle(vm: TradAmsVM) -> None:
    """Verify Hopper executes 3 leaps before entering the TIRED phase (phase=2)."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    spr0 = vm.addr("Tradams_Hopper_0")
    spr1 = vm.addr("Tradams_Hopper_1")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 10, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=16, w=3, y=90, h=12, lx=16, ly=90)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=90, h=16, lx=60, ly=90)
    vm.call("rebuild_active_enemies_asm")

    # Run until Hopper completes 3 leaps and enters TIRED (phase=2, Tradams_Hopper_1)
    entered_tired = False
    for _ in range(250):
        vm.call("enemies_update_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        if vm.read_u8(vm.addr("enemy_phase")) == 2 and ((row[1] << 8) | row[2]) == spr1:
            entered_tired = True
            break
    assert entered_tired


def test_mole_hides_intangible_telegraphs_and_emerges(vm: TradAmsVM) -> None:
    """Verify Mole hides intangibly underground, telegraphs near the player, and emerges vulnerable."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    spr0 = vm.addr("Tradams_Mole_0")
    spr1 = vm.addr("Tradams_Mole_1")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 11, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=20, w=3, y=80, h=12, lx=20, ly=80)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 5, 5, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=54, w=4, y=110, h=16, lx=54, ly=110)
    vm.call("rebuild_active_enemies_asm")

    # 1. Wait until Mole dives underground (enemy_hidden_mask bit 0 == 1)
    hid = False
    for _ in range(120):
        vm.call("enemies_update_asm")
        if (vm.read_u8(vm.addr("enemy_hidden_mask")) & 0x01) != 0:
            hid = True
            break
    assert hid

    # While underground, player bullet at Mole's position cannot hit it
    vm.call("get_enemy_position", bc=0)
    mx = vm.read_u8(vm.cpu.hl)
    my = vm.read_u8(vm.cpu.hl + 3)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 10, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_entity(vm.addr("all_attack_position"), x=mx, w=2, y=my, h=4, lx=mx, ly=my)
    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 5

    # 2. Wait until Mole telegraphs near player (phase=2, Tradams_Mole_1, hidden=0)
    telegraphed = False
    for _ in range(120):
        vm.call("enemies_update_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        if vm.read_u8(vm.addr("enemy_phase")) == 2 and ((row[1] << 8) | row[2]) == spr1:
            telegraphed = True
            break
    assert telegraphed
    assert (vm.read_u8(vm.addr("enemy_hidden_mask")) & 0x01) == 0

    # 3. Wait until Mole emerges (phase=0, Tradams_Mole_0) and kill it with a bullet
    emerged = False
    for _ in range(80):
        vm.call("enemies_update_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        if vm.read_u8(vm.addr("enemy_phase")) == 0 and ((row[1] << 8) | row[2]) == spr0:
            emerged = True
            break
    assert emerged
    vm.call("get_enemy_position", bc=0)
    mx = vm.read_u8(vm.cpu.hl)
    my = vm.read_u8(vm.cpu.hl + 3)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 10, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_entity(vm.addr("all_attack_position"), x=mx, w=2, y=my, h=4, lx=mx, ly=my)
    vm.call("enemies_bullet_collision_asm")
    vm.call("enemies_update_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 0


def test_puzzle_wave_spawn_grace_suppresses_contact_damage_and_blinks(vm: TradAmsVM) -> None:
    """Verify puzzle wave enemies start with spawn grace + blink and deal no contact damage until grace expires."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=150, h=16)
    vm.call("spawn_puzzle_wave_asm", bc=(90 << 8) | 20)

    # Confirm grace (18 frames) and blink flash (18 frames) are set for spawned wave enemies
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 1
    assert 15 <= vm.read_u8(vm.addr("enemy_spawn_grace")) <= 20
    assert vm.read_u8(vm.addr("enemy_hit_flash")) >= 15

    # Force slot 0 to ENEMY_ROBOT (contact damage) and overlap player directly during grace
    vm.write_u8(vm.addr("all_defined_enemies") + 3, 1)  # ENEMY_ROBOT
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    ex, ey = vm.read_u8(epos), vm.read_u8(epos + 3)
    vm.write_entity(vm.addr("player_position"), x=ex, w=4, y=ey, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))

    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life_before

    # Tick through grace period (18 frames) -> grace expires and contact damage applies
    for _ in range(18):
        vm.call("enemies_update_asm")
    assert vm.read_u8(vm.addr("enemy_spawn_grace")) == 0

    ex, ey = vm.read_u8(epos), vm.read_u8(epos + 3)
    vm.write_entity(vm.addr("player_position"), x=ex, w=4, y=ey, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) < life_before


def test_puzzle_wave_rejects_conflicting_coords_when_all_nudges_fail(vm: TradAmsVM) -> None:
    """Verify _ensure_enemy_clear_of_map picks a safe fallback or cancels slot instead of keeping conflicting coords."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("actual_level"), 2)

    # Case 1: Player stands at (38, 100) so all 8 nudge offsets (+/-10 X, +/-20 Y) fail the 16x36 safety check
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=100, h=16)
    vm.call("spawn_puzzle_wave_asm", bc=(100 << 8) | 38)
    for slot in range(2):
        if vm.read_u8(vm.addr("all_defined_enemies") + slot * 5) == 0:
            continue
        vm.call("get_enemy_position", bc=slot)
        ex = vm.read_u8(vm.cpu.hl)
        ey = vm.read_u8(vm.cpu.hl + 3)
        assert abs(ex - 38) >= 16 or abs(ey - 100) >= 36, f"slot {slot} kept unsafe coord ({ex}, {ey})"

    # Case 2: Cover the entire playfield with huge obstacles so all 8 nudges AND all 8 fallback slots conflict
    obs = vm.addr("room_obstacles")
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_bytes(obs, [4, 72, 4, 40, 144, 40])
    vm.call("spawn_puzzle_wave_asm", bc=(100 << 8) | 38)
    assert vm.read_u8(vm.addr("active_enemy_count")) == 0
    for slot in range(3):
        assert vm.read_u8(vm.addr("all_defined_enemies") + slot * 5) == 0


def test_set_enemies_room_applies_breached_variant_mask(vm: TradAmsVM) -> None:
    """Verify set_enemies_room_asm sets enemy_variant_mask to 0 normally and EVAR_BREACHED (0x06) when breached."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("active_room_enemy_cap"), 0)

    # Normal room (breached_room_hard = 0): spawned enemies must have variant mask 0
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("breached_room_hard"), 0)
    vm.call("set_enemies_room_asm")
    active_normal = vm.read_u8(vm.addr("active_enemy_count"))
    assert active_normal > 0
    for slot in range(8):
        is_active = vm.read_u8(vm.addr("all_defined_enemies") + slot * 5)
        mask = vm.read_u8(vm.addr("enemy_variant_mask") + slot)
        if is_active:
            assert mask == 0
        else:
            assert mask == 0

    # Breached room (breached_room_hard = 1): spawned enemies must get EVAR_BREACHED (0x06)
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("breached_room_hard"), 1)
    vm.call("set_enemies_room_asm")
    active_breached = vm.read_u8(vm.addr("active_enemy_count"))
    assert active_breached > 0
    for slot in range(8):
        is_active = vm.read_u8(vm.addr("all_defined_enemies") + slot * 5)
        mask = vm.read_u8(vm.addr("enemy_variant_mask") + slot)
        if is_active:
            assert mask == 0x06
        else:
            assert mask == 0
    assert vm.read_u8(vm.addr("breached_room_hard")) == 0


def test_multi_bullet_collision_hits_enemy_after_earlier_bullet_misses(vm: TradAmsVM) -> None:
    """Regression: bullet 1 missing enemy slot 0 must not shift IX before bullet 2 is tested."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    # Single active Robot in slot 0 at (40, 80, 4x16) with 15 HP
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=80, h=16)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 15)
    vm.call("rebuild_active_enemies_asm")

    # Bullet 0 misses at (10, 82); Bullet 1 hits enemy slot 0 at (40, 82)
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 20, 2, 5, 1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 2)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=10, w=2, y=82, h=6, lx=10, ly=82)
    vm.call("get_attack_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6, lx=40, ly=82)

    vm.call("enemies_bullet_collision_asm")

    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 10
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 5) == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 1


def test_shop_purchase_clears_price_tag_vram_at_item_position(vm: TradAmsVM) -> None:
    """Regression: _col_obj_buy must read unshifted IX to erase the 4x8 price tag below the item."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.write_u8(vm.addr("object_room_variant"), 0)
    vm.write_u8(vm.addr("player_bag"), 10)  # 10 coins

    # Place priced item (ID 7 = +1 damage, price 3) in slot 0 at (x=22, y=60, w=4, h=8)
    vm.call("set_priced_object_screen_asm", d=7, bc=(60 << 8) | 22, a=3)
    obj_pos = vm.addr("all_position_objects")
    obj_x = vm.read_u8(obj_pos)
    obj_y = vm.read_u8(obj_pos + 3)
    obj_h = vm.read_u8(obj_pos + 4)
    assert (obj_x, obj_y, obj_h) == (22, 60, 8)

    # Populate slot 1 position bytes so a shifted IX (+3) would target (x=60, y=46)
    vm.write_entity(obj_pos + 6, x=40, w=4, y=100, h=8)

    price_x, price_y = obj_x, obj_y + obj_h + 2  # (22, 70)
    shifted_x, shifted_y = obj_y, 40 + 4 + 2     # (60, 46)
    unrelated_x, unrelated_y = 22, 96

    for dy in range(8):
        vm.write_bytes(vm.cpc_vram_addr(price_x, price_y + dy), b"\xAA\xAA\xAA\xAA")
        vm.write_bytes(vm.cpc_vram_addr(shifted_x, shifted_y + dy), b"\x55\x55\x55\x55")
        vm.write_bytes(vm.cpc_vram_addr(unrelated_x, unrelated_y + dy), b"\x55\x55\x55\x55")

    # Overlap player with shop item: hover does not buy, then Space/Fire1 rising edge purchases
    vm.write_entity(vm.addr("player_position"), x=obj_x, w=4, y=obj_y, h=16)
    vm.write_u8(vm.addr("actual_action"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("player_bag")) == 10
    assert vm.read_u8(vm.addr("all_objects_price")) == 3

    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.call("objects_collision_asm")

    assert vm.read_u8(vm.addr("player_bag")) == 7
    assert vm.read_u8(vm.addr("all_objects_price")) == 0
    for dy in range(8):
        assert vm.read_bytes(vm.cpc_vram_addr(price_x, price_y + dy), 4) == b"\x00\x00\x00\x00"
        assert vm.read_bytes(vm.cpc_vram_addr(shifted_x, shifted_y + dy), 4) == b"\x55\x55\x55\x55"
        assert vm.read_bytes(vm.cpc_vram_addr(unrelated_x, unrelated_y + dy), 4) == b"\x55\x55\x55\x55"


def test_miner_stun_decrement_and_4way_movement_without_wall_steering(vm: TradAmsVM) -> None:
    """Verify miner_state_machine uses ai_check_stun_asm and ai_move_4way_dir_asm without Snake steering."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("setup_room_spikes_asm")
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16, lx=68, ly=160)

    spr0 = vm.addr("Tradams_miner_0")
    def0 = vm.addr("all_defined_enemies")
    vm.write_bytes(def0, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 0, 3])  # ENEMY_BOMBER, RIGHT
    vm.call("get_enemy_position", bc=0)
    pos0 = vm.cpu.hl
    vm.write_entity(pos0, x=36, w=2, y=96, h=8, lx=36, ly=96)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_ai_timer"), 20)
    vm.write_u8(vm.addr("enemy_attack_timer"), 50)

    # 1. Stun decrement: miner does not move while stunned
    vm.write_u8(vm.addr("enemy_stun_timer"), 2)
    vm.write_u8(vm.addr("enemy_stun_mask"), 0x01)
    vm.call("miner_state_machine", ix=def0, bc=0x5A00)
    assert vm.read_u8(vm.addr("enemy_stun_timer")) == 1
    assert vm.read_u8(vm.addr("enemy_stun_mask")) == 0x01
    assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (36, 96)
    vm.call("miner_state_machine", ix=def0, bc=0x5A00)
    assert vm.read_u8(vm.addr("enemy_stun_timer")) == 0
    assert vm.read_u8(vm.addr("enemy_stun_mask")) == 0x00
    assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (36, 96)

    # 2. Direct ai_move_4way_dir_asm covers all 4 directions and preserves BC, IX
    steps = [
        (3, (37, 96)),  # RIGHT (+1, 0)
        (1, (36, 96)),  # LEFT  (-1, 0)
        (0, (36, 98)),  # DOWN  (0, +2)
        (2, (36, 96)),  # UP    (0, -2)
    ]
    for state, expected_xy in steps:
        vm.write_u8(def0 + 4, state)
        vm.call("ai_move_4way_dir_asm", ix=def0, bc=0x5A00)
        assert vm.cpu.a == 0
        assert vm.cpu.bc == 0x5A00
        assert vm.cpu.ix == def0
        assert vm.cpu.iy == pos0
        assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == expected_xy

    # 3. ai_move_4way_dir_asm does NOT perform Snake wall-safe steering on obstacle hit
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=38, w=4, y=94, h=12)
    vm.write_u8(def0 + 4, 3)  # RIGHT into obstacle
    vm.write_entity(pos0, x=36, w=2, y=96, h=8, lx=36, ly=96)
    vm.call("ai_move_4way_dir_asm", ix=def0, bc=0x5A00)
    assert vm.cpu.a == 1
    assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (36, 96)
    assert vm.read_u8(def0 + 4) == 3  # Direction unchanged (no Snake pre-steer)

    # 4. Miner preserves its 65-tick mine grace period (>= 65 steps through; < 65 reverts)
    vm.call("clear_room_obstacles_asm")
    miner_drop = 0x9000
    vm.write_entity(miner_drop, x=36, w=2, y=98, h=8)
    vm.call("spawn_enemy_mine_asm", iy=miner_drop)

    vm.write_u8(def0 + 4, 0)  # DOWN into mine at y=98
    vm.write_entity(pos0, x=36, w=2, y=96, h=8, lx=36, ly=96)
    vm.write_u8(vm.addr("enemy_attack_timer"), 70)  # >= 65 grace active
    vm.call("miner_state_machine", ix=def0, bc=0)
    assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (36, 98)

    vm.write_u8(def0 + 4, 0)  # DOWN into mine again
    vm.write_entity(pos0, x=36, w=2, y=96, h=8, lx=36, ly=96)
    vm.write_u8(vm.addr("enemy_attack_timer"), 30)  # < 65 grace expired
    vm.call("miner_state_machine", ix=def0, bc=0)
    assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (36, 96)
    assert vm.read_u8(def0 + 4) != 0


def test_robot_and_sentinel_post_move_mine_spike_and_stuck_reverts(vm: TradAmsVM) -> None:
    """Verify robot_state_machine and sentinel_state_machine revert and unstuck on mines, spikes, and obstacles."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])  # CONNECTOR_ROOM, room_id=1
    vm.write_entity(vm.addr("player_position"), x=24, w=4, y=140, h=16, lx=24, ly=140)

    def0 = vm.addr("all_defined_enemies")
    vm.call("get_enemy_position", bc=0)
    pos0 = vm.cpu.hl
    vm.call("get_enemy_skills", bc=0)
    sk0 = vm.cpu.hl
    vm.write_bytes(sk0, [1, 2, 10, 10, 1, 0, 0, 0])

    # --- Robot: mine, spike, and obstacle stuck reverts ---
    rspr = vm.addr("Tradams_Robot_0")
    for hazard in ("mine", "spike", "obstacle"):
        vm.call("clear_room_obstacles_asm")
        vm.call("reset_enemy_hazards_asm")
        vm.write_u8(vm.addr("actual_level"), 1)
        vm.call("setup_room_spikes_asm")
        vm.write_bytes(def0, [1, (rspr >> 8) & 0xFF, rspr & 0xFF, 1, 3])  # ROBOT, RIGHT
        vm.write_entity(pos0, x=24, w=4, y=84, h=16, lx=24, ly=84)
        vm.write_u8(vm.addr("enemy_stun_timer"), 0)
        vm.write_u8(vm.addr("enemy_ai_timer"), 30)

        if hazard == "mine":
            src = 0x9600
            vm.write_entity(src, x=28, w=4, y=84, h=16)
            vm.call("spawn_enemy_mine_asm", iy=src)
        elif hazard == "spike":
            # Level 3, room_id 1 -> SAFE_SPIKE_SLOTS[4] = (28, 84)
            vm.write_u8(vm.addr("actual_level"), 3)
            vm.call("setup_room_spikes_asm")
        else:
            vm.write_u8(vm.addr("room_obstacles_count"), 1)
            vm.write_entity(vm.addr("room_obstacles"), x=28, w=4, y=84, h=16)

        vm.call("robot_state_machine", ix=def0, bc=0)
        assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (24, 84), f"robot did not revert on {hazard}"
        assert vm.read_u8(vm.addr("enemy_stun_timer")) == 6, f"robot did not unstuck on {hazard}"
        assert vm.read_u8(def0 + 4) != 3, f"robot did not change dir on {hazard}"

    # --- Sentinel: mine, spike, and obstacle stuck reverts ---
    sspr = vm.addr("Tradams_Sentinel_0")
    for hazard in ("mine", "spike", "obstacle"):
        vm.call("clear_room_obstacles_asm")
        vm.call("reset_enemy_hazards_asm")
        vm.write_u8(vm.addr("actual_level"), 1)
        vm.call("setup_room_spikes_asm")
        vm.write_bytes(def0, [1, (sspr >> 8) & 0xFF, sspr & 0xFF, 9, 3])  # SENTINEL, RIGHT
        vm.write_entity(pos0, x=24, w=4, y=84, h=12, lx=24, ly=84)
        vm.write_u8(vm.addr("enemy_stun_timer"), 0)
        vm.write_u8(vm.addr("enemy_attack_timer"), 50)

        if hazard == "mine":
            src = 0x9600
            vm.write_entity(src, x=28, w=4, y=84, h=12)
            vm.call("spawn_enemy_mine_asm", iy=src)
        elif hazard == "spike":
            vm.write_u8(vm.addr("actual_level"), 3)
            vm.call("setup_room_spikes_asm")
        else:
            vm.write_u8(vm.addr("room_obstacles_count"), 1)
            vm.write_entity(vm.addr("room_obstacles"), x=28, w=4, y=84, h=12)

        vm.call("sentinel_state_machine", ix=def0, bc=0)
        assert (vm.read_u8(pos0), vm.read_u8(pos0 + 3)) == (24, 84), f"sentinel did not revert on {hazard}"
        # Player is at (24, 140) directly below, so _robot_pick_snake_dir steers DOWN (0)
        assert vm.read_u8(def0 + 4) == 0, f"sentinel did not unstuck toward player on {hazard}"


    # Configure slot 0 as armored ENEMY_OVERLORD (type 7) with overlord_vulnerable = 0 and 20 HP
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 7, 0])
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=36, w=8, y=90, h=16)
    vm.call("get_enemy_skills", bc=0)
    eskills = vm.cpu.hl
    vm.write_u8(eskills + 2, 20)
    vm.write_u8(vm.addr("overlord_vulnerable"), 0)
    vm.write_u8(vm.addr("enemy_hit_flash"), 0)

    # Paint a sentinel boss HP bar pattern in HUD row 2 (y=12..17)
    for y in range(12, 18):
        vm.write_bytes(vm.cpc_vram_addr(2, y), bytes([0xA5] * 76))
    row2_before = vm.read_hud_row2()

    # Place an active player bullet overlapping the armored boss
    vm.write_bytes(vm.addr("all_attacks"), [1, 0, 10, 1, 3])  # active=1, life=10, dmg=3
    vm.call("get_attack_position", bc=0)
    apos = vm.cpu.hl
    vm.write_entity(apos, x=36, w=2, y=92, h=4)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("border_flash_timer"), 0)
    vm.write_u8(vm.addr("border_flash_colour"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)

    vm.call("enemies_bullet_collision_asm")

    assert vm.read_u8(eskills + 2) == 20, "Armored boss must take 0 HP damage"
    assert vm.read_u8(vm.addr("enemy_hit_flash")) == 0, "Armored hit must not trigger enemy_hit_flash"
    assert vm.read_u8(vm.addr("all_attacks")) == 0, "Colliding bullet must still be erased"
    assert vm.read_u8(vm.addr("sfx_active")) == 9, "Armored hit must trigger SFX_CLINK (ID 9)"
    assert vm.read_u8(vm.addr("sfx_prio")) == 2, "SFX_CLINK must keep priority 2"
    assert vm.read_u8(vm.addr("border_flash_colour")) == 0x0B, "Border flash must be bright white (0x0B)"
    assert vm.read_u8(vm.addr("border_flash_timer")) > 0, "Border flash timer must be armed"
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0, "Armored hit must not call hud_show_msg_asm"
    row2_after = vm.read_hud_row2()
    assert row2_after == row2_before, "Armored hit must leave row-2 boss HP bar VRAM intact"

    # When vulnerable (overlord_vulnerable = 1), bullet deals normal damage and plays SFX_ENEMY_HIT (5)
    vm.write_u8(vm.addr("overlord_vulnerable"), 1)
    vm.write_bytes(vm.addr("all_attacks"), [1, 0, 10, 1, 3])
    vm.write_entity(apos, x=36, w=2, y=92, h=4)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)

    vm.call("enemies_bullet_collision_asm")

    assert vm.read_u8(eskills + 2) == 17, "Vulnerable boss must take normal bullet damage"
    assert vm.read_u8(vm.addr("enemy_hit_flash")) == 10
    assert vm.read_u8(vm.addr("sfx_active")) == 5





def test_tier_weighted_enemy_pools_shift_across_tiers_room_and_wave(vm: TradAmsVM) -> None:
    """Verify set_enemies_room_asm and spawn_puzzle_wave_asm shift enemy composition across Tiers 0..4."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("active_room_enemy_cap"), 0)

    tier_expected = {
        1: {0, 1, 2},                     # Tier 0: basic Bomber, Robot, Turret
        3: {0, 1, 2, 8, 10},              # Tier 1: introduces Charger, Hopper
        6: {0, 1, 2, 8, 9, 10, 11},       # Tier 2: full 7-archetype mix
        10: {2, 8, 9, 10, 11},            # Tier 3: late-tier heavy mix
        14: {8, 9, 10, 11},               # Tier 4: elite Charger, Sentinel, Hopper, Mole
    }

    for lvl, allowed in tier_expected.items():
        vm.write_u8(vm.addr("actual_level"), lvl)
        seen_room = set()
        for i in range(60):
            vm.call("reset_enemies_room_asm")
            vm.call("cpct_getRandom_lcg_u8_asm", hl=i)
            vm.call("set_enemies_room_asm")
            for slot in range(8):
                row = vm.read_bytes(vm.addr("all_defined_enemies") + slot * 5, 5)
                if row[0] == 1:
                    assert row[3] in allowed, f"lv={lvl} room spawned unexpected type {row[3]}"
                    seen_room.add(row[3])
        assert seen_room == allowed, f"lv={lvl} room seen {seen_room} != {allowed}"

    # Verify spawn_puzzle_wave_asm also respects tier pools (Tier 0 vs Tier 4)
    for lvl, allowed in ((1, {0, 1, 2}), (14, {8, 9, 10, 11})):
        vm.write_u8(vm.addr("actual_level"), lvl)
        seen_wave = set()
        for i in range(60):
            vm.call("cpct_getRandom_lcg_u8_asm", hl=i)
            vm.call("spawn_puzzle_wave_asm", bc=0x6426)
            for slot in range(3):
                row = vm.read_bytes(vm.addr("all_defined_enemies") + slot * 5, 5)
                if row[0] == 1:
                    assert row[3] in allowed, f"lv={lvl} wave spawned unexpected type {row[3]}"
                    seen_wave.add(row[3])
        assert seen_wave == allowed, f"lv={lvl} wave seen {seen_wave} != {allowed}"


def test_set_enemy_skills_scales_common_by_tier_and_preserves_bosses_and_clamps(vm: TradAmsVM) -> None:
    """Verify deterministic HP/speed scaling in set_enemy_skills, boss invariance, and variant clamping."""
    vm.call("reset_enemies_room_asm")
    def_addr = vm.addr("all_defined_enemies")
    skills_addr = vm.addr("all_enemy_skills")

    # Robot (type 1): base [spX=1, spY=1, hp=8, max=8, dmg=1]
    expected_robot = [
        (1, 1, 1, 8),   # Tier 0: exact base stats
        (3, 1, 1, 10),  # Tier 1: +2 HP
        (6, 1, 1, 12),  # Tier 2: +4 HP
        (10, 2, 2, 14), # Tier 3: +6 HP, +1 speed
        (14, 2, 2, 18), # Tier 4: +10 HP, +1 speed
    ]
    for lvl, exp_spx, exp_spy, exp_hp in expected_robot:
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.write_bytes(def_addr, [1, 0, 0, 1, 0])
        vm.call("set_enemy_skills", c=0, ix=def_addr)
        sk = vm.read_bytes(skills_addr, 8)
        assert (sk[0], sk[1], sk[2], sk[3]) == (exp_spx, exp_spy, exp_hp, exp_hp), (
            f"lv={lvl} robot skills {list(sk[:4])}"
        )

    # Turret (type 2): stationary (spX=0, spY=0) must remain stationary at Tier 4 while HP scales
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.write_bytes(def_addr, [1, 0, 0, 2, 0])
    vm.call("set_enemy_skills", c=0, ix=def_addr)
    sk_turret = vm.read_bytes(skills_addr, 8)
    assert (sk_turret[0], sk_turret[1], sk_turret[2], sk_turret[3]) == (0, 0, 18, 18)

    # Charger (type 8, enemy_skills_ext): base [1, 2, 10, 10] -> Tier 4 [2, 3, 20, 20]
    vm.write_u8(vm.addr("actual_level"), 15)
    vm.write_bytes(def_addr, [1, 0, 0, 8, 0])
    vm.call("set_enemy_skills", c=0, ix=def_addr)
    sk_charger = vm.read_bytes(skills_addr, 8)
    assert (sk_charger[0], sk_charger[1], sk_charger[2], sk_charger[3]) == (2, 3, 20, 20)

    # Boss IDs (3..7): set_enemy_skills must NOT apply common-enemy tier bonuses
    for boss_id in range(3, 8):
        vm.write_u8(vm.addr("actual_level"), 1)
        vm.write_bytes(def_addr, [1, 0, 0, boss_id, 0])
        vm.call("set_enemy_skills", c=0, ix=def_addr)
        sk_t0 = vm.read_bytes(skills_addr, 8)
        vm.write_u8(vm.addr("actual_level"), 16)
        vm.call("set_enemy_skills", c=0, ix=def_addr)
        sk_t4 = vm.read_bytes(skills_addr, 8)
        assert sk_t4 == sk_t0, f"boss type {boss_id} changed across tiers: {sk_t0} -> {sk_t4}"

    # apply_enemy_variant_asm clamps spX<=3, spY<=4, HP<=125, dmg<=10 and keeps stationary at 0
    vm.write_bytes(skills_addr, [3, 4, 124, 124, 10, 0, 0, 0])
    vm.call("apply_enemy_variant_asm", c=0, a=0x07)
    sk_clamped = vm.read_bytes(skills_addr, 8)
    assert (sk_clamped[0], sk_clamped[1], sk_clamped[2], sk_clamped[3], sk_clamped[4]) == (3, 4, 125, 125, 10)

    vm.write_bytes(skills_addr, [0, 0, 18, 18, 1, 0, 0, 0])
    vm.call("apply_enemy_variant_asm", c=0, a=0x01)
    sk_stat = vm.read_bytes(skills_addr, 8)
    assert (sk_stat[0], sk_stat[1]) == (0, 0)


def test_bullet_overkill_clamps_hp_to_zero_and_skips_same_frame_contact(vm: TradAmsVM) -> None:
    """Regression: overkill bullet clamps HP to 0 and dead enemy deals no same-frame contact damage/knockback."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    # Active Robot (type 1, contact dmg + knockback) at (40, 80, 4x16) with 2 HP and 2 contact dmg
    spr0 = vm.addr("Tradams_Robot_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=40, w=4, y=80, h=16, lx=40, ly=80)
    vm.call("get_enemy_skills", bc=0)
    eskills = vm.cpu.hl
    vm.write_bytes(eskills, [1, 2, 2, 10, 2, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_spawn_grace"), 0)
    vm.call("rebuild_active_enemies_asm")

    # Overkill bullet (damage 5 > 2 HP) overlaps enemy
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6, lx=40, ly=82)

    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(eskills + 2) == 0
    assert vm.read_u8(vm.addr("enemy_hit_flash")) == 10

    # Same frame: player overlaps the just-killed enemy -> no damage, no cooldown, no knockback
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=80, h=16, lx=40, ly=80)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life_before
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 0
    assert vm.read_u8(epos) == 40 and vm.read_u8(epos + 3) == 80
    assert vm.read_u8(vm.addr("enemy_stun_timer")) == 0

    # Next frame: enemies_update_asm still deactivates the zero-HP enemy normally
    vm.call("enemies_update_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 0


def test_mine_overkill_clamps_hp_to_zero_and_skips_same_frame_contact(vm: TradAmsVM) -> None:
    """Regression: mine explosion overkill clamps HP to 0 and skips same-frame contact damage/knockback."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    # Active Robot at (40, 80, 4x16) with 3 HP (mine deals 8)
    spr0 = vm.addr("Tradams_Robot_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=40, w=4, y=80, h=16, lx=40, ly=80)
    vm.call("get_enemy_skills", bc=0)
    eskills = vm.cpu.hl
    vm.write_bytes(eskills, [1, 2, 3, 10, 2, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_spawn_grace"), 0)
    vm.call("rebuild_active_enemies_asm")

    # Detonate mine at (40, 80)
    mine_pos = 0x9000
    vm.write_entity(mine_pos, x=40, w=4, y=80, h=8, lx=40, ly=80)
    vm.call("mine_explode_damage_asm", iy=mine_pos)
    assert vm.read_u8(eskills + 2) == 0
    assert vm.read_u8(vm.addr("enemy_hit_flash")) == 10

    # Same-frame contact check must skip zero-HP enemy
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=80, h=16, lx=40, ly=80)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life_before
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 0
    assert vm.read_u8(epos) == 40 and vm.read_u8(epos + 3) == 80

    # Defensive check: negative signed HP (0xFE) is also skipped by contact collision
    vm.write_u8(eskills + 2, 0xFE)
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life_before
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 0
def test_for_each_active_enemy_sparse_slots_empty_and_dirty_rebuild(vm: TradAmsVM) -> None:
    """Verify _for_each_active_enemy callers early-exit when empty, handle sparse high slots in
    active_enemy_list, preserve IY, and rebuild automatically when active_enemies_dirty is set."""
    vm.call("reset_enemies_room_asm")
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 0
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0

    probe = 0x9000
    vm.write_entity(probe, x=24, w=4, y=80, h=16)

    # 1. Empty clean active_enemy_list -> fast early exit (< 150T), A == 0 (Z), preserves IY
    for fn in ("mine_check_enemy_contact_asm", "check_solid_enemy_collision_asm", "mine_explode_damage_asm"):
        t = vm.call(fn, iy=probe)
        assert vm.cpu.a == 0
        assert (vm.cpu.f & 0x40) != 0  # Z
        assert vm.cpu.iy == probe
        assert t < 150, f"{fn} did not early-exit when active_enemy_count == 0: {t}T"

    # 2. Sparse high slots: slot 3 = Robot (type 1, non-solid) at (24, 80),
    #    slot 7 = Bomber (type 0, EFLAG_SOLID) at (52, 120)
    def_base = vm.addr("all_defined_enemies")
    vm.write_bytes(def_base + 3 * 5, [1, 0, 0, 1, 0])
    vm.call("get_enemy_position", c=3)
    vm.write_entity(vm.cpu.hl, x=24, w=4, y=80, h=16)
    vm.call("get_enemy_skills", c=3)
    vm.write_bytes(vm.cpu.hl, [1, 1, 20, 20, 1, 0, 0, 0])

    vm.write_bytes(def_base + 7 * 5, [1, 0, 0, 0, 0])
    vm.call("get_enemy_position", c=7)
    vm.write_entity(vm.cpu.hl, x=52, w=2, y=120, h=8)
    vm.call("get_enemy_skills", c=7)
    vm.write_bytes(vm.cpu.hl, [1, 1, 20, 20, 1, 0, 0, 0])

    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 2
    assert list(vm.read_bytes(vm.addr("active_enemy_list"), 2)) == [3, 7]
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0x80

    # mine_check_enemy_contact_asm hits both sparse slots and misses elsewhere, preserving IY
    vm.write_entity(probe, x=52, w=2, y=120, h=8)
    vm.call("mine_check_enemy_contact_asm", iy=probe)
    assert vm.cpu.a == 1 and (vm.cpu.f & 0x40) == 0 and vm.cpu.iy == probe

    vm.write_entity(probe, x=24, w=2, y=80, h=8)
    vm.call("mine_check_enemy_contact_asm", iy=probe)
    assert vm.cpu.a == 1 and (vm.cpu.f & 0x40) == 0 and vm.cpu.iy == probe

    vm.write_entity(probe, x=10, w=2, y=50, h=8)
    vm.call("mine_check_enemy_contact_asm", iy=probe)
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe

    # check_solid_enemy_collision_asm hits solid slot 7 (Bomber) and misses non-solid slot 3 (Robot)
    vm.write_entity(probe, x=52, w=4, y=120, h=16)
    vm.call("check_solid_enemy_collision_asm", iy=probe)
    assert vm.cpu.a == 1 and (vm.cpu.f & 0x40) == 0 and vm.cpu.iy == probe

    vm.write_entity(probe, x=24, w=4, y=80, h=16)
    vm.call("check_solid_enemy_collision_asm", iy=probe)
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe

    # mine_explode_damage_asm damages slot 3 (-8 HP, hit flash = 10) and leaves distant slot 7 intact
    vm.write_u8(vm.addr("enemy_hit_flash") + 3, 0)
    vm.write_u8(vm.addr("enemy_hit_flash") + 7, 0)
    vm.write_entity(probe, x=24, w=2, y=80, h=8)
    vm.call("mine_explode_damage_asm", iy=probe)
    assert vm.cpu.iy == probe
    vm.call("get_enemy_skills", c=3)
    assert vm.read_u8(vm.cpu.hl + 2) == 12
    assert vm.read_u8(vm.addr("enemy_hit_flash") + 3) == 10
    vm.call("get_enemy_skills", c=7)
    assert vm.read_u8(vm.cpu.hl + 2) == 20
    assert vm.read_u8(vm.addr("enemy_hit_flash") + 7) == 0

    # 3. Dirty rebuild: add slot 5 and mark active_enemies_dirty = 1 without manual rebuild
    vm.write_bytes(def_base + 5 * 5, [1, 0, 0, 1, 0])
    vm.call("get_enemy_position", c=5)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=16)
    vm.write_u8(vm.addr("active_enemies_dirty"), 1)

    vm.write_entity(probe, x=40, w=2, y=100, h=8)
    vm.call("mine_check_enemy_contact_asm", iy=probe)
    assert vm.cpu.a == 1 and (vm.cpu.f & 0x40) == 0 and vm.cpu.iy == probe
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert vm.read_u8(vm.addr("active_enemy_count")) == 3
    assert list(vm.read_bytes(vm.addr("active_enemy_list"), 3)) == [3, 5, 7]
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0x80


def test_solid_enemy_mask_lifecycle_and_inlined_aabb_ceilings(vm: TradAmsVM) -> None:
    """Verify solid_enemy_mask across reset/spawn/kill/dirty rebuild, strict AABB edges,
    fast non-solid early exit, and T-state ceilings on mine_check_enemy_contact_asm and
    check_solid_enemy_collision_asm."""
    def_base = vm.addr("all_defined_enemies")
    probe = 0x9000

    # 1. Reset clears solid_enemy_mask
    vm.call("reset_enemies_room_asm")
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0

    # 2. Spawn 8 non-solid enemies (Robots/Chargers/Moles) -> solid_enemy_mask == 0,
    #    rebuild_active_enemies_asm preserves BC/DE/HL/IX/IY
    non_solid_types = [1, 8, 9, 10, 11, 1, 8, 9]
    for i, etype in enumerate(non_solid_types):
        vm.write_bytes(def_base + i * 5, [1, 0, 0, etype, 0])
        vm.call("get_enemy_position", c=i)
        vm.write_entity(vm.cpu.hl, x=10 + i * 8, w=4, y=60, h=16)

    vm.call(
        "rebuild_active_enemies_asm",
        bc=0x1234,
        de=0x5678,
        hl=0x9ABC,
        ix=0xA1B2,
        iy=probe,
    )
    assert vm.cpu.a == 8 and (vm.cpu.f & 0x40) == 0
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678
    assert vm.cpu.hl == 0x9ABC
    assert vm.cpu.ix == 0xA1B2
    assert vm.cpu.iy == probe
    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0xFF
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0x00

    # 3. Fast early exit when only non-solid enemies are active (< 180 T vs ~3,661 T baseline)
    vm.write_entity(probe, x=40, w=4, y=140, h=16)
    t_solid_early = vm.call("check_solid_enemy_collision_asm", iy=probe)
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe
    assert t_solid_early < 180, (
        f"check_solid_enemy_collision_asm did not early-exit with solid_enemy_mask == 0: {t_solid_early}T"
    )

    # 4. Inlined mine_check_enemy_contact_asm T-state ceiling across 8 active enemies (miss)
    t_mine_8 = vm.call("mine_check_enemy_contact_asm", iy=probe)
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe
    assert t_mine_8 < 1600, (
        f"mine_check_enemy_contact_asm regressed across 8 active enemies: {t_mine_8}T"
    )

    # 5. Dirty rebuild via check_solid_enemy_collision_asm: spawn Turret (slot 2) & Bomber (slot 6)
    vm.write_bytes(def_base + 2 * 5, [1, 0, 0, 2, 0])  # Turret (EFLAG_SOLID)
    vm.write_bytes(def_base + 6 * 5, [1, 0, 0, 0, 0])  # Bomber (EFLAG_SOLID)
    vm.write_u8(vm.addr("active_enemies_dirty"), 1)

    # Miss against 2 solid + 6 non-solid enemies triggers dirty rebuild and stays under ceiling
    vm.call("check_solid_enemy_collision_asm", iy=probe)
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0x44

    t_solid_2 = vm.call("check_solid_enemy_collision_asm", iy=probe)
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe
    assert t_solid_2 < 1200, (
        f"check_solid_enemy_collision_asm regressed with 2 solid + 6 non-solid enemies: {t_solid_2}T"
    )

    # 6. Kill slot 2 (Turret) and dirty rebuild -> solid_enemy_mask drops to 0x40 (slot 6 only)
    vm.write_u8(def_base + 2 * 5, 0)
    vm.write_u8(vm.addr("active_enemies_dirty"), 1)
    vm.call("get_enemy_position", c=2)
    vm.write_entity(probe, x=vm.read_u8(vm.cpu.hl), w=4, y=vm.read_u8(vm.cpu.hl + 3), h=16)
    vm.call("check_solid_enemy_collision_asm", iy=probe)
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0x40

    # 7. Exact strict unsigned 4-edge AABB semantics against remaining solid slot 6 at (40, 120, 4x16)
    vm.call("get_enemy_position", c=6)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=120, h=16)
    for fn in ("mine_check_enemy_contact_asm", "check_solid_enemy_collision_asm"):
        # Touching each edge without overlap -> miss (A == 0, Z)
        for tx, ty in ((36, 120), (44, 120), (40, 104), (40, 136)):
            vm.write_entity(probe, x=tx, w=4, y=ty, h=16)
            vm.call(fn, iy=probe)
            assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0 and vm.cpu.iy == probe, (
                f"{fn} falsely collided on touching edge ({tx}, {ty})"
            )
        # Overlapping by 1 unit on each side -> hit (A == 1, NZ)
        for tx, ty in ((37, 120), (43, 120), (40, 105), (40, 135)):
            vm.write_entity(probe, x=tx, w=4, y=ty, h=16)
            vm.call(fn, iy=probe)
            assert vm.cpu.a == 1 and (vm.cpu.f & 0x40) == 0 and vm.cpu.iy == probe, (
                f"{fn} missed 1-unit overlap at ({tx}, {ty})"
            )

    # 8. Kill remaining solid slot 6 -> solid_enemy_mask returns to 0x00
    vm.write_u8(def_base + 6 * 5, 0)
    vm.write_u8(vm.addr("active_enemies_dirty"), 1)
    vm.call("ensure_active_enemies_asm")
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0x00
def test_active_enemy_mask_sparse_slots_self_exclude_midframe_death_and_knockback_revert(
    vm: TradAmsVM,
) -> None:
    """Verify active_enemy_mask & HL-only scan across sparse slots, self-exclude, mid-frame death, and knockback."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0
    assert vm.read_u8(vm.addr("active_enemy_count")) == 0

    def_base = vm.addr("all_defined_enemies")
    pos_base = vm.addr("all_enemy_position")
    spr = vm.addr("Tradams_Robot_0")
    hi, lo = (spr >> 8) & 0xFF, spr & 0xFF

    # 1. Sparse active slots {1, 5, 7} -> mask == 0b10100010 (0xA2)
    sparse_coords = {1: (16, 60), 5: (40, 100), 7: (62, 140)}
    for slot, (ex, ey) in sparse_coords.items():
        vm.write_bytes(def_base + slot * 5, [1, hi, lo, 1, 0])
        vm.write_entity(pos_base + slot * 6, x=ex, w=4, y=ey, h=16, lx=ex, ly=ey)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0xA2
    assert vm.read_u8(vm.addr("active_enemy_count")) == 3

    # Touching edges around slot 5 (40..44, 100..116) must NOT overlap; 1-unit overlap MUST hit
    for px, py in ((36, 100), (44, 100), (40, 84), (40, 116)):
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
        vm.set_overlap_aabb(px, 4, py, 16)
        vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
        assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0, f"touching edge ({px},{py}) should not hit"

    # Both ey > _ovl_ly (probe above) and ey <= _ovl_ly (probe below) must hit slot 5 only
    for px, py in ((40, 92), (40, 108)):
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
        vm.set_overlap_aabb(px, 4, py, 16)
        vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
        assert vm.read_u8(vm.addr("enemy_dirty_mask")) == (1 << 5)

    # 2. Single active enemy excluded via _ovl_exclude exits immediately without entering slot loop
    vm.call("reset_enemies_room_asm")
    vm.write_bytes(def_base, [1, hi, lo, 1, 0])
    vm.write_entity(pos_base, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0x01
    t_self = vm.call("check_other_enemy_collision_asm", c=0, iy=pos_base)
    assert vm.cpu.a == 0
    assert t_self < 400, f"single-enemy self-excluded scan took {t_self}T (expected <400T)"

    # 3. Mid-frame death in enemies_update_asm: slot 0 dies while overlapping slot 1; slot 2 stays intact
    vm.call("reset_enemies_room_asm")
    for slot, (ex, ey, hp) in ((0, (30, 90, 0)), (1, (32, 94, 10)), (2, (56, 130, 10))):
        vm.write_bytes(def_base + slot * 5, [1, hi, lo, 1, 0])
        vm.write_entity(pos_base + slot * 6, x=ex, w=4, y=ey, h=16, lx=ex, ly=ey)
        vm.call("get_enemy_skills", c=slot)
        vm.write_bytes(vm.cpu.hl, [1, 1, hp, 10, 1, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0x07

    vm.call("enemies_update_asm")
    assert vm.read_u8(def_base) == 0
    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0x06
    assert vm.read_u8(vm.addr("active_enemy_count")) == 2
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    # Cleaning dead slot 0 must dirty overlapping live slot 1, and must NOT dirty dead slot 0
    dirty = vm.read_u8(vm.addr("enemy_dirty_mask"))
    assert (dirty & 0x01) == 0
    assert (dirty & 0x02) != 0

    # 4. Knockback revert reads live coordinates from all_enemy_position
    vm.call("reset_enemies_room_asm")
    vm.write_entity(vm.addr("player_position"), x=32, w=4, y=90, h=16, lx=32, ly=90)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    # Slot 0 overlaps player at (34, 90); knockback (+6, +16) targets (40, 106) where slot 1 sits
    for slot, (ex, ey) in ((0, (34, 90)), (1, (40, 106))):
        vm.write_bytes(def_base + slot * 5, [1, hi, lo, 1, 0])
        vm.write_entity(pos_base + slot * 6, x=ex, w=4, y=ey, h=16, lx=ex, ly=ey)
        vm.call("get_enemy_skills", c=slot)
        vm.write_bytes(vm.cpu.hl, [1, 1, 10, 10, 1, 0, 0, 0])
    vm.call("rebuild_active_enemies_asm")

    vm.call("player_enemies_collision_asm")
    assert (vm.read_u8(pos_base), vm.read_u8(pos_base + 3)) == (34, 90), (
        "knockback into occupied slot 1 must revert slot 0 position"
    )

    # Move slot 1 out of the way -> knockback now succeeds to (40, 106)
    vm.write_entity(pos_base + 6, x=60, w=4, y=150, h=16, lx=60, ly=150)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.call("player_enemies_collision_asm")
    assert (vm.read_u8(pos_base), vm.read_u8(pos_base + 3)) == (40, 106)


def test_enemy_stun_mask_lifecycle_and_robot_state_to_dir_lut(vm: TradAmsVM) -> None:
    """Verify enemy_stun_mask sync across unstuck/knockback/zero/disable and _robot_state_to_dir LUT mapping."""
    # 1. _robot_state_to_dir maps states 0..3 -> 0, 3, 1, 2 while preserving BC and HL
    expected = {0: 0, 1: 3, 2: 1, 3: 2}
    for state, exp_dir in expected.items():
        vm.call("_robot_state_to_dir", a=state, bc=0x1234, hl=0x5678)
        assert vm.cpu.a == exp_dir, f"state {state} mapped to {vm.cpu.a}, expected {exp_dir}"
        assert vm.cpu.bc == 0x1234
        assert vm.cpu.hl == 0x5678

    # 2. Robot unstuck sets enemy_stun_timer=6 and enemy_stun_mask bit, then clears on countdown to 0
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("setup_room_spikes_asm")
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16, lx=68, ly=160)

    spr0 = vm.addr("Tradams_Robot_0")
    def_base = vm.addr("all_defined_enemies")
    pos_base = vm.addr("all_enemy_position")
    stun_addr = vm.addr("enemy_stun_timer")
    mask_addr = vm.addr("enemy_stun_mask")

    # Box in slot 1 robot with an obstacle on all 4 sides so ai_step_snake_patrol_asm stays stuck -> _ai_unstuck_dir
    slot = 1
    def1 = def_base + slot * 5
    pos1 = pos_base + slot * 6
    vm.write_bytes(def1, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
    vm.write_entity(pos1, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("get_enemy_skills", bc=slot)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    # Surrounding obstacle overlapping robot's own bounding box forces revert in every direction
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=32, w=12, y=88, h=24)

    assert vm.read_u8(mask_addr) == 0
    vm.call("robot_state_machine", ix=def1, bc=slot)
    assert vm.read_u8(stun_addr + slot) == 6
    assert vm.read_u8(mask_addr) == (1 << slot)

    # Countdown 6 ticks -> mask stays set for ticks 1..5, clears on tick 6 when timer reaches 0
    for remaining in range(5, 0, -1):
        vm.call("ai_check_stun_asm", bc=slot)
        assert vm.read_u8(stun_addr + slot) == remaining
        assert vm.read_u8(mask_addr) == (1 << slot)
    vm.call("ai_check_stun_asm", bc=slot)
    assert vm.read_u8(stun_addr + slot) == 0
    assert vm.read_u8(mask_addr) == 0

    # 3. Player-enemy knockback sets enemy_stun_timer=25 and enemy_stun_mask bit
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_entity(vm.addr("player_position"), x=32, w=4, y=90, h=16, lx=32, ly=90)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_bytes(def_base + 2 * 5, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
    vm.write_entity(pos_base + 2 * 6, x=34, w=4, y=90, h=16, lx=34, ly=90)
    vm.call("get_enemy_skills", bc=2)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(mask_addr) == 0

    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(stun_addr + 2) == 25
    assert vm.read_u8(mask_addr) == (1 << 2)

    # 4. Deactivating a stunned enemy (HP=0 -> disable_enemy) clears its bit and timer cleanly
    vm.call("get_enemy_skills", bc=2)
    vm.write_u8(vm.cpu.hl + 2, 0)  # HP = 0
    vm.call("enemies_update_asm")
    assert vm.read_u8(def_base + 2 * 5) == 0
    assert vm.read_u8(stun_addr + 2) == 0
    assert vm.read_u8(mask_addr) == 0




