from z80_harness import TradAmsVM


def test_tiered_tactical_rooms_scale_with_level(vm: TradAmsVM) -> None:
    expected = [
        (1, 0, 2, 2),
        (3, 1, 3, 3),
        (6, 2, 4, 3),
        (10, 3, 4, 4),
    ]
    for lvl, exp_tier, exp_obs, exp_cap in expected:
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.write_bytes(vm.addr("actual_room"), [5, 0xFF, 1, 0])  # CONNECTOR_ROOM
        vm.call("setup_room_obstacles")
        assert vm.read_u8(vm.addr("active_room_tier")) == exp_tier
        assert vm.read_u8(vm.addr("room_obstacles_count")) == exp_obs
        assert vm.read_u8(vm.addr("active_room_enemy_cap")) == exp_cap

    # Boss and Puzzle rooms stay obstacle-free
    for special_id in (2, 9):
        vm.write_u8(vm.addr("actual_level"), 10)
        vm.write_bytes(vm.addr("actual_room"), [5, 0xFF, special_id, 0])
        vm.call("setup_room_obstacles")
        assert vm.read_u8(vm.addr("room_obstacles_count")) == 0


def test_secret_wall_assigned_to_connector_without_door(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("generate_new_level_asm")

    sw_room = vm.read_u8(vm.addr("secret_wall_room"))
    sw_dir = vm.read_u8(vm.addr("secret_wall_dir"))
    assert sw_room != 0xFF
    assert 0 <= sw_dir <= 3

    n_rooms = vm.read_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"))
    rooms_raw = vm.read_bytes(vm.addr("generated_rooms"), n_rooms * 4)
    matched = [
        (rooms_raw[i * 4], rooms_raw[i * 4 + 1], rooms_raw[i * 4 + 2])
        for i in range(n_rooms)
        if rooms_raw[i * 4] == sw_room
    ]
    assert len(matched) == 1
    _, conn_mask, rtype = matched[0]
    assert rtype == 1  # CONNECTOR_ROOM
    conn_vals = [128, 64, 32, 16]
    assert (conn_mask & conn_vals[sw_dir]) == 0


def test_blast_secret_wall_and_glitch_room_roundtrip(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("generate_new_level_asm")

    sw_room = vm.read_u8(vm.addr("secret_wall_room"))
    sw_dir = vm.read_u8(vm.addr("secret_wall_dir"))
    assert sw_room != 0xFF

    # Position player in secret_wall_room with combat unlocked
    vm.write_bytes(vm.addr("actual_room"), [sw_room, 0x0F, 1, 1])
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("draw_connection_room")

    # Read door coordinates from DOORS_POSITIONS[sw_dir] (little-endian: [x, y])
    dp_addr = vm.addr("DOORS_POSITIONS") + sw_dir * 2
    wall_x = vm.read_u8(dp_addr)
    wall_y = vm.read_u8(dp_addr + 1)

    # Blast near secret wall with a mine entity in IY (in free High RAM above binary)
    mine_ent = 0x9000
    vm.write_entity(mine_ent, x=wall_x, w=4, y=wall_y, h=12)
    vm.call("try_blast_locked_doors_asm", iy=mine_ent)

    assert vm.read_u8(vm.addr("secret_wall_opened")) == 1
    assert vm.read_u8(vm.addr("EXISTING_DOORS") + (3 - sw_dir)) == 1

    # Enter hidden glitch room
    vm.write_u8(vm.addr("change_room"), 0x7F)  # CHANGE_ROOM_GLITCH
    vm.call("change_room_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("glitch_room_active")) == 1
    assert vm.read_u8(vm.addr("glitch_room_cleared")) == 1
    assert vm.read_u8(vm.addr("actual_room") + 2) == 5  # HIDDEN_ROOM
    assert vm.read_u8(vm.addr("player_shot_flags")) != 0

    # Exit hidden glitch room back to secret_wall_room
    vm.write_u8(vm.addr("change_room"), 0x7F)
    vm.call("change_room_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("glitch_room_active")) == 0
    assert vm.read_u8(vm.addr("actual_room")) == sw_room
    assert vm.read_u8(vm.addr("actual_room") + 2) == 1


def test_doors_collision_enters_glitch_room_via_secret_wall(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("generate_new_level_asm")

    sw_room = vm.read_u8(vm.addr("secret_wall_room"))
    sw_dir = vm.read_u8(vm.addr("secret_wall_dir"))
    assert sw_room != 0xFF

    vm.write_bytes(vm.addr("actual_room"), [sw_room, 0x0F, 1, 1])
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("change_room"), 0)
    vm.write_u8(vm.addr("secret_wall_opened"), 1)
    vm.call("draw_connection_room")

    # entity_doors_asm order is [left(3), right(2), up(1), down(0)] -> index (3 - sw_dir)
    ed_ptr_addr = vm.addr("entity_doors_asm") + (3 - sw_dir) * 2
    door_ent = vm.read_u8(ed_ptr_addr) | (vm.read_u8(ed_ptr_addr + 1) << 8)
    dx = vm.read_u8(door_ent)
    dy = vm.read_u8(door_ent + 3)

    vm.write_entity(vm.addr("player_position"), x=dx, w=4, y=dy, h=16)
    vm.write_u8(vm.addr("actual_action"), 1 << sw_dir)
    vm.call("doors_collision_asm")

    assert vm.read_u8(vm.addr("change_room")) == 0x7F  # CHANGE_ROOM_GLITCH

