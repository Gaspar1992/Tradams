"""End-to-end multi-floor and multi-run integration tests on TradAmsVM."""

from collections import deque
from z80_harness import TradAmsVM

CONN_DIRS = (
    (128, 8, 0),    # DOWN
    (64, -8, 1),    # UP
    (32, 1, 2),     # RIGHT
    (16, -1, 3),    # LEFT
)

BOSS_BY_LEVEL_MOD3 = {1: 3, 2: 4, 0: 5}  # 1=Jumper, 2=Burrower, 0=Snake Head


def _step_room_frames(vm: TradAmsVM, frames: int = 2) -> None:
    """Draw the current room and step combat/hazard/special-room updates."""
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    vm.call("draw_room_asm", max_ticks=500_000)
    vm.call("draw_special_room_asm", max_ticks=500_000)
    vm.call("draw_objects_asm", max_ticks=500_000)
    vm.call("draw_all_enemies_asm", max_ticks=500_000)
    vm.call("draw_player_asm", max_ticks=500_000)
    for _ in range(frames):
        vm.call("update_attacks_asm", max_ticks=300_000)
        vm.call("update_enemy_hazards_asm", max_ticks=300_000)
        vm.call("enemies_update_asm", max_ticks=300_000)
        vm.call("update_special_room_asm", max_ticks=300_000)


def _enter_and_exit_glitch_room(vm: TradAmsVM, origin_room: int) -> None:
    """Blast the secret wall, enter the Glitch Room via door collision, step, and exit back."""
    sw_dir = vm.read_u8(vm.addr("secret_wall_dir"))
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("draw_connection_room")

    dp_addr = vm.addr("DOORS_POSITIONS") + sw_dir * 2
    wall_x = vm.read_u8(dp_addr)
    wall_y = vm.read_u8(dp_addr + 1)
    mine_ent = 0xBC00
    vm.write_entity(mine_ent, x=wall_x, w=4, y=wall_y, h=12)
    vm.call("try_blast_locked_doors_asm", iy=mine_ent)
    assert vm.read_u8(vm.addr("secret_wall_opened")) == 1

    ed_ptr_addr = vm.addr("entity_doors_asm") + (3 - sw_dir) * 2
    door_ent = vm.read_u8(ed_ptr_addr) | (vm.read_u8(ed_ptr_addr + 1) << 8)
    dx = vm.read_u8(door_ent)
    dy = vm.read_u8(door_ent + 3)

    vm.write_entity(vm.addr("player_position"), x=dx, w=4, y=dy, h=16)
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("change_room"), 0)
    vm.write_u8(vm.addr("actual_action"), 1 << sw_dir)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("change_room")) == 0x7F

    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("glitch_room_active")) == 1
    assert vm.read_u8(vm.addr("actual_room") + 2) == 5
    assert vm.read_u8(vm.addr("player_shot_flags")) != 0
    _step_room_frames(vm, frames=1)

    vm.write_u8(vm.addr("change_room"), 0x7F)
    vm.call("change_room_asm", max_ticks=500_000)
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("glitch_room_active")) == 0
    assert vm.read_u8(vm.addr("actual_room")) == origin_room


def _play_floor(vm: TradAmsVM, level: int, mask_snapshot: bytes) -> None:
    """Generate a floor, traverse all connected rooms, defeat the boss, and descend stairs."""
    vm.write_u8(vm.addr("actual_level"), level)
    vm.write_u8(vm.addr("change_level"), 0)
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_attacks_asm")
    vm.call("reset_blast_fx_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("room_walls_drawn"), 0)
    vm.write_u8(vm.addr("breached_room_hard"), 0)
    vm.call("reset_player_position_asm")
    vm.call("generate_new_level_asm")

    n_rooms = vm.read_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"))
    raw = vm.read_bytes(vm.addr("generated_rooms"), n_rooms * 4)
    rooms = {
        raw[i * 4]: (raw[i * 4 + 1], raw[i * 4 + 2], raw[i * 4 + 3])
        for i in range(n_rooms)
    }
    start_room = raw[0]
    assert start_room in rooms and rooms[start_room][1] == 10  # INITIAL_ROOM
    assert any(rtype == 9 for _, rtype, _ in rooms.values())  # BOSSES_ROOM

    # Build shortest-path parent map on the floor graph so we can walk real doors
    parent: dict[int, tuple[int, int] | None] = {start_room: None}
    q = deque([start_room])
    while q:
        cur = q.popleft()
        conn = rooms[cur][0]
        for bit, delta, _ in CONN_DIRS:
            if conn & bit:
                nxt = (cur + delta) & 0xFF
                assert nxt in rooms, f"Dangling door from {cur} via {delta} -> {nxt}"
                if nxt not in parent:
                    parent[nxt] = (cur, delta)
                    q.append(nxt)
    assert set(parent.keys()) == set(rooms.keys())

    # Start in initial room
    conn0, rtype0, fin0 = rooms[start_room]
    vm.write_bytes(vm.addr("actual_room"), [start_room, conn0, rtype0, fin0])
    vm.call("set_specific_setting_room", max_ticks=500_000)
    _step_room_frames(vm, frames=1)

    def walk_to(src: int, dst: int) -> int:
        """Traverse room-graph doors from src to dst via shortest path through start_room."""
        if src == dst:
            return dst
        # Path from src -> start_room -> dst using parent pointers
        path_up = []
        u = src
        while parent[u] is not None:
            p, d = parent[u]  # type: ignore[misc]
            path_up.append(-d)
            u = p
        path_down = []
        v = dst
        while parent[v] is not None:
            p, d = parent[v]  # type: ignore[misc]
            path_down.append(d)
            v = p
        for delta in path_up + list(reversed(path_down)):
            vm.write_u8(vm.addr("change_room"), delta & 0xFF)
            vm.call("change_room_asm", max_ticks=500_000)
            assert vm.cpu.a == 1
            vm.call("reset_objects_asm")
        return dst

    cur = start_room
    boss_room_idx = None
    sw_room = vm.read_u8(vm.addr("secret_wall_room"))

    for target in rooms:
        if target == start_room:
            continue
        cur = walk_to(cur, target)
        _step_room_frames(vm, frames=2)

        if cur == sw_room and vm.read_u8(vm.addr("secret_wall_opened")) == 0:
            _enter_and_exit_glitch_room(vm, cur)

        if rooms[cur][1] == 9:
            boss_room_idx = cur
            expected_boss = 7 if level in (8, 12, 16) else BOSS_BY_LEVEL_MOD3[level % 3]
            assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == expected_boss

    assert boss_room_idx is not None
    cur = walk_to(cur, boss_room_idx)
    # Defeat boss, verify relic + stairs, and step onto stairs
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("set_stairs")) == 1
    all_objs = vm.read_bytes(vm.addr("all_objects"), 10)
    assert any(25 <= oid <= 36 for oid in all_objs), f"No boss relic in {list(all_objs)}"

    ex = vm.read_u8(vm.addr("exit_position"))
    ey = vm.read_u8(vm.addr("exit_position") + 3)
    vm.write_entity(vm.addr("player_position"), x=ex, w=4, y=ey, h=16)
    vm.call("stairs_collision_asm")
    assert vm.read_u8(vm.addr("change_level")) == 1
    assert vm.read_bytes(0x9700, 256) == mask_snapshot


def test_two_consecutive_full_runs_end_to_end(vm: TradAmsVM) -> None:
    """Verify two back-to-back runs unlock Tier 1, reset run state, and clear Lv 1-3 bosses."""
    vm.call("init_mask_lut_asm")
    vm.call("init_doors_sprites_asm")
    vm.call("init_extra_objects_sprites_asm")
    vm.call("init_world_sprites_asm")
    vm.call("init_core_sprites_asm")
    mask_snapshot = vm.read_bytes(0x9700, 256)

    # Run 1 (Tier 0 -> cap = 2): complete Lv 1 & Lv 2 -> unlocks Tier 1
    vm.write_u8(vm.addr("max_unlocked_tier"), 0)
    vm.call("initialize_player_asm")

    _play_floor(vm, 1, mask_snapshot)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 0

    _play_floor(vm, 2, mask_snapshot)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1

    # Run 2 (Tier 1 -> cap = 4): new run resets shot_flags, preserves Tier 1, fights all 3 bosses
    vm.call("initialize_player_asm")
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1

    for lvl in (1, 2, 3):
        _play_floor(vm, lvl, mask_snapshot)
        vm.call("check_level_milestone_asm")
        assert vm.cpu.a == 0

    assert vm.read_bytes(0x9700, 256) == mask_snapshot


def test_milestone_overlord_floors_lv8_and_lv16_e2e(vm: TradAmsVM) -> None:
    """Verify Lv 8 and Lv 16 Overlord floors complete end-to-end and unlock Tier 3/cap Tier 4."""
    vm.call("init_mask_lut_asm")
    vm.call("init_doors_sprites_asm")
    vm.call("init_extra_objects_sprites_asm")
    vm.call("init_world_sprites_asm")
    vm.call("init_core_sprites_asm")
    mask_snapshot = vm.read_bytes(0x9700, 256)

    vm.write_u8(vm.addr("max_unlocked_tier"), 2)  # cap = 8
    vm.call("initialize_player_asm")
    _play_floor(vm, 8, mask_snapshot)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 3

    vm.write_u8(vm.addr("max_unlocked_tier"), 4)  # cap = 16
    _play_floor(vm, 16, mask_snapshot)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 4
