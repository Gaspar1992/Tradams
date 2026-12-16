"""VRAM integrity, dirty-flag, floor-healing, and AI regression tests for regular enemies."""

import pytest
from z80_harness import TradAmsVM


def _cpc_vram_addr(x: int, y: int) -> int:
    return 0xC000 + (y // 8) * 80 + (y % 8) * 0x800 + x


def _clear_playfield_vram(vm: TradAmsVM) -> None:
    zero_row = b"\x00" * 72
    for y in range(40, 184):
        vm.write_bytes(_cpc_vram_addr(4, y), zero_row)


def _read_xy(vm: TradAmsVM, addr: int) -> tuple[int, int]:
    b = vm.read_bytes(addr, 6)
    return b[0], b[3]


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


@pytest.mark.parametrize(
    ("etype", "spr_sym", "w", "h"),
    [
        (1, "Tradams_Robot_0", 4, 16),
        (8, "Tradams_Charger_0", 4, 12),
        (9, "Tradams_Sentinel_0", 4, 12),
        (10, "Tradams_Hopper_0", 3, 12),
    ],
)
def test_zero_ghost_trails_all_moving_archetypes(
    vm: TradAmsVM, etype: int, spr_sym: str, w: int, h: int
) -> None:
    """Verify all moving enemy archetypes erase their previous VRAM footprint cleanly."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    spr = vm.addr(spr_sym)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr >> 8) & 0xFF, spr & 0xFF, etype, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=w, y=96, h=h, lx=36, ly=96)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=130, h=16, lx=60, ly=130)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("rebuild_active_enemies_asm")

    for _ in range(30):
        vm.call("enemies_update_asm")
        vm.call("clean_moved_enemies_asm")
        vm.call("draw_all_enemies_asm")

    vm.call("get_enemy_position", bc=0)
    ex, ey = _read_xy(vm, vm.cpu.hl)
    assert _read_box_nonzero_count(vm, ex, ey, w, h) > 0
    _erase_box_vram(vm, ex, ey, w, h)
    assert _find_leftover_playfield_pixels(vm) == []


def test_moving_enemy_crossing_stationary_hopper_repaints_both(vm: TradAmsVM) -> None:
    """Verify a moving enemy crossing a stationary Hopper re-dirties both so neither vanishes."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    # Slot 0: stationary Hopper at (40, 100)
    hspr = vm.addr("Tradams_Hopper_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (hspr >> 8) & 0xFF, hspr & 0xFF, 10, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=3, y=100, h=12, lx=40, ly=100)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])

    # Slot 1: Charger moving from (36, 100) -> (40, 100) overlapping Hopper
    cspr = vm.addr("Tradams_Charger_1")
    vm.write_bytes(vm.addr("all_defined_enemies") + 5, [1, (cspr >> 8) & 0xFF, cspr & 0xFF, 8, 2])
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=12, lx=36, ly=100)
    vm.call("get_enemy_skills", bc=1)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])

    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x03)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")

    # Now Charger moves past Hopper from (40, 100) -> (44, 100)
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=44, w=4, y=100, h=12, lx=40, ly=100)
    vm.call("clean_moved_enemies_asm")
    vm.call("draw_all_enemies_asm")

    # Stationary Hopper at (40, 100) MUST still be visible in VRAM (not erased!)
    assert _read_box_nonzero_count(vm, 40, 100, 3, 12) > 0


def test_player_crossing_stationary_enemy_marks_enemy_dirty(vm: TradAmsVM) -> None:
    """Verify player movement across a stationary enemy marks the enemy dirty for redraw."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    hspr = vm.addr("Tradams_Hopper_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (hspr >> 8) & 0xFF, hspr & 0xFF, 10, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=3, y=100, h=12, lx=40, ly=100)
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=38, ly=100)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)

    vm.call("redraw_player_if_enemy_overlap_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0


def test_mole_telegraph_is_visible_and_deals_zero_contact_damage(vm: TradAmsVM) -> None:
    """Verify Mole underground telegraph renders in VRAM while dealing zero contact damage."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    spr0 = vm.addr("Tradams_Mole_0")
    spr1 = vm.addr("Tradams_Mole_1")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 11, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=20, w=3, y=80, h=12, lx=20, ly=80)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=54, w=4, y=110, h=16, lx=54, ly=110)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    hp_before = vm.read_u8(vm.addr("player_skills") + 2)
    vm.call("rebuild_active_enemies_asm")

    # Advance until Mole enters TELEGRAPH (phase 2, Tradams_Mole_1) right on player
    telegraphed = False
    for _ in range(250):
        vm.call("enemies_update_asm")
        vm.call("clean_moved_enemies_asm")
        vm.call("draw_all_enemies_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        if vm.read_u8(vm.addr("enemy_phase")) == 2 and ((row[1] << 8) | row[2]) == spr1:
            telegraphed = True
            break
    assert telegraphed

    # During telegraph: Mole mound MUST be drawn in VRAM AND deal zero contact damage
    vm.call("get_enemy_position", bc=0)
    mx, my = _read_xy(vm, vm.cpu.hl)
    assert _read_box_nonzero_count(vm, mx, my, 3, 12) > 0
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_skills") + 2) == hp_before

    # Advance until Mole emerges (phase 0, Tradams_Mole_0) -> now visible AND deals contact damage
    emerged = False
    for _ in range(80):
        vm.call("enemies_update_asm")
        vm.call("clean_moved_enemies_asm")
        vm.call("draw_all_enemies_asm")
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        if vm.read_u8(vm.addr("enemy_phase")) == 0 and ((row[1] << 8) | row[2]) == spr0:
            emerged = True
            break
    assert emerged
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_skills") + 2) < hp_before


def test_hopper_full_lifecycle_vram_clean(vm: TradAmsVM) -> None:
    """Verify Hopper idle/leap/land cycle leaves zero ghost pixels in VRAM."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    spr0 = vm.addr("Tradams_Hopper_0")
    spr1 = vm.addr("Tradams_Hopper_1")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 10, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=16, w=3, y=90, h=12, lx=16, ly=90)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=90, h=16, lx=60, ly=90)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("rebuild_active_enemies_asm")

    saw_tired = False
    saw_recovered = False
    for _ in range(360):
        vm.call("enemies_update_asm")
        vm.call("clean_moved_enemies_asm")
        vm.call("draw_all_enemies_asm")
        phase = vm.read_u8(vm.addr("enemy_phase"))
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        spr = (row[1] << 8) | row[2]
        if phase == 2 and spr == spr1:
            saw_tired = True
        elif saw_tired and phase == 0 and spr == spr0:
            saw_recovered = True
            break

    assert saw_tired and saw_recovered
    vm.call("get_enemy_position", bc=0)
    hx, hy = _read_xy(vm, vm.cpu.hl)
    assert _read_box_nonzero_count(vm, hx, hy, 3, 12) > 0
    _erase_box_vram(vm, hx, hy, 3, 12)
    assert _find_leftover_playfield_pixels(vm) == []


def test_floor_redraw_preserves_stationary_player_when_shooting_center(vm: TradAmsVM) -> None:
    """Verify healing floor art while shooting from room center never erases the stationary player."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    # Paint center emblem first, then place player stationary at (40, 100) on top of it
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    before = [vm.read_bytes(_cpc_vram_addr(40, y), 4) for y in range(100, 116)]

    # Bullet cleaning over center emblem sets floor_heal_needed bit 6 without overlapping player
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)

    vm.call("clean_moved_player_asm")
    vm.call("redraw_room_floor_art_asm")
    vm.call("draw_player_early_asm")
    vm.call("redraw_player_if_enemy_overlap_asm")

    after = [vm.read_bytes(_cpc_vram_addr(40, y), 4) for y in range(100, 116)]
    assert after == before


def test_floor_redraw_preserves_stationary_enemy_over_decor(vm: TradAmsVM) -> None:
    """Verify healing floor art re-dirties overlapping stationary enemies so they stay visible."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    # Place stationary Turret over EMBLEM_CPU_SOCKET (37..43, 100..112)
    tspr = vm.addr("Tradams_Turret_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (tspr >> 8) & 0xFF, tspr & 0xFF, 2, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=38, w=3, y=100, h=12, lx=38, ly=100)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("rebuild_active_enemies_asm")
    vm.call("draw_all_enemies_asm")

    # Floor heal bit 6 repaints emblem over turret; must mark turret dirty so draw_all_enemies restores it
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    vm.call("draw_all_enemies_asm")
    assert _read_box_nonzero_count(vm, 38, 100, 3, 12) > 0


def test_mole_emerged_animates_and_surface_does_not_erase_player(vm: TradAmsVM) -> None:
    """Verify emerged Mole animates its sprite and surfacing does not erase an overlapping player."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    spr0 = vm.addr("Tradams_Mole_0")
    spr1 = vm.addr("Tradams_Mole_1")
    spr2 = vm.addr("Tradams_Mole_2")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 11, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=20, w=3, y=80, h=12, lx=20, ly=80)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=50, w=4, y=110, h=16, lx=50, ly=110)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    player_before = [vm.read_bytes(_cpc_vram_addr(50, y), 4) for y in range(110, 126)]
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("enemy_hit_flash") + 24, 30)

    # 1. While emerged, Mole alternates between Tradams_Mole_0 and Tradams_Mole_2, and shows Mole_1 before diving
    seen_emerged = set()
    saw_windup = False
    for _ in range(90):
        vm.call("enemies_update_asm")
        phase = vm.read_u8(vm.addr("enemy_phase"))
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        spr = (row[1] << 8) | row[2]
        if phase == 0:
            seen_emerged.add(spr)
            if spr == spr1:
                saw_windup = True
        if phase == 1:
            break
    assert spr0 in seen_emerged and spr2 in seen_emerged
    assert saw_windup

    # 2. Place an obstacle right at (50, 108) and advance until Mole surfaces (phase 2)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=50, w=4, y=108, h=12)
    surfaced = False
    for _ in range(80):
        vm.call("enemies_update_asm")
        if vm.read_u8(vm.addr("enemy_phase")) == 2:
            surfaced = True
            break
    assert surfaced

    # Player VRAM at (50, 110) must NOT have been punched black by surfacing!
    player_after = [vm.read_bytes(_cpc_vram_addr(50, y), 4) for y in range(110, 126)]
    assert player_after == player_before

    # Surfaced Mole must not overlap the obstacle at (50, 108, 4x12)
    vm.call("get_enemy_position", bc=0)
    mx, my = _read_xy(vm, vm.cpu.hl)
    overlap_x = (mx < 54) and (50 < mx + 3)
    overlap_y = (my < 120) and (108 < my + 12)
    assert not (overlap_x and overlap_y)


def test_shooting_from_center_multi_frame_preserves_player_vram(vm: TradAmsVM) -> None:
    """Verify multi-frame shooting from center preserves player VRAM bytes across floor healing."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    _clear_playfield_vram(vm)

    # Paint center emblem (EMBLEM_CPU_SOCKET at 37..43, 100..112) and stationary player at (40, 100)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    expected = [vm.read_bytes(_cpc_vram_addr(40, y), 4) for y in range(100, 116)]

    # Spawn active player bullet inside center emblem moving RIGHT (dir=2, speed=2, life=15)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 15, 2, 4])
    vm.write_entity(vm.addr("all_attack_position"), x=40, w=2, y=104, h=4, lx=40, ly=104)

    for _ in range(12):
        vm.call("update_attacks_asm")
        # PASS 1
        vm.call("clean_moved_player_asm")
        vm.call("redraw_room_floor_art_asm")
        vm.call("draw_player_early_asm")
        # PASS 3
        vm.call("clean_moved_enemies_asm")
        vm.call("redraw_room_floor_art_asm")
        vm.call("draw_all_enemies_asm")
        vm.call("draw_attack_asm")
        vm.call("redraw_player_if_enemy_overlap_asm")

    bx = vm.read_u8(vm.addr("all_attack_position"))
    active = vm.read_u8(vm.addr("all_attacks"))
    assert active == 0 or bx >= 44
    actual = [vm.read_bytes(_cpc_vram_addr(40, y), 4) for y in range(100, 116)]
    assert actual == expected


def test_pass3_floor_redraw_preserves_stationary_player(vm: TradAmsVM) -> None:
    """Verify pass-3 floor redraw keeps stationary player pixels intact."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    before = [vm.read_bytes(_cpc_vram_addr(40, y), 4) for y in range(100, 116)]

    # Simulate PASS 3 floor heal after PASS 1 already finished with clean player
    vm.write_u8(vm.addr("frame_redraw_dirty"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    vm.call("redraw_player_if_enemy_overlap_asm")

    after = [vm.read_bytes(_cpc_vram_addr(40, y), 4) for y in range(100, 116)]
    assert after == before


def test_mole_telegraph_pulses_before_emerging_and_sprite_distinct_from_turret(vm: TradAmsVM) -> None:
    """Verify Mole telegraph pulses before surfacing and uses a distinct sprite from Turret."""
    vm.call("init_enemy_sprites_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    mole0 = vm.read_bytes(vm.addr("Tradams_Mole_0"), 36)
    mole2 = vm.read_bytes(vm.addr("Tradams_Mole_2"), 36)
    assert mole0 != mole2
    for t_sym in ("Tradams_Turret_0", "Tradams_Turret_1", "Tradams_Turret_2", "Tradams_Turret_3"):
        assert mole0 != vm.read_bytes(vm.addr(t_sym), 36)

    spr0 = vm.addr("Tradams_Mole_0")
    spr1 = vm.addr("Tradams_Mole_1")
    spr2 = vm.addr("Tradams_Mole_2")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (spr1 >> 8) & 0xFF, spr1 & 0xFF, 11, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=30, w=3, y=90, h=12, lx=30, ly=90)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("enemy_phase"), 2)
    vm.write_u8(vm.addr("enemy_hit_flash") + 24, 18)

    seen_telegraph = set()
    emerged = False
    for _ in range(60):
        vm.call("enemies_update_asm")
        phase = vm.read_u8(vm.addr("enemy_phase"))
        row = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        spr = (row[1] << 8) | row[2]
        if phase == 2:
            seen_telegraph.add(spr)
        elif phase == 0:
            emerged = (spr == spr0)
            break

    assert spr1 in seen_telegraph and spr2 in seen_telegraph
    assert emerged


def test_bloque_c_enemy_overlapping_other_enemy_draws_masked(vm: TradAmsVM) -> None:
    """Verify Bloque C+ enemies overlapping another enemy use masked drawing to avoid black-box overwrite."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    _clear_playfield_vram(vm)

    # Slot 0: Turret at (40, 100); Slot 1: Charger at (40, 101) overlapping Turret
    # Charger_0 row 0 has transparent 0x00 in bytes 1..2; Turret_0 row 1 has 0xFF at (41, 101)
    tspr = vm.addr("Tradams_Turret_0")
    cspr = vm.addr("Tradams_Charger_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (tspr >> 8) & 0xFF, tspr & 0xFF, 2, 0])
    vm.write_bytes(vm.addr("all_defined_enemies") + 5, [1, (cspr >> 8) & 0xFF, cspr & 0xFF, 8, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=3, y=100, h=12, lx=40, ly=100)
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=101, h=12, lx=40, ly=101)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x03)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")

    assert vm.read_u8(_cpc_vram_addr(41, 101)) == 0xFF


def test_hopper_ends_leap_on_obstacle_and_sentinel_avoids_spikes(vm: TradAmsVM) -> None:
    """Verify Hopper handles obstacle landings and Sentinel avoids spike hazards."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    # Hopper in leap phase (1) hits obstacle -> immediately exits leap phase
    hspr = vm.addr("Tradams_Hopper_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (hspr >> 8) & 0xFF, hspr & 0xFF, 10, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=20, w=3, y=80, h=12, lx=20, ly=80)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=50, w=4, y=80, h=16, lx=50, ly=80)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=23, w=4, y=78, h=16)
    vm.write_u8(vm.addr("enemy_phase"), 1)
    vm.write_u8(vm.addr("enemy_hit_flash") + 24, 6)
    vm.call("rebuild_active_enemies_asm")
    vm.call("enemies_update_asm")
    vm.call("enemies_update_asm")
    assert vm.read_u8(vm.addr("enemy_phase")) == 0

    # Sentinel blocked by an enemy mine reverts its position instead of stepping onto it
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    sspr = vm.addr("Tradams_Sentinel_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (sspr >> 8) & 0xFF, sspr & 0xFF, 9, 3])  # RIGHT
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=20, w=4, y=80, h=12, lx=20, ly=80)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_hit_flash") + 24, 50)
    miner = 0x7000
    vm.write_entity(miner, x=24, w=4, y=80, h=16)
    vm.call("spawn_enemy_mine_asm", iy=miner)
    vm.call("rebuild_active_enemies_asm")
    vm.call("enemies_update_asm")
    vm.call("enemies_update_asm")
    vm.call("get_enemy_position", bc=0)
    sx, sy = _read_xy(vm, vm.cpu.hl)
    assert (sx, sy) == (20, 80)
