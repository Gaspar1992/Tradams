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
