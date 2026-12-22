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
    """Verify Snake boss HP bar aggregates remaining HP across active body segments."""
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_snake_boss_asm")

    seg_hp = 6 + 3 * 2  # 12
    assert vm.read_u8(vm.addr("boss_bar_max_hp")) == seg_hp * 5

    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32

    # Deactivate slots 3..5 -> 2 segments left (40% HP -> fill ~12)
    base_enemies = vm.addr("all_defined_enemies")
    for slot in (3, 4, 5):
        vm.write_u8(base_enemies + slot * 5, 0)
    vm.call("hud_draw_boss_bar_asm")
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

