"""Tests for Bloque C+ enemy archetypes, ZX7B High-RAM sprites, and shared AI primitives."""

from z80_harness import TradAmsVM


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
    for _ in range(25):
        vm.call("reset_enemies_room_asm")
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
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 9, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=12, lx=40, ly=100)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=140, h=16, lx=40, ly=140)
    vm.call("rebuild_active_enemies_asm")

    # Tick up to 520 frames until Sentinel fires an enemy hazard bullet
    fired = False
    haz_addr = vm.addr("enemy_hazards")
    for _ in range(520):
        vm.call("enemies_update_asm")
        if any(vm.read_u8(haz_addr + i * 10) == 1 for i in range(6)):
            fired = True
            break
    assert fired


def test_set_enemies_room_spawns_new_common_archetypes(vm: TradAmsVM) -> None:
    """Verify set_enemies_room_asm spawns Charger (8), Sentinel (9), Hopper (10), and Mole (11)."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("active_room_enemy_cap"), 0)

    seen_types = set()
    for _ in range(25):
        vm.call("reset_enemies_room_asm")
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
    vm.write_entity(vm.addr("all_attack_position"), x=mx, w=2, y=my, h=4, lx=mx, ly=my)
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
    for _ in range(25):
        vm.call("reset_enemies_room_asm")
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
