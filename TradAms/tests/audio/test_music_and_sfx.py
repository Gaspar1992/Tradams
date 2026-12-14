from z80_harness import TradAmsVM


def test_music_set_theme_loads_track_once(vm: TradAmsVM) -> None:
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_theme")) == 2
    assert vm.read_u8(vm.addr("music_on")) == 3  # start requested
    assert vm.read_u8(vm.addr("music_step_len")) == 5  # boss tempo

    # Same theme again must not restart the track
    vm.write_u8(vm.addr("music_on"), 1)
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_music_update_plays_first_step_and_decays(vm: TradAmsVM) -> None:
    vm.call("music_set_theme_asm", a=2)
    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    vm.call("music_update_asm")
    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2  # one step = bass + lead bytes
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert vm.read_u8(vm.addr("music_vol_b")) == 12  # 13 on trigger, -1 decay
    assert vm.read_u8(vm.addr("music_vol_c")) == 10  # 11 on trigger, -1 decay


def test_music_stop_requests_silence(vm: TradAmsVM) -> None:
    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    vm.call("music_stop_asm")
    assert vm.read_u8(vm.addr("music_theme")) == 0xFF
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 0
    assert vm.read_u8(vm.addr("music_vol_b")) == 0
    assert vm.read_u8(vm.addr("music_vol_c")) == 0


def test_music_room_theme_selects_normal_special_and_boss(vm: TradAmsVM) -> None:
    room_id_addr = vm.addr("actual_room") + 2
    for room_id, expected_theme in [(10, 0), (1, 0), (4, 0), (6, 1), (2, 1), (9, 2)]:
        vm.write_u8(room_id_addr, room_id)
        vm.call("music_room_theme_asm")
        assert vm.read_u8(vm.addr("music_theme")) == expected_theme


def test_music_update_loops_at_track_end(vm: TradAmsVM) -> None:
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
    ay_state = {"data": 0, "reg": 0, "reg7": []}

    def on_out(port: int, val: int) -> None:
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
    ay = {"data": 0, "reg": 0, "vol_a": []}

    def on_out(port: int, val: int) -> None:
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
    vm.call("music_set_theme_asm", a=2)
    vm.call("music_update_asm")  # music_on transitions 3 -> 1 (active)
    assert vm.read_u8(vm.addr("music_on")) == 1

    vm.call("music_fade_to_theme_asm", a=0)
    assert vm.read_u8(vm.addr("music_fade_state")) == 1
    assert vm.read_u8(vm.addr("music_pending_theme")) == 0


def test_music_room_theme_cleared_boss_room_plays_normal(vm: TradAmsVM) -> None:
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 1])  # BOSSES_ROOM finished=1
    vm.call("music_room_theme_asm")
    assert vm.read_u8(vm.addr("music_theme")) == 0


def test_music_fade_noop_same_theme_and_stop_resets_fade(vm: TradAmsVM) -> None:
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
    writes = []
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
    vm.call("ay_write_reg", a=9, e=12)
    assert (9, 12) in writes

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


def test_boss_clear_triggers_music_fade_to_normal(vm: TradAmsVM) -> None:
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


def test_music_room_theme_cleared_boss_room_plays_normal(vm: TradAmsVM) -> None:
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 1])  # BOSSES_ROOM finished=1
    vm.call("music_room_theme_asm")
    assert vm.read_u8(vm.addr("music_theme")) == 0


def test_music_fade_noop_same_theme_and_stop_resets_fade(vm: TradAmsVM) -> None:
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
    writes = []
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
    vm.call("ay_write_reg", a=9, e=12)
    assert (9, 12) in writes
