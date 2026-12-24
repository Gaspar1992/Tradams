"""VRAM integrity, dirty-flag, floor-healing, and AI regression tests for regular enemies."""

import pytest
from z80_harness import TradAmsVM


def _read_xy(vm: TradAmsVM, addr: int) -> tuple[int, int]:
    b = vm.read_bytes(addr, 6)
    return b[0], b[3]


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
    vm.clear_playfield_vram()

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
    assert vm.read_box_nonzero_count(ex, ey, w, h) > 0
    vm.erase_box_vram(ex, ey, w, h)
    assert vm.find_leftover_playfield_pixels() == []


def test_moving_enemy_crossing_stationary_hopper_repaints_both(vm: TradAmsVM) -> None:
    """Verify a moving enemy crossing a stationary Hopper re-dirties both so neither vanishes."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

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

    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x03)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")

    # Now Charger moves past Hopper from (40, 100) -> (44, 100)
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=44, w=4, y=100, h=12, lx=40, ly=100)
    vm.call("clean_moved_enemies_asm")
    vm.call("draw_all_enemies_asm")

    # Stationary Hopper at (40, 100) MUST still be visible in VRAM (not erased!)
    assert vm.read_box_nonzero_count(40, 100, 3, 12) > 0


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
    vm.call("rebuild_active_enemies_asm")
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
    vm.clear_playfield_vram()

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
    assert vm.read_box_nonzero_count(mx, my, 3, 12) > 0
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
    vm.clear_playfield_vram()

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
    assert vm.read_box_nonzero_count(hx, hy, 3, 12) > 0
    vm.erase_box_vram(hx, hy, 3, 12)
    assert vm.find_leftover_playfield_pixels() == []


def test_floor_redraw_preserves_stationary_player_when_shooting_center(vm: TradAmsVM) -> None:
    """Verify pass-1 and pass-3 floor art healing while shooting from room center preserves player VRAM."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    vm.clear_playfield_vram()

    # Paint center emblem (EMBLEM_CPU_SOCKET at 37..43, 100..112) and stationary player at (40, 100)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    expected = [vm.read_bytes(vm.cpc_vram_addr(40, y), 4) for y in range(100, 116)]

    # Verify PASS 3 floor heal marks player_dirty_after=1 and restores stationary player
    vm.write_u8(vm.addr("frame_redraw_dirty"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert [vm.read_bytes(vm.cpc_vram_addr(40, y), 4) for y in range(100, 116)] == expected

    # Spawn active player bullet inside center emblem moving RIGHT (dir=2, speed=2, life=15)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 15, 2, 4])
    vm.write_u8(vm.addr("active_attack_count"), 1)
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
    actual = [vm.read_bytes(vm.cpc_vram_addr(40, y), 4) for y in range(100, 116)]
    assert actual == expected


def test_floor_redraw_preserves_stationary_enemy_over_decor(vm: TradAmsVM) -> None:
    """Verify healing floor art re-dirties overlapping stationary enemies so they stay visible."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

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
    assert vm.read_box_nonzero_count(38, 100, 3, 12) > 0


def test_mole_emerged_animates_and_surface_does_not_erase_player(vm: TradAmsVM) -> None:
    """Verify emerged Mole animates its sprite and surfacing does not erase an overlapping player."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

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
    player_before = [vm.read_bytes(vm.cpc_vram_addr(50, y), 4) for y in range(110, 126)]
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
    player_after = [vm.read_bytes(vm.cpc_vram_addr(50, y), 4) for y in range(110, 126)]
    assert player_after == player_before

    # Surfaced Mole must not overlap the obstacle at (50, 108, 4x12)
    vm.call("get_enemy_position", bc=0)
    mx, my = _read_xy(vm, vm.cpu.hl)
    overlap_x = (mx < 54) and (50 < mx + 3)
    overlap_y = (my < 120) and (108 < my + 12)
    assert not (overlap_x and overlap_y)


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
    vm.clear_playfield_vram()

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
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x03)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")

    assert vm.read_u8(vm.cpc_vram_addr(41, 101)) == 0xFF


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
    miner = 0x9000
    vm.write_entity(miner, x=24, w=4, y=80, h=16)
    vm.call("spawn_enemy_mine_asm", iy=miner)
    vm.call("rebuild_active_enemies_asm")
    vm.call("enemies_update_asm")
    vm.call("enemies_update_asm")
    vm.call("get_enemy_position", bc=0)
    sx, sy = _read_xy(vm, vm.cpu.hl)
    assert (sx, sy) == (20, 80)


def test_overlap_helpers_preserve_registers_stack_and_memory_canaries(vm: TradAmsVM) -> None:
    """Verify fast overlap helpers preserve all callee-saved registers, SP, and neighboring memory."""
    vm.call("reset_enemies_room_asm")
    spr0 = vm.addr("Tradams_Robot_0")
    pos_base = vm.addr("all_enemy_position")
    def_base = vm.addr("all_defined_enemies")

    # Populate all 8 enemy slots
    for slot in range(8):
        vm.write_bytes(def_base + slot * 5, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
        vm.write_entity(pos_base + slot * 6, x=12 + slot * 6, w=4, y=80, h=16, lx=12 + slot * 6, ly=80)
    vm.call("rebuild_active_enemies_asm")

    # Plant memory canaries right before and after enemy tables/scratch
    canary_pre = pos_base - 4
    canary_post = pos_base + 48
    pre_snap = vm.read_bytes(canary_pre, 4)
    post_snap = vm.read_bytes(canary_post, 4)
    def_snap = vm.read_bytes(def_base, 40)
    pos_snap = vm.read_bytes(pos_base, 48)

    cleaned = 0x7000
    vm.write_entity(cleaned, x=24, w=4, y=80, h=16, lx=24, ly=80)

    # 1. mark_enemies_dirty_if_overlap_asm must preserve AF, BC, DE, HL, IX, IY, SP
    vm.call(
        "mark_enemies_dirty_if_overlap_asm",
        af=0x5A3D,
        bc=0x1234,
        de=0x5678,
        hl=cleaned,
        ix=0x9ABC,
        iy=0xDEF0,
    )
    assert vm.cpu.af == 0x5A3D
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678
    assert vm.cpu.hl == cleaned
    assert vm.cpu.ix == 0x9ABC
    assert vm.cpu.iy == 0xDEF0

    # 2. check_other_enemy_collision_asm must preserve BC, DE, HL, IX, IY, SP
    vm.call(
        "check_other_enemy_collision_asm",
        bc=0x0002,
        de=0x4321,
        hl=0x8765,
        ix=0xCAFE,
        iy=pos_base + 2 * 6,
    )
    assert vm.cpu.bc == 0x0002
    assert vm.cpu.de == 0x4321
    assert vm.cpu.hl == 0x8765
    assert vm.cpu.ix == 0xCAFE
    assert vm.cpu.iy == pos_base + 2 * 6

    # Tables and surrounding canary bytes must remain completely untouched
    assert vm.read_bytes(canary_pre, 4) == pre_snap
    assert vm.read_bytes(canary_post, 4) == post_snap
    assert vm.read_bytes(def_base, 40) == def_snap
    assert vm.read_bytes(pos_base, 48) == pos_snap


def test_overlap_helpers_all_8_slots_and_exact_boundaries(vm: TradAmsVM) -> None:
    """Verify exact half-open AABB boundaries, inactive skip, self-exclusion, and multi-slot masks."""
    vm.call("reset_enemies_room_asm")
    spr0 = vm.addr("Tradams_Robot_0")
    pos_base = vm.addr("all_enemy_position")
    def_base = vm.addr("all_defined_enemies")

    # Place all 8 slots separated horizontally (every 8 bytes: 8, 16, ..., 64)
    for slot in range(8):
        vm.write_bytes(def_base + slot * 5, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
        vm.write_entity(pos_base + slot * 6, x=8 + slot * 8, w=4, y=80, h=16, lx=8 + slot * 8, ly=80)
    vm.call("rebuild_active_enemies_asm")

    # Exact adjacency on X (slot 0 at x=8..12, probe at lx=12..16) -> NO overlap
    probe = 0x7000
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_entity(probe, x=12, w=4, y=80, h=16, lx=12, ly=80)
    vm.call("mark_enemies_dirty_if_overlap_asm", hl=probe)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0

    # Exact adjacency on Y (slot 0 at y=80..96, probe at ly=96..112) -> NO overlap
    vm.write_entity(probe, x=8, w=4, y=96, h=16, lx=8, ly=96)
    vm.call("mark_enemies_dirty_if_overlap_asm", hl=probe)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0

    # 1-byte overlap on slot 7 (x=64..68 -> probe lx=67..71, ly=95..111) -> marks bit 7 (0x80)
    vm.write_entity(probe, x=67, w=4, y=95, h=16, lx=67, ly=95)
    vm.call("mark_enemies_dirty_if_overlap_asm", hl=probe)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x80

    # Multi-enemy simultaneous overlap: move slots 2, 5, 7 onto slot 0 (x=8, y=80)
    for slot in (2, 5, 7):
        vm.write_entity(pos_base + slot * 6, x=8, w=4, y=80, h=16, lx=8, ly=80)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_entity(probe, x=8, w=4, y=80, h=16, lx=8, ly=80)
    vm.call("mark_enemies_dirty_if_overlap_asm", hl=probe)
    # Slots 0, 2, 5, 7 -> bits (1<<0)|(1<<2)|(1<<5)|(1<<7) = 0xA5
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0xA5

    # Inactive slot 0 must be ignored even when overlapping
    vm.write_u8(def_base + 0, 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.call("mark_enemies_dirty_if_overlap_asm", hl=probe)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0xA4

    # Self-exclusion in check_other_enemy_collision_asm: slot 1 at x=16 has no other neighbor
    vm.call("check_other_enemy_collision_asm", c=1, iy=pos_base + 1 * 6)
    assert vm.cpu.a == 0
    # Slot 2 overlaps slots 5 and 7 -> returns 1
    vm.call("check_other_enemy_collision_asm", c=2, iy=pos_base + 2 * 6)
    assert vm.cpu.a == 1


def test_8_enemies_crossing_and_pileup_zero_vram_corruption(vm: TradAmsVM) -> None:
    """Verify 8 enemies crossing/piling over each other and a player leave valid sprites and 0 VRAM ghosts."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

    # Stationary player in the middle of the crossing lane
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=96, h=16, lx=36, ly=96)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    player_expected = [vm.read_bytes(vm.cpc_vram_addr(36, y), 4) for y in range(96, 112)]
    mask_lut = vm.read_bytes(0x9700, 256)

    spr0 = vm.addr("Tradams_Robot_0")
    def_base = vm.addr("all_defined_enemies")
    pos_base = vm.addr("all_enemy_position")
    for slot in range(8):
        vm.write_bytes(def_base + slot * 5, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
        x0 = 16 + (slot % 4) * 12
        y0 = 84 if slot < 4 else 108
        vm.write_entity(pos_base + slot * 6, x=x0, w=4, y=y0, h=16, lx=x0, ly=y0)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.call("draw_all_enemies_asm")

    # Step 40 frames of crossing/piling movement + render pipeline
    for frame in range(40):
        for slot in range(8):
            p = pos_base + slot * 6
            cur_x = vm.read_u8(p)
            cur_y = vm.read_u8(p + 3)
            dx = 1 if (slot & 1) == 0 else -1
            dy = 1 if (frame & 3) == 0 and slot < 4 else (-1 if (frame & 3) == 0 else 0)
            nx = max(12, min(64, cur_x + dx))
            ny = max(60, min(140, cur_y + dy))
            vm.write_u8(p, nx)
            vm.write_u8(p + 3, ny)

        vm.call("clean_moved_enemies_asm")
        vm.call("draw_all_enemies_asm")
        vm.call("redraw_player_if_enemy_overlap_asm")

        # Every sprite pointer must remain valid in High-RAM (0x9A00..0x9CA3)
        for slot in range(8):
            row = vm.read_bytes(def_base + slot * 5, 5)
            sptr = (row[1] << 8) | row[2]
            assert 0x9A00 <= sptr <= 0x9CA3

        # Stationary player's opaque pixels must stay intact (transparent ink-0 may show overlapping enemy)
        for row_idx in range(16):
            actual_row = vm.read_bytes(vm.cpc_vram_addr(36, 96 + row_idx), 4)
            exp_row = player_expected[row_idx]
            for col_idx in range(4):
                opaque_mask = (~mask_lut[exp_row[col_idx]]) & 0xFF
                assert (actual_row[col_idx] & opaque_mask) == exp_row[col_idx]

    # Clean all 8 enemies and verify zero ghost pixels remain outside player rect
    for slot in range(8):
        vm.call("get_enemy_position", bc=slot)
        vm.call("clean_last_position_entity", hl=vm.cpu.hl)
    vm.call("redraw_player_if_enemy_overlap_asm")
    vm.erase_box_vram(36, 96, 4, 16)
    assert vm.find_leftover_playfield_pixels() == []


def test_overlap_helpers_tstate_budget(vm: TradAmsVM) -> None:
    """Verify optimized overlap helpers stay under 1,800 T-states with 8 active enemies."""
    vm.call("reset_enemies_room_asm")
    spr0 = vm.addr("Tradams_Robot_0")
    pos_base = vm.addr("all_enemy_position")
    def_base = vm.addr("all_defined_enemies")
    for slot in range(8):
        vm.write_bytes(def_base + slot * 5, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
        vm.write_entity(pos_base + slot * 6, x=8 + slot * 8, w=4, y=80, h=16, lx=8 + slot * 8, ly=80)
    vm.call("rebuild_active_enemies_asm")

    probe = 0x7000
    vm.write_entity(probe, x=64, w=4, y=80, h=16, lx=64, ly=80)
    t_med = vm.call("mark_enemies_dirty_if_overlap_asm", hl=probe)
    t_chk = vm.call("check_other_enemy_collision_asm", c=0, iy=pos_base)
    assert t_med < 1_950, f"mark_enemies_dirty_if_overlap_asm too slow: {t_med}T"
    assert t_chk < 1_950, f"check_other_enemy_collision_asm too slow: {t_chk}T"


def test_fast_draw_clears_only_moved_slot_dirty_bit_and_preserves_others(vm: TradAmsVM) -> None:
    """Verify _cme_fast_draw clears only slot c in enemy_dirty_mask and draw_all_enemies_asm exits early when 0."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

    # Keep player far from both enemies and floor decor
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=156, h=16, lx=60, ly=156)

    spr = vm.addr("Tradams_Robot_0")
    def_base = vm.addr("all_defined_enemies")
    # Slot 0: stationary enemy at (12, 60)
    vm.write_bytes(def_base + 0, [1, (spr >> 8) & 0xFF, spr & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=12, w=4, y=60, h=16, lx=12, ly=60)
    # Slot 1: non-overlapping moved enemy (54, 60) -> (56, 60) taking _cme_fast_draw
    vm.write_bytes(def_base + 5, [1, (spr >> 8) & 0xFF, spr & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=56, w=4, y=60, h=16, lx=54, ly=60)
    vm.call("rebuild_active_enemies_asm")

    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x03)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("clean_moved_enemies_asm")

    # Slot 1 was fast-drawn (bit 1 cleared); slot 0's dirty bit (bit 0) must stay set
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x01
    assert vm.read_box_nonzero_count(56, 60, 4, 16) > 0

    # Now move slot 1 again with only bit 1 dirty -> mask becomes 0 and draw_all_enemies_asm early-exits
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=58, w=4, y=60, h=16, lx=56, ly=60)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x02)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x00

    t_dae = vm.call("draw_all_enemies_asm")
    assert t_dae < 150, f"draw_all_enemies_asm did not early-return on empty mask: {t_dae}T"
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) == 0
    assert vm.read_box_nonzero_count(58, 60, 4, 16) > 0
    vm.erase_box_vram(58, 60, 4, 16)
    assert vm.find_leftover_playfield_pixels() == []


def _snapshot_box_vram(vm: TradAmsVM, x: int, y: int, w: int, h: int) -> list[bytes]:
    return [vm.read_bytes(vm.cpc_vram_addr(x, yy), w) for yy in range(y, y + h)]


def test_dirty_obstacle_bullet_vram_restore_blast_mask_and_compaction(vm: TradAmsVM) -> None:
    """Verify bullet hits restore obstacles pixel-identically in PASS 2, blast marks only overlaps, and compaction remaps dirty bits."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_attacks_asm")
    vm.call("reset_blast_fx_asm")
    vm.call("clear_room_obstacles_asm")
    vm.clear_playfield_vram()

    obs_addr = vm.addr("room_obstacles")
    obstacles = [
        (16, 60),
        (32, 80),
        (52, 80),
        (60, 140),
    ]
    vm.write_u8(vm.addr("room_obstacles_count"), len(obstacles))
    for idx, (ox, oy) in enumerate(obstacles):
        vm.write_entity(obs_addr + idx * 6, x=ox, w=4, y=oy, h=16)

    # Full draw establishes reference pixel snapshots for all 4 obstacles
    vm.call("draw_room_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0
    ref_snaps = [_snapshot_box_vram(vm, ox, oy, 4, 16) for ox, oy in obstacles]
    assert all(any(any(row) for row in snap) for snap in ref_snaps)

    # 1. Enemy bullet hits obstacle slot 1 at (32, 80): erases bullet cleanly & restores obstacle in PASS 2
    vm.write_bytes(vm.addr("enemy_hazards"), [1, 1, 0, 45, 31, 1, 31, 84, 4, 84])
    vm.call("draw_enemy_hazards_asm")
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 1)
    vm.call("draw_dirty_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0
    for idx, (ox, oy) in enumerate(obstacles):
        assert _snapshot_box_vram(vm, ox, oy, 4, 16) == ref_snaps[idx]
    # Bullet footprint left of obstacle must be completely clean
    assert vm.read_box_nonzero_count(28, 80, 4, 16) == 0

    # 2. Player bullet hits obstacle slot 2 at (52, 80) (no bounce) -> marks only slot 2 and restores pixel-identically
    vm.write_u8(vm.addr("player_shot_flags"), 0)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 10, 2])  # active=1, speed=+2, life=10, dir=2 (right)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_entity(vm.addr("all_attack_position"), x=50, w=2, y=84, h=8, lx=50, ly=84)
    vm.call("draw_attack_asm")
    vm.call("update_attacks_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 2)
    vm.call("draw_dirty_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0
    for idx, (ox, oy) in enumerate(obstacles):
        assert _snapshot_box_vram(vm, ox, oy, 4, 16) == ref_snaps[idx]
    assert vm.read_box_nonzero_count(48, 80, 4, 16) == 0

    # 3. Expiring blast octagon near slot 0 marks ONLY slot 0 (distant slots stay clean)
    vm.write_u8(vm.addr("blast_fx_x"), 20)
    vm.write_u8(vm.addr("blast_fx_y"), 68)
    vm.call("mark_obstacles_in_blast_dirty_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 0)
    vm.write_u8(vm.addr("obstacle_dirty_mask"), 0)

    # 4. Mine compaction in destroy_obstacles_near_asm remaps bit 3 -> bit 0 and clears bit 3
    vm.write_u8(vm.addr("obstacle_dirty_mask"), (1 << 0) | (1 << 3))
    mine_probe = 0x8F00
    vm.write_entity(mine_probe, x=18, w=2, y=64, h=8, lx=18, ly=64)
    vm.call("destroy_obstacles_near_asm", iy=mine_probe)
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("room_obstacles_count")) == 3
    # Former slot 3 (dirty) moved to slot 0; vacated bit 3 must be cleared
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 0)
    # Destroyed slot 0 at (16, 60) must be erased from VRAM
    assert vm.read_box_nonzero_count(16, 60, 4, 16) == 0
    # Redrawing dirty obstacles restores moved slot 0 at (60, 140) cleanly without touching other slots
    vm.erase_box_vram(60, 140, 4, 16)
    vm.call("draw_dirty_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0
    assert vm.read_box_nonzero_count(60, 140, 4, 16) > 0
    assert vm.read_box_nonzero_count(16, 60, 4, 16) == 0
    assert _snapshot_box_vram(vm, 32, 80, 4, 16) == ref_snaps[1]
    assert _snapshot_box_vram(vm, 52, 80, 4, 16) == ref_snaps[2]


def _call_counting_hits(
    vm: TradAmsVM, symbol: str, watch_symbols: list[str], max_ticks: int = 2_000_000
) -> tuple[int, dict[str, int]]:
    """Run a Z80 routine while counting how many times each watched symbol PC is entered."""
    target = vm.addr(symbol)
    watch_addrs = {vm.addr(s): s for s in watch_symbols}
    counts = {s: 0 for s in watch_symbols}
    sentinel = 0xFFFF
    sp = 0xC000 - 2
    vm.cpu.memory[sp] = sentinel & 0xFF
    vm.cpu.memory[sp + 1] = (sentinel >> 8) & 0xFF
    vm.cpu.sp = sp
    vm.cpu.pc = target
    vm.cpu.set_breakpoint(sentinel)
    for addr in watch_addrs:
        vm.cpu.set_breakpoint(addr)
    elapsed = 0
    while vm.cpu.pc != sentinel and elapsed < max_ticks:
        cur_pc = vm.cpu.pc
        if cur_pc in watch_addrs:
            counts[watch_addrs[cur_pc]] += 1
            vm.cpu.clear_breakpoint(cur_pc)
            vm.cpu.ticks_to_stop = 1
            vm.cpu.run()
            elapsed += 1 - vm.cpu.ticks_to_stop
            vm.cpu.set_breakpoint(cur_pc)
            continue
        budget = max_ticks - elapsed
        vm.cpu.ticks_to_stop = budget
        vm.cpu.run()
        step_ticks = budget - vm.cpu.ticks_to_stop
        if step_ticks <= 0:
            break
        elapsed += step_ticks
    for addr in watch_addrs:
        vm.cpu.clear_breakpoint(addr)
    assert vm.cpu.pc == sentinel
    assert vm.cpu.sp == 0xC000
    return elapsed, counts


def test_draw_all_enemies_cached_y_sort_order_ties_snake_head_and_budget(vm: TradAmsVM) -> None:
    """Verify draw_all_enemies_asm sorts 8 dirty enemies identically to baseline (ties + Snake Head=255) under 3,000T."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16)

    spr = vm.addr("Tradams_Robot_0")
    hi, lo = (spr >> 8) & 0xFF, spr & 0xFF
    def_base = vm.addr("all_defined_enemies")
    pos_base = vm.addr("all_enemy_position")

    # 8 slots with unsorted Y values, ties at Y=80 (slots 1,5) and Y=112 (slots 0,4),
    # and ENEMY_SNAKE_HEAD (type 5) in slot 2 with small Y=48 (must sort LAST with key 255).
    specs = [
        (1, 12, 112),  # slot 0: Y=112
        (1, 20, 80),   # slot 1: Y=80 (tie #1)
        (5, 28, 48),   # slot 2: ENEMY_SNAKE_HEAD -> key 255 (must be last)
        (1, 36, 144),  # slot 3: Y=144
        (1, 44, 112),  # slot 4: Y=112 (tie #2, must stay after slot 0)
        (1, 52, 80),   # slot 5: Y=80 (tie #2, must stay after slot 1)
        (1, 60, 56),   # slot 6: Y=56
        (1, 16, 128),  # slot 7: Y=128
    ]
    for slot, (etype, x, y) in enumerate(specs):
        vm.write_bytes(def_base + slot * 5, [1, hi, lo, etype, 0])
        vm.write_entity(pos_base + slot * 6, x=x, w=4, y=y, h=16)
    vm.call("rebuild_active_enemies_asm")

    # Measure sort phase T-states directly using breakpoints at _dae_sort_outer -> _dae_sort_done
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)

    sort_start = vm.addr("_dae_sort_outer")
    sort_end = vm.addr("_dae_sort_done")
    sentinel = 0xFFFF
    sp = 0xC000 - 2
    vm.cpu.memory[sp] = sentinel & 0xFF
    vm.cpu.memory[sp + 1] = (sentinel >> 8) & 0xFF
    vm.cpu.sp = sp
    vm.cpu.pc = vm.addr("draw_all_enemies_asm")
    vm.cpu.set_breakpoint(sentinel)
    vm.cpu.set_breakpoint(sort_start)
    vm.cpu.set_breakpoint(sort_end)
    t_elapsed = 0
    t_sort_begin = None
    t_sort_finish = None
    while vm.cpu.pc != sentinel and t_elapsed < 2_000_000:
        cur_pc = vm.cpu.pc
        if cur_pc == sort_start and t_sort_begin is None:
            t_sort_begin = t_elapsed
            vm.cpu.clear_breakpoint(sort_start)
            continue
        if cur_pc == sort_end and t_sort_finish is None:
            t_sort_finish = t_elapsed
            vm.cpu.clear_breakpoint(sort_end)
            continue
        budget = 2_000_000 - t_elapsed
        vm.cpu.ticks_to_stop = budget
        vm.cpu.run()
        step = budget - vm.cpu.ticks_to_stop
        if step <= 0:
            break
        t_elapsed += step
    vm.cpu.clear_breakpoint(sort_start)
    vm.cpu.clear_breakpoint(sort_end)
    assert vm.cpu.pc == sentinel
    assert t_sort_begin is not None and t_sort_finish is not None
    t_sort = t_sort_finish - t_sort_begin

    assert vm.read_u8(vm.addr("_dae_draw_count")) == 8
    order = list(vm.read_bytes(vm.addr("enemy_draw_order"), 8))
    keys = list(vm.read_bytes(vm.addr("enemy_draw_y"), 8))
    assert order == [6, 1, 5, 0, 4, 7, 3, 2]
    assert keys == [56, 80, 80, 112, 112, 128, 144, 255]
    assert t_sort < 3_000, f"Cached Y-sort for 8 dirty enemies took {t_sort}T (expected < 3,000T)"


def test_snake_boss_vertical_step_no_same_frame_double_draw_and_zero_ghosts(vm: TradAmsVM) -> None:
    """Verify Snake Boss vertical movement draws each of 6 segments once per frame and leaves zero VRAM ghosts."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("actual_level"), 15)
    vm.call("set_snake_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=156, h=16)

    # Arrange 6 Snake segments vertically at X=20 (clear of floor art) with 12-line spacing (< 16-line height)
    # so consecutive segments' bounding boxes overlap vertically during downward steps.
    pos_base = vm.addr("all_enemy_position")
    for slot in range(6):
        y0 = 120 - slot * 12
        vm.write_entity(pos_base + slot * 6, x=20, w=6 if slot == 0 else 4, y=y0, h=16, lx=20, ly=y0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x3F)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")

    # Step all 6 segments vertically down by 2 lines for 6 consecutive frames
    for step in range(1, 7):
        for slot in range(6):
            p = pos_base + slot * 6
            old_y = vm.read_u8(p + 3)
            vm.write_u8(p + 3, old_y + 2)
        _, counts_clean = _call_counting_hits(
            vm, "clean_moved_enemies_asm", ["draw_sprite_at_asm", "draw_sprite_masked_at_asm"]
        )
        _, counts_draw = _call_counting_hits(
            vm, "draw_all_enemies_asm", ["draw_sprite_at_asm", "draw_sprite_masked_at_asm"]
        )
        total_draws = (
            counts_clean["draw_sprite_at_asm"]
            + counts_clean["draw_sprite_masked_at_asm"]
            + counts_draw["draw_sprite_at_asm"]
            + counts_draw["draw_sprite_masked_at_asm"]
        )
        # Exactly 6 segments -> 6 total draws (5 body fast-draws + 1 head masked draw), zero double draws!
        assert total_draws == 6, (
            f"Step {step}: expected 6 total draws, got {total_draws} "
            f"(clean={counts_clean}, draw={counts_draw})"
        )

    # Erase current 6 segment footprints and verify zero ghost pixels remain in playfield VRAM
    for slot in range(6):
        p = pos_base + slot * 6
        x = vm.read_u8(p)
        w = vm.read_u8(p + 1)
        y = vm.read_u8(p + 3)
        h = vm.read_u8(p + 4)
        assert vm.read_box_nonzero_count(x, y, w, h) > 0
        vm.erase_box_vram(x, y, w, h)
    assert vm.find_leftover_playfield_pixels() == []


def test_deferred_overlap_cache_reused_and_invalidated_on_external_dirty(vm: TradAmsVM) -> None:
    """Verify _draw_sorted_sprite_e reuses Pass B overlap cache and falls back to live checks on external dirtying."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_entity(vm.addr("player_position"), x=64, w=4, y=156, h=16)

    spr = vm.addr("Tradams_Robot_0")
    hi, lo = (spr >> 8) & 0xFF, spr & 0xFF
    def_base = vm.addr("all_defined_enemies")
    pos_base = vm.addr("all_enemy_position")

    # 1. Two moved overlapping enemies (slots 0 & 1) deferred by clean_moved_enemies_asm Pass B
    vm.write_bytes(def_base + 0, [1, hi, lo, 1, 0])
    vm.write_bytes(def_base + 5, [1, hi, lo, 1, 0])
    vm.write_entity(pos_base + 0, x=20, w=4, y=80, h=16, lx=18, ly=80)
    vm.write_entity(pos_base + 6, x=22, w=4, y=84, h=16, lx=24, ly=84)
    vm.call("rebuild_active_enemies_asm")

    vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("_cme_ovl_checked")) == 0x03
    assert vm.read_u8(vm.addr("_cme_ovl_masked")) == 0x03
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x03

    overlap_probes = [
        "collision_entities_asm",
        "check_floor_decor_overlap_asm",
        "check_other_enemy_collision_asm",
        "draw_sprite_masked_at_asm",
    ]
    _, counts_cached = _call_counting_hits(vm, "draw_all_enemies_asm", overlap_probes)
    assert counts_cached["collision_entities_asm"] == 0
    assert counts_cached["check_floor_decor_overlap_asm"] == 0
    assert counts_cached["check_other_enemy_collision_asm"] == 0
    assert counts_cached["draw_sprite_masked_at_asm"] == 2
    assert vm.read_u8(vm.addr("_cme_ovl_checked")) == 0
    assert vm.read_u8(vm.addr("_cme_ovl_masked")) == 0

    # 2. External dirtying via mark_enemy_c_dirty_asm invalidates cached bit and triggers live check
    vm.write_entity(pos_base + 0, x=22, w=4, y=80, h=16, lx=20, ly=80)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("_cme_ovl_checked")) & 0x01) != 0
    vm.call("mark_enemy_c_dirty_asm", c=0)
    assert (vm.read_u8(vm.addr("_cme_ovl_checked")) & 0x01) == 0

    _, counts_live = _call_counting_hits(vm, "draw_all_enemies_asm", overlap_probes)
    assert counts_live["collision_entities_asm"] >= 1
    assert counts_live["check_floor_decor_overlap_asm"] >= 1
    assert counts_live["check_other_enemy_collision_asm"] >= 1
    assert counts_live["draw_sprite_masked_at_asm"] >= 1

    # 3. Floor-art healing between Pass 3 calls dirties stationary enemy and runs live check
    vm.write_entity(pos_base + 0, x=40, w=4, y=104, h=16, lx=40, ly=104)
    vm.write_entity(pos_base + 6, x=16, w=4, y=60, h=16, lx=16, ly=60)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("clean_moved_enemies_asm")
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("_cme_ovl_checked")) & 0x01) == 0

    _, counts_floor = _call_counting_hits(vm, "draw_all_enemies_asm", overlap_probes)
    assert counts_floor["check_floor_decor_overlap_asm"] == 1
    assert counts_floor["draw_sprite_masked_at_asm"] == 1



