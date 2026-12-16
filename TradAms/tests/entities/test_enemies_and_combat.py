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



def test_enemy_hazard_bullet_spawns_hits_player_and_resets(vm: TradAmsVM) -> None:
    """Verify enemy hazard bullets damage the player and stop after reset_enemy_hazards_asm."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=96, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))

    shooter = 0x7000
    vm.write_entity(shooter, x=40, w=4, y=64, h=16)
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=0)  # DOWN toward player

    for _ in range(10):
        vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_life")) < life_before

    # Reset hazards clears active projectiles so no further hits occur
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_after_reset = vm.read_u8(vm.addr("player_life"))
    for _ in range(10):
        vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_life")) == life_after_reset


def test_enemy_helpers_overlap_dirty_clean_and_collision(vm: TradAmsVM) -> None:
    """Verify check_other_enemy_collision_asm, mark_enemies_dirty_if_overlap_asm, and clean_moved_enemies_asm."""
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

    # mark_enemies_dirty_if_overlap_asm sets dirty_groups bit 2 and enemy_dirty_mask
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.call("mark_enemies_dirty_if_overlap_asm", hl=p0)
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
