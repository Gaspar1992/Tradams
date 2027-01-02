"""Unit tests for shared zx7b_decrunch_preserve_asm helper and lazy sprite init wrappers."""

import pytest

from z80_harness import STACK_TOP, TradAmsVM


def test_zx7b_decrunch_preserve_asm_is_exported(vm: TradAmsVM) -> None:
    """Verify zx7b_decrunch_preserve_asm is globally exported in core/Tools.s."""
    assert "zx7b_decrunch_preserve_asm" in vm.symbols


@pytest.mark.parametrize(
    "init_sym,ready_sym",
    [
        ("init_enemy_sprites_asm", "enemy_sprites_ready"),
        ("init_extra_objects_sprites_asm", "ext_obj_sprites_ready"),
        ("init_doors_sprites_asm", "doors_sprites_ready"),
        ("init_world_sprites_asm", "world_sprites_ready"),
        ("init_core_sprites_asm", "core_sprites_ready"),
    ],
)
def test_lazy_zx7b_init_preserves_all_registers_and_fast_path_budget(
    vm: TradAmsVM, init_sym: str, ready_sym: str
) -> None:
    """Verify AF/BC/DE/HL/IX/IY/SP preservation on both cold and fast paths and <100T fast path."""
    vm.write_u8(vm.addr(ready_sym), 0)

    # Cold path: ready == 0 -> decompresses via zx7b_decrunch_preserve_asm
    vm.call(
        init_sym,
        af=0xA55A,
        bc=0x1234,
        de=0x5678,
        hl=0x9ABC,
        ix=0xBEEF,
        iy=0xCAFE,
    )
    assert vm.read_u8(vm.addr(ready_sym)) == 1
    assert vm.cpu.af == 0xA55A
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678
    assert vm.cpu.hl == 0x9ABC
    assert vm.cpu.ix == 0xBEEF
    assert vm.cpu.iy == 0xCAFE
    assert vm.cpu.sp == STACK_TOP

    # Fast path: ready == 1 -> returns inline under 100 T-states preserving all registers
    t_fast = vm.call(
        init_sym,
        af=0x3C81,
        bc=0x2345,
        de=0x6789,
        hl=0xABCD,
        ix=0x1357,
        iy=0x2468,
    )
    assert t_fast < 100, f"{init_sym} fast path took {t_fast}T (expected <100T)"
    assert vm.cpu.af == 0x3C81
    assert vm.cpu.bc == 0x2345
    assert vm.cpu.de == 0x6789
    assert vm.cpu.hl == 0xABCD
    assert vm.cpu.ix == 0x1357
    assert vm.cpu.iy == 0x2468
    assert vm.cpu.sp == STACK_TOP
