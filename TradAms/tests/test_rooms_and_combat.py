import pytest
from z80_harness import TradAmsVM


@pytest.fixture()
def vm() -> TradAmsVM:
    return TradAmsVM()


FRAME_BUDGET = 79_000


def test_collision_entities_hit_and_miss(vm: TradAmsVM) -> None:
    ent_a = 0x9000
    ent_b = 0x9010
    # Overlapping boxes: (10, 50, 4x12) vs (12, 56, 4x12)
    vm.write_entity(ent_a, x=10, w=4, y=50, h=12)
    vm.write_entity(ent_b, x=12, w=4, y=56, h=12)
    vm.call("collision_entities_asm", ix=ent_a, iy=ent_b)
    assert vm.cpu.a != 0

    # Non-overlapping boxes: (10, 50, 4x12) vs (20, 50, 4x12)
    vm.write_entity(ent_b, x=20, w=4, y=50, h=12)
    vm.call("collision_entities_asm", ix=ent_a, iy=ent_b)
    assert vm.cpu.a == 0


def test_draw_merged_box_preserves_map_pixels(vm: TradAmsVM) -> None:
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
    vm.write_u8(vm.addr("wall_anim_tick"), 0)
    idle = vm.call("update_wall_hardware_asm")
    assert idle < 100
    vm.write_u8(vm.addr("wall_anim_tick"), 31)
    active = vm.call("update_wall_hardware_asm")
    print(f"wall LED update: {active} T-states")
    assert active < FRAME_BUDGET * 0.08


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


def test_player_invulnerability_is_three_seconds(vm: TradAmsVM) -> None:
    vm.call("set_damage_cooldown")
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 150


def test_enemy_spawn_avoids_duplicate_positions(vm: TradAmsVM) -> None:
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


def test_store_purchase_checks_bits_and_marks_objects_dirty(vm: TradAmsVM) -> None:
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


def test_set_enemies_room_never_spawns_overlapping_enemies() -> None:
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


def test_doors_blocked_while_room_combat_locked(vm: TradAmsVM) -> None:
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


def test_room_clear_spawns_one_reward_object(vm: TradAmsVM) -> None:
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])  # CONNECTOR_ROOM
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    objs = vm.read_bytes(vm.addr("all_objects"), 10)
    rooms = vm.read_bytes(vm.addr("all_objects") + 10, 10)
    in_room = [objs[i] for i in range(10) if objs[i] != 0 and rooms[i] == 1]
    assert len(in_room) == 1


def test_enemy_dirty_mask_skips_stationary_enemies(vm: TradAmsVM) -> None:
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
    base = vm.addr("all_enemy_skills")
    for c in range(8):
        t = vm.call("get_enemy_skills", c=c)
        assert vm.cpu.hl == base + c * 8
        assert t < 100


def test_enemy_flyweight_archetypes_and_variants(vm: TradAmsVM) -> None:
    expected = [
        (0, 2, 8, 0x02),   # ENEMY_BOMBER: solid
        (1, 4, 16, 0x01),  # ENEMY_ROBOT: contact dmg
        (2, 4, 16, 0x02),  # ENEMY_TURRET: solid
        (3, 12, 48, 0x0D), # ENEMY_JUMPER: contact + no_knockback + armored_tired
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

