"""Tests for pause minimap rendering, destructible obstacles, and player dash mechanics."""

from z80_harness import TradAmsVM


def test_pause_minimap_draws_and_clears_cleanly(vm: TradAmsVM) -> None:
    """Verify draw_pause_screen renders centered minimap and border, and clear_pause_screen erases them."""
    # Populate 5 rooms: current(0,0), visited(1,0), store(2,0), boss(0,1), unvisited(1,1)
    rooms_addr = vm.addr("generated_rooms")
    entries = [
        (0x00, 0x01, 1, 0),   # id=0 (col=0,row=0), CONNECTOR, current
        (0x01, 0x01, 1, 1),   # id=1 (col=1,row=0), CONNECTOR, visited
        (0x02, 0x01, 6, 0),   # id=2 (col=2,row=0), STORE_ROOM
        (0x08, 0x01, 9, 0),   # id=8 (col=0,row=1), BOSSES_ROOM
        (0x09, 0x01, 1, 0),   # id=9 (col=1,row=1), CONNECTOR, unvisited
    ]
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), len(entries))
    for i, (rid, conn, rtype, fin) in enumerate(entries):
        base = rooms_addr + i * 4
        vm.write_u8(base + 0, rid)
        vm.write_u8(base + 1, conn)
        vm.write_u8(base + 2, rtype)
        vm.write_u8(base + 3, fin)
    vm.write_u8(vm.addr("actual_room"), 0x00)

    assert vm.call("draw_pause_screen") < 350_000

    # Frame border: left edge (24, 58)=0xC0, top edge (25, 58)=0xF0, bottom-right (55, 140)=0x30
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(58 << 8) | 24)
    assert vm.read_u8(vm.cpu.hl) == 0xC0
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(58 << 8) | 25)
    assert vm.read_u8(vm.cpu.hl) == 0xF0
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(140 << 8) | 55)
    assert vm.read_u8(vm.cpu.hl) == 0x30

    # Bounding-box centered: col 0..2 -> orig_x = 36, row 0..1 -> orig_y = 98
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(98 << 8) | 36)
    assert vm.read_u8(vm.cpu.hl) == 0xFF
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(106 << 8) | 36)
    assert vm.read_u8(vm.cpu.hl) == 0xF0

    assert vm.call("clear_pause_screen") < 200_000
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(58 << 8) | 24)
    assert vm.read_u8(vm.cpu.hl) == 0x00
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(98 << 8) | 36)
    assert vm.read_u8(vm.cpu.hl) == 0x00


def test_destroy_obstacles_near_mine_compacts_and_clears_collision(vm: TradAmsVM) -> None:
    """Verify destroy_obstacles_near_asm removes blasted obstacles, compacts the array, and clears collision."""
    obs_addr = vm.addr("room_obstacles")
    vm.write_u8(vm.addr("room_obstacles_count"), 2)
    # Slot 0: near mine at (24, 90)
    vm.write_bytes(obs_addr + 0, [24, 4, 24, 90, 16, 90])
    # Slot 1: far from mine at (60, 140)
    vm.write_bytes(obs_addr + 6, [60, 4, 60, 140, 16, 140])

    mine_entity = 0x9000
    vm.write_bytes(mine_entity, [26, 2, 26, 94, 8, 94])

    # Confirm collision before blast
    vm.call("check_obstacle_collision_asm", iy=mine_entity)
    assert vm.cpu.a == 1

    vm.call("destroy_obstacles_near_asm", iy=mine_entity)
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("room_obstacles_count")) == 1
    # Slot 0 now holds the former slot 1
    assert vm.read_u8(obs_addr + 0) == 60
    assert vm.read_u8(obs_addr + 3) == 140

    # Collision at old spot is gone
    vm.call("check_obstacle_collision_asm", iy=mine_entity)
    assert vm.cpu.a == 0


def test_player_dash_moves_grants_iframes_and_enforces_cooldown(vm: TradAmsVM) -> None:
    """Verify player dash (bit 7) moves across 4 frames, grants i-frames, and enforces cooldown."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("room_obstacles_count"), 0)
    vm.write_u8(vm.addr("active_enemy_count"), 0)

    ppos = vm.addr("player_position")
    vm.write_u8(ppos + 0, 30)
    vm.write_u8(ppos + 2, 30)
    vm.write_u8(ppos + 3, 90)
    vm.write_u8(ppos + 5, 90)
    vm.write_u8(vm.addr("player_vision"), 2)  # RIGHT

    # Trigger dash via bit 7 (KEY_Q)
    vm.write_u8(vm.addr("actual_action"), 0x80)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 4
    assert vm.read_u8(vm.addr("player_dash_cd")) == 35
    assert vm.read_u8(vm.addr("player_damage_cooldown")) >= 8

    # Release keys: dash continues stepping right across 4 frames
    vm.write_u8(vm.addr("actual_action"), 0x00)
    for _ in range(4):
        vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0
    assert vm.read_u8(ppos + 0) > 30

    # Cannot re-trigger dash while on cooldown
    cd_before = vm.read_u8(vm.addr("player_dash_cd"))
    assert cd_before > 0
    vm.write_u8(vm.addr("actual_action"), 0x80)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0
