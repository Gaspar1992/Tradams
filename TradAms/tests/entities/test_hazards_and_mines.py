"""Tests for enemy bullets, player/enemy mines, solid fuse timing, and blast FX."""

from z80_harness import TradAmsVM


def _expected_merge(screen_byte: int, fill_byte: int) -> int:
    ror4 = ((screen_byte >> 4) | (screen_byte << 4)) & 0xFF
    inv_mask = (~(screen_byte | ror4)) & 0xFF
    return screen_byte | (inv_mask & fill_byte)


def test_enemy_bullet_spawns_moves_and_damages_player(vm: TradAmsVM) -> None:
    """Verify enemy bullets spawn, advance per frame, and deal contact damage to the player."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemy_hazards_asm")

    shooter = 0x9000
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

    miner = 0x9000
    vm.write_entity(miner, x=40, w=4, y=100, h=16)
    vm.call("spawn_enemy_mine_asm", iy=miner)

    hz = vm.addr("enemy_hazards")
    assert vm.read_u8(hz) == 2  # type 2 = enemy mine
    mx, my = vm.read_u8(hz + 4), vm.read_u8(hz + 7)

    ent = 0x9020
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
        assert vm.read_box_nonzero_count(mx, my, 2, 8) > 0, f"player mine vanished at tick {tick}"
    vm.call("update_player_mines_asm")
    assert vm.read_u8(pm) == 0  # explodes on 125th tick

    # 2. Enemy mine spawns with 125-tick fuse and stays solid without blinking across all 124 ticks
    vm.call("reset_enemy_hazards_asm")
    miner = 0x9000
    vm.write_entity(miner, x=20, w=4, y=80, h=16)
    vm.call("spawn_enemy_mine_asm", iy=miner)
    hz = vm.addr("enemy_hazards")
    assert vm.read_u8(hz + 3) == 125
    emx, emy = vm.read_u8(hz + 4), vm.read_u8(hz + 7)
    for tick in range(124):
        vm.call("update_enemy_hazards_asm")
        vm.call("draw_enemy_hazards_asm")
        assert vm.read_u8(hz) == 2
        assert vm.read_box_nonzero_count(emx, emy, 2, 8) > 0, f"enemy mine blinked/vanished at tick {tick}"
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(hz) == 0  # explodes on 125th tick


def test_static_mines_skip_redundant_redraws_and_repaint_on_overlap(vm: TradAmsVM) -> None:
    """Verify static mines skip idle redraws, preserve registers, repaint on overlap, and erase on blast."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.clear_playfield_vram()

    # Spawn 1 player mine at (25, 94) and 1 enemy mine at (40, 100)
    vm.write_entity(vm.addr("player_position"), x=24, w=4, y=90, h=16, lx=24, ly=90)
    vm.call("spawn_player_mine_asm")
    assert vm.read_u8(vm.addr("player_mines_active")) == 1
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0x01

    miner = 0x9000
    vm.write_entity(miner, x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.call("spawn_enemy_mine_asm", iy=miner)
    assert vm.read_u8(vm.addr("enemy_mines_active")) == 1

    # First draw paints both mines and clears dirty flags
    vm.call("draw_player_mines_asm")
    vm.call("draw_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0
    assert vm.read_u8(vm.addr("enemy_hazards") + 1) == 0
    assert vm.read_box_nonzero_count(25, 94, 2, 8) > 0
    assert vm.read_box_nonzero_count(40, 100, 2, 8) > 0

    # Idle second draw skips sprite blits (~28T player mines, ~574T enemy hazards) while pixels stay
    t_pm_idle = vm.call("draw_player_mines_asm")
    t_eh_idle = vm.call("draw_enemy_hazards_asm")
    assert t_pm_idle < 100, f"draw_player_mines_asm not skipped when clean: {t_pm_idle}T"
    assert t_eh_idle < 650, f"draw_enemy_hazards_asm not skipped when clean: {t_eh_idle}T"
    assert vm.read_box_nonzero_count(25, 94, 2, 8) > 0 and vm.read_box_nonzero_count(40, 100, 2, 8) > 0

    # Verify mark_overlap_dirty_entity_asm preserves AF, BC, DE, HL, IX, IY, SP
    probe = 0x7020
    vm.write_entity(probe, x=24, w=4, y=92, h=16, lx=24, ly=92)
    vm.call(
        "mark_overlap_dirty_entity_asm",
        af=0x3C55,
        bc=0x1122,
        de=0x3344,
        hl=probe,
        ix=0x5566,
        iy=0x7788,
    )
    assert vm.cpu.af == 0x3C55
    assert vm.cpu.bc == 0x1122
    assert vm.cpu.de == 0x3344
    assert vm.cpu.hl == probe
    assert vm.cpu.ix == 0x5566
    assert vm.cpu.iy == 0x7788
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0x01
    vm.call("draw_player_mines_asm")

    # Simulate entities erasing across both mines via clean_last_position_entity -> must repaint both!
    vm.write_entity(probe, x=24, w=4, y=92, h=16, lx=24, ly=92)
    vm.call("clean_last_position_entity", hl=probe)
    assert vm.read_box_nonzero_count(25, 94, 2, 8) == 0  # erased by moving entity
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0x01

    vm.write_entity(probe, x=39, w=4, y=98, h=16, lx=39, ly=98)
    vm.call("clean_last_position_entity", hl=probe)
    assert vm.read_box_nonzero_count(40, 100, 2, 8) == 0
    assert vm.read_u8(vm.addr("enemy_hazards") + 1) == 1

    vm.call("draw_player_mines_asm")
    vm.call("draw_enemy_hazards_asm")
    assert vm.read_box_nonzero_count(25, 94, 2, 8) > 0
    assert vm.read_box_nonzero_count(40, 100, 2, 8) > 0

    # Detonate both mines -> active counters drop to 0 and VRAM is erased cleanly
    vm.write_u8(vm.addr("player_mines") + 1, 1)
    vm.call("update_player_mines_asm")
    vm.write_u8(vm.addr("enemy_hazards") + 3, 1)
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_mines_active")) == 0
    assert vm.read_u8(vm.addr("enemy_mines_active")) == 0
    assert vm.read_box_nonzero_count(25, 94, 2, 8) == 0
    assert vm.read_box_nonzero_count(40, 100, 2, 8) == 0


def test_draw_merged_box_lut_masks_pixels_and_auto_inits_when_unready(vm: TradAmsVM) -> None:
    """Verify draw_merged_box_asm uses the 0x9700 LUT, auto-initializes when unready, and preserves IX/IY."""
    x0, y0, width, height = 20, 62, 4, 10  # spans 0xC050 row wrap across y=63->64
    seed_row = [0x00, 0x80, 0x5A, 0x40]
    fill_byte = 0xF0

    # 1. Run with mask_lut_ready == 0 to verify lazy LUT initialization + IX/IY preservation
    vm.write_u8(vm.addr("mask_lut_ready"), 0)
    vm.write_bytes(0x9700, b"\x00" * 256)
    for dy in range(height):
        vm.write_bytes(TradAmsVM.cpc_vram_addr(x0, y0 + dy), seed_row)

    vm.call(
        "draw_merged_box_asm",
        de=TradAmsVM.cpc_vram_addr(x0, y0),
        a=fill_byte,
        bc=(height << 8) | width,
        ix=0x4321,
        iy=0x8765,
    )
    assert vm.cpu.ix == 0x4321
    assert vm.cpu.iy == 0x8765
    assert vm.read_u8(vm.addr("mask_lut_ready")) == 1

    expected_row = bytes(_expected_merge(b, fill_byte) for b in seed_row)
    for dy in range(height):
        assert vm.read_bytes(TradAmsVM.cpc_vram_addr(x0, y0 + dy), width) == expected_row

    # 2. Run with mask_lut_ready == 1 and verify identical result
    for dy in range(height):
        vm.write_bytes(TradAmsVM.cpc_vram_addr(x0, y0 + dy), seed_row)
    vm.call(
        "draw_merged_box_asm",
        de=TradAmsVM.cpc_vram_addr(x0, y0),
        a=fill_byte,
        bc=(height << 8) | width,
    )
    for dy in range(height):
        assert vm.read_bytes(TradAmsVM.cpc_vram_addr(x0, y0 + dy), width) == expected_row


def test_mine_blast_render_matches_when_lut_uninitialized_or_ready(vm: TradAmsVM) -> None:
    """Verify mine blast octagon rendering works when mask_lut_ready==0 and matches the LUT-ready path."""
    def seed_playfield() -> None:
        for y in range(60, 140):
            # Mix black and foreground ink-1 pixels so draw_merged_box_asm masking is exercised
            pattern = bytes([0x00, 0x80, 0x00, 0x08] * 14)
            vm.write_bytes(TradAmsVM.cpc_vram_addr(12, y), pattern)

    def snapshot_playfield() -> list[bytes]:
        return vm.read_box_vram(12, 60, 56, 80)

    pm = vm.addr("player_mines")

    def arm_and_detonate() -> None:
        vm.call("initialize_player_asm")
        vm.call("clear_room_obstacles_asm")
        vm.call("reset_enemies_room_asm")
        vm.call("reset_enemy_hazards_asm")
        vm.call("reset_player_mines_asm")
        vm.call("reset_blast_fx_asm")
        vm.write_bytes(pm, [1, 1, 36, 2, 36, 96, 8, 96])
        vm.write_u8(vm.addr("player_mines_active"), 1)
        seed_playfield()
        vm.call("update_player_mines_asm")

    # Uninitialized LUT path (mask_lut_ready == 0)
    vm.write_u8(vm.addr("mask_lut_ready"), 0)
    arm_and_detonate()
    assert vm.read_u8(vm.addr("mask_lut_ready")) == 1
    snap_uninit = snapshot_playfield()

    # Pre-initialized LUT path (mask_lut_ready == 1)
    arm_and_detonate()
    snap_ready = snapshot_playfield()

    assert snap_uninit == snap_ready
    # Blast actually drew non-zero pixels over black cells while preserving foreground pixels
    assert snap_ready != [bytes([0x00, 0x80, 0x00, 0x08] * 14)] * 80


def test_destroy_obstacles_near_batches_overlap_dirty_marks_and_skips_zero(vm: TradAmsVM) -> None:
    """Verify destroy_obstacles_near_asm marks overlapping entities dirty via batched union scan and skips when 0 destroyed."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")

    obs_addr = vm.addr("room_obstacles")
    mine_ent = 0x9600

    # 1. Zero obstacles destroyed -> must skip deferred overlap scan
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_bytes(obs_addr, [12, 4, 12, 56, 16, 56])  # far from mine at (60, 140)
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=56, h=16, lx=12, ly=56)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("player_mine_dirty_mask"), 0)

    vm.write_entity(mine_ent, x=60, w=2, y=140, h=8, lx=60, ly=140)
    vm.call("destroy_obstacles_near_asm", iy=mine_ent)
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("room_obstacles_count")) == 1
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0
    assert vm.read_u8(vm.addr("dirty_groups")) == 0

    # 2. Multiple obstacles destroyed -> VRAM cleared and all overlapping entities marked dirty
    vm.write_u8(vm.addr("room_obstacles_count"), 2)
    vm.write_bytes(obs_addr + 0, [30, 4, 30, 84, 16, 84])
    vm.write_bytes(obs_addr + 6, [40, 4, 40, 100, 16, 100])
    # Paint non-zero VRAM at both obstacles so we can confirm erase-only helper clears both
    for ox, oy in ((30, 84), (40, 100)):
        for dy in range(16):
            vm.write_bytes(TradAmsVM.cpc_vram_addr(ox, oy + dy), b"\xFF\xFF\xFF\xFF")

    # Player overlaps obstacle 0, active enemy overlaps obstacle 1, player mine overlaps obstacle 0
    vm.write_entity(vm.addr("player_position"), x=30, w=4, y=84, h=16, lx=30, ly=84)
    vm.call("spawn_player_mine_asm")  # spawns at (31, 88) overlapping obstacle 0
    vm.call("set_enemy_skills", bc=0)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.call("rebuild_active_enemies_asm")

    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("player_mine_dirty_mask"), 0)

    vm.write_entity(mine_ent, x=35, w=2, y=92, h=8, lx=35, ly=92)
    vm.call("destroy_obstacles_near_asm", iy=mine_ent)
    assert vm.cpu.a == 2
    assert vm.read_u8(vm.addr("room_obstacles_count")) == 0
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01 != 0
    assert vm.read_u8(vm.addr("dirty_groups")) & 0x04 != 0
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) & 0x01 != 0
    for ox, oy in ((30, 84), (40, 100)):
        for dy in range(16):
            assert vm.read_bytes(TradAmsVM.cpc_vram_addr(ox, oy + dy), 4) == b"\x00\x00\x00\x00"


def test_mine_contact_detects_second_enemy_when_first_is_distant(vm: TradAmsVM) -> None:
    """Regression: distant enemy slot 0 must not shift IY before enemy slot 1 is tested."""
    vm.call("initialize_player_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_enemies_room_asm")

    # Enemy slot 0 distant at (10, 50), enemy slot 1 overlapping mine at (40, 100)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0, 1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=10, w=4, y=50, h=16)
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=16)
    vm.call("rebuild_active_enemies_asm")

    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16)
    vm.call("spawn_player_mine_asm")

    pm = vm.addr("player_mines")
    assert vm.read_u8(pm) == 1
    vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
    assert vm.cpu.a == 1
    assert vm.cpu.iy == pm + 2


def test_blast_fx_erasure_marks_all_overlapping_layers_dirty(vm: TradAmsVM) -> None:
    """Verify blast octagon expiration and replacement mark overlapping non-obstacle layers dirty."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_blast_fx_asm")
    vm.clear_playfield_vram()

    # Place blast center near center emblem (35..45, 86..114) and overlapping layers:
    # player, enemy, stairs, and a second player mine.
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("spawn_player_mine_asm")  # slot 0 mine at (37, 96) -> will detonate
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=96, h=16, lx=40, ly=96)
    vm.call("spawn_player_mine_asm")  # slot 1 mine at (41, 100) -> stays active in blast radius

    # Active enemy at (34, 96)
    vm.call("set_enemy_skills", bc=0)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=34, w=4, y=96, h=16, lx=34, ly=96)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 20)
    vm.call("rebuild_active_enemies_asm")

    # Active stairs at center (exit_position)
    vm.call("set_stairs_asm")

    # Detonate slot 0 mine -> starts blast FX at (37, 96) with timer=10
    pm = vm.addr("player_mines")
    vm.write_u8(pm + 1, 1)
    vm.call("update_player_mines_asm")

    # Clear all dirty flags, then tick blast_fx_timer down to 0 so update_blast_fx_asm erases octagon
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_mine_dirty_mask"), 0)

    for _ in range(10):
        vm.call("update_blast_fx_asm")

    assert vm.read_u8(vm.addr("floor_heal_needed")) != 0
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) != 0  # stairs
    assert (vm.read_u8(vm.addr("player_mine_dirty_mask")) & 0x02) != 0  # slot 1 mine

    # Also test start_blast_fx replacement path (second mine explodes while first blast is still active)
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("spawn_player_mine_asm")  # slot 0 mine at (37, 96)
    vm.write_u8(pm + 1, 1)
    vm.call("update_player_mines_asm")  # starts blast at (37, 96), timer=10

    # Clear dirty flags, then detonate slot 1 mine while blast is active -> start_blast_fx erases old blast
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(pm + 8 + 1, 1)
    vm.call("update_player_mines_asm")

    assert vm.read_u8(vm.addr("floor_heal_needed")) != 0
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) != 0

    # Edge clamping check: blast at top-left (4, 40) and bottom-right (75, 180) does not underflow/overflow
    for bx, by in ((4, 40), (75, 180)):
        vm.write_u8(vm.addr("blast_fx_x"), bx)
        vm.write_u8(vm.addr("blast_fx_y"), by)
        vm.write_u8(vm.addr("blast_fx_x") - 1, 1)  # blast_fx_timer = 1
        t = vm.call("update_blast_fx_asm")
        assert t < 40_000


def test_moving_enemy_bullet_erasure_marks_overlapping_layers_dirty(vm: TradAmsVM) -> None:
    """Verify draw_enemy_hazards_asm marks overlapping layers dirty when erasing a moved 1x4 bullet."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.clear_playfield_vram()

    # Place player, enemy, and player mine all overlapping (38, 96)
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("spawn_player_mine_asm")  # mine at (37, 96)
    vm.call("set_enemy_skills", bc=0)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("rebuild_active_enemies_asm")

    # 1. Idle (unmoved) bullet at (38, 96): x==lx, y==ly -> skips _eh_b_erase and sets no dirty flags
    hz = vm.addr("enemy_hazards")
    vm.write_bytes(hz, [1, 2, 0, 45, 38, 1, 38, 96, 4, 96])
    vm.write_u8(vm.addr("enemy_hazards_active"), 1)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_mine_dirty_mask"), 0)

    vm.call("draw_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0
    assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == 0
    assert vm.read_box_nonzero_count(38, 96, 1, 4) > 0

    # 2. Moved bullet: (lx=38, ly=96) -> (x=42, y=96) erases old 1x4 AND marks overlapping layers dirty
    vm.write_u8(hz + 4, 42)  # x = 42, lx remains 38
    vm.call("draw_enemy_hazards_asm")

    assert vm.read_box_nonzero_count(38, 96, 1, 4) == 0
    assert vm.read_box_nonzero_count(42, 96, 1, 4) > 0
    assert vm.read_u8(vm.addr("floor_heal_needed")) != 0
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0
    assert (vm.read_u8(vm.addr("player_mine_dirty_mask")) & 0x01) != 0


def test_mine_contact_ignores_intangible_burrower_and_mole_but_hits_other_slots(vm: TradAmsVM) -> None:
    """Verify hidden/telegraphing Burrowers and Moles do not trigger mines while tangible slots still detonate them."""
    vm.call("initialize_player_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_enemies_room_asm")

    # 1. Burrower boss at (34, 60) with overlapping player mine at (39, 80)
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=76, h=16)
    vm.call("spawn_player_mine_asm")
    pm = vm.addr("player_mines")
    assert vm.read_u8(pm) == 1

    # Diving (phase 1), Underground/Hidden (phase 2, hidden=1), and Telegraph (phase 3) must return A = 0
    for phase, hidden in ((1, 0), (2, 1), (3, 0)):
        vm.write_u8(vm.addr("burrower_phase"), phase)
        vm.write_u8(vm.addr("burrower_hidden"), hidden)
        vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
        assert vm.cpu.a == 0, f"intangible Burrower (phase={phase}, hidden={hidden}) triggered mine"
        assert vm.cpu.iy == pm + 2

    # update_player_mines_asm must not detonate the mine while Burrower is underground
    vm.write_u8(vm.addr("burrower_phase"), 2)
    vm.write_u8(vm.addr("burrower_hidden"), 1)
    vm.write_u8(pm + 1, 50)
    vm.call("update_player_mines_asm")
    assert vm.read_u8(pm) == 1

    # Visible emerged (phase 4) and stunned (phase 5) Burrower must trigger contact
    for phase in (4, 5):
        vm.write_u8(vm.addr("burrower_phase"), phase)
        vm.write_u8(vm.addr("burrower_hidden"), 0)
        vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
        assert vm.cpu.a == 1, f"tangible Burrower (phase={phase}) failed to trigger mine"

    # 2. Mole (type 11) in slot 0 hidden or telegraphing (phase 2) must return A = 0
    vm.call("reset_player_mines_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 11, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=16)
    vm.call("rebuild_active_enemies_asm")

    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16)
    vm.call("spawn_player_mine_asm")

    # Hidden Mole (enemy_hidden_mask bit 0 set)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x01)
    vm.write_u8(vm.addr("enemy_phase"), 1)
    vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
    assert vm.cpu.a == 0
    assert vm.cpu.iy == pm + 2

    # Telegraphing Mole (visible bit, enemy_phase[0] == 2)
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x00)
    vm.write_u8(vm.addr("enemy_phase"), 2)
    vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
    assert vm.cpu.a == 0
    assert vm.cpu.iy == pm + 2

    # Emerged Mole (enemy_phase[0] == 3) triggers mine
    vm.write_u8(vm.addr("enemy_phase"), 3)
    vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
    assert vm.cpu.a == 1

    # 3. Intangible Mole in slot 0 must not block a tangible Robot in slot 1 from detonating the mine
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 11, 0, 1, 0, 0, 1, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=16)
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=100, h=16)
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("enemy_hidden_mask"), 0x01)
    vm.write_u8(vm.addr("enemy_phase"), 2)
    vm.call("mine_check_enemy_contact_asm", iy=pm + 2)
    assert vm.cpu.a == 1
    assert vm.cpu.iy == pm + 2
def test_check_mine_collision_early_exits_and_guards_pools(vm: TradAmsVM) -> None:
    """Verify check_mine_collision_asm early-exits when mine pools are empty (even with bullets),
    preserves BC/DE/HL/IX/IY, and detects hits in each single-mine pool independently."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")

    ent = 0x9000
    vm.write_entity(ent, x=36, w=4, y=96, h=16)

    # 1. Both mine pools empty -> fast early exit (< 80T), A == 0 (Z), preserves BC/DE/HL/IX/IY
    t_empty = vm.call(
        "check_mine_collision_asm",
        bc=0x1122,
        de=0x3344,
        hl=0x5566,
        ix=0x7788,
        iy=ent,
    )
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0  # Z flag set
    assert t_empty < 80, f"expected early exit <80T when empty, got {t_empty}T"
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1122, 0x3344, 0x5566, 0x7788, ent
    )

    # 2. Enemy bullets only (active == 1, enemy_mines_active == 0) -> still early exits
    for d in range(4):
        vm.call("spawn_enemy_bullet_asm", iy=ent, a=d)
    assert vm.read_u8(vm.addr("enemy_mines_active")) == 0
    t_bullets = vm.call(
        "check_mine_collision_asm",
        bc=0x1234,
        de=0x5678,
        hl=0x9ABC,
        ix=0xDEF0,
        iy=ent,
    )
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0
    assert t_bullets < 80, f"expected early exit <80T with bullets only, got {t_bullets}T"
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1234, 0x5678, 0x9ABC, 0xDEF0, ent
    )

    # 3. Enemy-mine-only pool (player_mines_active == 0): hit & miss + register preservation
    vm.call("reset_enemy_hazards_asm")
    miner = 0x9020
    vm.write_entity(miner, x=40, w=4, y=100, h=16)
    vm.call("spawn_enemy_mine_asm", iy=miner)
    assert vm.read_u8(vm.addr("enemy_mines_active")) == 1
    assert vm.read_u8(vm.addr("player_mines_active")) == 0
    hz = vm.addr("enemy_hazards")
    emx, emy = vm.read_u8(hz + 4), vm.read_u8(hz + 7)

    vm.write_entity(ent, x=emx, w=4, y=emy, h=16)
    vm.call("check_mine_collision_asm", bc=0x1111, de=0x2222, hl=0x3333, ix=0x4444, iy=ent)
    assert vm.cpu.a == 1
    assert (vm.cpu.f & 0x40) == 0  # NZ
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1111, 0x2222, 0x3333, 0x4444, ent
    )

    vm.write_entity(ent, x=8, w=4, y=48, h=16)
    vm.call("check_mine_collision_asm", bc=0x1111, de=0x2222, hl=0x3333, ix=0x4444, iy=ent)
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0  # Z
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1111, 0x2222, 0x3333, 0x4444, ent
    )

    # 4. Player-mine-only pool (enemy_mines_active == 0): hit & miss + register preservation
    vm.call("reset_enemy_hazards_asm")
    vm.write_entity(vm.addr("player_position"), x=24, w=4, y=90, h=16)
    vm.call("spawn_player_mine_asm")
    assert vm.read_u8(vm.addr("enemy_mines_active")) == 0
    assert vm.read_u8(vm.addr("player_mines_active")) == 1
    pm = vm.addr("player_mines")
    pmx, pmy = vm.read_u8(pm + 2), vm.read_u8(pm + 5)

    vm.write_entity(ent, x=pmx, w=4, y=pmy, h=16)
    vm.call("check_mine_collision_asm", bc=0xAAAA, de=0xBBBB, hl=0xCCCC, ix=0xDDDD, iy=ent)
    assert vm.cpu.a == 1
    assert (vm.cpu.f & 0x40) == 0  # NZ
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0xAAAA, 0xBBBB, 0xCCCC, 0xDDDD, ent
    )

    vm.write_entity(ent, x=64, w=4, y=150, h=16)
    vm.call("check_mine_collision_asm", bc=0xAAAA, de=0xBBBB, hl=0xCCCC, ix=0xDDDD, iy=ent)
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0  # Z
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0xAAAA, 0xBBBB, 0xCCCC, 0xDDDD, ent
    )


def test_check_spike_collision_early_exit_and_preserves_registers(vm: TradAmsVM) -> None:
    """Verify check_spike_collision_asm early-exits before stack saves when room_spikes_count == 0
    and preserves BC/DE/HL/IX/IY on both empty and populated spike rooms."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_special_room_asm")

    ent = 0x9600
    vm.write_entity(ent, x=28, w=4, y=84, h=16)

    # Empty spike room -> fast early exit (< 50T), A == 0 (Z), preserves BC/DE/HL/IX/IY
    t_empty = vm.call(
        "check_spike_collision_asm",
        bc=0x1357,
        de=0x2468,
        hl=0x3579,
        ix=0x468A,
        iy=ent,
    )
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0  # Z
    assert t_empty < 50, f"expected early exit <50T with 0 spikes, got {t_empty}T"
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1357, 0x2468, 0x3579, 0x468A, ent
    )

    # Populated spike room (Lv 3, room_id 1 -> spike at (28, 84)): hit & miss + register preservation
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("setup_room_spikes_asm")

    vm.call("check_spike_collision_asm", bc=0x1357, de=0x2468, hl=0x3579, ix=0x468A, iy=ent)
    assert vm.cpu.a == 1
    assert (vm.cpu.f & 0x40) == 0  # NZ
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1357, 0x2468, 0x3579, 0x468A, ent
    )

    vm.write_entity(ent, x=4, w=4, y=44, h=16)
    vm.call("check_spike_collision_asm", bc=0x1357, de=0x2468, hl=0x3579, ix=0x468A, iy=ent)
    assert vm.cpu.a == 0
    assert (vm.cpu.f & 0x40) != 0  # Z
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1357, 0x2468, 0x3579, 0x468A, ent
    )


def test_draw_merged_box_specialized_widths_and_tstate_ceilings(vm: TradAmsVM) -> None:
    """Verify width-1, width-2 (crossing 256-byte page boundary & 0xC050 wrap), and width-10
    paths in draw_merged_box_asm produce exact merged pixels, preserve IX/IY, handle lazy LUT
    init, and meet T-state regression ceilings."""
    fill_byte = 0xF2
    guard_l, guard_r = 0xAA, 0x55

    # 1. Width-1 fast path (1x28 spanning multiple 0xC050 character-row wraps) + lazy LUT init
    x1, y1, h1 = 15, 60, 28
    seeds_w1 = [(i * 0x17) & 0xFF for i in range(h1)]
    vm.write_u8(vm.addr("mask_lut_ready"), 0)
    vm.write_bytes(0x9700, b"\x00" * 256)
    for dy, s in enumerate(seeds_w1):
        addr = TradAmsVM.cpc_vram_addr(x1, y1 + dy)
        vm.write_bytes(addr - 1, bytes([guard_l, s, guard_r]))

    vm.call(
        "draw_merged_box_asm",
        de=TradAmsVM.cpc_vram_addr(x1, y1),
        a=fill_byte,
        bc=(h1 << 8) | 1,
        ix=0x1357,
        iy=0x2468,
    )
    assert vm.cpu.ix == 0x1357
    assert vm.cpu.iy == 0x2468
    assert vm.read_u8(vm.addr("mask_lut_ready")) == 1
    for dy, s in enumerate(seeds_w1):
        addr = TradAmsVM.cpc_vram_addr(x1, y1 + dy)
        assert vm.read_bytes(addr - 1, 3) == bytes([guard_l, _expected_merge(s, fill_byte), guard_r])

    # T-state ceiling check on width-1 (1x28, LUT ready: ~2,072T vs 4,213T generic baseline)
    for dy, s in enumerate(seeds_w1):
        vm.write_u8(TradAmsVM.cpc_vram_addr(x1, y1 + dy), s)
    t_w1 = vm.call(
        "draw_merged_box_asm",
        de=TradAmsVM.cpc_vram_addr(x1, y1),
        a=fill_byte,
        bc=(h1 << 8) | 1,
    )
    assert t_w1 < 2_500, f"width-1 1x28 regression: {t_w1}T (expected < 2,500T)"

    # 2. Width-2 fast path (2x6) crossing BOTH a 256-byte VRAM page boundary (0xE8FF -> 0xE900)
    #    and a 0xC050 character-row wrap (y=31 -> y=32), plus lazy LUT init
    x2, y2, h2 = 15, 29, 6
    assert (TradAmsVM.cpc_vram_addr(x2, y2) & 0xFF) == 0xFF
    assert (y2 // 8) != ((y2 + h2 - 1) // 8)
    seeds_w2 = [(0x00, 0x80), (0x08, 0x5A), (0x40, 0x00), (0x12, 0x34), (0xFF, 0x00), (0x01, 0x10)]
    vm.write_u8(vm.addr("mask_lut_ready"), 0)
    vm.write_bytes(0x9700, b"\x00" * 256)
    for dy, (s0, s1) in enumerate(seeds_w2):
        addr = TradAmsVM.cpc_vram_addr(x2, y2 + dy)
        vm.write_bytes(addr - 1, bytes([guard_l, s0, s1, guard_r]))

    vm.call(
        "draw_merged_box_asm",
        de=TradAmsVM.cpc_vram_addr(x2, y2),
        a=fill_byte,
        bc=(h2 << 8) | 2,
        ix=0x369C,
        iy=0x48BF,
    )
    assert vm.cpu.ix == 0x369C
    assert vm.cpu.iy == 0x48BF
    assert vm.read_u8(vm.addr("mask_lut_ready")) == 1
    for dy, (s0, s1) in enumerate(seeds_w2):
        addr = TradAmsVM.cpc_vram_addr(x2, y2 + dy)
        assert vm.read_bytes(addr - 1, 4) == bytes(
            [guard_l, _expected_merge(s0, fill_byte), _expected_merge(s1, fill_byte), guard_r]
        )

    # T-state ceiling check on width-2 (2x6, LUT ready: ~742T vs 1,220T generic baseline)
    for dy, (s0, s1) in enumerate(seeds_w2):
        vm.write_bytes(TradAmsVM.cpc_vram_addr(x2, y2 + dy), bytes([s0, s1]))
    t_w2 = vm.call(
        "draw_merged_box_asm",
        de=TradAmsVM.cpc_vram_addr(x2, y2),
        a=fill_byte,
        bc=(h2 << 8) | 2,
    )
    assert t_w2 < 1_000, f"width-2 2x6 regression: {t_w2}T (expected < 1,000T)"

    # 3. Width-10 generic path (10x2 crossing 0xC050 wrap at y=63 -> y=64)
    x10, y10, w10, h10 = 20, 63, 10, 2
    row_seed = [0x00, 0x80, 0x08, 0x5A, 0x40, 0x04, 0xFF, 0x11, 0x22, 0x00]
    for dy in range(h10):
        addr = TradAmsVM.cpc_vram_addr(x10, y10 + dy)
        vm.write_bytes(addr - 1, bytes([guard_l, *row_seed, guard_r]))

    t_w10 = vm.call(
        "draw_merged_box_asm",
        de=TradAmsVM.cpc_vram_addr(x10, y10),
        a=fill_byte,
        bc=(h10 << 8) | w10,
        ix=0xAAAA,
        iy=0x5555,
    )
    assert vm.cpu.ix == 0xAAAA
    assert vm.cpu.iy == 0x5555
    expected_w10 = bytes([guard_l, *(_expected_merge(b, fill_byte) for b in row_seed), guard_r])
    for dy in range(h10):
        addr = TradAmsVM.cpc_vram_addr(x10, y10 + dy)
        assert vm.read_bytes(addr - 1, w10 + 2) == expected_w10
    assert t_w10 < 1_600, f"width-10 10x2 regression: {t_w10}T (expected < 1,600T)"


def test_same_frame_dual_mine_detonation_coalesces_blast_fx_and_skips_same_coord_redraw(
    vm: TradAmsVM,
) -> None:
    """Verify multiple same-frame player mine detonations only render the final blast octagon once,
    and re-triggering an active blast at identical coordinates refreshes the timer without redrawing."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_blast_fx_asm")
    vm.clear_playfield_vram()

    # Keep player far from both mines so player damage is not triggered
    vm.write_entity(vm.addr("player_position"), x=8, w=4, y=160, h=16, lx=8, ly=160)

    # Baseline single detonation for comparison
    pm = vm.addr("player_mines")
    vm.write_bytes(pm + 0, [1, 1, 52, 2, 52, 96, 8, 96])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    t_single = vm.call("update_player_mines_asm")

    # 1. Dual same-frame detonation at non-overlapping coordinates (24, 96) and (52, 96)
    vm.call("reset_blast_fx_asm")
    vm.clear_playfield_vram()
    vm.write_bytes(pm + 0, [1, 1, 24, 2, 24, 96, 8, 96])
    vm.write_bytes(pm + 8, [1, 1, 52, 2, 52, 96, 8, 96])
    vm.write_u8(vm.addr("player_mines_active"), 2)

    t_dual = vm.call("update_player_mines_asm")
    assert vm.read_u8(vm.addr("player_mines_active")) == 0
    assert vm.read_u8(pm + 0) == 0
    assert vm.read_u8(pm + 8) == 0
    assert vm.read_u8(vm.addr("blast_fx_x")) == 52
    assert vm.read_u8(vm.addr("blast_fx_y")) == 96
    assert vm.read_u8(vm.addr("blast_fx_x") - 1) == 10  # blast_fx_timer == 10

    # Mine 0's octagon top bar (x=20..29, y=74..75) was never blitted; mine 1's (x=48..57, y=74..75) was
    for dy in range(2):
        assert vm.read_bytes(TradAmsVM.cpc_vram_addr(20, 74 + dy), 10) == b"\x00" * 10
        assert vm.read_bytes(TradAmsVM.cpc_vram_addr(48, 74 + dy), 10) == b"\xF2" * 10
    # Coalesced dual detonation adds only per-mine logic (~3k T), not a second octagon draw+erase (>30k T)
    assert t_dual < t_single + 6_000, (
        f"dual same-frame detonation not coalesced: t_dual={t_dual}T vs t_single={t_single}T"
    )

    # 2. Detonating another mine at the exact same (52, 96) while blast is active skips erase+redraw
    vm.write_u8(vm.addr("blast_fx_x") - 1, 3)  # blast_fx_timer = 3
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_bytes(pm + 0, [1, 1, 52, 2, 52, 96, 8, 96])
    vm.write_u8(vm.addr("player_mines_active"), 1)

    t_same = vm.call("update_player_mines_asm")
    assert vm.read_u8(vm.addr("blast_fx_x") - 1) == 10  # timer refreshed
    assert vm.read_u8(vm.addr("blast_fx_x")) == 52
    assert vm.read_u8(vm.addr("blast_fx_y")) == 96
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0
    assert vm.read_u8(vm.addr("dirty_groups")) == 0
    assert t_same < 5_000, f"same-coord active blast did not skip erase+redraw: {t_same}T"


def test_hazard_and_mine_loops_early_exit_after_active_entries(vm: TradAmsVM) -> None:
    """Verify update_enemy_hazards_asm, draw_enemy_hazards_asm, and update_player_mines_asm
    stop scanning once all active entries finish, while still handling trailing slots and blast FX."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_blast_fx_asm")
    vm.clear_playfield_vram()

    # Keep player far away from test coordinates
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=156, h=16, lx=68, ly=156)

    hz = vm.addr("enemy_hazards")
    # 1. update_enemy_hazards_asm & draw_enemy_hazards_asm: 1 active bullet in slot 0 vs slot 5
    vm.write_bytes(hz, [1, 2, 0, 45, 20, 1, 20, 80, 4, 80])
    vm.write_u8(vm.addr("enemy_hazards_active"), 1)
    t_upd_slot0 = vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(hz + 4) == 22
    t_drw_slot0 = vm.call("draw_enemy_hazards_asm")

    vm.call("reset_enemy_hazards_asm")
    vm.write_bytes(hz + 5 * 10, [1, 2, 0, 45, 20, 1, 20, 80, 4, 80])
    vm.write_u8(vm.addr("enemy_hazards_active"), 1)
    t_upd_slot5 = vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(hz + 5 * 10 + 4) == 22  # trailing slot still updated
    t_drw_slot5 = vm.call("draw_enemy_hazards_asm")
    assert vm.read_box_nonzero_count(22, 80, 1, 4) > 0  # trailing slot still drawn

    assert t_upd_slot0 < t_upd_slot5, f"expected update early exit ({t_upd_slot0}T vs {t_upd_slot5}T)"
    assert t_drw_slot0 < t_drw_slot5, f"expected draw early exit ({t_drw_slot0}T vs {t_drw_slot5}T)"

    # 2. update_player_mines_asm: 1 active mine in slot 0 vs slot 2, plus detonation blast FX on early exit
    vm.call("rebuild_active_enemies_asm")
    pm = vm.addr("player_mines")
    vm.write_bytes(pm, [1, 50, 24, 2, 24, 96, 8, 96])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    t_pm_slot0 = vm.call("update_player_mines_asm")
    assert vm.read_u8(pm + 1) == 49

    vm.call("reset_player_mines_asm")
    vm.write_bytes(pm + 2 * 8, [1, 50, 24, 2, 24, 96, 8, 96])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    t_pm_slot2 = vm.call("update_player_mines_asm")
    assert vm.read_u8(pm + 2 * 8 + 1) == 49  # trailing slot still ticked
    assert t_pm_slot0 < t_pm_slot2, f"expected mine early exit ({t_pm_slot0}T vs {t_pm_slot2}T)"

    # Early-exiting slot 0 detonation must still trigger deferred blast FX
    vm.call("reset_player_mines_asm")
    vm.call("reset_blast_fx_asm")
    vm.write_bytes(pm, [1, 1, 36, 2, 36, 96, 8, 96])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    vm.call("update_player_mines_asm")
    assert vm.read_u8(vm.addr("player_mines_active")) == 0
    assert vm.read_u8(vm.addr("blast_fx_x")) == 36
    assert vm.read_u8(vm.addr("blast_fx_y")) == 96
    assert vm.read_u8(vm.addr("blast_fx_x") - 1) == 10  # blast_fx_timer == 10


def test_enemy_hazard_hoisted_player_aabb_matches_collision_entities_and_cooldown(
    vm: TradAmsVM,
) -> None:
    """Verify inline hoisted player AABB in update_enemy_hazards_asm matches collision_entities_asm
    on all 4 edges (overlap vs exact adjacency) and enforces same-frame damage cooldown."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    # Player fixed at x=40..44, y=80..96 (w=4, h=16)
    # Test static enemy bullets (dx=0, dy=0 -> use dx=2 moving into target x) via enemy mines
    # (type=2, w=2, h=8) and moving 1x4 bullets (type=1, w=1, h=4, dx=2, dy=0)
    hz = vm.addr("enemy_hazards")
    player_pos = vm.addr("player_position")
    cases = [
        # (start_x, dx, start_y, dy, expected_hit) -> post-move bullet is (start_x+dx, w=1, start_y+dy, h=4)
        (38, 2, 84, 0, True),    # post-move x=40 (overlaps left edge 40..44)
        (41, 2, 84, 0, True),    # post-move x=43 (overlaps right edge 40..44)
        (40, 0, 73, 4, True),    # post-move y=77..81 (overlaps top edge 80..96)
        (40, 0, 91, 4, True),    # post-move y=95..99 (overlaps bottom edge 80..96)
        (37, 2, 84, 0, False),   # post-move x=39..40 (exact left adjacency: 39+1 == 40)
        (42, 2, 84, 0, False),   # post-move x=44..45 (exact right adjacency: 40+4 == 44)
        (40, 0, 72, 4, False),   # post-move y=76..80 (exact top adjacency: 76+4 == 80)
        (40, 0, 92, 4, False),   # post-move y=96..100 (exact bottom adjacency: 80+16 == 96)
    ]
    for sx, dx, sy, dy, expected_hit in cases:
        vm.call("initialize_player_asm")
        vm.call("reset_enemy_hazards_asm")
        vm.write_entity(player_pos, x=40, w=4, y=80, h=16, lx=40, ly=80)
        vm.write_u8(vm.addr("player_damage_cooldown"), 0)
        life0 = vm.read_u8(vm.addr("player_life"))
        vm.write_bytes(hz, [1, dx & 0xFF, dy & 0xFF, 45, sx, 1, sx, sy, 4, sy])
        vm.write_u8(vm.addr("enemy_hazards_active"), 1)
        vm.call("update_enemy_hazards_asm")
        if expected_hit:
            assert vm.read_u8(vm.addr("player_life")) == life0 - 1, f"missed hit for {(sx, dx, sy, dy)}"
            assert vm.read_u8(hz) == 0
        else:
            assert vm.read_u8(vm.addr("player_life")) == life0, f"false hit for {(sx, dx, sy, dy)}"
            assert vm.read_u8(hz) == 1

    # Same-frame double-hit guard: two overlapping bullets only damage the player once
    vm.call("initialize_player_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_entity(player_pos, x=40, w=4, y=80, h=16, lx=40, ly=80)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life0 = vm.read_u8(vm.addr("player_life"))
    vm.write_bytes(hz + 0, [1, 2, 0, 45, 38, 1, 38, 84, 4, 84])
    vm.write_bytes(hz + 10, [1, 2, 0, 45, 39, 1, 39, 86, 4, 86])
    vm.write_u8(vm.addr("enemy_hazards_active"), 2)
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_life")) == life0 - 1
    assert vm.read_u8(vm.addr("player_damage_cooldown")) > 0
    assert vm.read_u8(hz + 0) == 0
    assert vm.read_u8(hz + 10) == 1


def test_enemy_bullet_1x4_vram_wrap_and_full_layer_overlap_dirtying(vm: TradAmsVM) -> None:
    """Verify 1x4 bullet erase/draw handles 0xC050 VRAM bank wraps cleanly and dirties
    all overlapping layers including stairs, special rooms, enemy mines, and player mines."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.clear_playfield_vram()

    # Place stairs, special room, enemy mine, and player mine overlapping (38, 62..66)
    # y=62..65 crosses the y=63 -> y=64 0xC050 VRAM character-row wrap!
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_entity(vm.addr("exit_position"), x=36, w=4, y=60, h=16, lx=36, ly=60)
    vm.write_u8(vm.addr("sr_mode"), 1)
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=58, h=16, lx=36, ly=58)

    hz = vm.addr("enemy_hazards")
    # Slot 0: bullet moved from (38, 62) -> (42, 62) across 0xC050 wrap
    vm.write_bytes(hz + 0, [1, 2, 0, 45, 42, 1, 38, 62, 4, 62])
    # Slot 1: clean enemy mine at (37, 60) overlapping bullet's old position (38, 62)
    vm.write_bytes(hz + 10, [2, 0, 0, 125, 37, 2, 37, 60, 8, 60])
    vm.write_u8(vm.addr("enemy_hazards_active"), 2)
    vm.write_u8(vm.addr("enemy_mines_active"), 1)

    # Paint old bullet pixels at (38, 62..65)
    for dy, val in enumerate((0x66, 0xFF, 0xFF, 0x66)):
        vm.write_u8(TradAmsVM.cpc_vram_addr(38, 62 + dy), val)

    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)

    vm.call("draw_enemy_hazards_asm")

    # Old position (38, 62..65) erased across 0xC050 wrap; new position (42, 62..65) drawn with exact sprite bytes
    for dy, expected in enumerate((0x66, 0xFF, 0xFF, 0x66)):
        assert vm.read_u8(TradAmsVM.cpc_vram_addr(42, 62 + dy)) == expected
    # Slot 1 enemy mine was dirtied by slot 0's overlap and immediately repainted in the same draw pass!
    assert vm.read_box_nonzero_count(37, 60, 2, 8) > 0
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) != 0  # special room
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) != 0  # stairs


def test_check_mine_collision_hoisted_aabb_edges_and_active_early_exit(vm: TradAmsVM) -> None:
    """Verify check_mine_collision_asm enforces strict 4-edge unsigned AABB inequality in both
    mine pools, early-exits once remaining active mines finish, skips enemy bullets cleanly,
    and preserves BC/DE/HL/IX/IY."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")

    ent = 0x9000
    hz = vm.addr("enemy_hazards")
    pm = vm.addr("player_mines")

    # Enemy fixed at x=40..44, y=80..96 (w=4, h=16); mine is w=2, h=8
    vm.write_entity(ent, x=40, w=4, y=80, h=16)
    edge_cases = [
        # (mx, my, expected_hit)
        (39, 84, True),   # overlaps left edge (39+2=41 > 40)
        (43, 84, True),   # overlaps right edge (43 < 44)
        (40, 73, True),   # overlaps top edge (73+8=81 > 80)
        (40, 95, True),   # overlaps bottom edge (95 < 96)
        (38, 84, False),  # exact left adjacency (38+2 == 40)
        (44, 84, False),  # exact right adjacency (40+4 == 44)
        (40, 72, False),  # exact top adjacency (72+8 == 80)
        (40, 96, False),  # exact bottom adjacency (80+16 == 96)
    ]

    # 1. Enemy mine pool (enemy_hazards, active == 2)
    for mx, my, expected_hit in edge_cases:
        vm.call("reset_enemy_hazards_asm")
        vm.call("reset_player_mines_asm")
        vm.write_bytes(hz, [2, 0, 0, 120, mx, 2, mx, my, 8, my])
        vm.write_u8(vm.addr("enemy_hazards_active"), 1)
        vm.write_u8(vm.addr("enemy_mines_active"), 1)
        vm.call("check_mine_collision_asm", bc=0x1122, de=0x3344, hl=0x5566, ix=0x7788, iy=ent)
        assert vm.cpu.a == (1 if expected_hit else 0), f"enemy mine edge mismatch at {(mx, my)}"
        assert ((vm.cpu.f & 0x40) == 0) == expected_hit
        assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
            0x1122, 0x3344, 0x5566, 0x7788, ent
        )

    # 2. Player mine pool (player_mines, active == 1)
    for mx, my, expected_hit in edge_cases:
        vm.call("reset_enemy_hazards_asm")
        vm.call("reset_player_mines_asm")
        vm.write_bytes(pm, [1, 30, mx, 2, mx, my, 8, my])
        vm.write_u8(vm.addr("player_mines_active"), 1)
        vm.call("check_mine_collision_asm", bc=0xA1B2, de=0xC3D4, hl=0xE5F6, ix=0x0102, iy=ent)
        assert vm.cpu.a == (1 if expected_hit else 0), f"player mine edge mismatch at {(mx, my)}"
        assert ((vm.cpu.f & 0x40) == 0) == expected_hit
        assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
            0xA1B2, 0xC3D4, 0xE5F6, 0x0102, ent
        )

    # 3. Active-count early exit (slot 0 faster than trailing slot) + trailing slot hit detection
    vm.write_entity(ent, x=60, w=4, y=150, h=16)
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.write_bytes(hz + 0, [2, 0, 0, 120, 20, 2, 20, 80, 8, 80])
    vm.write_u8(vm.addr("enemy_mines_active"), 1)
    t_em_slot0 = vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 0

    vm.call("reset_enemy_hazards_asm")
    # Put bullets in slots 0..4 and a mine in slot 5: bullets must not decrement enemy_mines_active countdown
    for s in range(5):
        vm.write_bytes(hz + s * 10, [1, 2, 0, 45, 60, 1, 60, 150, 4, 150])
    vm.write_bytes(hz + 5 * 10, [2, 0, 0, 120, 20, 2, 20, 80, 8, 80])
    vm.write_u8(vm.addr("enemy_mines_active"), 1)
    t_em_slot5 = vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 0
    assert t_em_slot0 < t_em_slot5, f"expected enemy mine early exit ({t_em_slot0}T vs {t_em_slot5}T)"

    # Trailing slot 5 enemy mine overlapping enemy must still register as a hit despite bullets in slots 0..4
    vm.write_bytes(hz + 5 * 10, [2, 0, 0, 120, 60, 2, 60, 150, 8, 150])
    vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 1

    # Player mines: slot 0 early exit vs slot 2 trailing hit
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.write_bytes(pm + 0, [1, 30, 20, 2, 20, 80, 8, 80])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    t_pm_slot0 = vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 0

    vm.call("reset_player_mines_asm")
    vm.write_bytes(pm + 2 * 8, [1, 30, 20, 2, 20, 80, 8, 80])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    t_pm_slot2 = vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 0
    assert t_pm_slot0 < t_pm_slot2, f"expected player mine early exit ({t_pm_slot0}T vs {t_pm_slot2}T)"

    vm.write_bytes(pm + 2 * 8, [1, 30, 60, 2, 60, 150, 8, 150])
    vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 1

    # 4. Multi-mine scan cycle budgets (3 player mines & 3 enemy + 3 player mines)
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    for m in range(3):
        vm.write_bytes(pm + m * 8, [1, 30, 20 + m * 14, 2, 20 + m * 14, 110, 8, 110])
    vm.write_u8(vm.addr("player_mines_active"), 3)
    t_3pm = vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 0
    assert t_3pm < 900, f"3 player mines scan too slow: {t_3pm}T (expected <900T)"

    for m in range(3):
        vm.write_bytes(hz + m * 10, [2, 0, 0, 120, 16 + m * 12, 2, 16 + m * 12, 80, 8, 80])
    vm.write_u8(vm.addr("enemy_mines_active"), 3)
    t_3e3p = vm.call("check_mine_collision_asm", iy=ent)
    assert vm.cpu.a == 0
    assert t_3e3p < 1_500, f"3 enemy + 3 player mines scan too slow: {t_3e3p}T (expected <1500T)"


def test_enemy_bullet_spawns_on_muzzle_edge_and_preserves_ix_iy(vm: TradAmsVM) -> None:
    """Verify spawn_enemy_bullet_asm places 1x4 bullets on the outer muzzle edge for all 4 directions
    and preserves IX and IY on accepted and pool-full paths."""
    vm.call("reset_enemy_hazards_asm")

    shooter = 0x9000
    hz = vm.addr("enemy_hazards")

    # Test 4x16 Sentinel/standard shooter at (36, 80)
    ex, ew, ey, eh = 36, 4, 80, 16
    vm.write_entity(shooter, x=ex, w=ew, y=ey, h=eh)
    expected = [
        # (dir, bx, by, vx_u8, vy_u8)
        (0, ex + ((ew - 1) >> 1), ey + eh, 0, 4),          # DOWN
        (1, ex + ((ew - 1) >> 1), ey - 4, 0, 0xFC),        # UP (-4)
        (2, ex + ew, ey + ((eh - 4) >> 1), 2, 0),          # RIGHT
        (3, ex - 1, ey + ((eh - 4) >> 1), 0xFE, 0),        # LEFT (-2)
    ]

    for idx, (direction, exp_x, exp_y, exp_vx, exp_vy) in enumerate(expected):
        vm.call("spawn_enemy_bullet_asm", iy=shooter, a=direction, ix=0x5A3C)
        assert vm.cpu.ix == 0x5A3C
        assert vm.cpu.iy == shooter
        slot = vm.read_bytes(hz + idx * 10, 10)
        assert slot == bytes([1, exp_vx, exp_vy, 45, exp_x, 1, exp_x, exp_y, 4, exp_y])
        # Verify strictly outside shooter AABB
        overlaps = (
            exp_x < ex + ew and exp_x + 1 > ex and exp_y < ey + eh and exp_y + 4 > ey
        )
        assert not overlaps, f"dir {direction} bullet ({exp_x},{exp_y}) overlapped shooter"

    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 4

    # Fill remaining 2 slots and verify pool-full path preserves IX/IY and does not overflow count
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=0, ix=0xBEEF)
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=1, ix=0xBEEF)
    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 6
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=2, ix=0xCAFE)
    assert vm.cpu.ix == 0xCAFE
    assert vm.cpu.iy == shooter
    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 6


def test_enemy_bullet_bounds_guard_rejects_wall_adjacent_and_wraparound(vm: TradAmsVM) -> None:
    """Verify inclusive playfield bounds [4, 75] x [40, 179] accept edge-valid spawns and reject
    wall-adjacent or 8-bit wraparound spawns without leaking enemy_hazards_active."""
    shooter = 0x9000
    hz = vm.addr("enemy_hazards")

    # Inclusive boundary cases that MUST be accepted
    valid_cases = [
        # (ex, ew, ey, eh, dir, exp_bx, exp_by)
        (36, 4, 44, 16, 1, 37, 40),    # UP -> by = Min_screen_H (40)
        (36, 4, 163, 16, 0, 37, 179),  # DOWN -> by = Max_screen_H - 4 (179)
        (5, 4, 80, 16, 3, 4, 86),      # LEFT -> bx = Min_screen_W (4)
        (71, 4, 80, 16, 2, 75, 86),    # RIGHT -> bx = Max_screen_W - 1 (75)
    ]
    for ex, ew, ey, eh, direction, exp_bx, exp_by in valid_cases:
        vm.call("reset_enemy_hazards_asm")
        vm.write_entity(shooter, x=ex, w=ew, y=ey, h=eh)
        vm.call("spawn_enemy_bullet_asm", iy=shooter, a=direction, ix=0x1357)
        assert vm.cpu.ix == 0x1357
        assert vm.cpu.iy == shooter
        assert vm.read_u8(vm.addr("enemy_hazards_active")) == 1
        assert vm.read_u8(hz + 0) == 1
        assert vm.read_u8(hz + 4) == exp_bx
        assert vm.read_u8(hz + 7) == exp_by

    # Out-of-bounds wall-adjacent and 8-bit wraparound cases that MUST be rejected
    invalid_cases = [
        # (ex, ew, ey, eh, dir)
        (36, 4, 40, 16, 1),    # UP at top wall -> by = 36 < 40
        (36, 4, 164, 16, 0),   # DOWN at bottom wall -> by = 180 > 179
        (4, 4, 80, 16, 3),     # LEFT at left wall -> bx = 3 < 4
        (72, 4, 80, 16, 2),    # RIGHT at right wall -> bx = 76 > 75
        (0, 4, 80, 16, 3),     # LEFT wraparound -> bx = 255
        (36, 4, 0, 16, 1),     # UP wraparound -> by = 252
        (36, 4, 3, 16, 1),     # UP wraparound -> by = 255
    ]
    for ex, ew, ey, eh, direction in invalid_cases:
        vm.call("reset_enemy_hazards_asm")
        vm.write_entity(shooter, x=ex, w=ew, y=ey, h=eh)
        vm.call("spawn_enemy_bullet_asm", iy=shooter, a=direction, ix=0x2468)
        assert vm.cpu.ix == 0x2468
        assert vm.cpu.iy == shooter
        assert vm.read_u8(vm.addr("enemy_hazards_active")) == 0
        assert vm.read_u8(hz + 0) == 0





