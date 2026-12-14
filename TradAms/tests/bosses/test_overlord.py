from z80_harness import TradAmsVM


def _fire_bullet_at_overlord(vm: TradAmsVM, dmg: int = 10) -> None:
    vm.call("reset_attacks_asm")
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 1, 5, 2, dmg])
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=2, y=60, h=6)


def test_overlord_spawns_on_milestone_levels_8_12_16(vm: TradAmsVM) -> None:
    for lvl in (8, 12, 16):
        vm.call("reset_enemies_room_asm")
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("set_boss_room_asm")
        assert vm.read_u8(vm.addr("all_defined_enemies")) == 1
        assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 7  # ENEMY_OVERLORD

    for lvl, expected_type in ((1, 3), (2, 4), (3, 5), (7, 3), (9, 5), (15, 5)):
        vm.call("reset_enemies_room_asm")
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("set_boss_room_asm")
        assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == expected_type


def test_overlord_sprites_decompress_cleanly(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    shield = vm.read_bytes(0x8000, 576)
    core = vm.read_bytes(0x8240, 576)
    assert any(shield) and any(core)
    assert shield != core


def test_overlord_armor_vulnerable_cycle_and_summon(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    life_addr = vm.addr("all_enemy_skills") + 2
    start_life = vm.read_u8(life_addr)
    assert start_life == 80  # 40 + 8*5

    # Armored during BARRAGE
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 0
    _fire_bullet_at_overlord(vm, dmg=10)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life

    # Tick through BARRAGE (45) + SUMMON (12) -> opens core + summons minion in slot 1
    for _ in range(57):
        vm.call("overlord_state_machine")

    assert vm.read_u8(vm.addr("overlord_phase")) == 2  # VULNERABLE
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 1
    assert vm.read_u8(vm.addr("all_defined_enemies") + 5) == 1  # summoned Robot in slot 1

    # Vulnerable: bullet now deals damage
    _fire_bullet_at_overlord(vm, dmg=10)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life - 10


def test_overlord_enrages_at_half_hp_and_clears_minions_on_death(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")

    # Advance to VULNERABLE so minion is summoned in slot 1
    for _ in range(57):
        vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 5) == 1

    # Drop HP to <= 50% -> next tick sets overlord_enraged = 1
    life_addr = vm.addr("all_enemy_skills") + 2
    vm.write_u8(life_addr, 40)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("overlord_enraged")) == 1

    # Kill Overlord -> enemies_update_asm must also clear summoned minions
    vm.write_u8(life_addr, 0)
    vm.call("enemies_update_asm")
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0


def test_victory_screen_renders_without_crash(vm: TradAmsVM) -> None:
    for lvl in (2, 16):
        vm.write_u8(vm.addr("actual_level"), lvl)
        ticks = vm.call("draw_victory_screen")
        assert ticks < 250_000
