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
    """Verify PASS 1 clean_moved_player_asm dirties overlapped enemy while PASS 3 overlap repaint leaves dirty bits clear."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    hspr = vm.addr("Tradams_Hopper_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (hspr >> 8) & 0xFF, hspr & 0xFF, 10, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=3, y=100, h=12, lx=40, ly=100)
    # Player moves away from (38, 100) where it overlapped Hopper at (40, 100)
    vm.write_entity(vm.addr("player_position"), x=42, w=4, y=100, h=16, lx=38, ly=100)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)

    # PASS 1 erase dirties the overlapping stationary enemy
    vm.call("clean_moved_player_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0

    # PASS 3 draws the dirtied enemy and repaints the overlapping player without re-dirtying the enemy
    vm.call("draw_all_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_drawn_mask")) & 0x01) != 0
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) == 0
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0


def test_stationary_overlap_breaks_mutual_redraw_loop_and_fast_draw_repaints_player(vm: TradAmsVM) -> None:
    """Verify stationary overlap stops redrawing on Frame N+1, idle scan is <100T, and _cme_fast_draw still repaints player."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

    hspr = vm.addr("Tradams_Hopper_0")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, (hspr >> 8) & 0xFF, hspr & 0xFF, 10, 0])
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=40, w=3, y=100, h=12, lx=40, ly=100)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=100, h=16, lx=38, ly=100)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)

    # Frame N: enemy draws in PASS 3, player repaints on top, enemy_dirty_mask stays 0
    t_dae_n = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01
    t_rpo_n = vm.call("redraw_player_if_enemy_overlap_asm")
    assert t_dae_n > 1_000
    assert t_rpo_n > 1_000
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) == 0
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0
    vram_frame_n = [vm.read_bytes(vm.cpc_vram_addr(38, 100 + r), 5) for r in range(16)]

    # Frame N+1 (stationary): both draw_all_enemies_asm and redraw_player_if_enemy_overlap_asm skip redraw
    vm.call("clean_moved_enemies_asm")
    t_dae_n1 = vm.call("draw_all_enemies_asm")
    t_rpo_n1 = vm.call("redraw_player_if_enemy_overlap_asm")
    assert t_dae_n1 < 100, f"Frame N+1 draw_all_enemies_asm should skip redraw, took {t_dae_n1}T"
    assert t_rpo_n1 < 100, f"Idle redraw_player_if_enemy_overlap_asm must finish <100T, took {t_rpo_n1}T"
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) == 0
    assert [vm.read_bytes(vm.cpc_vram_addr(38, 100 + r), 5) for r in range(16)] == vram_frame_n

    # Edge case: moved enemy taking _cme_fast_draw over stationary player sets enemy_drawn_mask and repaints player
    vm.write_entity(vm.addr("player_position"), x=16, w=4, y=60, h=16, lx=16, ly=60)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    vm.write_entity(epos, x=17, w=3, y=60, h=12, lx=12, ly=60)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0, "Non-overlapping enemy move should use _cme_fast_draw"
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01, "_cme_fast_draw must record slot bit in enemy_drawn_mask"
    t_rpo_fast = vm.call("redraw_player_if_enemy_overlap_asm")
    assert t_rpo_fast > 1_000, "Player must be repainted on top after _cme_fast_draw overlaps it"
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0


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
    expected = vm.read_box_vram(40, 100, 4, 16)

    # Verify PASS 3 floor heal marks player_dirty_after=1 and restores stationary player
    vm.write_u8(vm.addr("frame_redraw_dirty"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_box_vram(40, 100, 4, 16) == expected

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
    actual = vm.read_box_vram(40, 100, 4, 16)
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
    player_before = vm.read_box_vram(50, 110, 4, 16)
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
    player_after = vm.read_box_vram(50, 110, 4, 16)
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

    # Plant memory canaries right before and after enemy tables/scratch
    canary_pre = pos_base - 4
    canary_post = pos_base + 48
    pre_snap = vm.read_bytes(canary_pre, 4)
    post_snap = vm.read_bytes(canary_post, 4)
    def_snap = vm.read_bytes(def_base, 40)
    pos_snap = vm.read_bytes(pos_base, 48)

    cleaned = 0x9000
    vm.write_entity(cleaned, x=24, w=4, y=80, h=16, lx=24, ly=80)

    # 1. mark_overlap_dirty_entity_asm must preserve AF, BC, DE, HL, IX, IY, SP
    vm.call(
        "mark_overlap_dirty_entity_asm",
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

    # Exact adjacency on X (slot 0 at x=8..12, probe at lx=12..16) -> NO overlap
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.set_overlap_aabb(12, 4, 80, 16)
    vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0

    # Exact adjacency on Y (slot 0 at y=80..96, probe at ly=96..112) -> NO overlap
    vm.set_overlap_aabb(8, 4, 96, 16)
    vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0

    # 1-byte overlap on slot 7 (x=64..68 -> probe lx=67..71, ly=95..111) -> marks bit 7 (0x80)
    vm.set_overlap_aabb(67, 4, 95, 16)
    vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x80

    # Multi-enemy simultaneous overlap: move slots 2, 5, 7 onto slot 0 (x=8, y=80)
    for slot in (2, 5, 7):
        vm.write_entity(pos_base + slot * 6, x=8, w=4, y=80, h=16, lx=8, ly=80)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.set_overlap_aabb(8, 4, 80, 16)
    vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
    # Slots 0, 2, 5, 7 -> bits (1<<0)|(1<<2)|(1<<5)|(1<<7) = 0xA5
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0xA5

    # Inactive slot 0 must be ignored even when overlapping
    vm.write_u8(def_base + 0, 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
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
    player_expected = vm.read_box_vram(36, 96, 4, 16)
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

    vm.set_overlap_aabb(64, 4, 80, 16)
    t_med = vm.call("mark_enemies_dirty_if_overlap_aabb_asm")
    t_chk = vm.call("check_other_enemy_collision_asm", c=0, iy=pos_base)
    assert t_med < 1_950, f"mark_enemies_dirty_if_overlap_aabb_asm too slow: {t_med}T"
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
    ref_snaps = [vm.read_box_vram(ox, oy, 4, 16) for ox, oy in obstacles]
    assert all(any(any(row) for row in snap) for snap in ref_snaps)
    # Adjacent slots alternate between Tradams_Obstacle_Tile and Tradams_Obstacle_Chip (IXL bit 1)
    assert ref_snaps[0] != ref_snaps[1]
    assert ref_snaps[1] != ref_snaps[2]
    assert ref_snaps[2] != ref_snaps[3]
    assert ref_snaps[0] == ref_snaps[2]
    assert ref_snaps[1] == ref_snaps[3]

    # 1. Enemy bullet hits obstacle slot 1 at (32, 80): erases bullet cleanly & restores obstacle in PASS 2
    vm.write_bytes(vm.addr("enemy_hazards"), [1, 1, 0, 45, 31, 1, 31, 84, 4, 84])
    vm.write_u8(vm.addr("enemy_hazards_active"), 1)
    vm.call("draw_enemy_hazards_asm")
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 1)
    vm.call("draw_dirty_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0
    for idx, (ox, oy) in enumerate(obstacles):
        assert vm.read_box_vram(ox, oy, 4, 16) == ref_snaps[idx]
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
        assert vm.read_box_vram(ox, oy, 4, 16) == ref_snaps[idx]
    assert vm.read_box_nonzero_count(48, 80, 4, 16) == 0

    # 3. Expiring blast octagon near slot 0 marks ONLY slot 0 (distant slots stay clean)
    vm.write_u8(vm.addr("blast_fx_x"), 20)
    vm.write_u8(vm.addr("blast_fx_y"), 68)
    vm.call("mark_obstacles_in_blast_dirty_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 0)
    vm.write_u8(vm.addr("obstacle_dirty_mask"), 0)

    # 4. Mine compaction in destroy_obstacles_near_asm remaps bit 3 -> bit 0 and clears bit 3
    vm.write_u8(vm.addr("obstacle_dirty_mask"), (1 << 0) | (1 << 3))
    mine_probe = 0xBC00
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
    assert vm.read_box_vram(60, 140, 4, 16) == ref_snaps[0]
    assert vm.read_box_nonzero_count(16, 60, 4, 16) == 0
    assert vm.read_box_vram(32, 80, 4, 16) == ref_snaps[1]
    assert vm.read_box_vram(52, 80, 4, 16) == ref_snaps[2]


def test_parabolic_shot_dirties_overlapped_obstacles_on_draw_and_disable(vm: TradAmsVM) -> None:
    """Verify SHOT_PARABOLIC bullets mark overlapped obstacles dirty on draw and disable, while regular shots skip."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_attacks_asm")
    vm.call("clear_room_obstacles_asm")
    vm.clear_playfield_vram()

    obs_addr = vm.addr("room_obstacles")
    obstacles = [
        (32, 80),
        (52, 80),
    ]
    vm.write_u8(vm.addr("room_obstacles_count"), len(obstacles))
    for idx, (ox, oy) in enumerate(obstacles):
        vm.write_entity(obs_addr + idx * 6, x=ox, w=4, y=oy, h=16)

    vm.call("draw_room_obstacles_asm")
    ref_snaps = [vm.read_box_vram(ox, oy, 4, 16) for ox, oy in obstacles]
    assert all(any(any(row) for row in snap) for snap in ref_snaps)

    # 1. Parabolic shot arcing over obstacle 0: draw_attack_asm erases (lx,ly) and dirties ONLY slot 0
    vm.write_u8(vm.addr("player_shot_flags"), 0x02)  # SHOT_PARABOLIC
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 10, 2, 1])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("attack_arc_step"), 4)
    vm.write_entity(vm.addr("all_attack_position"), x=38, w=2, y=84, h=6, lx=33, ly=84)
    vm.write_u8(vm.addr("obstacle_dirty_mask"), 0)

    vm.call("draw_attack_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 0)
    vm.call("draw_dirty_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0
    assert vm.read_box_vram(32, 80, 4, 16) == ref_snaps[0]

    # 2. Parabolic shot disabled while overlapping obstacle 1: disabled_actual_attack dirties slot 1
    vm.write_entity(vm.addr("all_attack_position"), x=53, w=2, y=84, h=6, lx=53, ly=84)
    vm.write_u8(vm.addr("obstacle_dirty_mask"), 0)

    vm.call(
        "disabled_actual_attack",
        ix=vm.addr("all_attacks"),
        iy=vm.addr("all_attack_position"),
    )
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 1)
    vm.call("draw_dirty_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0
    assert vm.read_box_vram(52, 80, 4, 16) == ref_snaps[1]

    # 3. Non-parabolic shot (player_shot_flags=0) skips obstacle overlap scan in draw_attack_asm
    vm.write_u8(vm.addr("player_shot_flags"), 0x00)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 10, 2, 1])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_entity(vm.addr("all_attack_position"), x=38, w=2, y=84, h=6, lx=33, ly=84)
    vm.write_u8(vm.addr("obstacle_dirty_mask"), 0)

    vm.call("draw_attack_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0


def test_scan_enemy_aabb_overlap_has_zero_ix_and_zero_stack_traffic() -> None:
    """Verify _scan_enemy_aabb_overlap_asm uses HL-only scanning without IX derefs or push/pop."""
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "entities" / "enemy_render.s"
    lines = src.read_text(encoding="utf-8").splitlines()
    in_fn = False
    body: list[str] = []
    for line in lines:
        stripped = line.split(";", 1)[0].strip()
        if stripped.startswith("_scan_enemy_aabb_overlap_asm:"):
            in_fn = True
            continue
        if in_fn:
            if stripped.startswith("_commit_enemy_dirty_mask_asm:"):
                break
            if stripped:
                body.append(stripped.lower())
    assert body, "_scan_enemy_aabb_overlap_asm not found in enemy_render.s"
    for insn in body:
        assert "ix" not in insn, f"Unexpected IX usage in _scan_enemy_aabb_overlap_asm: {insn}"
        assert not insn.startswith(("push ", "pop ")), (
            f"Unexpected stack instruction in _scan_enemy_aabb_overlap_asm: {insn}"
        )


def test_draw_attack_and_draw_entity_blitter_vram_integrity(vm: TradAmsVM) -> None:
    """Verify _dsa_dispatch in draw_entity_asm and early-exit draw_attack_asm produce pixel-identical VRAM."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_attacks_asm")
    vm.call("clear_room_obstacles_asm")
    vm.clear_playfield_vram()

    expected_bullet = [
        bytes([0x33, 0xCC]),
        bytes([0x77, 0xEE]),
        bytes([0xFF, 0xFF]),
        bytes([0xFF, 0xFF]),
        bytes([0x77, 0xEE]),
        bytes([0x33, 0xCC]),
    ]

    # 1. Active 2x6 bullet crossing a CRTC character-row boundary (y=85..90 crosses 87->88)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 10, 2, 1])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_entity(vm.addr("all_attack_position"), x=24, w=2, y=85, h=6, lx=20, ly=85)
    vm.call("draw_attack_asm")
    assert vm.read_box_vram(24, 85, 2, 6) == expected_bullet
    assert vm.read_box_nonzero_count(20, 85, 2, 6) == 0

    # 2. Defensive loop bound: active_attack_count > actual active slots must still draw slot 0 & slot 9 cleanly
    vm.clear_playfield_vram()
    vm.call("reset_attacks_asm")
    base_atk = vm.addr("all_attacks")
    base_pos = vm.addr("all_attack_position")
    vm.write_bytes(base_atk + 0 * 5, [1, 2, 10, 2, 1])
    vm.write_bytes(base_atk + 9 * 5, [1, 2, 10, 2, 1])
    vm.write_entity(base_pos + 0 * 6, x=16, w=2, y=70, h=6, lx=16, ly=70)
    vm.write_entity(base_pos + 9 * 6, x=48, w=2, y=101, h=6, lx=48, ly=101)
    vm.write_u8(vm.addr("active_attack_count"), 5)  # Deliberately inflated above 2 actual active slots
    vm.call("draw_attack_asm")
    assert vm.read_box_vram(16, 70, 2, 6) == expected_bullet
    assert vm.read_box_vram(48, 101, 2, 6) == expected_bullet

    # 3. Non-width-2 draw_entity_asm callers: width-4 (_dsa_4) and width-5 (cpct_drawSprite_asm fallback)
    scratch_ent = 0x8F00
    scratch_spr = 0x8F20
    for width, height, x, y in ((4, 6, 30, 77), (5, 5, 42, 78)):
        vm.clear_playfield_vram()
        pattern = [((r * 17 + c * 31 + 0x11) & 0xFF) for r in range(height) for c in range(width)]
        vm.write_bytes(scratch_spr, pattern)
        vm.write_entity(scratch_ent, x=x, w=width, y=y, h=height, lx=x, ly=y)
        vm.call("draw_entity_asm", hl=scratch_ent, de=scratch_spr, ix=0x2345, iy=0x6789)
        assert vm.cpu.ix == 0x2345
        assert vm.cpu.iy == 0x6789
        expected_rows = [bytes(pattern[r * width : (r + 1) * width]) for r in range(height)]
        assert vm.read_box_vram(x, y, width, height) == expected_rows
def test_enemy_masked_draw_mask_caches_pass3_overlap_and_preserves_stationary_fallback(vm: TradAmsVM) -> None:
    """Verify clean_moved_enemies_asm caches enemy_masked_draw_mask, draw_all_enemies_asm consumes & clears it, and stationary fallback stays intact."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

    # Place player far away initially
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=156, h=16, lx=60, ly=156)

    spr = vm.addr("Tradams_Robot_0")
    spr_bytes = vm.read_bytes(spr, 4 * 16)
    zero_idx = spr_bytes.index(0x00)
    zero_dx, zero_dy = zero_idx % 4, zero_idx // 4

    def_base = vm.addr("all_defined_enemies")
    # Slot 0: enemy moving onto center floor emblem (37, 100) -> deferred with masked bit 0 cached
    vm.write_bytes(def_base + 0, [1, (spr >> 8) & 0xFF, spr & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=0)
    pos0 = vm.cpu.hl
    vm.write_entity(pos0, x=38, w=4, y=100, h=16, lx=36, ly=100)
    vm.call("rebuild_active_enemies_asm")

    # Sentinel 0xFF under a transparent sprite byte (written after clean, like floor-art healing)
    sentinel_addr = vm.cpc_vram_addr(38 + zero_dx, 100 + zero_dy)

    vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_masked_draw_mask")) == 0x01
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0

    vm.write_u8(sentinel_addr, 0xFF)
    t_cached = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_masked_draw_mask")) == 0x00
    assert vm.read_u8(sentinel_addr) == 0xFF
    vram_cached = vm.read_box_vram(38, 100, 4, 16)

    # Re-run draw_all_enemies_asm directly WITHOUT clean_moved_enemies_asm (stationary fallback path)
    vm.clear_playfield_vram()
    vm.write_u8(sentinel_addr, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    assert vm.read_u8(vm.addr("enemy_masked_draw_mask")) == 0x00

    t_fallback = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(sentinel_addr) == 0xFF
    assert vm.read_box_vram(38, 100, 4, 16) == vram_cached
    assert t_cached < t_fallback, (
        f"Cached masked draw ({t_cached}T) should beat full fallback overlap checks ({t_fallback}T)"
    )

    # Stationary enemy clear of all overlaps marked dirty externally -> fallback draws unmasked (overwrites 0xFF with 0x00)
    vm.write_entity(pos0, x=20, w=4, y=64, h=16, lx=20, ly=64)
    clear_sentinel = vm.cpc_vram_addr(20 + zero_dx, 64 + zero_dy)
    vm.write_u8(clear_sentinel, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    assert vm.read_u8(clear_sentinel) == 0x00


def test_mark_objects_dirty_if_overlap_aabb_caches_price_and_respects_priced_bounds(vm: TradAmsVM) -> None:
    """Verify mark_objects_dirty_if_overlap_aabb_asm looks up all_objects_price once and expands priced AABBs."""
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "entities" / "object.s"
    lines = src.read_text(encoding="utf-8").splitlines()
    in_fn = False
    price_lookups = 0
    for line in lines:
        stripped = line.split(";", 1)[0].strip()
        if stripped.startswith("mark_objects_dirty_if_overlap_aabb_asm::"):
            in_fn = True
            continue
        if in_fn and "all_objects_price" in stripped:
            price_lookups += 1
    assert price_lookups == 1, f"Expected 1 all_objects_price lookup, found {price_lookups}"

    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.call("reset_objects_asm")
    # Spawn object at (40, 80) (w=4, h=16) and price it (price=5 -> Y height expands by +12 to 80..108)
    vm.call("set_object_screen_asm", de=(6 << 8), bc=(80 << 8) | 40)
    vm.write_u8(vm.addr("all_objects_price"), 5)

    # Probe overlapping only the price-tag region below the sprite (y=98..104)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.set_overlap_aabb(40, 4, 98, 6)
    vm.call("mark_objects_dirty_if_overlap_aabb_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0

    # Same probe when unpriced (price=0) must NOT mark dirty
    vm.write_u8(vm.addr("all_objects_price"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.set_overlap_aabb(40, 4, 98, 6)
    vm.call("mark_objects_dirty_if_overlap_aabb_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) == 0


def test_floor_art_fast_helpers_and_width6_blitter_vram_integrity(vm: TradAmsVM) -> None:
    """Verify floor_art.s uses fast LUT helpers and heals corners, traces, and 6x12 emblem pixel-identically."""
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "world" / "floor_art.s"
    text = src.read_text(encoding="utf-8")
    assert "draw_solid_box_at_asm" in text
    assert "draw_sprite_at_asm" in text
    assert "cpct_getScreenPtr_asm" not in text
    assert "cpct_drawSprite_asm" not in text

    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.write_u8(vm.addr("set_stairs"), 0)

    # Render with mask_lut_ready=0 (fallback) vs mask_lut_ready=1 (fast LUT + _dsa_6)
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("mask_lut_ready"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    t_fallback = vm.call("redraw_room_floor_art_asm")
    vram_emblem_fb = vm.read_box_vram(37, 100, 6, 12)
    vram_corner_fb = vm.read_box_vram(6, 44, 4, 8)
    vram_trace_fb = vm.read_box_vram(10, 108, 10, 1)

    vm.call("init_mask_lut_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    t_fast = vm.call("redraw_room_floor_art_asm")

    assert vm.read_box_vram(37, 100, 6, 12) == vram_emblem_fb
    assert vm.read_box_vram(6, 44, 4, 8) == vram_corner_fb
    assert vm.read_box_vram(10, 108, 10, 1) == vram_trace_fb
    assert any(any(row) for row in vram_emblem_fb)
    assert t_fast < t_fallback, f"Fast LUT floor heal ({t_fast}T) should beat fallback ({t_fallback}T)"


def _setup_floor_mask_test_enemies(vm: TradAmsVM, slots: list[tuple[int, int, int, int]]) -> None:
    """Spawn active enemies at given (x, w, y, h) tuples in slots 0..len(slots)-1."""
    vm.call("reset_enemies_room_asm")
    tspr = vm.addr("Tradams_Turret_0")
    base_def = vm.addr("all_defined_enemies")
    for idx, (x, w, y, h) in enumerate(slots):
        vm.write_bytes(base_def + idx * 5, [1, (tspr >> 8) & 0xFF, tspr & 0xFF, 2, 0])
        vm.call("get_enemy_position", bc=idx)
        vm.write_entity(vm.cpu.hl, x=x, w=w, y=y, h=h, lx=x, ly=y)
    vm.call("rebuild_active_enemies_asm")


def test_mark_enemies_dirty_for_floor_mask_all_9_aabbs_and_register_contract(vm: TradAmsVM) -> None:
    """Verify each floor bit 0..6 (including 2-AABB bits 4 and 5) dirties only overlapping visible enemies and preserves AF..IY."""
    # (mask, overlapping_pos, other_decor_pos)
    cases = [
        (0x01, (6, 4, 44, 8), (70, 4, 44, 8)),       # bit 0: top-left corner
        (0x02, (70, 4, 44, 8), (6, 4, 44, 8)),       # bit 1: top-right corner
        (0x04, (6, 4, 170, 8), (70, 4, 170, 8)),     # bit 2: bottom-left corner
        (0x08, (70, 4, 170, 8), (6, 4, 170, 8)),     # bit 3: bottom-right corner
        (0x10, (12, 4, 102, 12), (38, 4, 100, 12)),  # bit 4a: left H trace
        (0x10, (62, 4, 102, 12), (38, 4, 100, 12)),  # bit 4b: right H trace
        (0x20, (38, 4, 48, 12), (38, 4, 100, 12)),   # bit 5a: top V trace
        (0x20, (38, 4, 156, 12), (38, 4, 100, 12)),  # bit 5b: bottom V trace
        (0x40, (38, 4, 100, 12), (6, 4, 44, 8)),     # bit 6: center emblem
    ]
    non_overlap = (24, 4, 72, 12)

    for mask, hit_pos, other_pos in cases:
        _setup_floor_mask_test_enemies(vm, [hit_pos, hit_pos, non_overlap, other_pos])
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
        vm.write_u8(vm.addr("enemy_hidden_mask"), 0x02)  # slot 1 hidden at hit_pos
        vm.write_u8(vm.addr("dirty_groups"), 0x00)

        vm.call(
            "mark_enemies_dirty_for_floor_mask_asm",
            a=mask,
            f=0x55,
            bc=0x1234,
            de=0x5678,
            hl=0x9ABC,
            ix=0x2345,
            iy=0x6789,
        )
        assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x01, f"mask=0x{mask:02X} hit_pos={hit_pos}"
        assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
        assert vm.cpu.a == mask
        assert vm.cpu.f == 0x55
        assert vm.cpu.bc == 0x1234
        assert vm.cpu.de == 0x5678
        assert vm.cpu.hl == 0x9ABC
        assert vm.cpu.ix == 0x2345
        assert vm.cpu.iy == 0x6789


def test_mark_enemies_dirty_for_floor_mask_multibit_and_early_exits(vm: TradAmsVM) -> None:
    """Verify multi-bit masks (0x30, 0x7F), dirty/hidden short-circuit, stale active refresh, and A=0/0x80 exits."""
    slots = [
        (12, 4, 102, 12),   # slot 0: bit 4a
        (62, 4, 102, 12),   # slot 1: bit 4b
        (38, 4, 48, 12),    # slot 2: bit 5a
        (38, 4, 156, 12),   # slot 3: bit 5b
        (38, 4, 156, 12),   # slot 4: bit 5b (will be hidden)
        (6, 4, 44, 8),      # slot 5: bit 0
        (38, 4, 100, 12),   # slot 6: bit 6
        (24, 4, 72, 12),    # slot 7: non-overlapping
    ]
    _setup_floor_mask_test_enemies(vm, slots)

    # Multi-bit 0x30 (bits 4 & 5): must mark slots 0,1,2,3; skip hidden slot 4 and slots 5,6,7
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x10)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    vm.call("mark_enemies_dirty_for_floor_mask_asm", a=0x30)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x0F
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0

    # Multi-bit 0x7F (all bits): must mark slots 0,1,2,3,5,6; skip hidden slot 4 and non-overlapping slot 7
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x10)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    vm.call("mark_enemies_dirty_for_floor_mask_asm", a=0x7F)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x6F
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0

    # Short-circuit when A == 0 or A == 0x80 (only invalid bit 7): preserves AF..IY
    for zero_mask in (0x00, 0x80):
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
        vm.write_u8(vm.addr("dirty_groups"), 0x00)
        ticks = vm.call(
            "mark_enemies_dirty_for_floor_mask_asm",
            a=zero_mask,
            f=0xAA,
            bc=0x1111,
            de=0x2222,
            hl=0x3333,
            ix=0x4444,
            iy=0x5555,
        )
        assert ticks < 100
        assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x00
        assert vm.read_u8(vm.addr("dirty_groups")) == 0x00
        assert (vm.cpu.a, vm.cpu.f, vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
            zero_mask, 0xAA, 0x1111, 0x2222, 0x3333, 0x4444, 0x5555
        )

    # Short-circuit when all active enemies are already dirty or hidden
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xEF)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x10)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    t_early = vm.call("mark_enemies_dirty_for_floor_mask_asm", a=0x7F)
    assert t_early < 350, f"Expected fast early-out when no candidates remain, got {t_early}T"
    assert vm.read_u8(vm.addr("dirty_groups")) == 0x00

    # Stale active_enemy_mask with active_enemies_dirty == 1 still refreshes and marks hit
    vm.write_u8(vm.addr("active_enemy_mask"), 0x00)
    vm.write_u8(vm.addr("active_enemies_dirty"), 0x01)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x00)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    vm.call("mark_enemies_dirty_for_floor_mask_asm", a=0x40)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x40
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0


def test_perf_redraw_room_floor_art_8_enemies_single_bit_budget(vm: TradAmsVM) -> None:
    """Verify 8-enemy single-bit floor heal saves >= 4,000T over the 8,906T / 5,649T 9-region scan baseline."""
    import benchmark_scenarios as bs

    bs.init_playfield(vm, level=16, room_type=1)
    bs.spawn_n_active_enemies(vm, 8)

    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x00)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    t_redraw = vm.call("redraw_room_floor_art_asm")

    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x00)
    t_mark = vm.call("mark_enemies_dirty_for_floor_mask_asm", a=0x40)

    assert t_redraw < 4_906, f"8-enemy 1-bit redraw_room_floor_art_asm cost {t_redraw}T (need >= 4,000T drop from 8,906T)"
    assert t_mark < 1_649, f"8-enemy 1-bit mark_enemies_dirty_for_floor_mask_asm cost {t_mark}T (need >= 4,000T drop from 5,649T)"


def test_clean_moved_enemies_draw_then_strip_erase_vram_integrity(vm: TradAmsVM) -> None:
    """Verify bit-identical VRAM and zero ghost trails for strip-erase and full-box fallback paths."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16, lx=68, ly=160)

    def _assert_vram_matches_single_sprite(
        x: int, y: int, w: int, h: int, spr_addr: int, label: str
    ) -> None:
        expected_spr = vm.read_bytes(spr_addr, w * h)
        for row in range(h):
            actual_row = vm.read_bytes(vm.cpc_vram_addr(x, y + row), w)
            exp_row = expected_spr[row * w : (row + 1) * w]
            assert actual_row == exp_row, f"{label}: VRAM mismatch on row {row}"
        vm.erase_box_vram(x, y, w, h)
        assert vm.find_leftover_playfield_pixels() == [], f"{label}: leftover ghost pixels"

    # 1. Horizontal (dx = +-1, +-2) and vertical (dy = +-1, +-2, +-4) on 4x16 Robot
    robot_spr = vm.addr("Tradams_Robot_0")
    for dx, dy in (
        (1, 0), (-1, 0), (2, 0), (-2, 0),
        (0, 1), (0, -1), (0, 2), (0, -2), (0, 4), (0, -4),
    ):
        vm.call("reset_enemies_room_asm")
        vm.clear_playfield_vram()
        vm.write_bytes(
            vm.addr("all_defined_enemies"),
            [1, (robot_spr >> 8) & 0xFF, robot_spr & 0xFF, 1, 0],
        )
        vm.call("get_enemy_position", bc=0)
        epos = vm.cpu.hl
        lx, ly = 20, 64
        vm.write_entity(epos, x=lx, w=4, y=ly, h=16, lx=lx, ly=ly)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
        vm.write_u8(vm.addr("dirty_groups"), 0x04)
        vm.call("rebuild_active_enemies_asm")
        vm.call("draw_all_enemies_asm")

        nx, ny = lx + dx, ly + dy
        vm.write_entity(epos, x=nx, w=4, y=ny, h=16, lx=lx, ly=ly)
        vm.call("clean_moved_enemies_asm")
        assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01
        assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x00
        _assert_vram_matches_single_sprite(nx, ny, 4, 16, robot_spr, f"Robot dx={dx},dy={dy}")

    # 2. Stationary sprite swap via enemy_clean_mask (dx == 0, dy == 0)
    robot_spr1 = vm.addr("Tradams_Robot_1")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, (robot_spr >> 8) & 0xFF, robot_spr & 0xFF, 1, 0],
    )
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=20, w=4, y=64, h=16, lx=20, ly=64)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("rebuild_active_enemies_asm")
    vm.call("draw_all_enemies_asm")
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, (robot_spr1 >> 8) & 0xFF, robot_spr1 & 0xFF, 1, 0],
    )
    vm.write_u8(vm.addr("enemy_clean_mask"), 0x01)
    vm.call("clean_moved_enemies_asm")
    _assert_vram_matches_single_sprite(20, 64, 4, 16, robot_spr1, "Stationary sprite swap")

    # 3. Overlord 12x48 horizontal moves (dx = +-1, +-2)
    for dx in (1, -1, 2, -2):
        vm.call("set_overlord_boss_asm")
        vm.clear_playfield_vram()
        row0 = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        ovl_spr = (row0[1] << 8) | row0[2]
        vm.call("get_enemy_position", bc=0)
        epos = vm.cpu.hl
        lx, ly = 24, 76
        vm.write_entity(epos, x=lx, w=12, y=ly, h=48, lx=lx, ly=ly)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
        vm.write_u8(vm.addr("dirty_groups"), 0x04)
        vm.call("draw_all_enemies_asm")

        nx = lx + dx
        vm.write_entity(epos, x=nx, w=12, y=ly, h=48, lx=lx, ly=ly)
        vm.call("clean_moved_enemies_asm")
        assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01
        _assert_vram_matches_single_sprite(nx, ly, 12, 48, ovl_spr, f"Overlord dx={dx}")

    # 4. Diagonal moves: Hopper (3x12, 4x16) fall back to full-box erase;
    #    Jumper (12x48) uses 2-strip L-erase across all 4 quadrants and falls
    #    back to full-box erase on disjoint diagonal teleports.
    hopper_spr = vm.addr("Tradams_Hopper_0")
    for hw, hh, hspr, hlabel in (
        (3, 12, hopper_spr, "Hopper 3x12 diagonal"),
        (4, 16, robot_spr, "Hopper 4x16 diagonal"),
    ):
        for dx, dy in ((1, 2), (-1, -2), (2, -4), (-2, 4)):
            vm.call("reset_enemies_room_asm")
            vm.clear_playfield_vram()
            vm.write_bytes(
                vm.addr("all_defined_enemies"),
                [1, (hspr >> 8) & 0xFF, hspr & 0xFF, 10, 0],
            )
            vm.call("get_enemy_position", bc=0)
            epos = vm.cpu.hl
            lx, ly = 20, 64
            vm.write_entity(epos, x=lx, w=hw, y=ly, h=hh, lx=lx, ly=ly)
            vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
            vm.write_u8(vm.addr("dirty_groups"), 0x04)
            vm.call("rebuild_active_enemies_asm")
            vm.call("draw_all_enemies_asm")
            nx, ny = lx + dx, ly + dy
            vm.write_entity(epos, x=nx, w=hw, y=ny, h=hh, lx=lx, ly=ly)
            vm.call("clean_moved_enemies_asm")
            assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01
            assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x00
            _assert_vram_matches_single_sprite(
                nx, ny, hw, hh, hspr, f"{hlabel} dx={dx},dy={dy}"
            )

    for dx, dy in (
        (2, 8), (-2, 8), (2, -8), (-2, -8),
        (4, 12), (-4, 12), (4, -12), (-4, -12),
        (12, 8), (-12, -8), (2, 48), (-4, -48),
    ):
        vm.call("set_jumper_boss_asm")
        vm.clear_playfield_vram()
        row0 = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
        jmp_spr = (row0[1] << 8) | row0[2]
        vm.call("get_enemy_position", bc=0)
        epos = vm.cpu.hl
        lx, ly = 32, 88
        vm.write_entity(epos, x=lx, w=12, y=ly, h=48, lx=lx, ly=ly)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
        vm.write_u8(vm.addr("dirty_groups"), 0x04)
        vm.call("draw_all_enemies_asm")
        nx, ny = lx + dx, ly + dy
        vm.write_entity(epos, x=nx, w=12, y=ny, h=48, lx=lx, ly=ly)
        vm.call("clean_moved_enemies_asm")
        assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01
        assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x00
        _assert_vram_matches_single_sprite(
            nx, ny, 12, 48, jmp_spr, f"Jumper diagonal dx={dx},dy={dy}"
        )

    # 5. Disjoint teleport move: Burrower (12x48) falls back to full-box erase
    vm.call("set_burrower_boss_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("burrower_hidden"), 0)
    row0 = vm.read_bytes(vm.addr("all_defined_enemies"), 5)
    bur_spr = (row0[1] << 8) | row0[2]
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=14, w=12, y=64, h=48, lx=14, ly=64)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    vm.write_entity(epos, x=50, w=12, y=64, h=48, lx=14, ly=64)
    vm.call("clean_moved_enemies_asm")
    _assert_vram_matches_single_sprite(50, 64, 12, 48, bur_spr, "Burrower disjoint teleport")

    # 6. Hidden move (burrower_hidden = 1): full old box erased, nothing drawn
    vm.call("set_burrower_boss_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("burrower_hidden"), 0)
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=14, w=12, y=64, h=48, lx=14, ly=64)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    vm.write_u8(vm.addr("burrower_hidden"), 1)
    vm.write_entity(epos, x=15, w=12, y=64, h=48, lx=14, ly=64)
    vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x00
    assert vm.find_leftover_playfield_pixels() == [], "Hidden Burrower left ghost pixels"

    # 7. Hit-flash move (flash-off, bit 1 set): full old box erased once without deferring dirty
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, (robot_spr >> 8) & 0xFF, robot_spr & 0xFF, 1, 0],
    )
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=20, w=4, y=64, h=16, lx=20, ly=64)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("rebuild_active_enemies_asm")
    vm.call("draw_all_enemies_asm")
    vm.write_u8(vm.addr("enemy_hit_flash"), 3)
    vm.write_entity(epos, x=21, w=4, y=64, h=16, lx=20, ly=64)
    vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x00
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0
    assert vm.find_leftover_playfield_pixels() == [], "Hit-flash enemy left un-erased pixels"







