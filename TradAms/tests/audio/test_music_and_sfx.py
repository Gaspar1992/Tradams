"""Tests for the AY-3-8912 music sequencer, room theme selection, fades, and SFX."""

from z80_harness import TradAmsVM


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

    # Point music_ptr at the 0xFF end marker and trigger one step
    vm.write_u8(vm.addr("music_ptr"), end_marker & 0xFF)
    vm.write_u8(vm.addr("music_ptr") + 1, (end_marker >> 8) & 0xFF)
    vm.write_u8(vm.addr("music_on") + 1, 1)  # music_div = 1
    vm.write_u8(vm.addr("music_on") + 2, 1)  # music_step_cnt = 1
    vm.call("music_update_asm")

    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_sfx_preserves_music_channels_in_ay_mixer(vm: TradAmsVM) -> None:
    """Verify SFX updates never mute AY-3-8912 tone channels B and C (bits 1-2 of reg 7)."""
    ay_state = {"data": 0, "reg": 0, "reg7": []}

    def on_out(port: int, val: int) -> None:
        """Capture AY-3-8912 PPI port writes (0xF4xx data, 0xF6xx latch/write)."""
        hi = (port >> 8) & 0xFF
        if hi == 0xF4:
            ay_state["data"] = val & 0xFF
        elif hi == 0xF6:
            if val == 0xC0:
                ay_state["reg"] = ay_state["data"]
            elif val == 0x80 and ay_state["reg"] == 7:
                ay_state["reg7"].append(ay_state["data"])

    vm.cpu.set_output_callback(on_out)

    vm.call("sfx_play_shot_asm")
    for _ in range(20):
        vm.call("sfx_update_asm")

    vm.call("sfx_play_explosion_asm")
    for _ in range(30):
        vm.call("sfx_update_asm")

    assert len(ay_state["reg7"]) > 0
    assert all((v & 0x06) == 0 for v in ay_state["reg7"]), ay_state["reg7"]



def test_sfx_shot_triggers_and_decays_to_idle(vm: TradAmsVM) -> None:
    """Verify shot SFX writes channel A volume (reg 8) and decays back to 0."""
    ay = {"data": 0, "reg": 0, "vol_a": []}

    def on_out(port: int, val: int) -> None:
        """Capture AY-3-8912 register 8 (channel A amplitude) writes."""
        hi = (port >> 8) & 0xFF
        if hi == 0xF4:
            ay["data"] = val & 0xFF
        elif hi == 0xF6:
            if val == 0xC0:
                ay["reg"] = ay["data"]
            elif val == 0x80 and ay["reg"] == 8:
                ay["vol_a"].append(ay["data"])

    vm.cpu.set_output_callback(on_out)
    vm.call("sfx_play_shot_asm")
    for _ in range(32):
        vm.call("sfx_update_asm")
    assert len(ay["vol_a"]) > 1
    assert ay["vol_a"][-1] == 0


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
    writes = []
    state = {"data": 0, "reg": 0}

    def on_out(port: int, val: int) -> None:
        """Record (register, data) pairs latched to the AY-3-8912 PSG."""
        hi = (port >> 8) & 0xFF
        if hi == 0xF4:
            state["data"] = val & 0xFF
        elif hi == 0xF6:
            if val == 0xC0:
                state["reg"] = state["data"]
            elif val == 0x80:
                writes.append((state["reg"], state["data"]))

    vm.cpu.set_output_callback(on_out)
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
    ay = {"data": 0, "reg": 0, "vol_a": []}

    def on_out(port: int, val: int) -> None:
        """Capture AY-3-8912 register 8 (channel A amplitude) writes."""
        hi = (port >> 8) & 0xFF
        if hi == 0xF4:
            ay["data"] = val & 0xFF
        elif hi == 0xF6:
            if val == 0xC0:
                ay["reg"] = ay["data"]
            elif val == 0x80 and ay["reg"] == 8:
                ay["vol_a"].append(ay["data"])

    vm.cpu.set_output_callback(on_out)
    vm.call("sfx_play_shot_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 1

    # First 5 300Hz ticks must not step SFX
    for _ in range(5):
        vm.call("interruption_function")
    assert ay["vol_a"] == []
    assert vm.read_u8(vm.addr("sfx_active")) == 1

    # 6th 300Hz tick (first 50Hz tick) advances SFX once
    vm.call("interruption_function")
    assert ay["vol_a"] == [13]
    assert vm.read_u8(vm.addr("sfx_active")) == 1

    # Next 5 ticks do not advance SFX; 12th tick advances a second time
    for _ in range(5):
        vm.call("interruption_function")
    assert ay["vol_a"] == [13]
    vm.call("interruption_function")
    assert ay["vol_a"] == [13, 12]

    # Finish remaining 4 active ticks + 1 stop tick (5 * 6 = 30 more 300Hz ticks)
    for _ in range(30):
        vm.call("interruption_function")
    assert ay["vol_a"] == [13, 12, 11, 10, 9, 8, 0]
    assert vm.read_u8(vm.addr("sfx_active")) == 0


def test_music_update_skips_mixer_write_while_sfx_active(vm: TradAmsVM) -> None:
    """Verify music_update_asm skips writing 0x39 to AY reg 7 on start when sfx_active != 0."""
    ay = {"data": 0, "reg": 0, "reg7": []}

    def on_out(port: int, val: int) -> None:
        """Capture AY-3-8912 register 7 (mixer) writes."""
        hi = (port >> 8) & 0xFF
        if hi == 0xF4:
            ay["data"] = val & 0xFF
        elif hi == 0xF6:
            if val == 0xC0:
                ay["reg"] = ay["data"]
            elif val == 0x80 and ay["reg"] == 7:
                ay["reg7"].append(ay["data"])

    vm.cpu.set_output_callback(on_out)

    # Active SFX: starting music transitions music_on 3 -> 1 without overwriting reg 7
    vm.call("sfx_play_shot_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 1
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_on")) == 3
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert ay["reg7"] == []

    # Idle SFX: starting music writes MUSIC_MIXER (0x39) to reg 7 as expected
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.call("music_set_theme_asm", a=0)
    assert vm.read_u8(vm.addr("music_on")) == 3
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert ay["reg7"] == [0x39]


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


def test_music_fade_track_swap_sets_div_6_and_on_1_without_double_tick(
    vm: TradAmsVM,
) -> None:
    """Verify _mu_fade_step leaves music_div == 6 and music_on == 1 on track swap (no 3.3ms double-tick)."""
    vm.call("music_set_theme_asm", a=2)
    vm.call("music_update_asm")
    vm.call("music_fade_to_theme_asm", a=0)

    # Step 300Hz ticks until the exact tick that swaps tracks into fade-in (state 2)
    swapped = False
    for _ in range(400):
        vm.call("music_update_asm")
        if vm.read_u8(vm.addr("music_fade_state")) == 2:
            swapped = True
            break

    assert swapped
    assert vm.read_u8(vm.addr("music_theme")) == 0
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert vm.read_u8(vm.addr("music_on") + 1) == 6  # music_div == 6

    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    ptr_after_swap = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr_after_swap == start + 2  # first note played on the swap 50Hz tick

    # Next 5 300Hz ticks must only decrement music_div (no double-tick 3.3ms later)
    for expected_div in (5, 4, 3, 2, 1):
        vm.call("music_update_asm")
        assert vm.read_u8(vm.addr("music_on")) == 1
        assert vm.read_u8(vm.addr("music_on") + 1) == expected_div
        ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
        assert ptr == ptr_after_swap
