"""Z80 harness tests for PASS 1 unmasked player draw AABB overlap guard."""

from benchmark_scenarios import init_playfield, spawn_n_active_enemies
from z80_harness import SENTINEL_RET, STACK_TOP, TradAmsVM

OPEN_X = 20
OPEN_Y = 70


def _trace_blitter_calls(vm: TradAmsVM, symbol: str, max_ticks: int = 2_000_000) -> list[str]:
    """Run symbol to completion and record every call to draw_sprite_at_asm / draw_sprite_masked_at_asm."""
    target = vm.addr(symbol)
    dsa = vm.addr("draw_sprite_at_asm")
    dsm = vm.addr("draw_sprite_masked_at_asm")

    sp = STACK_TOP - 2
    vm.cpu.memory[sp] = SENTINEL_RET & 0xFF
    vm.cpu.memory[sp + 1] = (SENTINEL_RET >> 8) & 0xFF
    vm.cpu.sp = sp
    vm.cpu.pc = target

    vm.cpu.set_breakpoint(SENTINEL_RET)
    vm.cpu.set_breakpoint(dsa)
    vm.cpu.set_breakpoint(dsm)

    calls: list[str] = []
    elapsed = 0
    try:
        while vm.cpu.pc != SENTINEL_RET and elapsed < max_ticks:
            budget = max_ticks - elapsed
            vm.cpu.ticks_to_stop = budget
            vm.cpu.run()
            step_ticks = budget - vm.cpu.ticks_to_stop
            elapsed += max(step_ticks, 0)
            pc = vm.cpu.pc
            if pc == SENTINEL_RET:
                break
            if pc == dsa:
                calls.append("unmasked")
            elif pc == dsm:
                calls.append("masked")
            else:
                if step_ticks <= 0:
                    break
                continue
            # Temporarily clear breakpoint at pc, advance 1 instruction via tiny budget, re-arm
            vm.cpu.clear_breakpoint(pc)
            vm.cpu.ticks_to_stop = 1
            vm.cpu.run()
            elapsed += max(1 - vm.cpu.ticks_to_stop, 1)
            vm.cpu.set_breakpoint(pc)
    finally:
        vm.cpu.clear_breakpoint(dsa)
        vm.cpu.clear_breakpoint(dsm)
        vm.cpu.clear_breakpoint(SENTINEL_RET)

    assert vm.cpu.pc == SENTINEL_RET, f"{symbol} did not return (PC=0x{vm.cpu.pc:04X})"
    assert vm.cpu.sp == STACK_TOP, f"{symbol} unbalanced stack SP=0x{vm.cpu.sp:04X}"
    return calls


def _setup_open_floor_vm() -> TradAmsVM:
    vm = TradAmsVM()
    init_playfield(vm, level=5, room_type=1)
    vm.write_entity(vm.addr("player_position"), OPEN_X, 4, OPEN_Y, 16)
    vm.write_u8(vm.addr("set_stairs"), 0)
    vm.write_u8(vm.addr("active_enemies_dirty"), 0)
    vm.write_u8(vm.addr("active_enemy_mask"), 0)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    return vm


def test_open_floor_with_distant_enemies_and_bullets_draws_unmasked() -> None:
    vm = _setup_open_floor_vm()
    spawn_n_active_enemies(vm, 4)
    # Place player on open floor far from all 4 spawn slots
    vm.write_entity(vm.addr("player_position"), OPEN_X, 4, OPEN_Y, 16)
    # Add a distant active player bullet at (60, 140)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("all_attacks"), 1)
    vm.write_entity(vm.addr("all_attack_position"), 60, 2, 140, 4)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)

    calls = _trace_blitter_calls(vm, "draw_player_early_asm")
    assert calls == ["unmasked"]


def test_floor_decor_overlap_falls_back_to_masked() -> None:
    vm = _setup_open_floor_vm()
    # Center floor medallion is x=[35,45), y=[86,114)
    vm.write_entity(vm.addr("player_position"), 40, 4, 100, 16)
    calls = _trace_blitter_calls(vm, "draw_player_early_asm")
    assert calls == ["masked"]


def test_special_room_spikes_and_blast_fx_flags_fall_back_to_masked() -> None:
    for sym in ("sr_mode", "room_spikes_count", "blast_fx_timer"):
        vm = _setup_open_floor_vm()
        vm.write_u8(vm.addr(sym), 1)
        calls = _trace_blitter_calls(vm, "draw_player_early_asm")
        assert calls == ["masked"], f"Expected masked draw when {sym} != 0"


def test_stairs_overlap_guard() -> None:
    # Overlapping stairs -> masked
    vm = _setup_open_floor_vm()
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_entity(vm.addr("exit_position"), OPEN_X + 2, 4, OPEN_Y + 4, 16)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]

    # Distant stairs -> unmasked
    vm.write_entity(vm.addr("exit_position"), 60, 4, 140, 16)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["unmasked"]


def test_object_overlap_guard() -> None:
    vm = _setup_open_floor_vm()
    vm.write_u8(vm.addr("active_objects_count"), 1)
    vm.write_u8(vm.addr("all_objects"), 1)
    vm.write_entity(vm.addr("all_position_objects"), OPEN_X + 1, 4, OPEN_Y + 2, 16)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]

    # Distant object -> unmasked
    vm.write_entity(vm.addr("all_position_objects"), 60, 4, 140, 16)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["unmasked"]


def test_enemy_hazard_bullet_overlap_guard() -> None:
    vm = _setup_open_floor_vm()
    eh = vm.addr("enemy_hazards")
    vm.write_u8(vm.addr("enemy_hazards_active"), 1)
    vm.write_u8(eh + 0, 1)  # type 1 = enemy bullet
    vm.write_entity(eh + 4, OPEN_X + 1, 1, OPEN_Y + 4, 4)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]

    # Distant enemy bullet -> unmasked
    vm.write_entity(eh + 4, 60, 1, 140, 4)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["unmasked"]


def test_enemy_mine_overlap_guard() -> None:
    vm = _setup_open_floor_vm()
    # Spawn enemy mine at player's position via spawn_enemy_mine_asm
    vm.call("spawn_enemy_mine_asm", iy=vm.addr("player_position"))
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]

    # Move player far away from mine -> unmasked
    vm.write_entity(vm.addr("player_position"), 56, 4, 70, 16)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["unmasked"]


def test_player_mine_overlap_guard() -> None:
    vm = _setup_open_floor_vm()
    vm.call("spawn_player_mine_asm")
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]

    # Move player far away from mine -> unmasked
    vm.write_entity(vm.addr("player_position"), 56, 4, 70, 16)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["unmasked"]


def test_player_bullet_overlap_guard() -> None:
    vm = _setup_open_floor_vm()
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("all_attacks"), 1)
    vm.write_entity(vm.addr("all_attack_position"), OPEN_X + 1, 2, OPEN_Y + 4, 4)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]


def test_enemy_overlap_during_invulnerability_frames_draws_masked() -> None:
    vm = _setup_open_floor_vm()
    spawn_n_active_enemies(vm, 1)
    # Place enemy slot 0 overlapping player while player_damage_cooldown != 0 (bit 1 == 0 -> blink-on)
    vm.call("get_enemy_position", c=0)
    vm.write_entity(vm.cpu.hl, OPEN_X + 2, 4, OPEN_Y + 4, 16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 4)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 0)

    calls = _trace_blitter_calls(vm, "draw_player_early_asm")
    assert calls == ["masked"]


def test_invulnerability_blink_off_erases_and_preserves_dirty() -> None:
    vm = _setup_open_floor_vm()
    vm.write_u8(vm.addr("player_damage_cooldown"), 2)  # bit 1 set -> blink-off
    vm.write_u8(vm.addr("frame_redraw_dirty"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 1)

    calls = _trace_blitter_calls(vm, "draw_player_early_asm")
    assert calls == []
    assert vm.read_u8(vm.addr("frame_redraw_dirty")) == 1
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0


def test_draw_player_asm_pause_restore_and_pass3_overlap_stay_masked() -> None:
    # 1. Direct draw_player_asm (used by _change_actual_room) stays masked on open floor
    vm = _setup_open_floor_vm()
    assert _trace_blitter_calls(vm, "draw_player_asm") == ["masked"]

    # 2. pause_restore_room_asm calls draw_player_asm masked (last draw call in pause restore)
    vm = _setup_open_floor_vm()
    calls = _trace_blitter_calls(vm, "pause_restore_room_asm")
    assert calls[-1] == "masked"

    # 3. PASS 3 redraw_player_if_enemy_overlap_asm draws player masked when player_dirty_after != 0
    vm = _setup_open_floor_vm()
    vm.write_u8(vm.addr("player_dirty_after"), 1)
    assert _trace_blitter_calls(vm, "redraw_player_if_enemy_overlap_asm") == ["masked"]


def test_five_disjoint_pool_entities_still_draw_unmasked() -> None:
    """Up to 5 combined active disjoint pool entities keep scanning and select unmasked."""
    vm = _setup_open_floor_vm()
    # 1 stairs + 2 enemy bullets + 1 player mine + 1 player bullet = 5 disjoint entities
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_entity(vm.addr("exit_position"), 60, 4, 140, 16)

    eh = vm.addr("enemy_hazards")
    for s in range(2):
        vm.write_u8(eh + s * 10, 1)
        vm.write_entity(eh + s * 10 + 4, 60, 1, 100 + s * 8, 4)
    vm.write_u8(vm.addr("enemy_hazards_active"), 2)

    pm = vm.addr("player_mines")
    vm.write_bytes(pm, [1, 30, 56, 2, 56, 120, 8, 120])
    vm.write_u8(vm.addr("player_mines_active"), 1)

    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("all_attacks"), 1)
    vm.write_entity(vm.addr("all_attack_position"), 60, 2, 160, 4)

    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["unmasked"]


def test_six_disjoint_pool_entities_short_circuit_to_masked() -> None:
    """At 6 combined active pool entities (even all disjoint), guard short-circuits to masked."""
    vm = _setup_open_floor_vm()
    # 1 stairs + 2 enemy bullets + 1 player mine + 1 player bullet + 1 object = 6 disjoint entities
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_entity(vm.addr("exit_position"), 60, 4, 140, 16)

    eh = vm.addr("enemy_hazards")
    for s in range(2):
        vm.write_u8(eh + s * 10, 1)
        vm.write_entity(eh + s * 10 + 4, 60, 1, 100 + s * 8, 4)
    vm.write_u8(vm.addr("enemy_hazards_active"), 2)

    pm = vm.addr("player_mines")
    vm.write_bytes(pm, [1, 30, 56, 2, 56, 120, 8, 120])
    vm.write_u8(vm.addr("player_mines_active"), 1)

    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("all_attacks"), 1)
    vm.write_entity(vm.addr("all_attack_position"), 60, 2, 160, 4)

    vm.write_u8(vm.addr("active_objects_count"), 1)
    vm.write_u8(vm.addr("all_objects"), 1)
    vm.write_entity(vm.addr("all_position_objects"), 64, 4, 140, 16)

    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]


def test_bullet_hell_dense_guard_short_circuit_tstates() -> None:
    """Dense Bullet Hell pools short-circuit in O(1) to masked draw with reduced T-states."""
    vm = _setup_open_floor_vm()
    eh = vm.addr("enemy_hazards")
    for s in range(6):
        vm.write_u8(eh + s * 10, 1)
        vm.write_entity(eh + s * 10 + 4, OPEN_X, 1, 130 + s * 6, 4)
    vm.write_u8(vm.addr("enemy_hazards_active"), 6)

    pm = vm.addr("player_mines")
    for m in range(3):
        vm.write_bytes(pm + m * 8, [1, 30, OPEN_X, 2, OPEN_X, 150 + m * 10, 8, 150 + m * 10])
    vm.write_u8(vm.addr("player_mines_active"), 3)

    for b in range(3):
        vm.write_u8(vm.addr("all_attacks") + b * 5, 1)
        vm.write_entity(vm.addr("all_attack_position") + b * 6, OPEN_X, 2, 120 + b * 6, 4)
    vm.write_u8(vm.addr("active_attack_count"), 3)

    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]

    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    t_dense = vm.call("draw_player_early_asm")
    # O(1) short-circuit skips scanning 12 entities (~5,634 T vs ~7,500-8,500+ T baseline)
    assert t_dense < 5800, f"Expected dense short-circuit < 5800 T, got {t_dense} T"


def test_sparse_slot9_tstates_and_stride_accuracy() -> None:
    """Sparse slot-9 scan draws unmasked under tightened T-state budget and detects late-slot overlap."""
    vm = _setup_open_floor_vm()
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(vm.addr("all_attacks") + 9 * 5, 1)
    vm.write_entity(vm.addr("all_attack_position") + 9 * 6, 60, 2, 140, 4)

    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["unmasked"]

    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    t_slot9 = vm.call("draw_player_early_asm")
    # Tightened _pog_slot_loop saves 432 T on 9 skipped slots (~5,146 T vs 5,578 T baseline)
    assert t_slot9 < 5300, f"Expected sparse slot-9 draw < 5300 T, got {t_slot9} T"

    # Moving the slot-9 bullet onto the player must trigger masked fallback (verifies strides 5/6)
    vm.write_entity(vm.addr("all_attack_position") + 9 * 6, OPEN_X + 1, 2, OPEN_Y + 4, 4)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    assert _trace_blitter_calls(vm, "draw_player_early_asm") == ["masked"]

    # Verify late-slot overlap detection for objects (slot 9, strides 1/6), hazards (slot 5, 10/10), mines (slot 2, 8/8)
    vm_obj = _setup_open_floor_vm()
    vm_obj.write_u8(vm_obj.addr("active_objects_count"), 1)
    vm_obj.write_u8(vm_obj.addr("all_objects") + 9, 1)
    vm_obj.write_entity(vm_obj.addr("all_position_objects") + 9 * 6, OPEN_X + 1, 4, OPEN_Y + 2, 16)
    assert _trace_blitter_calls(vm_obj, "draw_player_early_asm") == ["masked"]

    vm_haz = _setup_open_floor_vm()
    eh = vm_haz.addr("enemy_hazards")
    vm_haz.write_u8(vm_haz.addr("enemy_hazards_active"), 1)
    vm_haz.write_u8(eh + 5 * 10, 1)
    vm_haz.write_entity(eh + 5 * 10 + 4, OPEN_X + 1, 1, OPEN_Y + 4, 4)
    assert _trace_blitter_calls(vm_haz, "draw_player_early_asm") == ["masked"]

    vm_mine = _setup_open_floor_vm()
    pm = vm_mine.addr("player_mines")
    vm_mine.write_u8(vm_mine.addr("player_mines_active"), 1)
    vm_mine.write_bytes(pm + 2 * 8, [1, 30, OPEN_X + 1, 2, OPEN_X + 1, OPEN_Y + 4, 8, OPEN_Y + 4])
    assert _trace_blitter_calls(vm_mine, "draw_player_early_asm") == ["masked"]

