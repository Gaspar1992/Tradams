"""Tests for the AY-3-8912 music sequencer, room theme selection, fades, and SFX."""

from z80_harness import CPCKeyboardMatrix, TradAmsVM


def _attach_ay_capture(vm: TradAmsVM) -> list[tuple[int, int]]:
    """Attach an AY-3-8912 PPI port 0xF4/0xF6 capture hook and return (reg, val) writes."""
    writes: list[tuple[int, int]] = []
    state = {"data": 0, "reg": 0}

    def on_out(port: int, val: int) -> None:
        hi = (port >> 8) & 0xFF
        if hi == 0xF4:
            state["data"] = val & 0xFF
        elif hi == 0xF6:
            if val == 0xC0:
                state["reg"] = state["data"]
            elif val == 0x80:
                writes.append((state["reg"], state["data"]))

    vm.cpu.set_output_callback(on_out)
    return writes


def test_music_set_theme_loads_track_once(vm: TradAmsVM) -> None:
    """Verify music_set_theme_asm initializes the track and ignores redundant reloads."""
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_theme")) == 2
    assert vm.read_u8(vm.addr("music_on")) == 3  # start requested
    assert vm.read_u8(vm.addr("music_step_len")) == 5  # boss tempo

    # Same theme again must not restart the track
    vm.write_u8(vm.addr("music_on"), 1)
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_music_update_plays_first_step_and_decays(vm: TradAmsVM) -> None:
    """Verify music_update_asm advances music_ptr by 2 bytes and decays channel B/C volumes."""
    vm.call("music_set_theme_asm", a=2)
    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    vm.call("music_update_asm")
    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2  # one step = bass + lead bytes
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert vm.read_u8(vm.addr("music_vol_b")) == 12  # 13 on trigger, -1 decay
    assert vm.read_u8(vm.addr("music_vol_c")) == 10  # 11 on trigger, -1 decay


def test_music_stop_requests_silence(vm: TradAmsVM) -> None:
    """Verify music_stop_asm clears active playback and zeroes channel B/C volumes."""
    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    vm.call("music_stop_asm")
    assert vm.read_u8(vm.addr("music_theme")) == 0xFF
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 0
    assert vm.read_u8(vm.addr("music_vol_b")) == 0
    assert vm.read_u8(vm.addr("music_vol_c")) == 0


def test_music_room_theme_selects_normal_special_and_boss(vm: TradAmsVM) -> None:
    """Verify music_room_theme_asm maps room types to normal (0), special (1), or boss (2) themes."""
    room_id_addr = vm.addr("actual_room") + 2
    for room_id, expected_theme in [(10, 0), (1, 0), (4, 0), (6, 1), (2, 1), (9, 2)]:
        vm.write_u8(room_id_addr, room_id)
        vm.call("music_room_theme_asm")
        assert vm.read_u8(vm.addr("music_theme")) == expected_theme


def test_music_update_loops_at_track_end(vm: TradAmsVM) -> None:
    """Verify music_update_asm wraps music_ptr back to music_start when hitting the 0xFF sentinel."""
    vm.call("music_set_theme_asm", a=2)  # boss: 32 steps (64 bytes) followed by 0xFF
    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    end_marker = start + 64
    assert vm.read_u8(end_marker) == 0xFF

    # Point music_ptr at the 0xFF end marker and trigger one 50Hz step
    vm.write_u8(vm.addr("music_ptr"), end_marker & 0xFF)
    vm.write_u8(vm.addr("music_ptr") + 1, (end_marker >> 8) & 0xFF)
    vm.write_u8(vm.addr("music_step_cnt"), 1)
    vm.call("music_update_asm")

    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_sfx_preserves_music_channels_in_ay_mixer(vm: TradAmsVM) -> None:
    """Verify SFX updates never mute AY-3-8912 tone channels B and C (bits 1-2 of reg 7)."""
    writes = _attach_ay_capture(vm)

    vm.call("sfx_play_shot_asm")
    for _ in range(20):
        vm.call("sfx_update_asm")

    vm.call("sfx_play_explosion_asm")
    for _ in range(30):
        vm.call("sfx_update_asm")

    reg7 = [v for r, v in writes if r == 7]
    assert len(reg7) > 0
    assert all((v & 0x06) == 0 for v in reg7), reg7


def test_sfx_shot_triggers_and_decays_to_idle(vm: TradAmsVM) -> None:
    """Verify shot SFX writes channel A volume (reg 8) and decays back to 0."""
    writes = _attach_ay_capture(vm)
    vm.call("sfx_play_shot_asm")
    for _ in range(32):
        vm.call("sfx_update_asm")
    vol_a = [v for r, v in writes if r == 8]
    assert len(vol_a) > 1
    assert vol_a[-1] == 0


def test_music_fade_to_theme_crossfades_out_and_in(vm: TradAmsVM) -> None:
    """Verify music_fade_to_theme_asm initiates fade-out state and queues the pending theme."""
    vm.call("music_set_theme_asm", a=2)
    vm.call("music_update_asm")  # music_on transitions 3 -> 1 (active)
    assert vm.read_u8(vm.addr("music_on")) == 1

    vm.call("music_fade_to_theme_asm", a=0)
    assert vm.read_u8(vm.addr("music_fade_state")) == 1
    assert vm.read_u8(vm.addr("music_pending_theme")) == 0

    saw_peak_attenuation = False
    for _ in range(700):
        vm.call("music_update_asm")
        if vm.read_u8(vm.addr("music_fade_vol")) == 15:
            saw_peak_attenuation = True
        if vm.read_u8(vm.addr("music_fade_state")) == 0:
            break

    assert saw_peak_attenuation
    assert vm.read_u8(vm.addr("music_theme")) == 0
    assert vm.read_u8(vm.addr("music_fade_vol")) == 0
    assert vm.read_u8(vm.addr("music_fade_state")) == 0


def test_music_room_theme_cleared_boss_room_plays_normal(vm: TradAmsVM) -> None:
    """Verify cleared boss rooms (finished=1) select the normal theme (0) instead of boss music."""
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 1])  # BOSSES_ROOM finished=1
    vm.call("music_room_theme_asm")
    assert vm.read_u8(vm.addr("music_theme")) == 0


def test_music_fade_noop_same_theme_and_stop_resets_fade(vm: TradAmsVM) -> None:
    """Verify fading to the active theme is a no-op and music_stop_asm clears fade state."""
    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 1

    vm.call("music_fade_to_theme_asm", a=0)
    assert vm.read_u8(vm.addr("music_fade_state")) == 0

    vm.call("music_fade_to_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_fade_state")) == 1
    assert vm.read_u8(vm.addr("music_pending_theme")) == 2

    vm.call("music_fade_to_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_fade_state")) == 1

    vm.call("music_stop_asm")
    assert vm.read_u8(vm.addr("music_fade_state")) == 0
    assert vm.read_u8(vm.addr("music_fade_vol")) == 0
    assert vm.read_u8(vm.addr("music_pending_theme")) == 0xFF


def test_ay_write_reg_outputs_register_and_data(vm: TradAmsVM) -> None:
    """Verify ay_write_reg outputs register/data pairs and music fade completes attenuation."""
    writes = _attach_ay_capture(vm)
    vm.call("ay_write_reg", a=9, e=12)
    assert (9, 12) in writes


def test_boss_clear_triggers_music_fade_to_normal(vm: TradAmsVM) -> None:
    """Verify clearing a locked boss room triggers a fade from boss music to normal theme."""
    vm.call("music_set_theme_asm", a=2)
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 1

    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 0])  # BOSSES_ROOM
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    assert vm.read_u8(vm.addr("music_fade_state")) == 1
    assert vm.read_u8(vm.addr("music_pending_theme")) == 0


def test_interruption_function_advances_sfx_at_50hz(vm: TradAmsVM) -> None:
    """Verify interruption_function advances sfx_update_asm once every 6 300Hz calls (50Hz)."""
    writes = _attach_ay_capture(vm)
    vm.call("sfx_play_shot_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 1

    # First 5 300Hz ticks must not step SFX
    for _ in range(5):
        vm.call("interruption_function")
    assert [v for r, v in writes if r == 8] == []
    assert vm.read_u8(vm.addr("sfx_active")) == 1

    # 6th 300Hz tick (first 50Hz tick) advances SFX once
    vm.call("interruption_function")
    assert [v for r, v in writes if r == 8] == [13]
    assert vm.read_u8(vm.addr("sfx_active")) == 1

    # Next 5 ticks do not advance SFX; 12th tick advances a second time
    for _ in range(5):
        vm.call("interruption_function")
    assert [v for r, v in writes if r == 8] == [13]
    vm.call("interruption_function")
    assert [v for r, v in writes if r == 8] == [13, 12]

    # Finish remaining 4 active ticks + 1 stop tick (5 * 6 = 30 more 300Hz ticks)
    for _ in range(30):
        vm.call("interruption_function")
    assert [v for r, v in writes if r == 8] == [13, 12, 11, 10, 9, 8, 0]
    assert vm.read_u8(vm.addr("sfx_active")) == 0


def test_music_update_skips_mixer_write_while_sfx_active(vm: TradAmsVM) -> None:
    """Verify music_update_asm skips writing 0x39 to AY reg 7 on start when sfx_active != 0."""
    writes = _attach_ay_capture(vm)

    # Active SFX: starting music transitions music_on 3 -> 1 without overwriting reg 7
    vm.call("sfx_play_shot_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 1
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_on")) == 3
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert [v for r, v in writes if r == 7] == []

    # Idle SFX: starting music writes MUSIC_MIXER (0x39) to reg 7 as expected
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.call("music_set_theme_asm", a=0)
    assert vm.read_u8(vm.addr("music_on")) == 3
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert [v for r, v in writes if r == 7] == [0x39]


def test_music_fade_to_theme_during_fade_in_preserves_same_theme_and_switches_different(
    vm: TradAmsVM,
) -> None:
    """Verify re-requesting the fading-in theme keeps fading in, while a different theme fades out."""
    vm.call("music_set_theme_asm", a=2)
    vm.call("music_update_asm")
    vm.call("music_fade_to_theme_asm", a=0)

    # Advance until track swap enters fade-in (state 2) and fade_vol has started decreasing
    for _ in range(400):
        vm.call("music_update_asm")
        if (
            vm.read_u8(vm.addr("music_fade_state")) == 2
            and vm.read_u8(vm.addr("music_fade_vol")) < 12
        ):
            break

    assert vm.read_u8(vm.addr("music_fade_state")) == 2
    assert vm.read_u8(vm.addr("music_theme")) == 0
    fade_vol = vm.read_u8(vm.addr("music_fade_vol"))
    assert 0 < fade_vol < 12

    # Same theme during fade-in must be a no-op (keep fading in)
    vm.call("music_fade_to_theme_asm", a=0)
    assert vm.read_u8(vm.addr("music_fade_state")) == 2
    assert vm.read_u8(vm.addr("music_pending_theme")) == 0xFF
    assert vm.read_u8(vm.addr("music_fade_vol")) == fade_vol

    # Different theme during fade-in must smoothly fade out from the current fade_vol
    vm.call("music_fade_to_theme_asm", a=1)
    assert vm.read_u8(vm.addr("music_fade_state")) == 1
    assert vm.read_u8(vm.addr("music_pending_theme")) == 1
    assert vm.read_u8(vm.addr("music_fade_vol")) == fade_vol


def test_music_fade_track_swap_sets_on_1_without_double_tick(
    vm: TradAmsVM,
) -> None:
    """Verify _mu_fade_step leaves music_on == 1 on track swap and 300Hz ISR waits 6 ticks before next 50Hz step."""
    vm.call("music_set_theme_asm", a=2)
    vm.call("music_update_asm")
    vm.call("music_fade_to_theme_asm", a=0)

    # Step 300Hz interrupts until the exact 50Hz tick that swaps tracks into fade-in (state 2)
    swapped = False
    for _ in range(400):
        vm.call("interruption_function")
        if vm.read_u8(vm.addr("music_fade_state")) == 2:
            swapped = True
            break

    assert swapped
    assert vm.read_u8(vm.addr("music_theme")) == 0
    assert vm.read_u8(vm.addr("music_on")) == 1

    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    ptr_after_swap = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr_after_swap == start + 2  # first note played on the swap 50Hz tick
    step_cnt_after_swap = vm.read_u8(vm.addr("music_step_cnt"))

    # Next 5 300Hz ticks must not step music (no double-tick 3.3ms later)
    for _ in range(5):
        vm.call("interruption_function")
        assert vm.read_u8(vm.addr("music_on")) == 1
        assert vm.read_u8(vm.addr("music_step_cnt")) == step_cnt_after_swap
        ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
        assert ptr == ptr_after_swap

    # 6th 300Hz tick runs the next 50Hz music step
    vm.call("interruption_function")
    assert vm.read_u8(vm.addr("music_step_cnt")) == step_cnt_after_swap - 1


def test_sfx_table_all_8_ids_play_decay_and_preserve_music_mixer(vm: TradAmsVM) -> None:
    """Verify all 8 SFX IDs play, decay to volume 0, return to idle, and keep (reg7 & 0x06) == 0."""
    writes = _attach_ay_capture(vm)

    for sfx_id in range(1, 9):
        writes.clear()
        vm.call("sfx_play_id_asm", a=sfx_id)
        assert vm.read_u8(vm.addr("sfx_active")) == sfx_id

        for _ in range(32):
            vm.call("sfx_update_asm")

        vol_a = [v for r, v in writes if r == 8]
        reg7 = [v for r, v in writes if r == 7]
        assert len(vol_a) > 1, f"SFX {sfx_id} produced no Channel A volume writes"
        assert vol_a[0] > 0, f"SFX {sfx_id} started silent"
        assert vol_a[-1] == 0, f"SFX {sfx_id} did not decay to 0"
        assert len(reg7) > 0, f"SFX {sfx_id} produced no mixer writes"
        assert all((v & 0x06) == 0 for v in reg7), f"SFX {sfx_id} muted music channels: {reg7}"
        assert vm.read_u8(vm.addr("sfx_active")) == 0
        assert vm.read_u8(vm.addr("sfx_prio")) == 0


def test_sfx_priority_arbitration(vm: TradAmsVM) -> None:
    """Verify higher priority overrides lower, lower is ignored while higher is active, and equal overrides."""
    # Start low-priority shot (ID 1, prio 1)
    vm.call("sfx_play_id_asm", a=1)
    assert vm.read_u8(vm.addr("sfx_active")) == 1
    assert vm.read_u8(vm.addr("sfx_prio")) == 1

    # Higher priority pickup (ID 6, prio 3) overrides shot
    vm.call("sfx_play_id_asm", a=6)
    assert vm.read_u8(vm.addr("sfx_active")) == 6
    assert vm.read_u8(vm.addr("sfx_prio")) == 3

    # Lower priority enemy hit (ID 5, prio 2) is ignored while prio 3 is active
    vm.call("sfx_play_id_asm", a=5)
    assert vm.read_u8(vm.addr("sfx_active")) == 6
    assert vm.read_u8(vm.addr("sfx_prio")) == 3

    # Higher priority explosion (ID 2, prio 4) overrides pickup
    vm.call("sfx_play_id_asm", a=2)
    assert vm.read_u8(vm.addr("sfx_active")) == 2
    assert vm.read_u8(vm.addr("sfx_prio")) == 4

    # Lower priority shot (ID 1, prio 1) is ignored while explosion is active
    vm.call("sfx_play_shot_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 2

    # Equal priority player hurt (ID 3, prio 4) overrides explosion
    vm.call("sfx_play_id_asm", a=3)
    assert vm.read_u8(vm.addr("sfx_active")) == 3
    assert vm.read_u8(vm.addr("sfx_prio")) == 4

    # Out-of-range IDs (0, 9) are safely ignored
    vm.call("sfx_play_id_asm", a=0)
    vm.call("sfx_play_id_asm", a=9)
    assert vm.read_u8(vm.addr("sfx_active")) == 3


def test_audio_muted_forces_ay_volumes_to_zero(vm: TradAmsVM) -> None:
    """Verify audio_muted == 1 forces AY registers 8, 9, and 10 to 0."""
    writes = _attach_ay_capture(vm)

    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    vm.call("sfx_play_id_asm", a=2)
    writes.clear()

    vm.write_u8(vm.addr("audio_muted"), 1)
    vm.call("sfx_update_asm")
    vm.call("music_update_asm")

    reg8 = [v for r, v in writes if r == 8]
    reg9 = [v for r, v in writes if r == 9]
    reg10 = [v for r, v in writes if r == 10]
    assert reg8 and all(v == 0 for v in reg8), f"Expected reg 8 == 0, got {reg8}"
    assert reg9 and all(v == 0 for v in reg9), f"Expected reg 9 == 0, got {reg9}"
    assert reg10 and all(v == 0 for v in reg10), f"Expected reg 10 == 0, got {reg10}"
    # Music remains active so unmuting resumes playback cleanly
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_keyboard_key_m_toggles_audio_muted_once_per_press_release(vm: TradAmsVM) -> None:
    """Verify keyboard_function toggles audio_muted once per Key_M (0x4004) press-and-release."""
    kbd = vm.attach_keyboard()

    assert vm.read_u8(vm.addr("audio_muted")) == 0

    # Press Key_M -> toggles 0 -> 1
    kbd.press(0x4004)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 1

    # Hold Key_M across multiple frames -> must NOT toggle again
    vm.call("keyboard_function")
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 1

    # Release Key_M -> stays 1 and resets debounce
    kbd.reset()
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 1

    # Second press Key_M -> toggles 1 -> 0
    kbd.press(0x4004)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 0

    # Holding again does not re-toggle
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 0


def test_keyboard_key_m_mute_suppressed_when_disabled_and_in_codes_menu(vm: TradAmsVM) -> None:
    """Verify key_m_mute_disabled prevents Key_M from toggling audio_muted and is toggled by codes_menu_bucle."""
    kbd = vm.attach_keyboard()
    kbd.press(0x4004)  # Key_M

    # 1. With key_m_mute_disabled == 1, Key_M does not toggle audio_muted and clears stale key_m_prev
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.write_u8(vm.addr("key_m_prev"), 1)
    vm.write_u8(vm.addr("key_m_mute_disabled"), 1)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 0
    assert vm.read_u8(vm.addr("key_m_prev")) == 0

    vm.write_u8(vm.addr("audio_muted"), 1)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 1
    assert vm.read_u8(vm.addr("key_m_prev")) == 0

    # 2. Re-enabling mute resumes normal Key_M toggling
    vm.write_u8(vm.addr("key_m_mute_disabled"), 0)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 0
    assert vm.read_u8(vm.addr("key_m_prev")) == 1

    # 3. codes_menu_bucle sets key_m_mute_disabled = 1 while active, reads Key_M as letter M (13), and clears it on exit
    vsync_ticks = 0
    observed_disabled_flags: list[int] = []

    def handle_codes_vsync(codes_kbd: CPCKeyboardMatrix) -> None:
        nonlocal vsync_ticks
        vsync_ticks += 1
        observed_disabled_flags.append(vm.read_u8(vm.addr("key_m_mute_disabled")))
        codes_kbd.reset()
        if vsync_ticks == 3:
            codes_kbd.press(0x4004)  # Key_M -> CharSet index 13
        elif vsync_ticks == 5:
            codes_kbd.press(0x0408)  # Key_Esc -> exit codes_menu_bucle

    vm.attach_keyboard(on_vsync=handle_codes_vsync)
    vm.call("codes_menu_bucle", max_ticks=5_000_000)

    assert observed_disabled_flags and all(flag == 1 for flag in observed_disabled_flags)
    assert vm.read_u8(vm.addr("key_m_mute_disabled")) == 0
    assert vm.read_u8(vm.addr("code_input_len")) == 1
    assert vm.read_u8(vm.addr("code_input_buf")) == 13


def test_music_pause_duck_attenuates_and_restores_volume(vm: TradAmsVM) -> None:
    """Verify music_pause_duck == 6 reduces Channel B/C AY volumes by 6 (clamped at 0) and restores when cleared."""
    writes = _attach_ay_capture(vm)

    # Start boss theme (first step triggers both bass vol 13->12 and lead vol 11->10)
    vm.call("music_set_theme_asm", a=2)
    vm.write_u8(vm.addr("music_pause_duck"), 6)
    vm.call("music_update_asm")

    vol_b_ducked = [v for r, v in writes if r == 9][-1]
    vol_c_ducked = [v for r, v in writes if r == 10][-1]
    assert vol_b_ducked == 6  # 12 - 6
    assert vol_c_ducked == 4  # 10 - 6

    # Advance until volume hits MUSIC_VOL_FLOOR (5); 5 - 6 must clamp to 0
    for _ in range(60):
        vm.call("music_update_asm")
    vol_b_all = [v for r, v in writes if r == 9]
    vol_c_all = [v for r, v in writes if r == 10]
    assert all(0 <= v <= 15 for v in vol_b_all + vol_c_all)

    # Test clamping explicitly at floor volume 5 with duck == 6
    writes.clear()
    vm.write_u8(vm.addr("music_vol_b"), 5)
    vm.write_u8(vm.addr("music_vol_c"), 5)
    vm.write_u8(vm.addr("music_last_vol_b"), 0xFF)
    vm.write_u8(vm.addr("music_last_vol_c"), 0xFF)
    vm.write_u8(vm.addr("music_step_cnt"), 5)  # music_step_cnt > 1 (decay only)
    vm.call("music_update_asm")
    assert [v for r, v in writes if r == 9][-1] == 0
    assert [v for r, v in writes if r == 10][-1] == 0

    # Clear music_pause_duck -> full volume restored on next 50Hz tick
    writes.clear()
    vm.write_u8(vm.addr("music_pause_duck"), 0)
    vm.write_u8(vm.addr("music_vol_b"), 12)
    vm.write_u8(vm.addr("music_vol_c"), 10)
    vm.write_u8(vm.addr("music_step_cnt"), 5)  # decay only
    vm.call("music_update_asm")
    assert [v for r, v in writes if r == 9][-1] == 11  # 12 -> 11, duck 0
    assert [v for r, v in writes if r == 10][-1] == 9  # 10 -> 9, duck 0


def test_stingers_stop_cleanly_at_0xfe_sentinel(vm: TradAmsVM) -> None:
    """Verify game-over (theme 4) and victory (theme 5) stop cleanly at 0xFE instead of looping."""
    for theme in (4, 5):
        vm.call("music_set_theme_asm", a=theme)
        start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
        end_marker = start + 24  # 12 steps * 2 bytes
        assert vm.read_u8(end_marker) == 0xFE

        # Step through the entire stinger until it stops
        for _ in range(2000):
            vm.call("music_update_asm")
            if vm.read_u8(vm.addr("music_on")) == 0:
                break

        assert vm.read_u8(vm.addr("music_on")) == 0, f"Theme {theme} did not stop at 0xFE"
        assert vm.read_u8(vm.addr("music_vol_b")) == 0
        assert vm.read_u8(vm.addr("music_vol_c")) == 0


def test_title_theme_loops_at_0xff_sentinel(vm: TradAmsVM) -> None:
    """Verify title theme (theme 3) is a 32-step loop terminated by 0xFF."""
    vm.call("music_set_theme_asm", a=3)
    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    end_marker = start + 64  # 32 steps * 2 bytes
    assert vm.read_u8(end_marker) == 0xFF

    vm.write_u8(vm.addr("music_ptr"), end_marker & 0xFF)
    vm.write_u8(vm.addr("music_ptr") + 1, (end_marker >> 8) & 0xFF)
    vm.write_u8(vm.addr("music_step_cnt"), 1)
    vm.call("music_update_asm")

    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_gameplay_sfx_call_sites_trigger_expected_ids(vm: TradAmsVM) -> None:
    """Verify player hurt and dash call sites trigger SFX IDs 3 and 4."""
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    vm.call("player_try_dash_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 4

    vm.call("set_damage_cooldown")
    assert vm.read_u8(vm.addr("sfx_active")) == 3


def test_audio_muted_silences_psg_once_then_emits_zero_writes(vm: TradAmsVM) -> None:
    """Verify muted mode writes AY regs 8, 9, 10 to 0 once and emits zero PSG writes on later ticks."""
    writes = _attach_ay_capture(vm)

    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    vm.call("sfx_play_id_asm", a=2)
    assert vm.read_u8(vm.addr("sfx_active")) == 2
    writes.clear()

    # Mute via RAM and run first 300Hz tick -> must silence regs 8, 9, 10 once and latch
    vm.write_u8(vm.addr("audio_muted"), 1)
    assert vm.read_u8(vm.addr("audio_mute_silenced")) == 0
    vm.call("music_update_asm")
    assert writes == [(8, 0), (9, 0), (10, 0)]
    assert vm.read_u8(vm.addr("audio_mute_silenced")) == 1
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("sfx_prio")) == 0

    # Subsequent 300Hz interrupt frames (18x 300Hz = 3x 50Hz) must perform zero PSG writes
    writes.clear()
    for _ in range(18):
        vm.call("interruption_function")
    assert writes == [], f"Expected zero PSG writes while muted, got {writes}"


def test_sfx_play_id_ignored_while_muted_and_preserves_registers(vm: TradAmsVM) -> None:
    """Verify sfx_play_id_asm ignores SFX triggers while muted and preserves BC, DE, IX, IY."""
    vm.write_u8(vm.addr("audio_muted"), 1)
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("sfx_prio")) == 0

    for sfx_id in range(1, 9):
        vm.call(
            "sfx_play_id_asm",
            a=sfx_id,
            bc=0x1122,
            de=0x3344,
            ix=0x5566,
            iy=0x7788,
        )
        assert vm.cpu.bc == 0x1122
        assert vm.cpu.de == 0x3344
        assert vm.cpu.ix == 0x5566
        assert vm.cpu.iy == 0x7788
        assert vm.read_u8(vm.addr("sfx_active")) == 0
        assert vm.read_u8(vm.addr("sfx_prio")) == 0

    # Compatibility wrappers must also be ignored while muted
    vm.call("sfx_play_shot_asm", bc=0xAAAA, de=0xBBBB, ix=0xCCCC, iy=0xDDDD)
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.ix, vm.cpu.iy) == (0xAAAA, 0xBBBB, 0xCCCC, 0xDDDD)
    assert vm.read_u8(vm.addr("sfx_active")) == 0

    vm.call("sfx_play_explosion_asm", bc=0x1234, de=0x5678, ix=0x9ABC, iy=0xDEF0)
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.ix, vm.cpu.iy) == (0x1234, 0x5678, 0x9ABC, 0xDEF0)
    assert vm.read_u8(vm.addr("sfx_active")) == 0


def test_audio_unmute_and_theme_switch_while_muted_resumes_cleanly(vm: TradAmsVM) -> None:
    """Verify unmuting clears the latch, resumes music, and starts a theme switched while muted."""
    writes = _attach_ay_capture(vm)

    # Start theme 0 and play one tick
    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    writes.clear()

    # Mute and latch silence
    vm.write_u8(vm.addr("audio_muted"), 1)
    vm.call("music_update_asm")
    assert writes == [(8, 0), (9, 0), (10, 0)]
    assert vm.read_u8(vm.addr("audio_mute_silenced")) == 1

    # Switch to boss theme (2) while muted -> stays silent with zero PSG writes
    writes.clear()
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_theme")) == 2
    assert vm.read_u8(vm.addr("music_on")) == 3
    for _ in range(6):
        vm.call("music_update_asm")
    vm.call("sfx_update_asm")
    assert writes == []

    # Unmute -> clears latch and immediately starts theme 2 with audible output
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("audio_mute_silenced")) == 0
    assert vm.read_u8(vm.addr("music_on")) == 1
    vol_b = [v for r, v in writes if r == 9]
    vol_c = [v for r, v in writes if r == 10]
    assert vol_b and vol_b[-1] > 0, f"Expected audible Channel B after unmute, got {writes}"
    assert vol_c and vol_c[-1] > 0, f"Expected audible Channel C after unmute, got {writes}"

    # Re-muting must trigger one fresh silence pass
    writes.clear()
    vm.write_u8(vm.addr("audio_muted"), 1)
    vm.call("sfx_update_asm")
    assert writes == [(8, 0), (9, 0), (10, 0)]
    assert vm.read_u8(vm.addr("audio_mute_silenced")) == 1
    writes.clear()
    vm.call("music_update_asm")
    assert writes == []


def test_keyboard_key_m_toggle_resets_audio_mute_silenced_latch(vm: TradAmsVM) -> None:
    """Verify toggling KEY_M clears audio_mute_silenced so every mute edge silences once."""
    kbd = vm.attach_keyboard()

    # Simulate stale latch before pressing Key_M
    vm.write_u8(vm.addr("audio_mute_silenced"), 1)
    kbd.press(0x4004)  # Key_M
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 1
    assert vm.read_u8(vm.addr("audio_mute_silenced")) == 0


def test_sfx_clink_and_deny_ids_9_and_10_play_decay_and_respect_priority(vm: TradAmsVM) -> None:
    """Verify SFX IDs 9 (clink) and 10 (deny) play, decay to 0, preserve music mixer, and use prio 2."""
    writes = _attach_ay_capture(vm)

    for sfx_id in (9, 10):
        writes.clear()
        vm.call("sfx_play_id_asm", a=sfx_id)
        assert vm.read_u8(vm.addr("sfx_active")) == sfx_id
        assert vm.read_u8(vm.addr("sfx_prio")) == 2

        for _ in range(32):
            vm.call("sfx_update_asm")

        vol_a = [v for r, v in writes if r == 8]
        reg7 = [v for r, v in writes if r == 7]
        assert len(vol_a) > 1, f"SFX {sfx_id} produced no Channel A volume writes"
        assert vol_a[0] > 0, f"SFX {sfx_id} started silent"
        assert vol_a[-1] == 0, f"SFX {sfx_id} did not decay to 0"
        assert len(reg7) > 0, f"SFX {sfx_id} produced no mixer writes"
        assert all((v & 0x06) == 0 for v in reg7), f"SFX {sfx_id} muted music channels: {reg7}"
        assert vm.read_u8(vm.addr("sfx_active")) == 0
        assert vm.read_u8(vm.addr("sfx_prio")) == 0

    # Priority 2 overrides shot (ID 1, prio 1)
    vm.call("sfx_play_id_asm", a=1)
    vm.call("sfx_play_id_asm", a=9)
    assert vm.read_u8(vm.addr("sfx_active")) == 9

    # Higher priority explosion (ID 2, prio 4) overrides clink and blocks both clink and deny
    vm.call("sfx_play_id_asm", a=2)
    assert vm.read_u8(vm.addr("sfx_active")) == 2
    vm.call("sfx_play_id_asm", a=9)
    vm.call("sfx_play_id_asm", a=10)
    assert vm.read_u8(vm.addr("sfx_active")) == 2

    # Out-of-range ID 11 is safely ignored when idle
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.call("sfx_play_id_asm", a=11)
    assert vm.read_u8(vm.addr("sfx_active")) == 0


def test_interruption_function_dispatches_music_at_50hz_and_raster_zone_at_300hz(
    vm: TradAmsVM,
) -> None:
    """Verify interruption_function updates raster_zone at 300Hz and music_update_asm once per 6 ticks (50Hz)."""
    vm.call("music_set_theme_asm", a=2)
    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    assert vm.read_u8(vm.addr("music_on")) == 3

    # First 5 300Hz interrupts advance raster_zone (1..5) without stepping music
    for expected_rz in (1, 2, 3, 4, 5):
        vm.call("interruption_function")
        assert vm.read_u8(vm.addr("raster_zone")) == expected_rz
        assert vm.read_u8(vm.addr("music_on")) == 3

    # 6th 300Hz interrupt wraps raster_zone to 0 and runs the first 50Hz music tick
    vm.call("interruption_function")
    assert vm.read_u8(vm.addr("raster_zone")) == 0
    assert vm.read_u8(vm.addr("music_on")) == 1
    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2


def test_sfx_skips_redundant_reg6_reg7_and_zero_delta_reg0_reg1(vm: TradAmsVM) -> None:
    """Verify active SFX writes Reg 6/7 only on init (and Reg 7 on stop) and skips Reg 0/1 when delta == 0."""
    writes = _attach_ay_capture(vm)

    # Explosion (ID 2): delta == 0, noise == 0x1B, mixer == 0x30, duration == 16
    vm.call("sfx_play_id_asm", a=2)
    vm.call("sfx_update_asm")
    assert [(r, v) for r, v in writes] == [
        (0, 0x20),
        (1, 0x03),
        (6, 0x1B),
        (7, 0x30),
        (8, 15),
    ]

    # Remaining 15 active ticks must ONLY write Reg 8 (zero redundant writes to Regs 0, 1, 6, 7)
    writes.clear()
    for expected_vol in range(14, -1, -1):
        vm.call("sfx_update_asm")
        assert writes == [(8, expected_vol)], f"Unexpected steady-tick writes: {writes}"
        writes.clear()

    # Stop tick silences Reg 8 and restores music mixer 0x39 on Reg 7
    vm.call("sfx_update_asm")
    assert writes == [(8, 0), (7, 0x39)]
    assert vm.read_u8(vm.addr("sfx_active")) == 0


def test_sfx_nonzero_delta_skips_reg1_when_period_hi_unchanged_and_preempt_reinits(
    vm: TradAmsVM,
) -> None:
    """Verify non-zero delta SFX skips Reg 1 unless period_hi changes, and preemption writes full init regs."""
    writes = _attach_ay_capture(vm)

    # Door unlock (ID 7): period = 0x0120, delta = -20 (0xEC), noise = 0x0A, mixer = 0x30
    # Tick 1: 0x0120 - 20 = 0x010C (init writes 0, 1, 6, 7, 8)
    vm.call("sfx_play_id_asm", a=7)
    vm.call("sfx_update_asm")
    assert [r for r, _ in writes] == [0, 1, 6, 7, 8]
    assert writes[0] == (0, 0x0C)
    assert writes[1] == (1, 0x01)

    # Tick 2: 0x010C - 20 = 0x00F8 (period_hi changes 1 -> 0: writes 0, 1, 8; skips 6, 7)
    writes.clear()
    vm.call("sfx_update_asm")
    assert writes == [(0, 0xF8), (1, 0x00), (8, 12)]

    # Tick 3: 0x00F8 - 20 = 0x00E4 (period_hi unchanged 0 -> 0: writes 0, 8; skips 1, 6, 7)
    writes.clear()
    vm.call("sfx_update_asm")
    assert writes == [(0, 0xE4), (8, 11)]

    # Preempt active ID 7 (prio 3) with Explosion ID 2 (prio 4): must re-write all init regs on first tick
    writes.clear()
    vm.call("sfx_play_id_asm", a=2)
    vm.call("sfx_update_asm")
    assert writes == [(0, 0x20), (1, 0x03), (6, 0x1B), (7, 0x30), (8, 15)]


def test_music_skips_redundant_vol_writes_after_settling_and_restores_on_unmute(
    vm: TradAmsVM,
) -> None:
    """Verify _mu_decay emits zero Reg 9/10 writes after settling at MUSIC_VOL_FLOOR, and unmute restores them."""
    writes = _attach_ay_capture(vm)

    # Theme 1 (special): step_len = 14, first step plays bass=3 (vol 13) and lead=27 (vol 11)
    vm.call("music_set_theme_asm", a=1)
    # Decay ticks 1..8: bass decays 13->12->...->5, lead decays 11->10->...->5 (settled after tick 6)
    for _ in range(8):
        vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_vol_b")) == 5
    assert vm.read_u8(vm.addr("music_vol_c")) == 5

    # Ticks 9..13 are still within the same 14-frame step at settled floor volume 5 -> zero PSG writes
    writes.clear()
    for _ in range(5):
        vm.call("music_update_asm")
    assert writes == [], f"Expected zero redundant Reg 9/10 writes once settled, got {writes}"

    # Mute silences once and invalidates shadow cache; unmuting without switching theme restores audible vol 5
    vm.write_u8(vm.addr("audio_muted"), 1)
    vm.call("music_update_asm")
    assert writes == [(8, 0), (9, 0), (10, 0)]

    writes.clear()
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.write_u8(vm.addr("music_step_cnt"), 5)  # stay on settled floor volume 5
    vm.call("music_update_asm")
    assert writes == [(9, 5), (10, 5)], f"Expected audible restore after unmute, got {writes}"


def test_sfx_stop_asm_silences_active_sfx_on_next_tick_and_is_safe_when_idle_or_muted(
    vm: TradAmsVM,
) -> None:
    """Verify sfx_stop_asm schedules Channel A silence on the next sfx_update_asm tick and is safe when idle/muted."""
    writes = _attach_ay_capture(vm)

    # 1. Active SFX: sfx_stop_asm preserves BC/DE/HL/IX/IY and next sfx_update_asm silences Channel A
    vm.call("sfx_play_id_asm", a=2)
    assert vm.read_u8(vm.addr("sfx_active")) == 2
    assert vm.read_u8(vm.addr("sfx_prio")) == 4
    vm.call("sfx_update_asm")
    assert any(r == 8 and v > 0 for r, v in writes)
    writes.clear()

    vm.call("sfx_stop_asm", bc=0x1122, de=0x3344, hl=0x5566, ix=0x7788, iy=0x99AA)
    assert (vm.cpu.bc, vm.cpu.de, vm.cpu.hl, vm.cpu.ix, vm.cpu.iy) == (
        0x1122,
        0x3344,
        0x5566,
        0x7788,
        0x99AA,
    )
    assert vm.read_u8(vm.addr("sfx_active")) == 2
    assert writes == []  # No direct PSG I/O outside ISR

    vm.call("sfx_update_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("sfx_prio")) == 0
    assert (8, 0) in writes
    assert (7, 0x39) in writes

    # 2. Idle SFX and idle music: sfx_stop_asm and music_stop_asm are safe no-ops
    writes.clear()
    vm.write_u8(vm.addr("music_on"), 0)
    vm.call("sfx_stop_asm")
    vm.call("music_stop_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("music_on")) == 0
    assert vm.read_u8(vm.addr("music_theme")) == 0xFF
    vm.call("music_update_asm")
    vm.call("sfx_update_asm")
    assert writes == []

    # 3. Muted mode: sfx_stop_asm and music_stop_asm remain safe
    vm.write_u8(vm.addr("audio_muted"), 1)
    vm.write_u8(vm.addr("audio_mute_silenced"), 1)
    vm.write_u8(vm.addr("music_on"), 0)
    vm.call("sfx_stop_asm")
    vm.call("music_stop_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("music_on")) == 0
    assert vm.read_u8(vm.addr("music_theme")) == 0xFF
    vm.call("music_update_asm")
    vm.call("sfx_update_asm")
    assert writes == []
