"""Tests for main menu keycaps, ZX7B menu decrunch, sticky/timed HUD messages, and UI screens."""

from z80_harness import TradAmsVM


def test_main_menu_keycaps_draw_and_clear_cleanly(vm: TradAmsVM) -> None:
    """Verify main menu keycap prompts and secret-code UI screens draw and clear VRAM cleanly."""
    vm.call("draw_main_senteces_menu")
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(114 << 8) | 17)
    vram_w = vm.cpu.hl
    assert vm.read_u8(vram_w) != 0
    # Verify P (x=53, y=132), ESC (x=57, y=132), and PAUSE (x=63, y=132) render inside clearable area
    pause_vram = []
    for x_pos in (53, 57, 63):
        vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(132 << 8) | x_pos)
        assert vm.read_u8(vm.cpu.hl) != 0, f"Expected non-zero glyph at x={x_pos}, y=132"
        pause_vram.append(vm.cpu.hl)

    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(148 << 8) | 53)
    vram_q = vm.cpu.hl
    assert vm.read_u8(vram_q) != 0

    # Verify M (x=13, y=156) and MUTE (x=17, y=156) render inside clearable area
    mute_vram = []
    for x_pos in (13, 17):
        vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(156 << 8) | x_pos)
        assert vm.read_u8(vm.cpu.hl) != 0, f"Expected non-zero glyph at x={x_pos}, y=156"
        mute_vram.append(vm.cpu.hl)

    vm2 = TradAmsVM()
    vm2.write_u8(vram_w, 0xAA)
    vm2.write_u8(vram_q, 0xAA)
    for addr in pause_vram + mute_vram:
        vm2.write_u8(addr, 0xAA)
    vm2.call("clear_main_menu_sentences")
    assert vm2.read_u8(vram_w) == 0
    assert vm2.read_u8(vram_q) == 0
    for addr in pause_vram + mute_vram:
        assert vm2.read_u8(addr) == 0

    assert vm.call("draw_codes_screen_asm") < 200_000
    assert vm.call("draw_codes_input_asm", hl=vm.addr("code_input_buf")) < 100_000
    assert vm.call("draw_codes_status_asm", a=1) < 100_000
    assert vm.call("draw_codes_status_asm", a=0) < 100_000


def test_main_menu_zx7b_decrunch_populates_buffer(vm: TradAmsVM) -> None:
    """Verify draw_main_menu decrunches ZX7B menu assets into 0x9D00 and 0xA100 buffers."""
    vm.write_bytes(0x9D00, [0] * 16)
    vm.call("draw_main_menu")
    assert any(vm.read_bytes(0x9D00, 64))
    assert any(vm.read_bytes(0xA100, 64))


def test_hud_sticky_msg_persists_until_cleared(vm: TradAmsVM) -> None:
    """Verify hud_show_sticky_msg_asm keeps hud_msg_timer=0xFF until hud_clear_msg_asm is called."""
    # Write a short #99-terminated message ("SHOP BITS" = 9 chars) in scratch RAM
    msg_addr = 0x9000
    vm.write_bytes(msg_addr, [19, 8, 15, 16, 0, 2, 9, 20, 19, 99])
    vm.call("hud_show_sticky_msg_asm", hl=msg_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    x_pos = vm.read_u8(vm.addr("Sentences_values"))
    assert 20 < x_pos < 50

    for _ in range(100):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF

    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0


def test_hud_clear_msg_clears_full_banner_safely(vm: TradAmsVM) -> None:
    """Verify hud_clear_msg_asm zeroes the entire HUD message banner across VRAM."""
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(12 << 8) | 2)
    vram_left = vm.cpu.hl
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(17 << 8) | 77)
    vram_right = vm.cpu.hl
    vm.write_u8(vram_left, 0xAA)
    vm.write_u8(vram_right, 0xAA)
    vm.write_u8(vm.addr("hud_msg_timer"), 50)

    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_u8(vram_left) == 0
    assert vm.read_u8(vram_right) == 0



def test_draw_player_hud_clears_dirty_flag(vm: TradAmsVM) -> None:
    """Verify draw_player_hud_asm clears hud_changes after redrawing."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("hud_changes"), 1)
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_changes")) == 0


def test_hud_init_and_timed_message_countdown(vm: TradAmsVM) -> None:
    """Verify hud_show_msg_asm sets a finite timer that counts down to 0 via hud_update_msg_asm."""
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    msg_addr = 0x9000
    vm.write_bytes(msg_addr, [15, 11, 99])  # "OK"
    vm.call("hud_show_msg_asm", hl=msg_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) > 0

    for _ in range(130):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0


def test_all_ui_screens_render_and_clear_cleanly(vm: TradAmsVM) -> None:
    """Verify pause, game-over, level-transition, and menu sentence routines complete within budget."""
    vm.write_u8(vm.addr("actual_level"), 5)
    assert vm.call("draw_pause_screen") < 200_000
    assert vm.call("clear_pause_screen") < 200_000
    assert vm.call("draw_game_over_screen") < 200_000
    assert vm.call("draw_level_screen") < 200_000


def test_boss_hp_bar_draw_dirty_skip_and_enrage(vm: TradAmsVM) -> None:
    """Verify hud_draw_boss_bar_asm draws fill widths, skips unchanged frames, and tracks enrage."""
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_overlord_boss_asm")

    max_hp = vm.read_u8(vm.addr("boss_bar_max_hp"))
    assert max_hp == 88  # 48 + 8 * 5
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF

    # Full HP -> fill = 32
    t_draw = vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 0

    # Dirty check: unchanged state skips VRAM writes cleanly (much faster than drawing)
    t_idle = vm.call("hud_draw_boss_bar_asm")
    assert t_idle < 3000
    assert t_idle * 4 < t_draw

    # 50% HP -> fill = 16
    vm.call("get_enemy_skills", c=0)
    skills_ptr = vm.cpu.hl
    vm.write_u8(skills_ptr + 2, max_hp // 2)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 16

    # Minimum 1-byte sliver when cur_hp == 1
    vm.write_u8(skills_ptr + 2, 1)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 1

    # Overlord enrage switches cached enrage flag
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 1

    # Leaving boss room / unlocking combat clears boss bar
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF


def test_boss_hp_bar_snake_sums_body_segments(vm: TradAmsVM) -> None:
    """Verify Snake boss HP bar tracks cached total HP across tail kills via snake_damage_tail_asm."""
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_snake_boss_asm")

    seg_hp = 6 + 3 * 2  # 12
    assert vm.read_u8(vm.addr("boss_bar_max_hp")) == seg_hp * 5
    assert vm.read_u8(vm.addr("snake_total_hp")) == seg_hp * 5

    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32

    # Kill 3 tail segments via snake_damage_tail_asm -> 2 segments left (24/60 = 40% -> fill 12)
    for _ in range(3):
        vm.call("snake_damage_tail_asm", a=seg_hp)
    assert vm.read_u8(vm.addr("snake_total_hp")) == seg_hp * 2
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == seg_hp * 2
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 12


def test_run_stats_screens_render_cleanly(vm: TradAmsVM) -> None:
    """Verify Game Over/Victory screens render within budget and run_rooms_cleared saturates at 99."""
    vm.write_u8(vm.addr("actual_level"), 12)
    vm.write_u8(vm.addr("run_rooms_cleared"), 27)
    vm.write_u8(vm.addr("run_items_collected"), 9)

    assert vm.call("draw_game_over_screen") < 350_000
    assert vm.call("draw_victory_screen") < 450_000

    # Verify check_room_clear_asm increments run_rooms_cleared and saturates at 99
    vm.write_u8(vm.addr("run_rooms_cleared"), 98)
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.write_u8(vm.addr("active_enemy_count"), 0)
    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("run_rooms_cleared")) == 99

    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("run_rooms_cleared")) == 99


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


def test_hud_dash_readiness_and_shot_flags_update_vram(vm: TradAmsVM) -> None:
    """Verify draw_player_hud_asm updates row-1 VRAM on dash readiness and shot-flag transitions."""
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.erase_box_vram(40, 0, 8, 8)

    def read_dash_slot() -> bytes:
        return b"".join(vm.read_bytes(vm.cpc_vram_addr(40, y), 2) for y in range(8))

    # Ready state (player_dash_cd == 0) renders dash cue at X=40..41
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    t_draw = vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_last_dash_ready")) == 1
    ready_vram = read_dash_slot()
    assert any(ready_vram), "Expected non-zero dash-ready VRAM indicator"

    # Unchanged frame skips redraw cheaply
    t_idle = vm.call("draw_player_hud_asm")
    assert t_idle < 2_000 and t_idle * 4 < t_draw

    # Transition to cooling (player_dash_cd > 0) updates VRAM to distinct cooling bar
    vm.write_u8(vm.addr("player_dash_cd"), 35)
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_last_dash_ready")) == 0
    cooling_vram = read_dash_slot()
    assert any(cooling_vram) and cooling_vram != ready_vram

    # Transition back to ready restores ready VRAM indicator
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_last_dash_ready")) == 1
    assert read_dash_slot() == ready_vram

    # Shot modifiers start empty at X=43..47
    assert vm.read_box_nonzero_count(43, 0, 5, 8) == 0

    # SHOT_PIERCE (0x01) draws at X=43
    vm.call("player_add_shot_flag_asm", a=0x01)
    vm.call("draw_player_hud_asm")
    assert vm.read_box_nonzero_count(43, 1, 1, 6) > 0
    assert vm.read_box_nonzero_count(45, 1, 1, 6) == 0
    assert vm.read_box_nonzero_count(47, 1, 1, 6) == 0

    # SHOT_PARABOLIC (0x02) draws at X=45
    vm.call("player_add_shot_flag_asm", a=0x02)
    vm.call("draw_player_hud_asm")
    assert vm.read_box_nonzero_count(45, 1, 1, 6) > 0
    assert vm.read_box_nonzero_count(47, 1, 1, 6) == 0

    # SHOT_BOUNCE (0x04) draws at X=47
    vm.call("player_add_shot_flag_asm", a=0x04)
    vm.call("draw_player_hud_asm")
    assert vm.read_box_nonzero_count(47, 1, 1, 6) > 0


def test_boss_bar_skips_div_loop_when_hp_and_enrage_unchanged(vm: TradAmsVM) -> None:
    """Verify hud_draw_boss_bar_asm returns before _hdb_div_loop when boss HP and enrage are unchanged."""
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_overlord_boss_asm")

    # Initial draw populates raw HP and enrage cache
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == vm.read_u8(vm.addr("boss_bar_max_hp"))

    # Set a Z80 breakpoint on _hdb_div_loop: unchanged call must return without hitting it
    div_loop_addr = vm.addr("_hdb_div_loop")
    vm.cpu.set_breakpoint(div_loop_addr)
    try:
        t_cached = vm.call("hud_draw_boss_bar_asm", max_ticks=50_000)
    finally:
        vm.cpu.clear_breakpoint(div_loop_addr)
    assert t_cached < 400, f"Expected fast cached boss-bar early return, took {t_cached}T"

    # Changing overlord_enraged invalidates cache and updates boss_bar_last_enrage
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 1

    # Again unchanged after enrage -> skips _hdb_div_loop
    vm.cpu.set_breakpoint(div_loop_addr)
    try:
        vm.call("hud_draw_boss_bar_asm", max_ticks=50_000)
    finally:
        vm.cpu.clear_breakpoint(div_loop_addr)


def test_draw_sentence_preserves_first_sentence_x_pos_across_spaces(vm: TradAmsVM) -> None:
    """Verify space_char advances X without overwriting First_sentence_x_pos."""
    msg_addr = 0x9000
    # "A B C" -> 1, 0(space), 2, 0(space), 3, 99(terminator)
    vm.write_bytes(msg_addr, [1, 0, 2, 0, 3, 99])
    sv_addr = vm.addr("Sentences_values")
    vm.write_bytes(sv_addr, [20, 100, 0])

    vm.call("draw_sentence", hl=msg_addr)
    assert vm.read_u8(vm.addr("First_sentence_x_pos")) == 20
    assert vm.read_u8(sv_addr) == 25


def test_non_gameplay_screens_restore_palette_green(vm: TradAmsVM) -> None:
    """Verify draw_main_menu, level_transition_screen, and game_over_bucle load palette_GREEN."""
    expected_green = list(vm.read_bytes(vm.addr("palette_GREEN"), 4))
    assert expected_green == [0x54, 0x44, 0x52, 0x40]

    def attach_ga_capture() -> dict[int, int]:
        pens: dict[int, int] = {}
        selected_pen = -1

        def on_out(port: int, val: int) -> None:
            nonlocal selected_pen
            if (port >> 8) == 0x7F:
                if (val & 0xC0) == 0x00:
                    selected_pen = val & 0x1F
                elif (val & 0xC0) == 0x40 and 0 <= selected_pen < 4:
                    pens[selected_pen] = val

        vm.cpu.set_output_callback(on_out)
        vm.cpu.set_input_callback(lambda port: 0xFF)
        return pens

    # 1. draw_main_menu
    pens = attach_ga_capture()
    vm.call("draw_main_menu")
    assert [pens.get(i) for i in range(4)] == expected_green

    # 2. level_transition_screen
    pens = attach_ga_capture()
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("level_transition_screen", max_ticks=5_000_000)
    assert [pens.get(i) for i in range(4)] == expected_green

    # 3. game_over_bucle (simulate Joy0_Fire1 press & release)
    pens = {}
    selected_pen = -1
    selected_row = 0
    vsync_ticks = 0
    matrix = [0xFF] * 10

    def on_out_gob(port: int, val: int) -> None:
        nonlocal selected_pen, selected_row
        hi = port >> 8
        if hi == 0x7F:
            if (val & 0xC0) == 0x00:
                selected_pen = val & 0x1F
            elif (val & 0xC0) == 0x40 and 0 <= selected_pen < 4:
                pens[selected_pen] = val
        elif hi == 0xF6 and (val & 0xC0) == 0x40:
            selected_row = val & 0x0F

    def on_in_gob(port: int) -> int:
        nonlocal vsync_ticks
        hi = port >> 8
        if hi == 0xF5:
            vsync_ticks += 1
            for i in range(10):
                matrix[i] = 0xFF
            if vsync_ticks in (4, 5):
                matrix[9] &= ~0x10 & 0xFF
            return 0xFF
        if hi == 0xF4 and 0 <= selected_row < 10:
            return matrix[selected_row]
        return 0xFF

    vm.cpu.set_output_callback(on_out_gob)
    vm.cpu.set_input_callback(on_in_gob)
    vm.call("game_over_bucle", max_ticks=5_000_000)
    assert [pens.get(i) for i in range(4)] == expected_green


def test_victory_screen_centering_and_tier_unlocked_gating(vm: TradAmsVM) -> None:
    """Verify Victory screen centers text and draws Tier_Unlocked only when tier_just_unlocked != 0."""
    # Case 1: New tier unlocked at level 2 -> RUN COMPLETE (X=34), TIER UNLOCKED (X=33), PRESS ANY KEY (X=33)
    vm.call("clear_screen_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.write_u8(vm.addr("tier_just_unlocked"), 1)
    vm.call("draw_victory_screen")

    assert vm.read_box_nonzero_count(28, 78, 6, 6) == 0
    assert vm.read_box_nonzero_count(34, 78, 1, 6) > 0
    assert vm.read_box_nonzero_count(45, 78, 1, 6) > 0
    assert vm.read_box_nonzero_count(46, 78, 4, 6) == 0

    assert vm.read_box_nonzero_count(27, 92, 6, 6) == 0
    assert vm.read_box_nonzero_count(33, 92, 1, 6) > 0
    assert vm.read_box_nonzero_count(45, 92, 1, 6) > 0

    assert vm.read_box_nonzero_count(27, 122, 6, 6) == 0
    assert vm.read_box_nonzero_count(33, 122, 1, 6) > 0
    assert vm.read_box_nonzero_count(45, 122, 1, 6) > 0

    # Case 2: Level 16 / tier_just_unlocked = 0 -> SYSTEM FREE (X=34), no TIER UNLOCKED
    vm.call("clear_screen_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.write_u8(vm.addr("tier_just_unlocked"), 0)
    vm.call("draw_victory_screen")

    assert vm.read_box_nonzero_count(28, 78, 6, 6) == 0
    assert vm.read_box_nonzero_count(34, 78, 1, 6) > 0
    assert vm.read_box_nonzero_count(44, 78, 1, 6) > 0
    assert vm.read_box_nonzero_count(45, 78, 4, 6) == 0
    assert vm.read_box_nonzero_count(0, 92, 80, 6) == 0
    assert vm.read_box_nonzero_count(0, 100, 80, 6) == 0
    assert vm.read_box_nonzero_count(33, 122, 1, 6) > 0


def test_victory_screen_reveals_tier_code_for_all_tiers(vm: TradAmsVM) -> None:
    """Verify Victory screen renders CODE XXXX below TIER UNLOCKED for tiers 1..4 and guards invalid/zero states."""
    charset_addr = vm.addr("CharSet")

    def expected_glyph(char_idx: int) -> list[int]:
        if char_idx == 0:
            return [0] * 6
        return [vm.read_u8(charset_addr + (char_idx - 1) * 6 + row) for row in range(6)]

    def read_vram_col(x: int, y: int) -> list[int]:
        return [vm.read_u8(vm.cpc_vram_addr(x, y + row)) for row in range(6)]

    # CharSet indices: C=3, O=15, D=4, E=5, space=0; T=20, R=18, 1=28, 2=29, 3=30, 4=31, 6=33, 8=35
    expected_codes = [
        (1, 2, [20, 28, 18, 31]),   # T1R4
        (2, 4, [20, 29, 18, 35]),   # T2R8
        (3, 8, [20, 30, 28, 29]),   # T312
        (4, 12, [20, 31, 28, 33]),  # T416
    ]

    for tier, level, code_chars in expected_codes:
        vm.call("clear_screen_asm")
        vm.write_u8(vm.addr("actual_level"), level)
        vm.write_u8(vm.addr("max_unlocked_tier"), tier)
        vm.write_u8(vm.addr("tier_just_unlocked"), 1)
        assert vm.call("draw_victory_screen") < 450_000

        # TIER UNLOCKED at Y=92, CODE XXXX at X=35..43, Y=100, stats at Y=110, PRESS ANY KEY at Y=122
        assert vm.read_box_nonzero_count(33, 92, 13, 6) > 0
        assert vm.read_box_nonzero_count(30, 100, 5, 6) == 0
        assert vm.read_box_nonzero_count(44, 100, 5, 6) == 0

        full_sentence = [3, 15, 4, 5, 0] + code_chars  # "CODE XXXX"
        for offset, char_idx in enumerate(full_sentence):
            assert read_vram_col(35 + offset, 100) == expected_glyph(char_idx), (
                f"Tier {tier} char offset {offset} (idx={char_idx}) mismatch at X={35 + offset}, Y=100"
            )

    # When tier_just_unlocked == 0, neither TIER UNLOCKED nor CODE XXXX is drawn even if max_unlocked_tier > 0
    vm.call("clear_screen_asm")
    vm.write_u8(vm.addr("actual_level"), 4)
    vm.write_u8(vm.addr("max_unlocked_tier"), 2)
    vm.write_u8(vm.addr("tier_just_unlocked"), 0)
    vm.call("draw_victory_screen")
    assert vm.read_box_nonzero_count(0, 92, 80, 6) == 0
    assert vm.read_box_nonzero_count(0, 100, 80, 6) == 0

    # Guard against out-of-range max_unlocked_tier (0 or 5) when tier_just_unlocked != 0
    for invalid_tier in (0, 5):
        vm.call("clear_screen_asm")
        vm.write_u8(vm.addr("actual_level"), 2)
        vm.write_u8(vm.addr("max_unlocked_tier"), invalid_tier)
        vm.write_u8(vm.addr("tier_just_unlocked"), 1)
        vm.call("draw_victory_screen")
        assert vm.read_box_nonzero_count(33, 92, 13, 6) > 0
        assert vm.read_box_nonzero_count(0, 100, 80, 6) == 0


def test_secret_codes_screen_centered_and_input_box_framed(vm: TradAmsVM) -> None:
    """Verify Secret Codes text is centered and draw_codes_input_asm renders frame, 4 slots, and cursor."""
    vm.call("clear_screen_asm")
    vm.call("draw_codes_screen_asm")

    # Enter_Code (10 chars) at X=35..44, Y=76
    assert vm.read_box_nonzero_count(30, 76, 5, 6) == 0
    assert vm.read_box_nonzero_count(35, 76, 1, 6) > 0
    assert vm.read_box_nonzero_count(44, 76, 1, 6) > 0
    assert vm.read_box_nonzero_count(45, 76, 5, 6) == 0

    # Code_Help (16 chars) at X=32..47, Y=124
    assert vm.read_box_nonzero_count(24, 124, 8, 6) == 0
    assert vm.read_box_nonzero_count(32, 124, 1, 6) > 0
    assert vm.read_box_nonzero_count(47, 124, 1, 6) > 0
    assert vm.read_box_nonzero_count(48, 124, 8, 6) == 0

    # Empty input (len=0): outer frame (X=33..46, Y=92..105), cursor on slot 0 (X=35)
    buf_addr = vm.addr("code_input_buf")
    vm.write_bytes(buf_addr, [0, 0, 0, 0, 99])
    vm.write_u8(vm.addr("code_input_len"), 0)
    assert vm.call("draw_codes_input_asm", hl=buf_addr) < 100_000

    for fx, fy in ((33, 92), (46, 92), (33, 105), (46, 105), (33, 98), (46, 98)):
        assert vm.read_u8(vm.cpc_vram_addr(fx, fy)) == 0xFF
    assert vm.read_u8(vm.cpc_vram_addr(34, 94)) == 0x00

    assert vm.read_u8(vm.cpc_vram_addr(35, 102)) == 0x0F
    assert vm.read_u8(vm.cpc_vram_addr(35, 103)) == 0x0F
    for sx in (38, 41, 44):
        assert vm.read_u8(vm.cpc_vram_addr(sx, 102)) == 0xF0
        assert vm.read_u8(vm.cpc_vram_addr(sx, 103)) == 0x00

    # Two chars typed ("T1", len=2): glyphs at X=35,38; active cursor moved to slot 2 (X=41)
    vm.write_bytes(buf_addr, [20, 28, 0, 0, 99])
    vm.write_u8(vm.addr("code_input_len"), 2)
    assert vm.call("draw_codes_input_asm", hl=buf_addr) < 100_000

    assert vm.read_box_nonzero_count(35, 95, 1, 6) > 0
    assert vm.read_box_nonzero_count(38, 95, 1, 6) > 0
    assert vm.read_box_nonzero_count(41, 95, 1, 6) == 0
    assert vm.read_box_nonzero_count(44, 95, 1, 6) == 0
    assert vm.read_u8(vm.cpc_vram_addr(35, 102)) == 0xF0
    assert vm.read_u8(vm.cpc_vram_addr(35, 103)) == 0x00
    assert vm.read_u8(vm.cpc_vram_addr(41, 102)) == 0x0F
    assert vm.read_u8(vm.cpc_vram_addr(41, 103)) == 0x0F

    # Status messages ("CODE OK" / "INVALID", 7 chars) centered at X=36..42, Y=110
    for valid_flag in (1, 0):
        vm.erase_box_vram(30, 110, 20, 6)
        vm.call("draw_codes_status_asm", a=valid_flag)
        assert vm.read_box_nonzero_count(33, 110, 3, 6) == 0
        assert vm.read_box_nonzero_count(36, 110, 1, 6) > 0
        assert vm.read_box_nonzero_count(42, 110, 1, 6) > 0
        assert vm.read_box_nonzero_count(43, 110, 3, 6) == 0


def test_pause_minimap_corridors_glitch_legend_and_clean_clear(vm: TradAmsVM) -> None:
    """Verify minimap renders RIGHT/DOWN corridor ticks, Glitch highlight/0xFE guard, legend, P ESC hint, and clears cleanly."""
    rooms_addr = vm.addr("generated_rooms")
    # 3x2 layout: (0,0) has RIGHT(0x20)|DOWN(0x80), (1,0) is Glitch host, (2,0) STORE, (0,1) BOSS, plus sentinel 0xFE
    entries = [
        (0x00, 0xA0, 1, 1),   # (0,0): RIGHT + DOWN doors, current
        (0x01, 0x20, 1, 1),   # (1,0): RIGHT door, Glitch Room host
        (0x02, 0x00, 6, 0),   # (2,0): STORE_ROOM
        (0x08, 0x00, 9, 0),   # (0,1): BOSSES_ROOM
        (0xFE, 0x00, 1, 0),   # non-grid Glitch Room sentinel (must be skipped in bbox & draw)
    ]
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), len(entries))
    for i, (rid, conn, rtype, fin) in enumerate(entries):
        base = rooms_addr + i * 4
        vm.write_u8(base + 0, rid)
        vm.write_u8(base + 1, conn)
        vm.write_u8(base + 2, rtype)
        vm.write_u8(base + 3, fin)

    vm.write_u8(vm.addr("actual_room"), 0x00)
    vm.write_u8(vm.addr("secret_wall_room"), 0x01)
    vm.write_u8(vm.addr("secret_wall_opened"), 1)
    vm.call("clear_screen_asm")

    t_draw = vm.call("draw_pause_screen")
    assert t_draw < 350_000, f"draw_pause_screen exceeded cycle budget: {t_draw}"

    # Valid grid is col 0..2, row 0..1 -> orig_x = 36, orig_y = 98 (0xFE entry must not corrupt bbox)
    assert vm.read_u8(vm.cpc_vram_addr(36, 98)) == 0xFF      # current room (0,0)
    assert vm.read_u8(vm.cpc_vram_addr(39, 98)) == 0xA5      # opened Glitch host (1,0)
    assert vm.read_u8(vm.cpc_vram_addr(42, 98)) == 0xAA      # STORE_ROOM (2,0)
    assert vm.read_u8(vm.cpc_vram_addr(36, 106)) == 0xF0     # BOSSES_ROOM (0,1)

    # Corridor ticks: RIGHT of (0,0) at (38, 100) and DOWN of (0,0) at (36, 103..105)
    assert vm.read_u8(vm.cpc_vram_addr(38, 100)) == 0x0F
    for y in (103, 104, 105):
        assert vm.read_u8(vm.cpc_vram_addr(36, y)) == 0x0F

    # Resume hint "P ESC" at X=48..52, Y=62..67 and compact legend swatches at Y=134
    assert vm.read_box_nonzero_count(48, 62, 5, 6) > 0
    for x, expected in ((26, 0xFF), (32, 0xF0), (38, 0xAA), (44, 0xA5), (50, 0x0F)):
        assert vm.read_u8(vm.cpc_vram_addr(x, 134)) == expected
        assert vm.read_box_nonzero_count(x + 2, 133, 1, 6) > 0

    # Active Glitch Room state (actual_room == 0xFE) highlights host room (1,0) with 0xA5
    vm.write_u8(vm.addr("actual_room"), 0xFE)
    vm.write_u8(vm.addr("secret_wall_opened"), 0)
    assert vm.call("draw_pause_screen") < 350_000
    assert vm.read_u8(vm.cpc_vram_addr(36, 98)) == 0x0F      # (0,0) visited (not current)
    assert vm.read_u8(vm.cpc_vram_addr(39, 98)) == 0xA5      # Glitch host highlighted

    # Full cleanup: clear_pause_screen erases every drawn pixel within cycle budget
    t_clear = vm.call("clear_pause_screen")
    assert t_clear < 200_000, f"clear_pause_screen exceeded cycle budget: {t_clear}"
    assert vm.read_box_nonzero_count(34, 46, 11, 6) == 0
    assert vm.read_box_nonzero_count(24, 58, 32, 84) == 0


def test_boss_bar_respects_active_banner_and_redraws_on_expiry(vm: TradAmsVM) -> None:
    """Verify mid-fight row-2 banners are not overwritten by the boss bar and boss bar redraws on expiry."""
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_overlord_boss_asm")

    # Initial boss bar draw
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32
    assert vm.read_box_nonzero_count(24, 13, 32, 4) > 0

    # Mid-fight banner ("OK") clears row 2 and invalidates boss-bar cache
    msg_addr = 0x9000
    vm.write_bytes(msg_addr, [15, 11, 99])
    vm.call("hud_show_msg_asm", hl=msg_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 0xFF
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 0xFF

    # While banner is active, hud_draw_boss_bar_asm must not overwrite row 2
    banner_vram_before = [
        vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)
    ]
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF
    banner_vram_after = [
        vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)
    ]
    assert banner_vram_after == banner_vram_before

    # Tick banner to expiry -> clears row 2 and leaves boss-bar cache invalidated
    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 0xFF
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 0xFF

    # Next boss-bar draw restores the bar even though boss HP/enrage never changed
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32
    assert vm.read_box_nonzero_count(24, 13, 32, 4) > 0


def test_boss_bar_inactive_preserves_active_banner_on_room_unlock(vm: TradAmsVM) -> None:
    """Verify _hdb_inactive skips hud_clear_msg_asm when a row-2 banner is active on boss unlock."""
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_snake_boss_asm")
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32

    # Simulate Snake self-eat banner shown right before boss room unlocks in the same frame
    msg_addr = 0x9000
    vm.write_bytes(msg_addr, [19, 14, 1, 11, 5, 99])  # "SNAKE"
    vm.call("hud_show_msg_asm", hl=msg_addr)
    # Force non-0xFF last_fill to exercise the _hdb_inactive guard directly
    vm.write_u8(vm.addr("boss_bar_last_fill"), 32)
    vm.write_u8(vm.addr("boss_bar_last_hp"), 10)
    vm.write_u8(vm.addr("boss_bar_last_enrage"), 0)
    banner_vram_before = [
        vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)
    ]

    # Room unlocks -> hud_draw_boss_bar_asm enters _hdb_inactive
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("hud_draw_boss_bar_asm")

    # Banner timer and VRAM must remain intact, while boss-bar cache bytes are reset
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 0xFF
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 0xFF
    banner_vram_after = [
        vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)
    ]
    assert banner_vram_after == banner_vram_before


def test_hud_audio_muted_indicator_updates_vram(vm: TradAmsVM) -> None:
    """Verify draw_player_hud_asm renders and clears the dirty-tracked M mute cue at X=48, Y=0..7."""
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.erase_box_vram(40, 0, 10, 8)
    assert vm.read_u8(vm.addr("hud_last_audio_muted")) == 0xFF

    # Unmuted: X=48 stays blank and cache records 0
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_last_audio_muted")) == 0
    assert vm.read_box_nonzero_count(48, 0, 1, 8) == 0

    # Muted: draws 'M' glyph at X=48, Y=1..6
    vm.write_u8(vm.addr("audio_muted"), 1)
    t_draw = vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_last_audio_muted")) == 1
    assert vm.read_box_nonzero_count(48, 1, 1, 6) > 0

    # Unchanged muted frame skips redraw cheaply
    t_idle = vm.call("draw_player_hud_asm")
    assert t_idle < 2_000 and t_idle * 2 < t_draw

    # Unmuted again: clears X=48, Y=0..7 without disturbing dash cue at X=40..41
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_last_audio_muted")) == 0
    assert vm.read_box_nonzero_count(48, 0, 1, 8) == 0
    assert vm.read_box_nonzero_count(40, 0, 2, 8) > 0


def test_hud_dirty_mask_clean_frame_skips_loops_and_tracks_updates(vm: TradAmsVM) -> None:
    """Verify clean draw_player_hud_asm skips life/consumables/stats and tracks player.s dirty updates."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_dirty_mask")) != 0

    # Initial draw processes all dirty sections and clears hud_dirty_mask
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_dirty_mask")) == 0

    # Clean frame must skip draw_player_life_hud, consumable_objects_hud, and draw_player_stats_hud
    bps = (
        vm.addr("draw_player_life_hud"),
        vm.addr("consumable_objects_hud"),
        vm.addr("draw_player_stats_hud"),
    )
    for bp in bps:
        vm.cpu.set_breakpoint(bp)
    try:
        t_clean = vm.call("draw_player_hud_asm", max_ticks=50_000)
        assert t_clean < 200, f"Clean draw_player_hud_asm took {t_clean}T (expected <200T)"

        # Direct combat-cue changes still update VRAM on clean frames without hitting skipped sections
        vm.write_u8(vm.addr("player_dash_cd"), 20)
        vm.call("draw_player_hud_asm", max_ticks=50_000)
        assert vm.read_u8(vm.addr("hud_last_dash_ready")) == 0
    finally:
        for bp in bps:
            vm.cpu.clear_breakpoint(bp)

    # player_add_skills_values_asm (life and non-life) sets hud_dirty_mask non-zero
    vm.call("player_add_skills_values_asm", a=2, e=0xFF)
    assert vm.read_u8(vm.addr("hud_dirty_mask")) != 0
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_dirty_mask")) == 0

    vm.call("player_add_skills_values_asm", a=4, e=1)
    assert vm.read_u8(vm.addr("hud_dirty_mask")) != 0
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_dirty_mask")) == 0

    # player_add_consumables_values_asm sets hud_dirty_mask non-zero
    vm.call("player_add_consumables_values_asm", a=0, e=1)
    assert vm.read_u8(vm.addr("hud_dirty_mask")) != 0
    vm.call("draw_player_hud_asm")
    assert vm.read_u8(vm.addr("hud_dirty_mask")) == 0


def test_consumable_objects_hud_never_reads_player_bag_plus_3(vm: TradAmsVM) -> None:
    """Verify consumable_objects_hud reads only player_bag[0..2] and resets iterator/value to 0."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")

    bag_addr = vm.addr("player_bag")
    sentinel = 0xA5
    vm.write_bytes(bag_addr, [12, 34, 56])
    vm.write_u8(bag_addr + 3, sentinel)

    # Step through draw_player_hud_asm instruction-by-instruction and assert
    # player_bag_it never reaches 3 and player_bag_value never loads the sentinel at player_bag+3.
    it_addr = vm.addr("player_bag_it")
    val_addr = vm.addr("player_bag_value")

    sentinel_ret = 0xFFFF
    sp = 0xC000 - 2
    vm.cpu.memory[sp] = sentinel_ret & 0xFF
    vm.cpu.memory[sp + 1] = (sentinel_ret >> 8) & 0xFF
    vm.cpu.sp = sp
    vm.cpu.pc = vm.addr("draw_player_hud_asm")
    vm.cpu.set_breakpoint(sentinel_ret)

    steps = 0
    while vm.cpu.pc != sentinel_ret and steps < 50_000:
        vm.cpu.ticks_to_stop = 1
        vm.cpu.run()
        assert vm.read_u8(it_addr) < 3, f"player_bag_it reached {vm.read_u8(it_addr)} (out of bounds)"
        assert vm.read_u8(val_addr) != sentinel, "consumable_objects_hud read sentinel from player_bag + 3"
        steps += 1

    assert vm.cpu.pc == sentinel_ret
    assert vm.read_u8(it_addr) == 0
    assert vm.read_u8(val_addr) == 0
    assert vm.read_u8(bag_addr + 3) == sentinel


def test_draw_sentence_pixel_exact_vram_across_y_coordinates(vm: TradAmsVM) -> None:
    """Verify pixel-exact VRAM output of draw_sentence at Y=0, 1, 12 (8-line boundary), and 100."""
    charset_addr = vm.addr("CharSet")
    sv_addr = vm.addr("Sentences_values")
    msg_addr = 0x9000
    # Letters + spaces + all digits 0..9 + punctuation ('A', ' ', '0'..'9', ' ', 'Z', '!', '?')
    codes = [1, 0, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 0, 26, 38, 39]
    vm.write_bytes(msg_addr, codes + [99])

    for use_lut in (False, True):
        if use_lut:
            vm.call("init_mask_lut_asm")
        else:
            vm.write_u8(vm.addr("mask_lut_ready"), 0)

        for y_pos in (0, 1, 12, 100):
            x_start = 10
            # Pre-fill target strip with sentinel 0x5A so we verify spaces do not overwrite VRAM
            for yy in range(y_pos, y_pos + 6):
                vm.write_bytes(vm.cpc_vram_addr(x_start, yy), [0x5A] * len(codes))

            vm.write_bytes(sv_addr, [x_start, y_pos, 0])
            vm.call("draw_sentence", hl=msg_addr)

            assert vm.read_u8(vm.addr("First_sentence_x_pos")) == x_start
            assert vm.read_u8(sv_addr) == x_start + len(codes)

            for idx, code in enumerate(codes):
                x = x_start + idx
                for row in range(6):
                    actual = vm.read_u8(vm.cpc_vram_addr(x, y_pos + row))
                    if code == 0:
                        expected = 0x5A
                    else:
                        expected = vm.read_u8(charset_addr + (code - 1) * 6 + row)
                    assert actual == expected, (
                        f"VRAM mismatch (use_lut={use_lut}) at code={code}, x={x}, y={y_pos + row}: "
                        f"got 0x{actual:02X}, expected 0x{expected:02X}"
                    )


def test_pause_action_strip_and_confirm_prompts_draw_and_clear_cleanly(vm: TradAmsVM) -> None:
    """Verify pause action cues (below Y=141) and inline confirmation prompts render and erase cleanly."""
    vm.clear_playfield_vram()
    assert vm.call("draw_pause_screen") < 200_000

    # Action strip "P RESUME  R RESTART  X TITLE" renders at X=26..53, Y=150..155
    assert vm.read_box_nonzero_count(26, 150, 28, 6) > 40
    # Confirmation row starts clean before R/X is pressed
    assert vm.read_box_nonzero_count(24, 160, 32, 12) == 0

    # Confirmation for restart (A=1 -> "RESTART? Y OR N")
    assert vm.call("draw_pause_confirm_asm", a=1) < 100_000
    assert vm.read_u8(vm.cpc_vram_addr(30, 160)) == 0x0F
    assert vm.read_u8(vm.cpc_vram_addr(30, 171)) == 0x0F
    assert vm.read_u8(vm.cpc_vram_addr(30, 165)) == 0x08
    assert vm.read_u8(vm.cpc_vram_addr(49, 165)) == 0x01
    restart_vram = b"".join(vm.read_bytes(vm.cpc_vram_addr(32, y), 16) for y in range(163, 169))
    assert any(restart_vram)

    # clear_pause_confirm_asm erases only the confirmation row, keeping the action strip intact
    assert vm.call("clear_pause_confirm_asm") < 50_000
    assert vm.read_box_nonzero_count(24, 160, 32, 12) == 0
    assert vm.read_box_nonzero_count(26, 150, 28, 6) > 40

    # Confirmation for title exit (A=2 -> "EXIT RUN? Y OR N") renders distinct text
    assert vm.call("draw_pause_confirm_asm", a=2) < 100_000
    title_vram = b"".join(vm.read_bytes(vm.cpc_vram_addr(32, y), 16) for y in range(163, 169))
    assert any(title_vram)
    assert title_vram != restart_vram

    # clear_pause_screen erases both action strip and confirmation row cleanly
    assert vm.call("clear_pause_screen") < 200_000
    assert vm.read_box_nonzero_count(24, 148, 32, 24) == 0




def test_main_menu_draws_and_clears_m_mute_keycap(vm: TradAmsVM) -> None:
    """Verify M keycap (x=16, y=156) and MUTE label (x=20, y=156) render and clear cleanly."""
    vm.call("draw_main_senteces_menu")
    mute_vram = []
    for x_pos in (13, 17):
        vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(156 << 8) | x_pos)
        assert vm.read_u8(vm.cpu.hl) != 0, f"Expected non-zero glyph at x={x_pos}, y=156"
        mute_vram.append(vm.cpu.hl)

    vm.call("clear_main_menu_sentences")
    for addr in mute_vram:
        assert vm.read_u8(addr) == 0


def test_audio_mute_toggle_dispatches_row2_hud_banner_outside_isr(vm: TradAmsVM) -> None:
    """Verify Key_M sets audio_mute_hud_pending and hud_update_msg_asm shows a 50-tick row-2 banner."""
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    assert vm.read_u8(vm.addr("audio_mute_hud_pending")) == 0

    kbd = vm.attach_keyboard()
    kbd.press(0x4004)  # Key_M

    # Toggle mute ON via keyboard_function (ISR path): sets pending flag without drawing yet
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 1
    assert vm.read_u8(vm.addr("audio_mute_hud_pending")) == 1
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0

    # Main loop dispatches HUD message safely via hud_update_msg_asm ("AUDIO OFF")
    vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("audio_mute_hud_pending")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_box_nonzero_count(30, 12, 20, 6) > 0

    # Release and press Key_M again -> toggles mute OFF and dispatches "AUDIO ON"
    kbd.release(0x4004)
    vm.call("keyboard_function")
    kbd.press(0x4004)
    vm.call("keyboard_function")
    assert vm.read_u8(vm.addr("audio_muted")) == 0
    assert vm.read_u8(vm.addr("audio_mute_hud_pending")) == 1

    vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("audio_mute_hud_pending")) == 0
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert vm.read_box_nonzero_count(30, 12, 20, 6) > 0


def test_pause_minimap_four_way_door_connectors_and_wall_separated_gaps(vm: TradAmsVM) -> None:
    """Verify 4-way door bits (DOWN/UP/RIGHT/LEFT) draw connectors iff set, leaving wall-separated gaps empty."""
    rooms_addr = vm.addr("generated_rooms")
    # 3x2 grid (cols 0..2, rows 0..1 -> orig_x=36, orig_y=98):
    #   (0,0): RIGHT(0x20) -> connects horizontally to (1,0)
    #   (1,0): 0x00 -> wall-separated from (2,0) and (1,1)
    #   (2,0): DOWN(0x80) -> connects vertically to (2,1)
    #   (0,1): UP(0x40) -> asymmetric UP door connects vertically to (0,0)
    #   (1,1): 0x00 -> wall-separated from (1,0) and (0,1)
    #   (2,1): LEFT(0x10) -> asymmetric LEFT door connects horizontally to (1,1)
    entries = [
        (0x00, 0x20, 1, 1),  # (0,0) RIGHT(0x20) -> gap at (38, 100)
        (0x01, 0x00, 1, 1),  # (1,0) no doors
        (0x02, 0x80, 1, 1),  # (2,0) DOWN(0x80) -> gap at (42, 103..105)
        (0x08, 0x40, 1, 0),  # (0,1) UP(0x40) -> gap at (36, 103..105)
        (0x09, 0x00, 1, 0),  # (1,1) no doors (wall-separated from (1,0) and (0,1))
        (0x0A, 0x10, 1, 0),  # (2,1) LEFT(0x10) -> gap at (41, 108)
    ]
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), len(entries))
    for i, (rid, conn, rtype, fin) in enumerate(entries):
        base = rooms_addr + i * 4
        vm.write_u8(base + 0, rid)
        vm.write_u8(base + 1, conn)
        vm.write_u8(base + 2, rtype)
        vm.write_u8(base + 3, fin)
    vm.write_u8(vm.addr("actual_room"), 0x00)
    vm.call("clear_screen_asm")

    assert vm.call("draw_pause_screen") < 350_000

    # Connected gaps:
    # 1. RIGHT from (0,0) at (36,98) -> horizontal gap (38, 100)
    assert vm.read_u8(vm.cpc_vram_addr(38, 100)) == 0x0F
    # 2. LEFT from (2,1) at (42,106) -> horizontal gap (41, 108)
    assert vm.read_u8(vm.cpc_vram_addr(41, 108)) == 0x0F
    # 3. DOWN from (2,0) at (42,98) -> vertical gap (42, 103..105)
    for y in (103, 104, 105):
        assert vm.read_u8(vm.cpc_vram_addr(42, y)) == 0x0F
    # 4. UP from (0,1) at (36,106) -> vertical gap (36, 103..105)
    for y in (103, 104, 105):
        assert vm.read_u8(vm.cpc_vram_addr(36, y)) == 0x0F

    # Wall-separated adjacent gaps MUST remain completely empty (0x00):
    # 1. Between (1,0) at (39,98) and (2,0) at (42,98): horizontal gap X=41, Y=98..102
    assert vm.read_box_nonzero_count(41, 98, 1, 5) == 0
    # 2. Between (0,1) at (36,106) and (1,1) at (39,106): horizontal gap X=38, Y=106..110
    assert vm.read_box_nonzero_count(38, 106, 1, 5) == 0
    # 3. Between (1,0) at (39,98) and (1,1) at (39,106): vertical gap X=39..40, Y=103..105
    assert vm.read_box_nonzero_count(39, 103, 2, 3) == 0


def test_pause_minimap_distinct_room_glyphs_and_two_row_legend(vm: TradAmsVM) -> None:
    """Verify Store vs Treasure separation, all 10 room types, current highlight, 2-row legend, and clean erase."""
    rooms_addr = vm.addr("generated_rooms")
    # 4x3 grid (cols 0..3, rows 0..2 -> span_x=11, orig_x=34; span_y=21, orig_y=94)
    entries = [
        (0x00, 0x00, 10, 1),  # (0,0) INITIAL_ROOM
        (0x01, 0x00, 1,  1),  # (1,0) CONNECTOR visited
        (0x02, 0x00, 1,  0),  # (2,0) CONNECTOR unvisited
        (0x03, 0x00, 6,  0),  # (3,0) STORE_ROOM
        (0x08, 0x00, 8,  0),  # (0,1) OBJECT_ROOM (Treasure)
        (0x09, 0x00, 9,  0),  # (1,1) BOSSES_ROOM
        (0x0A, 0x00, 2,  0),  # (2,1) PUZZLE_ROOM (Special)
        (0x0B, 0x00, 3,  0),  # (3,1) TEMPLE_ROOM (Special)
        (0x10, 0x00, 4,  0),  # (0,2) SURVIVE_ROOM (Special)
        (0x11, 0x00, 5,  0),  # (1,2) HIDDEN_ROOM (Special)
        (0x12, 0x00, 7,  0),  # (2,2) BET_ROOM (Special)
        (0x13, 0x00, 1,  0),  # (3,2) CURRENT room
    ]
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), len(entries))
    for i, (rid, conn, rtype, fin) in enumerate(entries):
        base = rooms_addr + i * 4
        vm.write_u8(base + 0, rid)
        vm.write_u8(base + 1, conn)
        vm.write_u8(base + 2, rtype)
        vm.write_u8(base + 3, fin)
    vm.write_u8(vm.addr("actual_room"), 0x13)
    vm.write_u8(vm.addr("secret_wall_opened"), 0)
    vm.call("clear_screen_asm")

    assert vm.call("draw_pause_screen") < 350_000

    def read_cell(col: int, row: int) -> bytes:
        cx = 34 + col * 3
        cy = 94 + row * 8
        return b"".join(vm.read_bytes(vm.cpc_vram_addr(cx, cy + dy), 2) for dy in range(5))

    g_initial = read_cell(0, 0)
    g_visited = read_cell(1, 0)
    g_unvisited = read_cell(2, 0)
    g_store = read_cell(3, 0)
    g_treasure = read_cell(0, 1)
    g_boss = read_cell(1, 1)
    g_puzzle = read_cell(2, 1)
    g_temple = read_cell(3, 1)
    g_survive = read_cell(0, 2)
    g_hidden = read_cell(1, 2)
    g_bet = read_cell(2, 2)
    g_current = read_cell(3, 2)

    # Store (6) and Treasure/Object (8) must be distinct
    assert g_store != g_treasure

    # All 5 Special room types share the distinct Special glyph
    assert g_puzzle == g_temple == g_survive == g_hidden == g_bet

    # All 8 distinct room categories must have pairwise-unique 2x5 VRAM patterns
    distinct_glyphs = [
        g_current,
        g_boss,
        g_store,
        g_treasure,
        g_puzzle,
        g_initial,
        g_visited,
        g_unvisited,
    ]
    assert len(set(distinct_glyphs)) == len(distinct_glyphs)

    # Current-room highlight overrides underlying room type (e.g., standing in OBJECT_ROOM)
    vm.write_u8(vm.addr("actual_room"), 0x08)
    assert vm.call("draw_pause_screen") < 350_000
    assert read_cell(0, 1) == g_current

    # Legend Row 1 (Y=133..138) and Legend Row 2 (Y=142..147) both render inside safe floor interior
    for x, expected in ((26, 0xFF), (32, 0xF0), (38, 0xAA), (44, 0xA5), (50, 0x0F)):
        assert vm.read_u8(vm.cpc_vram_addr(x, 134)) == expected
        assert vm.read_box_nonzero_count(x + 2, 133, 1, 6) > 0
    for x, expected in ((27, 0xAF), (34, 0xFA), (41, 0x9F), (48, 0x55)):
        assert vm.read_u8(vm.cpc_vram_addr(x, 143)) == expected
        assert vm.read_box_nonzero_count(x + 2, 142, 1, 6) > 0

    # Clean erasure resets every byte of title, minimap, both legend rows, action strip, and confirm row
    assert vm.call("clear_pause_screen") < 200_000
    assert vm.read_box_nonzero_count(34, 46, 11, 6) == 0
    assert vm.read_box_nonzero_count(24, 58, 32, 84) == 0
    assert vm.read_box_nonzero_count(24, 142, 32, 30) == 0


def test_pause_minimap_full_8x8_grid_fits_without_clipping_within_budget(vm: TradAmsVM) -> None:
    """Verify 26-room 8x8 floor fits inside minimap without overlapping divider or legend, within T-state budgets."""
    coords = [
        (0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0),
        (7, 1), (7, 2), (7, 3), (7, 4), (7, 5), (7, 6), (7, 7),
        (6, 7), (5, 7), (4, 7), (3, 7), (2, 7), (1, 7), (0, 7),
        (0, 6), (0, 5), (0, 4), (0, 3),
    ]
    coord_set = set(coords)
    rooms_addr = vm.addr("generated_rooms")
    vm.write_u8(vm.addr("NUMBER_OF_GENERATED_ROOMS"), len(coords))
    for i, (c, r) in enumerate(coords):
        conn = 0
        if (c + 1, r) in coord_set:
            conn |= 0x20
        if (c - 1, r) in coord_set:
            conn |= 0x10
        if (c, r + 1) in coord_set:
            conn |= 0x80
        if (c, r - 1) in coord_set:
            conn |= 0x40
        base = rooms_addr + i * 4
        vm.write_u8(base + 0, (r << 3) | c)
        vm.write_u8(base + 1, conn)
        vm.write_u8(base + 2, 10 if i == 0 else (9 if i == 14 else 1))
        vm.write_u8(base + 3, 1 if i < 10 else 0)
    vm.write_u8(vm.addr("actual_room"), (3 << 3) | 7)
    vm.call("clear_screen_asm")

    t_draw = vm.call("draw_pause_screen")
    assert t_draw < 350_000, f"8x8 draw_pause_screen exceeded 350kT budget: {t_draw}"

    # Divider at Y=70 and borders at X=24, X=55, Y=58..59, Y=140..141 remain intact
    for x in range(25, 55):
        assert vm.read_u8(vm.cpc_vram_addr(x, 70)) == 0x0F
    assert vm.read_u8(vm.cpc_vram_addr(24, 72)) == 0xC0
    assert vm.read_u8(vm.cpc_vram_addr(55, 132)) == 0x30
    assert vm.read_u8(vm.cpc_vram_addr(25, 140)) == 0xF0

    # Legend Row 1 at Y=133..138 is not overwritten by row 7 (which ends at Y=132)
    for x, expected in ((26, 0xFF), (32, 0xF0), (38, 0xAA), (44, 0xA5), (50, 0x0F)):
        assert vm.read_u8(vm.cpc_vram_addr(x, 134)) == expected

    # Everything stays strictly inside safe interior floor (X=12..67, Y=46..165)
    assert vm.read_box_nonzero_count(0, 46, 12, 120) == 0
    assert vm.read_box_nonzero_count(68, 46, 12, 120) == 0
    assert vm.read_box_nonzero_count(0, 0, 80, 46) == 0

    t_clear = vm.call("clear_pause_screen")
    assert t_clear < 200_000, f"8x8 clear_pause_screen exceeded 200kT budget: {t_clear}"
    assert vm.read_box_nonzero_count(12, 46, 56, 126) == 0


def test_boss_hp_bar_renders_zero_fill_on_overkill_frame(vm: TradAmsVM) -> None:
    """Regression: overkill bullet on a single-slot boss clamps HP to 0 so boss bar renders 0 fill, not 100%."""
    vm.call("initialize_player_asm")
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_vulnerable"), 1)

    # Set Overlord HP to 2 and draw initial low-HP bar (1-byte sliver)
    vm.call("get_enemy_skills", c=0)
    skills_ptr = vm.cpu.hl
    vm.write_u8(skills_ptr + 2, 2)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 1

    # Hit Overlord with an overkill bullet (damage 5 > 2 HP) at boss position
    vm.call("get_enemy_position", bc=0)
    bx = vm.read_u8(vm.cpu.hl)
    by = vm.read_u8(vm.cpu.hl + 3)
    vm.write_bytes(vm.addr("all_attacks"), [1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=bx, w=2, y=by, h=6, lx=bx, ly=by)

    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(skills_ptr + 2) == 0

    # Same-frame boss bar draw must render 0 fill (not wrap to 0xFD and clamp to 32)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 0
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0
def test_seed_xx_renders_on_pause_game_over_and_victory_and_clears_cleanly(vm: TradAmsVM) -> None:
    """Verify SEED XX renders exact CharSet glyphs on Pause (35,62), Game Over (36,106), and Victory (36,114)."""
    charset_addr = vm.addr("CharSet")

    def assert_seed_glyphs(m: TradAmsVM, x_start: int, y_start: int, seed_val: int) -> None:
        hi = (seed_val >> 4) & 0x0F
        lo = seed_val & 0x0F
        hex_to_code = lambda n: (27 + n) if n < 10 else (n - 9)
        expected_codes = [19, 5, 5, 4, 0, hex_to_code(hi), hex_to_code(lo)]
        for offset, code in enumerate(expected_codes):
            x = x_start + offset
            for row in range(6):
                actual = m.read_u8(m.cpc_vram_addr(x, y_start + row))
                expected = 0x00 if code == 0 else m.read_u8(charset_addr + (code - 1) * 6 + row)
                assert actual == expected, (
                    f"SEED 0x{seed_val:02X} mismatch at ({x}, {y_start + row}) code={code}: "
                    f"got 0x{actual:02X}, expected 0x{expected:02X}"
                )

    for seed_val in (0x00, 0x7A, 0xFF):
        # 1. Pause screen (X=35, Y=62) + clean erase by clear_pause_screen
        vm.call("clear_screen_asm")
        vm.write_u8(vm.addr("run_seed"), seed_val)
        assert vm.call("draw_pause_screen") < 200_000
        assert_seed_glyphs(vm, 35, 62, seed_val)
        assert vm.call("clear_pause_screen") < 200_000
        assert vm.read_box_nonzero_count(35, 62, 7, 6) == 0

        # 2. Game Over screen (X=36, Y=106)
        vm.call("clear_screen_asm")
        vm.write_u8(vm.addr("run_seed"), seed_val)
        assert vm.call("draw_game_over_screen") < 350_000
        assert_seed_glyphs(vm, 36, 106, seed_val)

        # 3. Victory screen (X=36, Y=114)
        vm.call("clear_screen_asm")
        vm.write_u8(vm.addr("actual_level"), 4)
        vm.write_u8(vm.addr("tier_just_unlocked"), 1)
        vm.write_u8(vm.addr("run_seed"), seed_val)
        assert vm.call("draw_victory_screen") < 450_000
        assert_seed_glyphs(vm, 36, 114, seed_val)
def test_game_over_killer_attribution_renders_within_budget_and_skips_invalid(vm: TradAmsVM) -> None:
    """Verify draw_game_over_screen renders killer attribution under 200kT and skips invalid source IDs."""
    vm.write_u8(vm.addr("actual_level"), 6)
    vm.write_u8(vm.addr("run_rooms_cleared"), 14)
    vm.write_u8(vm.addr("run_items_collected"), 4)

    # Valid killer ID (8 = OVERLORD): draws title, BY OVERLORD (Y=84..89), stats (Y=98..103), prompt (Y=114..119)
    vm.call("clear_screen_asm")
    vm.write_u8(vm.addr("last_damage_source"), 8)
    t_overlord = vm.call("draw_game_over_screen")
    assert t_overlord < 200_000, f"draw_game_over_screen with killer exceeded 200kT: {t_overlord}"
    assert vm.read_box_nonzero_count(35, 72, 9, 6) > 0
    assert vm.read_box_nonzero_count(34, 84, 11, 6) > 0
    assert vm.read_box_nonzero_count(22, 98, 35, 6) > 0
    assert vm.read_box_nonzero_count(33, 114, 13, 6) > 0

    # Zero and out-of-range IDs skip the killer row cleanly without reading past _SMS_KILLER_TABLE
    for invalid_src in (0, 16, 255):
        vm.call("clear_screen_asm")
        vm.write_u8(vm.addr("last_damage_source"), invalid_src)
        t_inv = vm.call("draw_game_over_screen")
        assert t_inv < 200_000, f"draw_game_over_screen (src={invalid_src}) exceeded 200kT: {t_inv}"
        assert vm.read_box_nonzero_count(0, 84, 80, 6) == 0, (
            f"Expected blank killer row for last_damage_source={invalid_src}"
        )
        assert vm.read_box_nonzero_count(33, 114, 13, 6) > 0

    # Victory screen renders retry prompt on Y=122..127 within budget
    vm.call("clear_screen_asm")
    vm.write_u8(vm.addr("tier_just_unlocked"), 1)
    assert vm.call("draw_victory_screen") < 350_000
    assert vm.read_box_nonzero_count(33, 122, 13, 6) > 0


def test_hud_sticky_banner_restores_after_timed_toast_and_clears_on_explicit_clear(vm: TradAmsVM) -> None:
    """Verify timed toasts restore saved sticky banners on expiry, while hud_clear_msg_asm clears the pointer."""
    def read_row2() -> list[bytes]:
        return [vm.read_bytes(vm.cpc_vram_addr(2, y), 76) for y in range(12, 18)]

    def read_sticky_ptr() -> int:
        addr = vm.addr("hud_sticky_msg_ptr")
        return vm.read_u8(addr) | (vm.read_u8(addr + 1) << 8)

    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.write_u8(vm.addr("sr_mode"), 0)

    sticky_addr = vm.addr("GLITCH_ROOM_BANNER")
    vm.call("hud_show_sticky_msg_asm", hl=sticky_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert read_sticky_ptr() == sticky_addr
    sticky_vram = read_row2()
    assert any(any(row) for row in sticky_vram)

    # 1. Timed toast overwrites row 2 for 50 ticks, then restores sticky banner
    toast_addr = 0x9400
    vm.write_bytes(toast_addr, [16, 9, 3, 11, 21, 16, 99])  # "PICKUP"
    vm.call("hud_show_msg_asm", hl=toast_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert read_sticky_ptr() == sticky_addr
    assert read_row2() != sticky_vram

    for _ in range(49):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 1
    assert read_row2() != sticky_vram

    vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert read_sticky_ptr() == sticky_addr
    assert read_row2() == sticky_vram

    # 2. Audio mute toast via hud_update_msg_asm also restores sticky banner after 50 ticks
    vm.write_u8(vm.addr("audio_muted"), 1)
    vm.write_u8(vm.addr("audio_mute_hud_pending"), 1)
    vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    assert read_sticky_ptr() == sticky_addr
    assert read_row2() != sticky_vram

    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert read_row2() == sticky_vram

    # 3. Explicit hud_clear_msg_asm zeroes hud_sticky_msg_ptr so future timed toasts clear cleanly
    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert read_sticky_ptr() == 0
    assert vm.read_box_nonzero_count(2, 12, 76, 6) == 0

    vm.call("hud_show_msg_asm", hl=toast_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert read_sticky_ptr() == 0
    assert vm.read_box_nonzero_count(2, 12, 76, 6) == 0

    # 4. Shop mode (sr_mode == 4) continues to restore store banner via restore_shop_hud_msg_asm
    vm.write_u8(vm.addr("shop_hover_slot"), 0xFF)
    vm.write_u8(vm.addr("object_room_variant"), 0)
    vm.call("enter_store_banner_asm")
    assert vm.read_u8(vm.addr("sr_mode")) == 4
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    shop_vram = read_row2()

    vm.call("hud_show_msg_asm", hl=toast_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 50
    for _ in range(50):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    assert read_row2() == shop_vram
def test_draw_player_life_hud_differential_single_hp_update_matches_vram_and_saves_cycles(
    vm: TradAmsVM,
) -> None:
    """Verify 1-HP changes in player_skills+2 update only the affected heart slot and cost fewer T-states than a full redraw."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.erase_box_vram(0, 0, 20, 8)

    assert vm.read_u8(vm.addr("hud_last_life")) == 0xFF
    assert vm.read_u8(vm.addr("hud_last_max_life")) == 0xFF

    skills_addr = vm.addr("player_skills")
    changes_addr = vm.addr("hud_changes")

    def read_heart_bar(num_hearts: int) -> bytes:
        return b"".join(vm.read_bytes(vm.cpc_vram_addr(0, y), num_hearts * 2) for y in range(8))

    def reference_heart_bar(life: int, max_life: int) -> bytes:
        ref = TradAmsVM()
        ref.call("init_mask_lut_asm")
        ref.call("initialize_player_asm")
        ref.call("initialize_player_hud_asm")
        ref.erase_box_vram(0, 0, 20, 8)
        ref.write_u8(ref.addr("player_skills") + 2, life)
        ref.write_u8(ref.addr("player_skills") + 3, max_life)
        ref.write_u8(ref.addr("hud_changes"), 1)
        ref.call("draw_player_life_hud", hl=ref.addr("hud_changes"))
        return b"".join(ref.read_bytes(ref.cpc_vram_addr(0, y), max_life) for y in range(8))

    # Full initial draw with 5 hearts (max_life=10, life=10)
    vm.write_u8(skills_addr + 2, 10)
    vm.write_u8(skills_addr + 3, 10)
    vm.write_u8(changes_addr, 1)
    t_full = vm.call("draw_player_life_hud", hl=changes_addr)
    assert vm.read_u8(vm.addr("hud_last_life")) == 10
    assert vm.read_u8(vm.addr("hud_last_max_life")) == 10
    assert read_heart_bar(5) == reference_heart_bar(10, 10)

    # Single-HP damage (10 -> 9): updates only slot 4, matches full redraw VRAM, strictly fewer T-states
    vm.write_u8(skills_addr + 2, 9)
    vm.write_u8(changes_addr, 1)
    t_dmg1 = vm.call("draw_player_life_hud", hl=changes_addr)
    assert vm.read_u8(vm.addr("hud_last_life")) == 9
    assert read_heart_bar(5) == reference_heart_bar(9, 10)
    assert t_dmg1 < t_full, f"Expected differential 1-HP damage ({t_dmg1}T) < full draw ({t_full}T)"

    # Single-HP damage (9 -> 8): full -> half -> empty on slot 4
    vm.write_u8(skills_addr + 2, 8)
    vm.write_u8(changes_addr, 1)
    t_dmg2 = vm.call("draw_player_life_hud", hl=changes_addr)
    assert vm.read_u8(vm.addr("hud_last_life")) == 8
    assert read_heart_bar(5) == reference_heart_bar(8, 10)
    assert t_dmg2 < t_full

    # Single-HP heal (8 -> 9): restores half heart on slot 4
    vm.write_u8(skills_addr + 2, 9)
    vm.write_u8(changes_addr, 1)
    t_heal1 = vm.call("draw_player_life_hud", hl=changes_addr)
    assert vm.read_u8(vm.addr("hud_last_life")) == 9
    assert read_heart_bar(5) == reference_heart_bar(9, 10)
    assert t_heal1 < t_full

    # Unchanged HP skips drawing completely
    vm.write_u8(changes_addr, 1)
    t_noop = vm.call("draw_player_life_hud", hl=changes_addr)
    assert t_noop < t_heal1

    # Increasing max_life (10 -> 12) triggers a full heart bar redraw
    vm.write_u8(skills_addr + 2, 11)
    vm.write_u8(skills_addr + 3, 12)
    vm.write_u8(changes_addr, 1)
    vm.call("draw_player_life_hud", hl=changes_addr)
    assert vm.read_u8(vm.addr("hud_last_life")) == 11
    assert vm.read_u8(vm.addr("hud_last_max_life")) == 12
    assert read_heart_bar(6) == reference_heart_bar(11, 12)


def test_boss_hp_bar_snake_cached_total_hp_events_and_budget(vm: TradAmsVM) -> None:
    """Verify cached snake_total_hp handles partial hits, overkill kills, self-eat, clamping, and steady-frame T-state budget."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 15)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_snake_boss_asm")

    # Initial draw caches full HP (5 * 36 = 180)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_max_hp")) == 180
    assert vm.read_u8(vm.addr("snake_total_hp")) == 180
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 180
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32

    # Steady-frame cached Snake call skips _hdb_div_loop and runs in O(1) (< 350 T)
    div_loop_addr = vm.addr("_hdb_div_loop")
    vm.cpu.set_breakpoint(div_loop_addr)
    try:
        t_cached = vm.call("hud_draw_boss_bar_asm", max_ticks=50_000)
    finally:
        vm.cpu.clear_breakpoint(div_loop_addr)
    assert t_cached < 350, f"Expected O(1) Snake boss-bar early return, took {t_cached}T"

    # Partial (non-lethal) tail hit subtracts exact applied damage
    vm.call("snake_damage_tail_asm", a=10)
    assert vm.read_u8(vm.addr("snake_total_hp")) == 170
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 5
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 170

    # Overkill tail kill (80 dmg on 26 remaining tail HP) subtracts only prior 26 HP, not 80
    vm.call("snake_damage_tail_asm", a=80)
    assert vm.read_u8(vm.addr("snake_total_hp")) == 144  # 4 * 36
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 4
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 144
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == (144 * 32) // 180

    # Clamping: snake_total_hp above boss_bar_max_hp clamps to max_hp (fill = 32)
    vm.write_u8(vm.addr("snake_total_hp"), 255)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 180
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32

    # Floor clamping: damage exceeding snake_total_hp clamps at 0 instead of underflowing
    vm.write_u8(vm.addr("snake_total_hp"), 5)
    vm.call("snake_damage_tail_asm", a=10)
    assert vm.read_u8(vm.addr("snake_total_hp")) == 0

    # Self-eat instakill zeroes snake_total_hp and boss bar HP once banner expires
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 15)
    vm.call("set_snake_boss_asm")
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("snake_total_hp")) == 180

    trail_head = vm.read_u8(vm.addr("snake_trail_head"))
    target_idx = (trail_head - 9) & 0x1F
    vm.write_u8(vm.addr("snake_trail_x") + target_idx, 38)
    vm.write_u8(vm.addr("snake_trail_y") + target_idx, 92)
    vm.write_u8(vm.addr("snake_dir"), 2)  # RIGHT
    vm.write_u8(vm.addr("snake_turn_timer"), 10)
    vm.call("snake_head_state_machine")

    assert vm.read_u8(vm.addr("snake_self_eat_triggered")) == 1
    assert vm.read_u8(vm.addr("snake_tail_slot")) == 0
    assert vm.read_u8(vm.addr("snake_total_hp")) == 0
    # Clear banner timer so hud_draw_boss_bar_asm updates bar while room is still locked
    vm.write_u8(vm.addr("hud_msg_timer"), 0)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_hp")) == 0
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0


def test_clear_sentence_single_span_vram_cursor_and_tstates(vm: TradAmsVM) -> None:
    """Verify clear_sentence clears combined span, updates cursor, handles empty strings, and skips cpct_getScreenPtr_asm."""
    vm.call("init_mask_lut_asm")
    sv_addr = vm.addr("Sentences_values")
    first_x_addr = vm.addr("First_sentence_x_pos")
    msg_addr = 0xB400  # High-RAM scratch above EXT_OBJ_END (0xB380), below stack reserve (0xBF00)

    # 1. Empty string (length 0): sets First_sentence_x_pos, leaves cursor & VRAM untouched
    vm.write_bytes(msg_addr, [99])
    vm.write_bytes(sv_addr, [20, 12, 0])
    for yy in range(12, 18):
        vm.write_bytes(vm.cpc_vram_addr(20, yy), [0x5A] * 4)
    t_empty = vm.call("clear_sentence", hl=msg_addr)
    assert vm.read_u8(first_x_addr) == 20
    assert vm.read_u8(sv_addr) == 20
    for yy in range(12, 18):
        assert vm.read_bytes(vm.cpc_vram_addr(20, yy), 4) == bytes([0x5A] * 4)
    assert t_empty < 200

    # 2. Non-empty string across 8-line boundary (Y=12) and Y=100: byte-identical to per-char clearing
    codes = [16, 18, 5, 19, 19, 0, 1, 14, 25, 0, 11, 5, 25]  # "PRESS ANY KEY" (13 chars)
    vm.write_bytes(msg_addr, codes + [99])
    cpct_ptr = vm.addr("cpct_getScreenPtr_asm")

    for y_pos in (0, 12, 100):
        x_start = 34
        vm_ref = TradAmsVM()
        vm.write_bytes(0xC000, b"\xAA" * 0x4000)
        vm_ref.write_bytes(0xC000, b"\xAA" * 0x4000)
        vm.write_bytes(sv_addr, [x_start, y_pos, 0])

        # Verify zero calls to cpct_getScreenPtr_asm when mask_lut_ready != 0
        vm.cpu.set_breakpoint(cpct_ptr)
        try:
            t_clear = vm.call("clear_sentence", hl=msg_addr)
        finally:
            vm.cpu.clear_breakpoint(cpct_ptr)

        assert vm.read_u8(first_x_addr) == x_start
        assert vm.read_u8(sv_addr) == x_start + len(codes)

        # Reference per-character clearing via cpct_getScreenPtr_asm + cpct_drawSolidBox_asm
        t_ref = 0
        for i in range(len(codes)):
            t_ref += vm_ref.call("cpct_getScreenPtr_asm", de=0xC000, c=x_start + i, b=y_pos)
            t_ref += vm_ref.call("cpct_drawSolidBox_asm", de=vm_ref.cpu.hl, a=0x00, bc=(6 << 8) | 1)

        assert vm.read_bytes(0xC000, 0x4000) == vm_ref.read_bytes(0xC000, 0x4000)
        assert t_clear * 3 < t_ref, (
            f"Expected single-span clear_sentence ({t_clear}T) < 1/3 of per-char baseline ({t_ref}T)"
        )


def test_hud_static_chrome_split_and_incremental_update_tstates(vm: TradAmsVM) -> None:
    """Verify static HUD icons & LV label draw only on hud_changes+5 and incremental updates skip draw_sprite_at_asm."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.call("clear_screen_asm")

    changes_addr = vm.addr("hud_changes")
    assert vm.read_u8(changes_addr + 5) == 1

    # Initial full draw renders all static icons + LV label and clears hud_changes + 5
    t_init = vm.call("draw_player_hud_asm")
    assert vm.read_u8(changes_addr + 5) == 0

    static_boxes = (
        ("bit_coin", 20, 0, 3, 8),
        ("TradamsKeys", 26, 0, 2, 8),
        ("TradamsMina_0", 32, 0, 2, 8),
        ("TradamsDMG", 50, 0, 2, 8),
        ("TradamsFireRate", 58, 0, 2, 8),
        ("TradamsSPD", 66, 0, 2, 8),
        ("HUD_LBL_LV", 74, 0, 2, 6),
    )
    initial_chrome = {}
    for label, x, y, w, h in static_boxes:
        assert vm.read_box_nonzero_count(x, y, w, h) > 0, f"Static chrome {label} missing from VRAM"
        initial_chrome[label] = b"".join(vm.read_bytes(vm.cpc_vram_addr(x, yy), w) for yy in range(y, y + h))

    # Subsequent stat & consumable updates must NOT invoke draw_sprite_at_asm for static icons
    spr_bp = vm.addr("draw_sprite_at_asm")
    vm.cpu.set_breakpoint(spr_bp)
    try:
        # Stat update (DMG +1 -> hud_changes + 4 dirty, hud_changes + 5 clean)
        dmg_before = b"".join(vm.read_bytes(vm.cpc_vram_addr(53, yy), 2) for yy in range(6))
        vm.call("player_add_skills_values_asm", a=4, e=1)
        assert vm.read_u8(changes_addr + 5) == 0
        t_stat = vm.call("draw_player_hud_asm")
        dmg_after = b"".join(vm.read_bytes(vm.cpc_vram_addr(53, yy), 2) for yy in range(6))
        assert dmg_after != dmg_before, "DMG numeric value did not update in VRAM"

        # Consumable update (Coins +1 -> hud_changes + 1 dirty, hud_changes + 5 clean)
        coins_before = b"".join(vm.read_bytes(vm.cpc_vram_addr(23, yy), 2) for yy in range(6))
        vm.call("player_add_consumables_values_asm", a=0, e=1)
        assert vm.read_u8(changes_addr + 5) == 0
        t_cons = vm.call("draw_player_hud_asm")
        coins_after = b"".join(vm.read_bytes(vm.cpc_vram_addr(23, yy), 2) for yy in range(6))
        assert coins_after != coins_before, "Coins numeric value did not update in VRAM"
    finally:
        vm.cpu.clear_breakpoint(spr_bp)

    # All static icons and LV label remain untouched in VRAM
    for label, x, y, w, h in static_boxes:
        current = b"".join(vm.read_bytes(vm.cpc_vram_addr(x, yy), w) for yy in range(y, y + h))
        assert current == initial_chrome[label], f"Static chrome {label} was modified during incremental update"

    # T-state regression guards (baseline was ~13,150T stat / ~4,383T consumable / ~31,857T init)
    assert t_init < 27_000, f"Initial draw_player_hud_asm took {t_init}T (expected <27,000T)"
    assert t_stat < 7_000, f"Incremental stat HUD update took {t_stat}T (expected <7,000T)"
    assert t_cons < 3_000, f"Incremental consumable HUD update took {t_cons}T (expected <3,000T)"



