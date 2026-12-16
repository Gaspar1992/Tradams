"""Tests for enemy bullets, player/enemy mines, solid fuse timing, and blast FX."""

from z80_harness import TradAmsVM


def test_enemy_bullet_spawns_moves_and_damages_player(vm: TradAmsVM) -> None:
    """Verify enemy bullets spawn, advance per frame, and deal contact damage to the player."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemy_hazards_asm")

    shooter = 0x7000
    vm.write_entity(shooter, x=36, w=4, y=80, h=16)
    for d in (0, 1, 2, 3):
        vm.call("spawn_enemy_bullet_asm", iy=shooter, a=d)

    hz = vm.addr("enemy_hazards")
    assert all(vm.read_u8(hz + i * 10) == 1 for i in range(4))
    y0_before = vm.read_u8(hz + 7)
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(hz + 7) > y0_before  # direction 0 moves DOWN

    # Place player directly on bullet 0 -> takes damage
    bx = vm.read_u8(hz + 4)
    by = vm.read_u8(hz + 7)
    vm.write_entity(vm.addr("player_position"), x=bx, w=4, y=by, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_life")) < life_before

    # Reset hazards clears active projectiles so no further hits occur
    vm.call("reset_enemy_hazards_asm")
    assert all(vm.read_u8(hz + i * 10) == 0 for i in range(4))
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_after_reset = vm.read_u8(vm.addr("player_life"))
    for _ in range(10):
        vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_life")) == life_after_reset


def test_enemy_mine_spawns_and_triggers_collision(vm: TradAmsVM) -> None:
    """Verify enemy mines spawn at target coordinates and trigger damage on player overlap."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemy_hazards_asm")

    miner = 0x7000
    vm.write_entity(miner, x=40, w=4, y=100, h=16)
    vm.call("spawn_enemy_mine_asm", iy=miner)

    hz = vm.addr("enemy_hazards")
    assert vm.read_u8(hz) == 2  # type 2 = enemy mine
    mx, my = vm.read_u8(hz + 4), vm.read_u8(hz + 7)

    ent = 0x7020
    vm.write_entity(ent, x=mx, w=4, y=my, h=16)
    vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a != 0

    vm.write_entity(ent, x=10, w=4, y=50, h=16)
    vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 0


def test_player_mine_arms_explodes_and_updates_blast_fx(vm: TradAmsVM) -> None:
    """Verify player mines count down, detonate, and drive the blast FX lifecycle."""
    vm.call("initialize_player_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_blast_fx_asm")

    # Spawn robot at (36, 92) and player mine at (36, 92)
    vm.call("set_enemy_skills", bc=0)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=4, y=92, h=16)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 10)
    vm.call("rebuild_active_enemies_asm")

    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=92, h=16)
    vm.call("spawn_player_mine_asm")

    pm = vm.addr("player_mines")
    assert vm.read_u8(pm) == 1
    vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
    assert vm.cpu.a != 0

    # Arm and trigger mine via update_player_mines_asm
    vm.write_u8(pm + 1, 1)  # timer = 1
    vm.call("update_player_mines_asm")
    assert vm.read_u8(pm) == 0  # exploded

    t_fx = vm.call("update_blast_fx_asm")
    assert t_fx < 30_000


def test_hazard_and_mine_draw_routines_stay_in_budget(vm: TradAmsVM) -> None:
    """Verify hazard and mine draw routines execute within the frame T-state budget."""
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    t1 = vm.call("draw_enemy_hazards_asm")
    t2 = vm.call("draw_player_mines_asm")
    t3 = vm.call("draw_front_mines_asm")
    assert t1 < 20_000 and t2 < 20_000 and t3 < 20_000


def test_mines_stay_solid_visible_without_blinking_and_explode_at_2_5s(vm: TradAmsVM) -> None:
    """Verify both enemy and player mines remain solidly visible (no blink) and explode at 125 ticks (2.5s)."""
    def vram_addr(x: int, y: int) -> int:
        return 0xC000 + (y // 8) * 80 + (y % 8) * 0x800 + x

    def mine_pixels(x: int, y: int) -> int:
        return sum(1 for yy in range(y, y + 8) for b in vm.read_bytes(vram_addr(x, yy), 2) if b != 0)

    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_blast_fx_asm")

    # 1. Player mine spawns with 125-tick (2.5s) fuse and stays solid after player walks off
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=100, h=16, lx=36, ly=100)
    vm.call("spawn_player_mine_asm")
    pm = vm.addr("player_mines")
    assert vm.read_u8(pm + 1) == 125
    mx, my = vm.read_u8(pm + 2), vm.read_u8(pm + 5)

    # Walk player far away so clean_moved_player_asm erases (36, 100)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=140, h=16, lx=36, ly=100)
    vm.call("clean_moved_player_asm")
    for tick in range(124):
        vm.call("update_player_mines_asm")
        vm.call("draw_player_mines_asm")
        assert vm.read_u8(pm) == 1
        assert mine_pixels(mx, my) > 0, f"player mine vanished at tick {tick}"
    vm.call("update_player_mines_asm")
    assert vm.read_u8(pm) == 0  # explodes on 125th tick

    # 2. Enemy mine spawns with 125-tick fuse and stays solid without blinking across all 124 ticks
    vm.call("reset_enemy_hazards_asm")
    miner = 0x7000
    vm.write_entity(miner, x=20, w=4, y=80, h=16)
    vm.call("spawn_enemy_mine_asm", iy=miner)
    hz = vm.addr("enemy_hazards")
    assert vm.read_u8(hz + 3) == 125
    emx, emy = vm.read_u8(hz + 4), vm.read_u8(hz + 7)
    for tick in range(124):
        vm.call("update_enemy_hazards_asm")
        vm.call("draw_enemy_hazards_asm")
        assert vm.read_u8(hz) == 2
        assert mine_pixels(emx, emy) > 0, f"enemy mine blinked/vanished at tick {tick}"
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(hz) == 0  # explodes on 125th tick
