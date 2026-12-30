"""Tests for tactical room obstacle templates, level scaling, and secret glitch rooms."""

import pytest

from z80_harness import TradAmsVM


def test_tiered_tactical_rooms_scale_with_level(vm: TradAmsVM) -> None:
    """Verify obstacle count and template tier scale up with dungeon level."""
    # For room=5: (5 + lvl) & 3 selects template variant:
    # lv1 -> idx 2 (3 obs), lv3 -> idx 0 (5 obs), lv6 -> idx 3 (7 obs), lv10 -> idx 3 (7 obs)
    expected = [
        (1, 0, 3, 2),
        (3, 1, 5, 3),
        (6, 2, 7, 3),
        (10, 3, 7, 4),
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
    """Verify secret walls only spawn on connector walls that have no normal door."""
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
    """Verify bombing a secret wall opens the glitch room and allows safe return."""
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
    mine_ent = 0x9600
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


@pytest.mark.parametrize(
    ("dx", "dy", "expected_hit"),
    [
        (13, 0, True),
        (-13, 0, True),
        (14, 0, False),
        (-14, 0, False),
        (0, 25, True),
        (0, -25, True),
        (0, 26, False),
        (0, -26, False),
        (13, 25, True),
        (-13, -25, True),
        (13, 26, False),
        (14, 25, False),
    ],
)
def test_blast_secret_wall_range_boundaries(
    vm: TradAmsVM, dx: int, dy: int, expected_hit: bool
) -> None:
    """Verify secret-wall blast proximity enforces strict |dx| < 14 and |dy| < 26 bounds."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("generate_new_level_asm")

    # Pin secret wall to dir 2 (RIGHT: x=76, y=88) so +/-14 and +/-26 never wrap u8
    sw_room = vm.read_u8(vm.addr("secret_wall_room"))
    assert sw_room != 0xFF
    sw_dir = 2
    vm.write_u8(vm.addr("secret_wall_dir"), sw_dir)
    vm.write_u8(vm.addr("secret_wall_opened"), 0)
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_bytes(vm.addr("actual_room"), [sw_room, 0x00, 1, 1])
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("draw_connection_room")
    assert vm.read_u8(vm.addr("EXISTING_DOORS") + (3 - sw_dir)) == 0xFF

    dp_addr = vm.addr("DOORS_POSITIONS") + sw_dir * 2
    wall_x = vm.read_u8(dp_addr)
    wall_y = vm.read_u8(dp_addr + 1)

    mine_ent = 0x9600
    vm.write_entity(mine_ent, x=wall_x + dx, w=4, y=wall_y + dy, h=12)
    vm.call("try_blast_locked_doors_asm", iy=mine_ent)

    if expected_hit:
        assert vm.read_u8(vm.addr("secret_wall_opened")) == 1
        assert vm.read_u8(vm.addr("EXISTING_DOORS") + (3 - sw_dir)) == 1
    else:
        assert vm.read_u8(vm.addr("secret_wall_opened")) == 0
        assert vm.read_u8(vm.addr("EXISTING_DOORS") + (3 - sw_dir)) == 0xFF


def test_doors_collision_enters_glitch_room_via_secret_wall(vm: TradAmsVM) -> None:
    """Verify player door collision transitions into the glitch room through an open secret wall."""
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


def test_all_16_tactical_templates_form_walls_clear_doors_and_spawns(vm: TradAmsVM) -> None:
    """Verify all 16 tactical templates stay clear of doors/spawns and contain valid obstacles."""
    vm.call("initialize_player_asm")
    door_zones = [
        (36, 8, 40, 20),   # UP entry corridor
        (36, 8, 164, 20),  # DOWN entry corridor
        (4, 14, 84, 40),   # LEFT entry corridor
        (62, 14, 84, 40),  # RIGHT entry corridor
    ]

    for lvl in (1, 3, 6, 10):
        vm.write_u8(vm.addr("actual_level"), lvl)
        for room_idx in range(4):
            vm.write_bytes(vm.addr("actual_room"), [room_idx, 0xFF, 1, 0])  # CONNECTOR_ROOM
            vm.call("setup_room_obstacles")
            ocnt = vm.read_u8(vm.addr("room_obstacles_count"))
            assert 3 <= ocnt <= 8
            obs = [vm.read_bytes(vm.addr("room_obstacles") + i * 6, 6) for i in range(ocnt)]

            # 1. Every obstacle clears all 4 door entry corridors
            for ox, ow, _, oy, oh, _ in obs:
                for dx, dw, dy, dh in door_zones:
                    assert not (ox < dx + dw and dx < ox + ow and oy < dy + dh and dy < oy + oh)

            # 2. Tiers 1..3 (lvl >= 3) form contiguous wall segments (touching horizontally or vertically)
            if lvl >= 3:
                has_wall = any(
                    (abs(o1[0] - o2[0]) == 4 and o1[3] == o2[3])
                    or (o1[0] == o2[0] and abs(o1[3] - o2[3]) <= 20)
                    for i, o1 in enumerate(obs)
                    for o2 in obs[i + 1 :]
                )
                assert has_wall, f"lv={lvl} room={room_idx} lacks contiguous wall"

            # 3. Enemies spawn with zero obstacle overlap
            vm.call("reset_enemies_room_asm")
            vm.write_entity(vm.addr("player_position"), x=36, w=4, y=54, h=16, lx=36, ly=54)
            vm.call("set_enemies_room_asm")
            for s in range(8):
                row = vm.read_bytes(vm.addr("all_defined_enemies") + s * 5, 5)
                if row[0] == 0:
                    continue
                vm.call("get_enemy_position", bc=s)
                ex, ew, _, ey, eh, _ = vm.read_bytes(vm.cpu.hl, 6)
                for ox, ow, _, oy, oh, _ in obs:
                    assert not (ex < ox + ow and ox < ex + ew and ey < oy + oh and oy < ey + eh)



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


def test_bet_room_third_gamble_preserves_outcome_message(vm: TradAmsVM) -> None:
    """Verify the third Bet Room gamble keeps its win/loss banner on HUD row 2 instead of SR_MSG_SAC."""
    def _render_row2(msg_bytes: list[int]) -> list[bytes]:
        tmp = TradAmsVM()
        tmp.write_bytes(0x9000, msg_bytes)
        tmp.call("hud_show_msg_asm", hl=0x9000)
        return [tmp.read_bytes(tmp.cpc_vram_addr(2, y), 76) for y in range(12, 18)]

    sac_vram = _render_row2([19, 1, 3, 18, 9, 6, 9, 3, 5, 0, 15, 11, 99])       # "SACRIFICE OK"
    valid_outcomes = [
        _render_row2([23, 9, 14, 0, 31, 0, 2, 9, 20, 19, 99]),                   # "WIN 4 BITS"
        _render_row2([23, 9, 14, 0, 9, 20, 5, 13, 99]),                          # "WIN ITEM"
        _render_row2([14, 15, 0, 12, 21, 3, 11, 99]),                            # "NO LUCK"
    ]

    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("player_bag"), 10)  # >= 2 bits
    sr_mode_addr = vm.addr("sr_mode")
    vm.write_u8(sr_mode_addr, 3)      # sr_mode = BET
    vm.write_u8(sr_mode_addr + 2, 1)  # sr_uses = 1 (final 3rd gamble)
    vm.write_u8(sr_mode_addr + 3, 0)  # sr_cooldown = 0
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)

    vm.call("update_special_room_asm")

    assert vm.read_u8(sr_mode_addr) == 0      # Bet room finished
    assert vm.read_u8(sr_mode_addr + 2) == 0  # sr_uses decremented to 0
    row2 = [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)]
    assert row2 != sac_vram, "Third gamble must not overwrite outcome with SACRIFICE OK"
    assert row2 in valid_outcomes, "Row 2 must preserve WIN 4 BITS, WIN ITEM, or NO LUCK"


def test_secret_wall_randomizes_across_rng_seeds_and_draws_multistroke_crack(vm: TradAmsVM) -> None:
    """Verify init_secret_wall_asm varies eligible connector walls across seeds and draws jagged crack."""
    # Build a synthetic map with 4 CONNECTOR_ROOMs, each having 3 free walls
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), 4)
    rooms = [
        1, 0x80, 1, 0,  # room 1: DOWN used, UP/RIGHT/LEFT free
        2, 0x40, 1, 0,  # room 2: UP used
        3, 0x20, 1, 0,  # room 3: RIGHT used
        4, 0x10, 1, 0,  # room 4: LEFT used
    ]
    vm.write_bytes(vm.addr("generated_rooms"), rooms)
    conn_vals = [128, 64, 32, 16]

    placements: set[tuple[int, int]] = set()
    for _ in range(24):
        vm.call("init_secret_wall_asm")
        sw_room = vm.read_u8(vm.addr("secret_wall_room"))
        sw_dir = vm.read_u8(vm.addr("secret_wall_dir"))
        assert sw_room in (1, 2, 3, 4)
        assert 0 <= sw_dir <= 3
        mask = rooms[(sw_room - 1) * 4 + 1]
        assert (mask & conn_vals[sw_dir]) == 0
        placements.add((sw_room, sw_dir))
    assert len(placements) >= 4, f"Expected randomized secret wall placements, got {placements}"

    # Verify draw_secret_wall_crack_asm renders the high-contrast multi-stroke jagged crack
    sw_room, sw_dir = next(iter(placements))
    vm.write_u8(vm.addr("secret_wall_room"), sw_room)
    vm.write_u8(vm.addr("secret_wall_dir"), sw_dir)
    vm.write_u8(vm.addr("secret_wall_opened"), 0)
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("actual_room"), sw_room)

    dp_addr = vm.addr("DOORS_POSITIONS") + sw_dir * 2
    bx = vm.read_u8(dp_addr)
    by = vm.read_u8(dp_addr + 1)
    # Pre-fill wall area with 0x55 so we can observe dark 0x00 fissure stroke as well as 0xFF/0x0F
    for y in range(by, by + 16):
        vm.write_bytes(vm.cpc_vram_addr(bx, y), b"\x55" * 4)

    vm.call("draw_secret_wall_crack_asm")

    # Top bright stroke (bx+1..bx+2, by+2..by+4) = 0xFF
    assert vm.read_bytes(vm.cpc_vram_addr(bx + 1, by + 2), 2) == b"\xFF\xFF"
    # Mid dark fissure (bx+2..bx+3, by+5..by+8) = 0x00
    assert vm.read_bytes(vm.cpc_vram_addr(bx + 2, by + 5), 2) == b"\x00\x00"
    # Bottom bright stroke (bx+1..bx+2, by+9..by+11) = 0xFF
    assert vm.read_bytes(vm.cpc_vram_addr(bx + 1, by + 9), 2) == b"\xFF\xFF"
    # Left glitch accent notch (bx+0, by+6..by+7) = 0x0F
    assert vm.read_u8(vm.cpc_vram_addr(bx, by + 6)) == 0x0F


def test_exit_glitch_room_erases_all_four_glitch_bars_in_vram(vm: TradAmsVM) -> None:
    """Verify exiting a glitch room clears all four 4x6 artifact bars from VRAM."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("generate_new_level_asm")

    sw_room = vm.read_u8(vm.addr("secret_wall_room"))
    sw_dir = vm.read_u8(vm.addr("secret_wall_dir"))
    assert sw_room != 0xFF

    # Enter glitch room from secret_wall_room
    vm.write_bytes(vm.addr("actual_room"), [sw_room, 0x0F, 1, 1])
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("secret_wall_opened"), 1)
    vm.write_u8(vm.addr("change_room"), 0x7F)
    vm.call("change_room_asm")
    assert vm.read_u8(vm.addr("glitch_room_active")) == 1

    # Draw glitch room and verify all four 4x6 bars are painted in VRAM
    vm.clear_playfield_vram()
    vm.call("draw_room_asm")
    bar_coords = [(10, 52), (66, 52), (10, 168), (66, 168)]
    for bx, by in bar_coords:
        assert vm.read_box_nonzero_count(bx, by, 4, 6) == 24

    # Exit glitch room and verify all four 4x6 bars are completely erased to 0x00
    vm.write_u8(vm.addr("change_room"), 0x7F)
    vm.call("change_room_asm")
    assert vm.read_u8(vm.addr("glitch_room_active")) == 0
    for bx, by in bar_coords:
        assert vm.read_box_nonzero_count(bx, by, 4, 6) == 0


def test_temple_and_bet_denial_banners_sfx_and_debounce(vm: TradAmsVM) -> None:
    """Verify Temple (<2 HP) and Bet (<2 bits) set sr_cooldown=25, play SFX_DENY (10), and show NEED 2HP / NEED BITS."""
    def _render_symbol_row2(sym: str) -> list[bytes]:
        tmp = TradAmsVM()
        tmp.call("hud_show_msg_asm", hl=tmp.addr(sym))
        return [tmp.read_bytes(tmp.cpc_vram_addr(2, y), 76) for y in range(12, 18)]

    need_hp_vram = _render_symbol_row2("SR_MSG_NEED_HP")
    need_bits_vram = _render_symbol_row2("SR_MSG_NEED_BITS")

    # Temple denial with 1 HP (< 2)
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("player_life"), 1)
    vm.write_u8(vm.addr("sr_mode"), 2)      # TEMPLE
    vm.write_u8(vm.addr("sr_cooldown"), 0)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=92, h=16)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)

    vm.call("update_special_room_asm")

    assert vm.read_u8(vm.addr("player_life")) == 1
    assert vm.read_u8(vm.addr("sr_mode")) == 2
    assert vm.read_u8(vm.addr("sr_cooldown")) == 25
    assert vm.read_u8(vm.addr("sfx_active")) == 10
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    row2 = [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)]
    assert row2 == need_hp_vram

    # Next frame in Temple: debounced by sr_cooldown
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)
    vm.call("update_special_room_asm")
    assert vm.read_u8(vm.addr("sr_cooldown")) == 24
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0

    # Bet denial with 1 bit (< 2)
    vm.write_u8(vm.addr("player_bag"), 1)
    vm.write_u8(vm.addr("sr_mode"), 3)      # BET
    vm.write_u8(vm.addr("sr_mode") + 2, 3)  # sr_uses = 3
    vm.write_u8(vm.addr("sr_cooldown"), 0)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)

    vm.call("update_special_room_asm")

    assert vm.read_u8(vm.addr("player_bag")) == 1
    assert vm.read_u8(vm.addr("sr_mode")) == 3
    assert vm.read_u8(vm.addr("sr_mode") + 2) == 3
    assert vm.read_u8(vm.addr("sr_cooldown")) == 25
    assert vm.read_u8(vm.addr("sfx_active")) == 10
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    row2 = [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)]
    assert row2 == need_bits_vram

    # Next frame in Bet: debounced by sr_cooldown
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.write_u8(vm.addr("hud_msg_timer"), 0)
    vm.call("update_special_room_asm")
    assert vm.read_u8(vm.addr("sr_cooldown")) == 24
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0





def test_tier3_and_tier4_obstacle_templates_distinct_and_door_safe(vm: TradAmsVM) -> None:
    """Verify Tier 3 (lv 9-12) and Tier 4 (lv 13-16) use distinct, door-safe templates with zero Tier 2 duplicates."""
    vm.call("initialize_player_asm")
    door_zones = [
        (36, 8, 40, 20),   # UP entry corridor
        (36, 8, 164, 20),  # DOWN entry corridor
        (4, 14, 84, 40),   # LEFT entry corridor
        (62, 14, 84, 40),  # RIGHT entry corridor
    ]

    tier_layouts: dict[int, list[frozenset[tuple[int, int]]]] = {}
    for exp_tier, lvl in ((2, 6), (3, 10), (4, 14)):
        vm.write_u8(vm.addr("actual_level"), lvl)
        layouts = []
        for room_idx in range(4):
            vm.write_bytes(vm.addr("actual_room"), [room_idx, 0xFF, 1, 0])  # CONNECTOR_ROOM
            vm.call("setup_room_obstacles")
            assert vm.read_u8(vm.addr("active_room_tier")) == exp_tier
            ocnt = vm.read_u8(vm.addr("room_obstacles_count"))
            assert 6 <= ocnt <= 8
            obs = [vm.read_bytes(vm.addr("room_obstacles") + i * 6, 6) for i in range(ocnt)]
            coords = frozenset((o[0], o[3]) for o in obs)
            assert len(coords) == ocnt, f"tier={exp_tier} room={room_idx} has duplicate obstacle slots"
            layouts.append(coords)

            # Door safety + contiguous wall segments + enemy spawn safety
            for ox, ow, _, oy, oh, _ in obs:
                for dx, dw, dy, dh in door_zones:
                    assert not (ox < dx + dw and dx < ox + ow and oy < dy + dh and dy < oy + oh)
            has_wall = any(
                (abs(o1[0] - o2[0]) == 4 and o1[3] == o2[3])
                or (o1[0] == o2[0] and abs(o1[3] - o2[3]) <= 20)
                for i, o1 in enumerate(obs)
                for o2 in obs[i + 1 :]
            )
            assert has_wall, f"tier={exp_tier} room={room_idx} lacks contiguous wall"

            vm.call("reset_enemies_room_asm")
            vm.write_entity(vm.addr("player_position"), x=36, w=4, y=54, h=16, lx=36, ly=54)
            vm.call("set_enemies_room_asm")
            for s in range(8):
                row = vm.read_bytes(vm.addr("all_defined_enemies") + s * 5, 5)
                if row[0] == 0:
                    continue
                vm.call("get_enemy_position", bc=s)
                ex, ew, _, ey, eh, _ = vm.read_bytes(vm.cpu.hl, 6)
                for ox, ow, _, oy, oh, _ in obs:
                    assert not (ex < ox + ow and ox < ex + ew and ey < oy + oh and oy < ey + eh)
        tier_layouts[exp_tier] = layouts

    # All 12 templates across Tiers 2, 3, and 4 must be strictly unique (zero duplicates)
    all_late = tier_layouts[2] + tier_layouts[3] + tier_layouts[4]
    assert len(set(all_late)) == 12, "Found duplicate obstacle layouts across Tiers 2..4"


def test_room_variants_hud_badges_and_reset_on_entry(vm: TradAmsVM) -> None:
    """Verify room_env_variant and object_room_variant activate with HUD badges and reset cleanly on room entry."""
    def _render_row2(sym: str) -> list[bytes]:
        tmp = TradAmsVM()
        tmp.call("hud_show_msg_asm", hl=tmp.addr(sym))
        return [tmp.read_bytes(tmp.cpc_vram_addr(2, y), 76) for y in range(12, 18)]

    vram_fast = _render_row2("VAR_MSG_FAST")
    vram_armor = _render_row2("VAR_MSG_ARMOR")
    vram_over = _render_row2("VAR_MSG_OVER")
    vram_dbl = _render_row2("VAR_MSG_DBL")
    vram_sale = _render_row2("SR_LBL_SHOP_SALE")

    vm.call("initialize_player_asm")

    # 1. Combat room EVAR_OVERCLOCK: (room=7 + lvl=2) & 7 == 1
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.write_bytes(vm.addr("actual_room"), [7, 0x0F, 1, 0])  # CONNECTOR_ROOM
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("room_env_variant")) == 0x01
    assert vm.read_u8(vm.addr("object_room_variant")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)] == vram_fast

    # 2. Combat room EVAR_ARMORED: (room=0 + lvl=2) & 7 == 2
    vm.write_bytes(vm.addr("actual_room"), [0, 0x0F, 1, 0])
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("room_env_variant")) == 0x02
    assert [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)] == vram_armor

    # 3. Combat room EVAR_OVERDRIVE (lv >= 5): (room=6 + lvl=5) & 7 == 3
    vm.write_u8(vm.addr("actual_level"), 5)
    vm.write_bytes(vm.addr("actual_room"), [6, 0x0F, 1, 0])
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("room_env_variant")) == 0x04
    assert [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)] == vram_over

    # 4. Store room OVAR_STORE_DISCOUNT: (room=2 + lvl=5) & 1 == 1 -> prices 1, 2, 4 & sticky SHOP SALE
    vm.call("reset_objects_asm")
    vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 6, 0])  # STORE_ROOM
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("room_env_variant")) == 0
    assert vm.read_u8(vm.addr("object_room_variant")) == 0x02
    assert list(vm.read_bytes(vm.addr("all_objects_price"), 3)) == [1, 2, 4]
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)] == vram_sale

    # 5. Object room OVAR_DOUBLE_EFFECT: (room=2 + lvl=5) & 1 == 1 -> "2X ITEM"
    vm.call("reset_objects_asm")
    vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 8, 0])  # OBJECT_ROOM
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("object_room_variant")) == 0x01
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)] == vram_dbl

    # 6. Entering INITIAL_ROOM resets both variants cleanly (no cross-room leak)
    vm.write_bytes(vm.addr("actual_room"), [0, 0x0F, 10, 0])  # INITIAL_ROOM
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("room_env_variant")) == 0
    assert vm.read_u8(vm.addr("object_room_variant")) == 0

    # 7. Boss room never activates room variants
    vm.write_u8(vm.addr("room_env_variant"), 0x07)
    vm.write_u8(vm.addr("object_room_variant"), 0x03)
    vm.write_bytes(vm.addr("actual_room"), [2, 0x0F, 9, 0])  # BOSSES_ROOM
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("room_env_variant")) == 0
    assert vm.read_u8(vm.addr("object_room_variant")) == 0


def test_glitch_room_banner_persists_across_pickup_and_restores_on_reentry(vm: TradAmsVM) -> None:
    """Verify Glitch Room banner survives pickup toasts, does not leak on exit, and restores on re-entry without respawning items."""
    def read_row2(m: TradAmsVM) -> list[bytes]:
        return [m.read_bytes(m.cpc_vram_addr(2, y), 76) for y in range(12, 18)]

    def read_sticky_ptr(m: TradAmsVM) -> int:
        addr = m.addr("hud_sticky_msg_ptr")
        return m.read_u8(addr) | (m.read_u8(addr + 1) << 8)

    ref_vm = TradAmsVM()
    ref_vm.call("hud_show_sticky_msg_asm", hl=ref_vm.addr("GLITCH_ROOM_BANNER"))
    glitch_banner_vram = read_row2(ref_vm)

    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.call("reset_objects_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("generate_new_level_asm")

    sw_room = vm.read_u8(vm.addr("secret_wall_room"))
    assert sw_room != 0xFF

    # 1. First entry into Glitch Room shows GLITCH_ROOM_BANNER and spawns 1 reward item
    vm.write_bytes(vm.addr("actual_room"), [sw_room, 0x0F, 1, 1])
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("secret_wall_opened"), 1)
    vm.write_u8(vm.addr("change_room"), 0x7F)  # CHANGE_ROOM_GLITCH
    vm.call("change_room_asm")

    assert vm.read_u8(vm.addr("glitch_room_active")) == 1
    assert vm.read_u8(vm.addr("glitch_room_cleared")) == 1
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert read_sticky_ptr(vm) == vm.addr("GLITCH_ROOM_BANNER")
    assert read_row2(vm) == glitch_banner_vram
    assert vm.read_u8(vm.addr("active_objects_count")) == 1
    shot_flags_after_first = vm.read_u8(vm.addr("player_shot_flags"))
    assert shot_flags_after_first != 0

    # 2. Collecting the Glitch Room item triggers a timed pickup toast that restores GLITCH_ROOM_BANNER after 50 ticks
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=72, h=16)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("active_objects_count")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert read_sticky_ptr(vm) == vm.addr("GLITCH_ROOM_BANNER")
    assert read_row2(vm) != glitch_banner_vram

    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert read_sticky_ptr(vm) == vm.addr("GLITCH_ROOM_BANNER")
    assert read_row2(vm) == glitch_banner_vram

    # 3. Leaving Glitch Room during an active timed toast clears hud_sticky_msg_ptr so banner never leaks
    vm.call("hud_show_msg_asm", hl=vm.addr("HUD_MSG_AUDIO_OFF"))
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    vm.write_u8(vm.addr("change_room"), 0x7F)
    vm.call("change_room_asm")
    assert vm.read_u8(vm.addr("glitch_room_active")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert read_sticky_ptr(vm) == 0

    # A timed toast in the host room clears row 2 cleanly upon expiry
    vm.call("hud_show_msg_asm", hl=vm.addr("HUD_MSG_AUDIO_ON"))
    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_box_nonzero_count(2, 12, 76, 6) == 0

    # 4. Re-entering the cleared Glitch Room restores GLITCH_ROOM_BANNER without respawning items
    vm.write_u8(vm.addr("change_room"), 0x7F)
    vm.call("change_room_asm")
    assert vm.read_u8(vm.addr("glitch_room_active")) == 1
    assert vm.read_u8(vm.addr("glitch_room_cleared")) == 1
    assert vm.read_u8(vm.addr("actual_room") + 2) == 5  # HIDDEN_ROOM
    assert vm.read_u8(vm.addr("actual_room") + 3) == 1  # finished
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert read_sticky_ptr(vm) == vm.addr("GLITCH_ROOM_BANNER")
    assert read_row2(vm) == glitch_banner_vram
    assert vm.read_u8(vm.addr("active_objects_count")) == 0
    assert vm.read_u8(vm.addr("player_shot_flags")) == shot_flags_after_first

    # 5. Re-entering a cleared normal HIDDEN_ROOM (glitch_room_active == 0) does not respawn items or show Glitch banner
    vm.call("hud_clear_msg_asm")
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("breached_room_id"), 0xFF)
    vm.write_bytes(vm.addr("actual_room"), [3, 0x0F, 5, 1])  # cleared normal HIDDEN_ROOM
    vm.call("set_specific_setting_room")
    assert vm.read_u8(vm.addr("active_objects_count")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert read_sticky_ptr(vm) == 0
    assert vm.read_box_nonzero_count(2, 12, 76, 6) == 0



