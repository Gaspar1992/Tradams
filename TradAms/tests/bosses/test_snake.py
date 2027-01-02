"""Tests for the Snake boss: 3-way boss rotation, tail-inward damage, movement, and VRAM integrity."""

from z80_harness import TradAmsVM


def _enemy_pos_addr(vm: TradAmsVM, slot: int) -> int:
    vm.call("get_enemy_position", bc=slot)
    return vm.cpu.hl


def _enemy_skills_addr(vm: TradAmsVM, slot: int) -> int:
    vm.call("get_enemy_skills", bc=slot)
    return vm.cpu.hl


def _spawn_player_bullet_at(vm: TradAmsVM, x: int, y: int, dmg: int = 10) -> None:
    vm.call("reset_attacks_asm")
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 10, 0, dmg])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    pos = vm.cpu.hl
    vm.write_entity(pos, x=x, w=2, y=y, h=4)


def test_boss_rotation_three_way(vm: TradAmsVM) -> None:
    """Verify boss rooms rotate cleanly across Jumper, Burrower, and Snake."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("set_boss_room_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 3  # Jumper

    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("set_boss_room_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 4  # Burrower
    assert vm.read_u8(vm.addr("all_enemy_position") + 1) == 12
    assert vm.read_u8(vm.addr("all_enemy_position") + 4) == 48

    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_boss_room_asm")
    base = vm.addr("all_defined_enemies")
    assert vm.read_u8(base + 3) == 5  # Snake Head
    for slot in range(1, 6):
        assert vm.read_u8(base + slot * 5) == 1
        assert vm.read_u8(base + slot * 5 + 3) == 6  # Snake Body
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 6


def test_snake_sprites_decompress_cleanly(vm: TradAmsVM) -> None:
    """Verify Snake ZX7B sprites decompress into VRAM buffers without overflow."""
    vm.call("set_snake_boss_asm")
    head = vm.read_bytes(0x9D00, 96)
    body = vm.read_bytes(0x9D60, 64)
    tail = vm.read_bytes(0x9DA0, 64)
    assert any(head) and any(body) and any(tail)
    assert body != tail and head[:64] != body


def test_snake_head_is_immune_to_bullets(vm: TradAmsVM) -> None:
    """Verify Snake head deflects player bullets without taking HP damage."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    head_skills = _enemy_skills_addr(vm, 0)
    head_hp_before = vm.read_u8(head_skills + 2)
    tail_hp_before = vm.read_u8(_enemy_skills_addr(vm, 5) + 2)

    _spawn_player_bullet_at(vm, x=36, y=92, dmg=20)
    vm.call("enemies_bullet_collision_asm")

    assert vm.read_u8(head_skills + 2) == head_hp_before
    assert vm.read_u8(_enemy_skills_addr(vm, 5) + 2) == tail_hp_before
    assert vm.read_u8(vm.addr("all_attacks") + 2) == 0  # bullet absorbed


def test_snake_body_destroys_from_tail_inward(vm: TradAmsVM) -> None:
    """Verify Snake body segments are destroyed strictly from tail inward."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    base = vm.addr("all_defined_enemies")
    # Repeatedly shoot slot 1 (right behind the head at X=30, Y=92);
    # damage must always route to the farthest active tail (5 -> 4 -> 3 -> 2 -> 1).
    for expected_tail in (5, 4, 3, 2, 1):
        assert vm.read_u8(vm.addr("snake_tail_slot")) == expected_tail
        _spawn_player_bullet_at(vm, x=30, y=92, dmg=50)
        vm.call("enemies_bullet_collision_asm")

        assert vm.read_u8(base + expected_tail * 5) == 0  # tail destroyed
        if expected_tail > 1:
            new_tail = expected_tail - 1
            assert vm.read_u8(vm.addr("snake_tail_slot")) == new_tail
            assert vm.read_u8(base + new_tail * 5) == 1
            # Sprite pointer (big-endian in all_defined_enemies: +1 hi, +2 lo) == SNAKE_SPRITE_TAIL (0x80A0)
            spr_hi = vm.read_u8(base + new_tail * 5 + 1)
            spr_lo = vm.read_u8(base + new_tail * 5 + 2)
            assert (spr_hi << 8) | spr_lo == 0x9DA0

    # When slot 1 dies, Head (slot 0) must die too
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 0
    assert vm.read_u8(base) == 0
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0


def test_snake_movement_keeps_bounds_and_drags_body(vm: TradAmsVM) -> None:
    """Verify Snake head stays inside room bounds and drags body segments along its path."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    head_pos = _enemy_pos_addr(vm, 0)
    start_x = vm.read_u8(head_pos)
    start_y = vm.read_u8(head_pos + 3)

    for _ in range(20):
        vm.call("snake_head_state_machine")

    end_x = vm.read_u8(head_pos)
    end_y = vm.read_u8(head_pos + 3)
    assert (end_x, end_y) != (start_x, start_y)

    for slot in range(6):
        pos = _enemy_pos_addr(vm, slot)
        x = vm.read_u8(pos)
        y = vm.read_u8(pos + 3)
        assert 6 <= x <= 66
        assert 44 <= y <= 160


def test_mine_explode_damage_on_snake_head_and_body(vm: TradAmsVM) -> None:
    """Verify mine blasts damage Snake segments appropriately."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    vm.call("get_enemy_skills", bc=0)
    head_hp_before = vm.read_u8(vm.cpu.hl + 2)
    vm.call("get_enemy_skills", bc=5)
    tail_hp_before = vm.read_u8(vm.cpu.hl + 2)

    # Mine at Head (36, 92) must be absorbed (Head immune)
    mine_ent = 0x9000
    vm.write_entity(mine_ent, x=36, w=4, y=92, h=12)
    vm.call("mine_explode_damage_asm", iy=mine_ent)
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == head_hp_before

    # Mine at Body tail (6, 92) overlaps tail segments -> routes 8 dmg per hit to snake_tail_slot
    vm.write_entity(mine_ent, x=6, w=4, y=92, h=12)
    vm.call("mine_explode_damage_asm", iy=mine_ent)
    assert tail_hp_before == 12
    assert vm.read_u8(vm.addr("snake_tail_slot")) < 5
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 1


def test_snake_never_piles_up_on_wall(vm: TradAmsVM) -> None:
    """Verify Snake turns cleanly at walls without piling body segments onto the same tile."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    # Bait Snake into left wall: head near X=6 moving LEFT, player pinned at X=6
    head_pos = _enemy_pos_addr(vm, 0)
    vm.write_entity(head_pos, x=8, w=6, y=92, h=16, lx=8, ly=92)
    vm.write_u8(vm.addr("snake_dir"), 3)  # LEFT
    vm.write_entity(vm.addr("player_position"), x=6, w=4, y=92, h=16)

    for _ in range(40):
        vm.call("snake_head_state_machine")

    positions = set()
    for slot in range(6):
        pos = _enemy_pos_addr(vm, slot)
        x = vm.read_u8(pos)
        y = vm.read_u8(pos + 3)
        assert 6 <= x <= 66
        assert 44 <= y <= 160
        positions.add((x, y))

    # Segments must stay spread out (never collapsed onto one coordinate)
    assert len(positions) >= 4


def test_snake_self_eat_easter_egg_instakills(vm: TradAmsVM) -> None:
    """Verify Snake self-collision triggers the instant-kill easter egg."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    # Arrange trail so slot 3 sits at (38, 92) and head steps right from (36, 92) into (38, 92)
    trail_head = vm.read_u8(vm.addr("snake_trail_head"))
    # In snake_head_state_machine, trail_head increments by 1 before reading slot 3,
    # so write (38, 92) at (trail_head - 9) & 0x1F.
    target_idx = (trail_head - 9) & 0x1F
    vm.write_u8(vm.addr("snake_trail_x") + target_idx, 38)
    vm.write_u8(vm.addr("snake_trail_y") + target_idx, 92)
    vm.write_u8(vm.addr("snake_dir"), 2)  # RIGHT
    vm.write_u8(vm.addr("snake_turn_timer"), 10)

    vm.call("snake_head_state_machine")

    assert vm.read_u8(vm.addr("snake_self_eat_triggered")) == 1
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 0
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0


def test_snake_self_eat_message_encoding_and_vram(vm: TradAmsVM) -> None:
    """Verify MSG_SNAKE_SELF_EAT uses 99-terminated CharSet indices and renders cleanly on row 2."""
    expected_msg = [19, 14, 1, 11, 5, 0, 19, 5, 12, 6, 0, 5, 1, 20, 99]
    msg_addr = vm.addr("MSG_SNAKE_SELF_EAT")
    raw_msg = list(vm.read_bytes(msg_addr, len(expected_msg)))
    assert raw_msg == expected_msg
    assert raw_msg[-1] == 99
    assert all(b == 0 or 1 <= b <= 39 for b in raw_msg[:-1])

    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    # Seed sentinels adjacent to the clearable row-2 banner band (Y=12..17, X=2..77)
    for x in range(80):
        vm.write_u8(vm.cpc_vram_addr(x, 11), 0xAA)
        vm.write_u8(vm.cpc_vram_addr(x, 18), 0xAA)
    for y in range(12, 18):
        for x in (0, 1, 78, 79):
            vm.write_u8(vm.cpc_vram_addr(x, y), 0xAA)

    row2_banner_addrs = {
        vm.cpc_vram_addr(x, y)
        for y in range(12, 18)
        for x in range(2, 78)
    }
    vram_before = vm.read_bytes(0xC000, 0x4000)

    # Arrange trail so slot 3 sits at (38, 92) and head steps right into it
    trail_head = vm.read_u8(vm.addr("snake_trail_head"))
    target_idx = (trail_head - 9) & 0x1F
    vm.write_u8(vm.addr("snake_trail_x") + target_idx, 38)
    vm.write_u8(vm.addr("snake_trail_y") + target_idx, 92)
    vm.write_u8(vm.addr("snake_dir"), 2)  # RIGHT
    vm.write_u8(vm.addr("snake_turn_timer"), 10)

    vm.call("snake_head_state_machine")

    assert vm.read_u8(vm.addr("snake_self_eat_triggered")) == 1
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    # 14-char message centered at X = (80 - 14) // 2 = 33, advancing X to 33 + 14 = 47 at Y = 12
    assert vm.read_u8(vm.addr("Sentences_values")) == 47
    assert vm.read_u8(vm.addr("Sentences_values") + 1) == 12

    # Banner pixels appear strictly inside X=33..46, Y=12..17
    assert vm.read_box_nonzero_count(33, 12, 14, 6) > 0
    assert vm.read_box_nonzero_count(2, 12, 31, 6) == 0
    assert vm.read_box_nonzero_count(47, 12, 31, 6) == 0

    # All VRAM outside the row-2 banner band must be completely untouched
    vram_after = vm.read_bytes(0xC000, 0x4000)
    corrupted = [
        (0xC000 + offset, b0, b1)
        for offset, (b0, b1) in enumerate(zip(vram_before, vram_after))
        if b0 != b1 and (0xC000 + offset) not in row2_banner_addrs
    ]
    assert corrupted == [], f"Unexpected VRAM writes outside row 2: {corrupted[:8]}"

    # Direct clear erases the banner and resets timer
    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_box_nonzero_count(2, 12, 76, 6) == 0

    # Timed auto-clear via hud_update_msg_asm clears cleanly after 50 ticks
    vm.call("hud_show_msg_asm", hl=msg_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_box_nonzero_count(33, 12, 14, 6) > 0
    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_box_nonzero_count(2, 12, 76, 6) == 0


def test_snake_reset_and_partial_tail_damage_flashes(vm: TradAmsVM) -> None:
    """Verify Snake reset restores initial state and partial tail hits trigger flash feedback."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("snake_tail_slot"), 2)
    vm.write_u8(vm.addr("snake_self_eat_triggered"), 1)
    vm.call("snake_reset_asm")
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 5
    assert vm.read_u8(vm.addr("snake_self_eat_triggered")) == 0
    assert vm.read_u8(vm.addr("snake_trail_head")) == 16

    vm.call("snake_body_state_machine")  # no-op, must not crash
    vm.call("get_enemy_skills", bc=5)
    hp_before = vm.read_u8(vm.cpu.hl + 2)
    vm.call("snake_damage_tail_asm", a=3)
    vm.call("get_enemy_skills", bc=5)
    assert vm.read_u8(vm.cpu.hl + 2) == hp_before - 3
    assert vm.read_u8(vm.addr("enemy_hit_flash") + 5) == 10
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 5


def test_snake_draw_fast_path_tstate_budget(vm: TradAmsVM) -> None:
    """Verify Snake draw routine stays within the frame T-state budget."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=150, h=16)

    vm.call("snake_head_state_machine")
    t_clean = vm.call("clean_moved_enemies_asm")
    t_draw = vm.call("draw_all_enemies_asm")
    assert t_draw < 65_000
    assert t_clean < 50_000


def test_snake_accelerates_as_segments_are_destroyed(vm: TradAmsVM) -> None:
    """Verify Snake movement cadence accelerates as body segments are destroyed."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")
    assert vm.read_u8(vm.addr("snake_move_cd")) == 1

    # Full length (5 segments) at Lv 3 -> cooldown reloads to 5
    vm.call("snake_head_state_machine")
    assert vm.read_u8(vm.addr("snake_move_cd")) == 5

    # Lose 3 segments -> cooldown shrinks to 2 (faster as it shrinks)
    vm.write_u8(vm.addr("snake_tail_slot"), 2)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    vm.call("snake_head_state_machine")
    assert vm.read_u8(vm.addr("snake_move_cd")) == 2

    # High-level bonus (Lv 12 >= 9) -> cooldown is 1 tick faster (5 -> 4)
    vm.write_u8(vm.addr("actual_level"), 12)
    vm.write_u8(vm.addr("snake_tail_slot"), 5)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    vm.call("snake_head_state_machine")
    assert vm.read_u8(vm.addr("snake_move_cd")) == 4


def test_snake_head_zero_vram_corruption_over_400_frames(vm: TradAmsVM) -> None:
    """Verify Snake head sprite rotation/redraw leaves zero VRAM corruption over 400 frames."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=160, h=16, lx=36, ly=160)
    vm.call("set_snake_boss_asm")
    vm.call("rebuild_active_enemies_asm")
    head_spr = vm.read_bytes(vm.addr("SNAKE_SPRITE_HEAD"), 96)

    for _ in range(400):
        vm.call("enemies_update_asm")
        vm.call("clean_moved_enemies_asm")
        vm.call("draw_all_enemies_asm")
        if vm.read_u8(vm.addr("all_defined_enemies")) == 0:
            break
        vm.call("get_enemy_position", bc=0)
        hx, hw, _, hy, hh, _ = vm.read_bytes(vm.cpu.hl, 6)
        for yy in range(hh):
            row = vm.read_bytes(vm.cpc_vram_addr(hx, hy + yy), hw)
            exp = head_spr[yy * hw : (yy + 1) * hw]
            for a, b in zip(row, exp):
                for s in (3, 2, 1, 0):
                    pm = (1 << (s + 4)) | (1 << s)
                    if (b & pm) != 0:
                        assert (a & pm) == (b & pm)


def test_snake_self_eat_in_enemies_update_skips_dead_slots(vm: TradAmsVM) -> None:
    """Verify Snake self-eat inside enemies_update_asm deactivates slots 0..5, skips dead body slots, and compacts list."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    # Arrange trail so slot 3 sits at (38, 92) and head steps right into it
    trail_head = vm.read_u8(vm.addr("snake_trail_head"))
    target_idx = (trail_head - 9) & 0x1F
    vm.write_u8(vm.addr("snake_trail_x") + target_idx, 38)
    vm.write_u8(vm.addr("snake_trail_y") + target_idx, 92)
    vm.write_u8(vm.addr("snake_dir"), 2)  # RIGHT
    vm.write_u8(vm.addr("snake_turn_timer"), 10)
    vm.write_u8(vm.addr("snake_move_cd"), 1)

    # Ensure slot 0 runs on this enemies_update_asm tick ((3+1 + 0) & 3 == 0)
    vm.write_u8(vm.addr("enemy_ai_tick"), 3)
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)

    # Sentinel timers on body slots 1..5: must stay untouched if dead slots are skipped
    for slot in range(1, 6):
        vm.write_u8(vm.addr("enemy_hit_flash") + slot, 7)
        vm.write_u8(vm.addr("enemy_spawn_grace") + slot, 7)

    vm.call("enemies_update_asm")

    assert vm.read_u8(vm.addr("snake_self_eat_triggered")) == 1
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 0
    base = vm.addr("all_defined_enemies")
    for slot in range(6):
        assert vm.read_u8(base + slot * 5) == 0
    for slot in range(1, 6):
        assert vm.read_u8(vm.addr("enemy_hit_flash") + slot) == 7
        assert vm.read_u8(vm.addr("enemy_spawn_grace") + slot) == 7
    assert vm.read_u8(vm.addr("active_enemy_count")) == 0
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert vm.read_u8(vm.addr("sfx_active")) == 2


def test_snake_body_bullet_hits_play_sfx_and_compact_active_list(vm: TradAmsVM) -> None:
    """Verify ENEMY_SNAKE_BODY bullet hits play SFX 5 on hit, SFX 2 on kill, and compact active_enemy_list on exit."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("audio_muted"), 0)

    # Non-lethal hit -> SFX ID 5, list unchanged (6 active)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    _spawn_player_bullet_at(vm, x=30, y=92, dmg=3)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 5
    assert vm.read_u8(vm.addr("active_enemy_count")) == 6
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0

    # Segment kills (5 -> 4 -> 3 -> 2) and final segment + head kill (1 -> 0) -> SFX ID 2 + compacted list
    for expected_tail in (5, 4, 3, 2, 1):
        vm.write_u8(vm.addr("sfx_active"), 0)
        vm.write_u8(vm.addr("sfx_prio"), 0)
        _spawn_player_bullet_at(vm, x=30, y=92, dmg=50)
        vm.call("enemies_bullet_collision_asm")
        assert vm.read_u8(vm.addr("sfx_active")) == 2
        assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
        expected_count = expected_tail if expected_tail > 1 else 0
        assert vm.read_u8(vm.addr("active_enemy_count")) == expected_count
        if expected_count > 0:
            assert list(vm.read_bytes(vm.addr("active_enemy_list"), expected_count)) == list(
                range(expected_count)
            )


def test_snake_body_mine_hits_play_hit_and_kill_sfx(vm: TradAmsVM) -> None:
    """Verify mine hits on ENEMY_SNAKE_BODY play SFX 5 on non-lethal damage and SFX 2 on kill."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("audio_muted"), 0)

    # Leave only head (slot 0) and slot 1 (at X=30, Y=92, HP=12) so a single mine blast hits once
    base = vm.addr("all_defined_enemies")
    for slot in range(2, 6):
        vm.write_u8(base + slot * 5, 0)
    vm.write_u8(vm.addr("snake_tail_slot"), 1)
    vm.call("rebuild_active_enemies_asm")

    mine_ent = 0x9600
    vm.write_entity(mine_ent, x=30, w=4, y=92, h=12)

    # First blast: 12 - 8 = 4 HP (non-lethal) -> SFX ID 5
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.call("mine_explode_damage_asm", iy=mine_ent)
    assert vm.read_u8(vm.addr("sfx_active")) == 5
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 1

    # Second blast: 4 - 8 <= 0 (lethal, kills head too) -> SFX ID 2
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.call("mine_explode_damage_asm", iy=mine_ent)
    assert vm.read_u8(vm.addr("sfx_active")) == 2
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 0
    assert vm.read_u8(base) == 0


def test_mine_explode_skips_killed_snake_tail_and_compacts_active_list(vm: TradAmsVM) -> None:
    """Verify mine_explode_damage_asm skips slots killed mid-blast and rebuilds active_enemy_list on exit."""
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    # Initial Lv 3 Snake: slots 1..5 at X=30, 24, 18, 12, 6 (Y=92), each with HP=12 (snake_total_hp=60).
    # Mine at (12, 92) overlaps slots 3 (X=18), 4 (X=12), and 5 (X=6):
    # - Slot 3 deals 8 dmg to tail slot 5 (12 -> 4 HP)
    # - Slot 4 deals 8 dmg to tail slot 5 (4 -> 0 HP, kills slot 5, promotes slot 4 to tail, sets dirty)
    # - Slot 5 is now inactive and must be skipped (0 phantom dmg to slot 4)
    base = vm.addr("all_defined_enemies")
    assert vm.read_u8(vm.addr("snake_total_hp")) == 60
    assert vm.read_u8(_enemy_skills_addr(vm, 4) + 2) == 12
    assert vm.read_u8(_enemy_skills_addr(vm, 5) + 2) == 12

    mine_ent = 0x9600
    vm.write_entity(mine_ent, x=12, w=4, y=92, h=12)
    vm.call("mine_explode_damage_asm", iy=mine_ent)

    assert vm.read_u8(base + 5 * 5) == 0
    assert vm.read_u8(_enemy_skills_addr(vm, 5) + 2) == 0
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 4
    assert vm.read_u8(_enemy_skills_addr(vm, 4) + 2) == 12
    assert vm.read_u8(vm.addr("snake_total_hp")) == 48
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert vm.read_u8(vm.addr("active_enemy_count")) == 5
    assert list(vm.read_bytes(vm.addr("active_enemy_list"), 5)) == [0, 1, 2, 3, 4]

    # Edge case: killing the final body segment (slot 1) also deactivates head (slot 0) and clears active_enemy_count.
    for slot in range(2, 5):
        vm.write_u8(base + slot * 5, 0)
    vm.write_u8(vm.addr("snake_tail_slot"), 1)
    vm.write_u8(_enemy_skills_addr(vm, 1) + 2, 4)
    vm.write_u8(vm.addr("snake_total_hp"), 4)
    vm.call("rebuild_active_enemies_asm")

    vm.write_entity(mine_ent, x=30, w=4, y=92, h=12)
    vm.call("mine_explode_damage_asm", iy=mine_ent)

    assert vm.read_u8(vm.addr("snake_tail_slot")) == 0
    assert vm.read_u8(base + 0 * 5) == 0
    assert vm.read_u8(base + 1 * 5) == 0
    assert vm.read_u8(vm.addr("snake_total_hp")) == 0
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert vm.read_u8(vm.addr("active_enemy_count")) == 0


def test_snake_interior_erasure_vram_integrity_over_400_frames(vm: TradAmsVM) -> None:
    """Verify interior Snake body VRAM-only erasure leaves zero ghost pixels and keeps player & mine sprites intact over 400 frames."""
    vm.call("init_mask_lut_asm")
    vm.call("init_core_sprites_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.write_u8(vm.addr("actual_level"), 15)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM

    # Place player and an active player mine directly along the Snake's movement path
    px, py = 40, 92
    mx, my = 24, 92
    vm.write_entity(vm.addr("player_position"), x=px, w=4, y=py, h=16, lx=px, ly=py)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    mines_addr = vm.addr("player_mines")
    # [active=1, dirty=1, x, w=2, lx, y, h=8, ly]
    vm.write_bytes(mines_addr, [1, 1, mx, 2, mx, my, 8, my])
    vm.write_u8(vm.addr("player_mines_active"), 1)

    vm.call("set_snake_boss_asm")
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("floor_heal_needed"), 0)

    # Clear playfield VRAM and draw initial player + mine + Snake
    vm.erase_box_vram(4, 36, 72, 148)
    vm.call("draw_player_asm")
    # Capture expected player sprite bytes at (px, py) from a clean render
    player_ref_vram = vm.read_box_vram(px, py, 4, 16)
    assert any(any(row) for row in player_ref_vram)
    vm.call("draw_player_mines_asm")
    vm.call("draw_all_enemies_asm")
    vm.call("redraw_player_if_enemy_overlap_asm")

    mine_spr = vm.read_bytes(vm.addr("TradamsMina_0"), 16)

    saw_player_overlap = False
    saw_mine_overlap = False

    def _overlaps(ax: int, aw: int, ay: int, ah: int, bx: int, bw: int, by: int, bh: int) -> bool:
        return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by

    for _ in range(400):
        # Keep player stationary and non-blinking, and keep mine active
        vm.write_u8(vm.addr("player_damage_cooldown"), 0)
        vm.write_u8(mines_addr + 0, 1)

        vm.call("enemies_update_asm")
        vm.call("draw_player_mines_asm")

        # Active mine sprite must be intact (healed by draw_player_mines_asm if uncovered)
        if vm.read_u8(vm.addr("all_defined_enemies")) != 0:
            tail_slot_pre = vm.read_u8(vm.addr("snake_tail_slot"))
            mine_covered_pre = False
            for slot in range(tail_slot_pre + 1):
                pos = _enemy_pos_addr(vm, slot)
                _, ew, lx, _, eh, ly = vm.read_bytes(pos, 6)
                if _overlaps(lx, ew, ly, eh, mx, 2, my, 8):
                    mine_covered_pre = True
                    break
            if not mine_covered_pre:
                for yy in range(8):
                    row = vm.read_bytes(vm.cpc_vram_addr(mx, my + yy), 2)
                    exp = mine_spr[yy * 2 : (yy + 1) * 2]
                    for a, b in zip(row, exp):
                        for s in (3, 2, 1, 0):
                            pm = (1 << (s + 4)) | (1 << s)
                            if (b & pm) != 0:
                                assert (a & pm) == (b & pm), "Mine sprite pixel corrupted by Snake erasure"

        vm.call("clean_moved_enemies_asm")
        vm.call("draw_all_enemies_asm")
        vm.call("draw_front_mines_asm")
        vm.call("redraw_player_if_enemy_overlap_asm")

        if vm.read_u8(vm.addr("all_defined_enemies")) == 0:
            break

        # Collect all active rects (Snake segments + player + mine)
        active_rects: list[tuple[int, int, int, int]] = [(px, 4, py, 16), (mx, 2, my, 8)]
        tail_slot = vm.read_u8(vm.addr("snake_tail_slot"))
        for slot in range(tail_slot + 1):
            pos = _enemy_pos_addr(vm, slot)
            ex, ew, _, ey, eh, _ = vm.read_bytes(pos, 6)
            active_rects.append((ex, ew, ey, eh))
            if 1 <= slot < tail_slot:
                if _overlaps(ex, ew, ey, eh, px, 4, py, 16):
                    saw_player_overlap = True
                if _overlaps(ex, ew, ey, eh, mx, 2, my, 8):
                    saw_mine_overlap = True

        # 1. Player sprite must remain intact (no black cutouts from interior erasures)
        for yy in range(16):
            row = vm.read_bytes(vm.cpc_vram_addr(px, py + yy), 4)
            exp = player_ref_vram[yy]
            for a, b in zip(row, exp):
                for s in (3, 2, 1, 0):
                    pm = (1 << (s + 4)) | (1 << s)
                    if (b & pm) != 0:
                        assert (a & pm) == (b & pm), "Player sprite pixel corrupted by Snake erasure"

    # 3. Verify zero ghost pixels remain in the playfield outside active rects
    occupied: set[tuple[int, int]] = set()
    for rx, rw, ry, rh in active_rects:
        for yy in range(ry, ry + rh):
            for xx in range(rx, rx + rw):
                occupied.add((xx, yy))

    ghosts = []
    for yy in range(44, 176):
        row = vm.read_bytes(vm.cpc_vram_addr(6, yy), 66)
        for dx, val in enumerate(row):
            if val != 0 and (6 + dx, yy) not in occupied:
                ghosts.append((6 + dx, yy, val))
    assert ghosts == [], f"Found {len(ghosts)} ghost pixels in playfield: {ghosts[:8]}"
    assert saw_player_overlap, "Expected Snake interior segments to overlap player during 400-frame run"
    assert saw_mine_overlap, "Expected Snake interior segments to overlap mine during 400-frame run"


def test_snake_blocked_turn_fallback_order(vm: TradAmsVM) -> None:
    """Verify _spd_search_safe preserves ascending 0..3 fallback tie-breaking in Pass 1 and Pass 2."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)

    # Case 1 (Pass 1 fallback): head at (36, 92) moving LEFT (3).
    # Player at (60, 44) -> p1=UP(1), p2=RIGHT(2) (opposite to LEFT).
    # Place slot 2 at (36, 78): |dy|=10<12 for UP(36,88), but >=14 for DOWN(36,96) and LEFT(34,92).
    # Remaining safe-and-free dirs are DOWN(0) and LEFT(3) -> ascending 0..3 picks DOWN(0).
    vm.call("set_snake_boss_asm")
    head = vm.addr("all_enemy_position")
    vm.write_entity(head, x=36, w=6, y=92, h=16, lx=36, ly=92)
    vm.write_entity(head + 2 * 6, x=36, w=4, y=78, h=16, lx=36, ly=78)
    for slot in (3, 4, 5):
        vm.write_entity(head + slot * 6, x=10, w=4, y=150, h=16, lx=10, ly=150)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=44, h=16)
    vm.write_u8(vm.addr("snake_dir"), 3)  # LEFT
    vm.write_u8(vm.addr("snake_turn_timer"), 0)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    vm.call("snake_head_state_machine")
    assert vm.read_u8(vm.addr("snake_dir")) == 0  # DOWN

    # Case 2 (Pass 1 fallback skipping p1, p2, and body-blocked 0):
    # Same setup, plus slot 3 at (36, 106) blocking DOWN(36,96) (|dy|=10) while leaving LEFT(34,92) free (|dy|=14).
    vm.call("set_snake_boss_asm")
    vm.write_entity(head, x=36, w=6, y=92, h=16, lx=36, ly=92)
    vm.write_entity(head + 2 * 6, x=36, w=4, y=78, h=16, lx=36, ly=78)
    vm.write_entity(head + 3 * 6, x=36, w=4, y=106, h=16, lx=36, ly=106)
    for slot in (4, 5):
        vm.write_entity(head + slot * 6, x=10, w=4, y=150, h=16, lx=10, ly=150)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=44, h=16)
    vm.write_u8(vm.addr("snake_dir"), 3)  # LEFT
    vm.write_u8(vm.addr("snake_turn_timer"), 0)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    vm.call("snake_head_state_machine")
    assert vm.read_u8(vm.addr("snake_dir")) == 3  # LEFT

    # Case 3 (Pass 2 valid-only fallback when all safe-and-free dirs are blocked):
    # Head at top-left corner (6, 44) moving UP (1) -> DOWN(0) is opposite, UP(1) & LEFT(3) wall-blocked.
    # Player at (6, 44) -> p1=DOWN(0) (opposite), p2=RIGHT(2).
    # Instead place player at (4, 40) so p1=UP(1) (wall) and p2=LEFT(3) (wall), and block RIGHT(2) with body at (8, 44).
    # Pass 1 fails all 4; Pass 2 skips p1=1 & p2=3, rejects 0 (opposite), picks 2 (RIGHT).
    vm.call("set_snake_boss_asm")
    vm.write_entity(head, x=6, w=6, y=44, h=16, lx=6, ly=44)
    vm.write_entity(head + 2 * 6, x=8, w=4, y=44, h=16, lx=8, ly=44)
    for slot in (3, 4, 5):
        vm.write_entity(head + slot * 6, x=50, w=4, y=150, h=16, lx=50, ly=150)
    vm.write_entity(vm.addr("player_position"), x=4, w=4, y=40, h=16)
    vm.write_u8(vm.addr("snake_dir"), 1)  # UP
    vm.write_u8(vm.addr("snake_turn_timer"), 0)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    vm.call("snake_head_state_machine")
    assert vm.read_u8(vm.addr("snake_dir")) == 2  # RIGHT


def test_snake_segment_dragging_across_tail_counts_0_to_5(vm: TradAmsVM) -> None:
    """Verify _shs_body_loop drags exact trail coordinates for tail counts 0..5 and handles wrap-around."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)

    head = vm.addr("all_enemy_position")
    trail_x_addr = vm.addr("snake_trail_x")
    trail_y_addr = vm.addr("snake_trail_y")

    for tail_slot in range(6):
        vm.call("set_snake_boss_asm")
        vm.write_u8(vm.addr("snake_tail_slot"), tail_slot)
        # Seed unique non-colliding trail coordinates far from head (38, 92)
        for idx in range(32):
            vm.write_u8(trail_x_addr + idx, 10 + (idx % 10) * 2)
            vm.write_u8(trail_y_addr + idx, 130 + (idx // 10) * 4)
        # Exercise ring-buffer wrap when tail_slot is even (head=0 wraps to 31, 28, 25...)
        init_trail_head = 0 if (tail_slot % 2 == 0) else 16
        vm.write_u8(vm.addr("snake_trail_head"), init_trail_head)

        # Write sentinel positions into body slots 1..5
        for slot in range(1, 6):
            vm.write_entity(head + slot * 6, x=0x55, w=4, y=0xAA, h=16, lx=0x55, ly=0xAA)

        vm.write_u8(vm.addr("snake_dir"), 2)  # RIGHT
        vm.write_u8(vm.addr("snake_turn_timer"), 10)
        vm.write_u8(vm.addr("snake_move_cd"), 1)
        vm.call("snake_head_state_machine")

        assert vm.read_u8(head) == 38
        assert vm.read_u8(head + 3) == 92
        new_trail_head = (init_trail_head + 1) & 0x1F
        assert vm.read_u8(vm.addr("snake_trail_head")) == new_trail_head

        for slot in range(1, tail_slot + 1):
            t_idx = (new_trail_head - 1 - slot * 3) & 0x1F
            exp_x = vm.read_u8(trail_x_addr + t_idx)
            exp_y = vm.read_u8(trail_y_addr + t_idx)
            assert vm.read_u8(head + slot * 6) == exp_x
            assert vm.read_u8(head + slot * 6 + 3) == exp_y

        for slot in range(tail_slot + 1, 6):
            assert vm.read_u8(head + slot * 6) == 0x55
            assert vm.read_u8(head + slot * 6 + 3) == 0xAA


def test_snake_self_eat_boundaries_and_short_tail_guard(vm: TradAmsVM) -> None:
    """Verify _snake_check_self_eat hitbox boundaries, slot 2..tail coverage, and tail<2 guard."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)

    head = vm.addr("all_enemy_position")
    trail_x_addr = vm.addr("snake_trail_x")
    trail_y_addr = vm.addr("snake_trail_y")

    def _run_step(tail_slot: int, target_slot: int, seg_x: int, seg_y: int) -> int:
        vm.call("set_snake_boss_asm")
        vm.write_u8(vm.addr("snake_tail_slot"), tail_slot)
        # Keep all trail entries far from head (38, 92)
        for idx in range(32):
            vm.write_u8(trail_x_addr + idx, 10)
            vm.write_u8(trail_y_addr + idx, 150)
        # Also set stale slot 2 position directly for tail<2 guard checks
        vm.write_entity(head + 2 * 6, x=seg_x, w=4, y=seg_y, h=16, lx=seg_x, ly=seg_y)
        trail_head = vm.read_u8(vm.addr("snake_trail_head"))
        if target_slot >= 1:
            t_idx = (trail_head - target_slot * 3) & 0x1F
            vm.write_u8(trail_x_addr + t_idx, seg_x)
            vm.write_u8(trail_y_addr + t_idx, seg_y)
        vm.write_u8(vm.addr("snake_dir"), 2)  # RIGHT -> head moves (36, 92) -> (38, 92)
        vm.write_u8(vm.addr("snake_turn_timer"), 10)
        vm.write_u8(vm.addr("snake_move_cd"), 1)
        vm.call("snake_head_state_machine")
        return vm.read_u8(vm.addr("snake_self_eat_triggered"))

    # tail=0 and tail=1 must never trigger self-eat even with stale slot 2 at (38, 92)
    assert _run_step(tail_slot=0, target_slot=0, seg_x=38, seg_y=92) == 0
    assert _run_step(tail_slot=1, target_slot=1, seg_x=38, seg_y=92) == 0

    # Exact hitbox boundaries: |dx| < 4 and |dy| < 12 triggers; |dx| == 4 or |dy| == 12 does not
    assert _run_step(tail_slot=2, target_slot=2, seg_x=38 + 3, seg_y=92 + 11) == 1
    assert _run_step(tail_slot=5, target_slot=5, seg_x=38 - 3, seg_y=92 - 11) == 1
    assert _run_step(tail_slot=5, target_slot=5, seg_x=38 + 4, seg_y=92) == 0
    assert _run_step(tail_slot=5, target_slot=5, seg_x=38, seg_y=92 + 12) == 0


def test_snake_head_state_machine_tstate_budget(vm: TradAmsVM) -> None:
    """Verify snake_head_state_machine T-state cost stays well below pre-optimization baselines."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 15)

    # 1. Straight step (no turn) with 5 body segments (pre-opt baseline: 3,086 T)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("snake_turn_timer"), 10)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    t_straight = vm.call("snake_head_state_machine")
    assert t_straight < 2_400, f"Straight step regressed to {t_straight} T"

    # 2. Open turn with 5 body segments (pre-opt baseline: 4,411 T)
    vm.call("set_snake_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=92, h=16)
    vm.write_u8(vm.addr("snake_turn_timer"), 0)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    t_turn_open = vm.call("snake_head_state_machine")
    assert t_turn_open < 3_400, f"Open turn regressed to {t_turn_open} T"

    # 3. Blocked turn falling back across Pass 1 + Pass 2 (pre-opt baseline: 5,924 T)
    vm.call("set_snake_boss_asm")
    head = vm.addr("all_enemy_position")
    vm.write_entity(head, x=66, w=6, y=44, h=16, lx=66, ly=44)
    for slot, (bx, by) in [(2, (64, 44)), (3, (66, 48)), (4, (64, 48)), (5, (62, 44))]:
        vm.write_entity(head + slot * 6, x=bx, w=4, y=by, h=16, lx=bx, ly=by)
    vm.write_entity(vm.addr("player_position"), x=66, w=4, y=44, h=16)
    vm.write_u8(vm.addr("snake_dir"), 1)
    vm.write_u8(vm.addr("snake_turn_timer"), 0)
    vm.write_u8(vm.addr("snake_move_cd"), 1)
    t_turn_blocked = vm.call("snake_head_state_machine")
    assert t_turn_blocked < 4_900, f"Blocked turn regressed to {t_turn_blocked} T"


def test_snake_head_masking_gated_on_aabb_overlap(vm: TradAmsVM) -> None:
    """Verify ENEMY_SNAKE_HEAD uses fast unmasked draw on disjoint horizontal steps and masked draw on overlap."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 15)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_snake_boss_asm")
    vm.call("rebuild_active_enemies_asm")
    vm.erase_box_vram(4, 36, 72, 148)

    head = vm.addr("all_enemy_position")

    # 1. Disjoint horizontal step (Head [38,44) vs Slot 1 [32,36), overlapping center emblem):
    #    Head takes _cme_fast_draw and Slot 1 does NOT re-dirty Slot 0.
    vm.write_entity(head, x=38, w=6, y=92, h=16, lx=36, ly=92)
    vm.write_entity(head + 6, x=32, w=4, y=92, h=16, lx=30, ly=92)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("enemy_masked_draw_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0
    assert (vm.read_u8(vm.addr("enemy_masked_draw_mask")) & 0x01) == 0
    assert vm.call("draw_all_enemies_asm") < 200

    # Direct draw_all_enemies_asm on disjoint Head uses unmasked _dsa_6 (~6.4k T vs ~9.5k+ T masked)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("enemy_masked_draw_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_disjoint_draw = vm.call("draw_all_enemies_asm")
    assert t_disjoint_draw < 7_200, f"Disjoint Snake Head draw was masked: {t_disjoint_draw}T"

    # 2. Overlapping vertical/turn step (Head [36,42)x[88,104) overlaps Slot 1 [36,40)x[96,112)):
    #    Head defers to masked draw in draw_all_enemies_asm.
    vm.write_entity(head, x=36, w=6, y=88, h=16, lx=36, ly=92)
    vm.write_entity(head + 6, x=36, w=4, y=96, h=16, lx=36, ly=100)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("enemy_masked_draw_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("enemy_masked_draw_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    t_overlap_draw = vm.call("draw_all_enemies_asm")
    assert t_overlap_draw > t_disjoint_draw + 1_800, (
        f"Overlapping Snake Head draw was not masked: {t_overlap_draw}T vs disjoint {t_disjoint_draw}T"
    )

    # 3. Stationary Head + Slot 1 moving into AABB overlap: Slot 1 dirties Slot 0 for masked redraw.
    vm.write_entity(head, x=36, w=6, y=88, h=16, lx=36, ly=88)
    vm.write_entity(head + 6, x=36, w=4, y=96, h=16, lx=36, ly=100)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("enemy_masked_draw_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    t_re_dirty_draw = vm.call("draw_all_enemies_asm")
    assert t_re_dirty_draw > t_disjoint_draw + 2_500, (
        f"Slot 1->0 overlapping redraw was not masked: {t_re_dirty_draw}T vs disjoint {t_disjoint_draw}T"
    )


def _setup_snake_interior_head_pass(
    vm: TradAmsVM,
    head_xy: tuple[int, int],
    head_lxy: tuple[int, int],
    slot3_xy: tuple[int, int],
    slot3_lxy: tuple[int, int],
) -> None:
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 15)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_snake_boss_asm")
    vm.call("rebuild_active_enemies_asm")
    vm.erase_box_vram(4, 36, 72, 148)

    # Keep player and non-test Snake segments stationary and disjoint
    vm.write_entity(vm.addr("player_position"), x=66, w=4, y=152, h=16, lx=66, ly=152)
    head = vm.addr("all_enemy_position")
    vm.write_entity(head, x=head_xy[0], w=6, y=head_xy[1], h=16, lx=head_lxy[0], ly=head_lxy[1])
    for slot, sx in ((1, 6), (2, 14), (4, 22), (5, 30)):
        vm.write_entity(head + slot * 6, x=sx, w=4, y=152, h=16, lx=sx, ly=152)
    vm.write_entity(
        head + 3 * 6,
        x=slot3_xy[0],
        w=4,
        y=slot3_xy[1],
        h=16,
        lx=slot3_lxy[0],
        ly=slot3_lxy[1],
    )
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("enemy_masked_draw_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)


def _assert_snake_head_vram_intact(vm: TradAmsVM, head_x: int, head_y: int) -> None:
    head_sprite = vm.read_bytes(0x9D00, 96)
    assert any(head_sprite)
    for row in range(16):
        vram_row = vm.read_bytes(vm.cpc_vram_addr(head_x, head_y + row), 6)
        for col in range(6):
            expected = head_sprite[row * 6 + col]
            if expected != 0:
                assert vram_row[col] == expected, (
                    f"Snake Head VRAM byte corrupted at ({head_x + col}, {head_y + row}): "
                    f"got 0x{vram_row[col]:02X}, expected 0x{expected:02X}"
                )


def test_snake_interior_body_horizontal_pass_repairs_head_vram(vm: TradAmsVM) -> None:
    """Verify interior body strip erase overlapping Head on a horizontal pass dirties and repairs slot 0."""
    _setup_snake_interior_head_pass(
        vm,
        head_xy=(16, 92),
        head_lxy=(18, 92),
        slot3_xy=(22, 92),
        slot3_lxy=(20, 92),
    )

    vm.call("clean_moved_enemies_asm")

    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    assert (vm.read_u8(vm.addr("enemy_masked_draw_mask")) & 0x01) == 0

    vm.call("draw_all_enemies_asm")
    _assert_snake_head_vram_intact(vm, 16, 92)


def test_snake_interior_body_vertical_pass_repairs_head_vram(vm: TradAmsVM) -> None:
    """Verify interior body strip erase overlapping Head on a vertical pass dirties and repairs slot 0."""
    _setup_snake_interior_head_pass(
        vm,
        head_xy=(36, 68),
        head_lxy=(36, 72),
        slot3_xy=(36, 84),
        slot3_lxy=(36, 80),
    )

    vm.call("clean_moved_enemies_asm")

    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    assert (vm.read_u8(vm.addr("enemy_masked_draw_mask")) & 0x01) == 0

    vm.call("draw_all_enemies_asm")
    _assert_snake_head_vram_intact(vm, 36, 68)






