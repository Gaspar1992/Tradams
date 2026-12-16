"""Tests for main menu keycaps, ZX7B menu decrunch, sticky/timed HUD messages, and UI screens."""

from z80_harness import TradAmsVM


def test_main_menu_keycaps_draw_and_clear_cleanly(vm: TradAmsVM) -> None:
    """Verify main menu keycap prompts and secret-code UI screens draw and clear VRAM cleanly."""
    vm.call("draw_main_senteces_menu")
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(114 << 8) | 17)
    vram_w = vm.cpu.hl
    assert vm.read_u8(vram_w) != 0

    vm2 = TradAmsVM()
    vm2.write_u8(vram_w, 0xAA)
    vm2.call("clear_main_menu_sentences")
    assert vm2.read_u8(vram_w) == 0

    assert vm.call("draw_codes_screen_asm") < 200_000
    assert vm.call("draw_codes_input_asm", hl=vm.addr("code_input_buf")) < 100_000
    assert vm.call("draw_codes_status_asm", a=1) < 100_000
    assert vm.call("draw_codes_status_asm", a=0) < 100_000


def test_main_menu_zx7b_decrunch_populates_buffer(vm: TradAmsVM) -> None:
    """Verify draw_main_menu decrunches ZX7B menu assets into 0x8000 and 0x8400 buffers."""
    vm.write_bytes(0x8000, [0] * 16)
    vm.call("draw_main_menu")
    assert any(vm.read_bytes(0x8000, 64))
    assert any(vm.read_bytes(0x8400, 64))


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
    assert vm.call("draw_real_main_senteces_menu") < 250_000
    assert vm.call("draw_initial_senteces") < 250_000
    assert vm.call("clear_initial_sentences") < 250_000
