"""Tests for the Overlord milestone boss: spawning, armor/vulnerable cycles, barrage, and minions."""

from z80_harness import TradAmsVM


def _fire_bullet_at_overlord(vm: TradAmsVM, dmg: int = 10) -> None:
    vm.call("reset_attacks_asm")
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 1, 5, 2, dmg])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=2, y=84, h=6)


def test_overlord_spawns_on_milestone_levels_8_12_16(vm: TradAmsVM) -> None:
    """Verify Overlord spawns on milestone boss levels 8, 12, and 16."""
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
    """Verify Overlord ZX7B sprites decompress cleanly without buffer overrun."""
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    shield = vm.read_bytes(0x9D00, 576)
    core = vm.read_bytes(0x9F40, 576)
    assert any(shield) and any(core)
    assert shield != core


def test_overlord_armor_vulnerable_cycle_and_summon(vm: TradAmsVM) -> None:
    """Verify Overlord alternates armored and vulnerable phases and summons minions."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    life_addr = vm.addr("all_enemy_skills") + 2
    start_life = vm.read_u8(life_addr)
    assert start_life == 88  # 48 + 8*5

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
    """Verify Overlord enrages below half HP and clears active minions upon defeat."""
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


def test_overlord_barrage_fires_2_bullets_normal_and_3_enraged(vm: TradAmsVM) -> None:
    """Verify Overlord barrage fires 2 bullets normally and 3 when enraged."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    # Trigger one normal barrage volley
    vm.write_u8(vm.addr("overlord_shot_cd"), 1)
    vm.call("overlord_state_machine")
    hz_addr = vm.addr("enemy_hazards")
    active_normal = sum(1 for i in range(6) if vm.read_u8(hz_addr + i * 10) == 1)
    assert active_normal == 2

    # Trigger one enraged 3-way volley
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.write_u8(vm.addr("overlord_shot_cd"), 1)
    vm.call("overlord_state_machine")
    active_enraged = sum(1 for i in range(6) if vm.read_u8(hz_addr + i * 10) == 1)
    assert active_enraged == 3


def test_overlord_vulnerable_cycles_back_to_barrage(vm: TradAmsVM) -> None:
    """Verify Overlord transitions from vulnerable phase back to armored barrage."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    for _ in range(57):
        vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("overlord_phase")) == 2
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 1
    spr_hi = vm.read_u8(vm.addr("all_defined_enemies") + 1)
    spr_lo = vm.read_u8(vm.addr("all_defined_enemies") + 2)
    assert ((spr_hi << 8) | spr_lo) == vm.addr("OVERLORD_SPRITE_CORE")

    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("overlord_phase")) == 0
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 0
    assert vm.read_u8(vm.addr("overlord_cycles")) == 1
    spr_hi = vm.read_u8(vm.addr("all_defined_enemies") + 1)
    spr_lo = vm.read_u8(vm.addr("all_defined_enemies") + 2)
    assert ((spr_hi << 8) | spr_lo) == vm.addr("OVERLORD_SPRITE_SHIELD")


def test_overlord_asymmetric_scaling_lv8_lv12_lv16(vm: TradAmsVM) -> None:
    """Verify Overlord HP and difficulty scale asymmetrically across levels 8, 12, and 16."""
    expected = [
        (8, 88, 4, 59, 14),
        (12, 108, 5, 51, 12),
        (16, 125, 6, 43, 10),
    ]
    for lvl, exp_hp, exp_dmg, exp_vuln, exp_cd in expected:
        vm.call("reset_enemies_room_asm")
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("set_overlord_boss_asm")
        assert vm.read_u8(vm.addr("all_enemy_skills") + 2) == exp_hp
        assert vm.read_u8(vm.addr("all_enemy_skills") + 4) == exp_dmg
        assert vm.read_u8(vm.addr("overlord_vuln_len")) == exp_vuln
        assert vm.read_u8(vm.addr("overlord_barrage_cd")) == exp_cd


def test_overlord_contact_damage_and_reset(vm: TradAmsVM) -> None:
    """Verify Overlord deals contact damage and resets cleanly between rooms."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_phase"), 2)
    vm.write_u8(vm.addr("overlord_vulnerable"), 1)
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("overlord_reset_asm")
    assert vm.read_u8(vm.addr("overlord_phase")) == 0
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 0
    assert vm.read_u8(vm.addr("overlord_enraged")) == 0

    vm.call("get_enemy_position", bc=0)
    pos = vm.cpu.hl
    bx, by = vm.read_u8(pos), vm.read_u8(pos + 3)
    vm.write_entity(vm.addr("player_position"), x=bx + 2, w=4, y=by + 10, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) < life_before
    assert vm.read_u8(pos) == bx and vm.read_u8(pos + 3) == by


def test_overlord_minion_spawns_with_valid_robot_sprite_ptr(vm: TradAmsVM) -> None:
    """Verify Overlord-summoned minions initialize with a valid Robot sprite pointer."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_phase"), 1)
    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.call("overlord_state_machine")

    row1 = vm.read_bytes(vm.addr("all_defined_enemies") + 5, 5)
    assert row1[0] == 1
    assert row1[3] == 1  # ENEMY_ROBOT
    assert ((row1[1] << 8) | row1[2]) == vm.addr("Tradams_Robot_0")


def _cpc_vram_addr(x: int, y: int) -> int:
    return 0xC000 + (y // 8) * 80 + (y % 8) * 0x800 + x


def _clear_playfield_vram(vm: TradAmsVM) -> None:
    zero_row = b"\x00" * 72
    for y in range(40, 184):
        vm.write_bytes(_cpc_vram_addr(4, y), zero_row)


def _read_box_nonzero_count(vm: TradAmsVM, x: int, y: int, w: int, h: int) -> int:
    nz = 0
    for yy in range(y, y + h):
        row = vm.read_bytes(_cpc_vram_addr(x, yy), w)
        nz += sum(1 for b in row if b != 0)
    return nz


def _erase_box_vram(vm: TradAmsVM, x: int, y: int, w: int, h: int) -> None:
    zero_row = b"\x00" * w
    for yy in range(y, y + h):
        vm.write_bytes(_cpc_vram_addr(x, yy), zero_row)


def _find_leftover_playfield_pixels(vm: TradAmsVM) -> list[tuple[int, int, int]]:
    leftovers = []
    for y in range(40, 184):
        row = vm.read_bytes(_cpc_vram_addr(4, y), 72)
        for dx, val in enumerate(row):
            if val != 0:
                leftovers.append((4 + dx, y, val))
                if len(leftovers) >= 8:
                    return leftovers
    return leftovers


def test_overlord_patrol_clears_dirty_bit_with_clean_vram_and_zero_ghosts(vm: TradAmsVM) -> None:
    """Verify Overlord patrol tick leaves enemy_dirty_mask bit 0 clear after clean_moved_enemies_asm with zero ghosts."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    # Place player well below boss and boss clear of center floor decor so it uses fast draw
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)
    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    vm.write_entity(pos_addr, x=46, w=12, y=76, h=48, lx=46, ly=76)

    # Initial draw at (46, 76)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    assert _read_box_nonzero_count(vm, 46, 76, 12, 48) > 0

    # Patrol tick: _osb_step must not force bit 0 of enemy_dirty_mask
    vm.write_u8(vm.addr("overlord_dir_x"), 1)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    vm.call("overlord_state_machine")
    ex = vm.read_u8(pos_addr)
    ey = vm.read_u8(pos_addr + 3)
    assert ex == 47 and ey == 76
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # Even if bit 0 was already set before clean_moved_enemies_asm, _cme_fast_draw clears it
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # Overlord sprite must be rendered at new position with zero ghost pixels left behind
    assert _read_box_nonzero_count(vm, ex, ey, 12, 48) > 0
    _erase_box_vram(vm, ex, ey, 12, 48)
    assert _find_leftover_playfield_pixels(vm) == []

