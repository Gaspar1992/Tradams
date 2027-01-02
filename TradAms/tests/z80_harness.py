"""Headless Z80 binary test harness for TradAms (reads TradAms.bin + TradAms.noi)."""
from collections.abc import Callable
from pathlib import Path
import re
import z80

ROOT_DIR = Path(__file__).resolve().parent.parent
BUILD_CONFIG_PATH = ROOT_DIR / "cfg" / "build_config.mk"
BIN_PATH = ROOT_DIR / "obj" / "TradAms.bin"
NOI_PATH = ROOT_DIR / "obj" / "TradAms.noi"
LOAD_ADDR = 0x0100
SENTINEL_RET = 0xFFFF
STACK_TOP = 0xC000


def load_low_ram_ceiling(config_path: Path = BUILD_CONFIG_PATH) -> int:
    """Parse the authoritative LOW_RAM_CEILING constant from cfg/build_config.mk."""
    text = config_path.read_text(encoding="utf-8")
    m = re.search(r"^\s*LOW_RAM_CEILING\s*[:?]?=\s*(0x[0-9a-fA-F]+|\d+)", text, re.MULTILINE)
    if not m:
        raise ValueError(f"LOW_RAM_CEILING not found in {config_path}")
    return int(m.group(1), 0)


LOW_RAM_CEILING = load_low_ram_ceiling()


def load_symbols(noi_path: Path = NOI_PATH) -> dict[str, int]:
    """Parse SDCC .noi file into a symbol -> 16-bit address dict."""
    syms: dict[str, int] = {}
    pat = re.compile(r"^DEF\s+(\S+)\s+0x([0-9a-fA-F]+)")
    for line in noi_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = pat.match(line.strip())
        if m:
            syms[m.group(1)] = int(m.group(2), 16)
    return syms


class CPCKeyboardMatrix:
    """Active-low 10-row Amstrad CPC keyboard matrix (0xFF = all keys released)."""

    def __init__(self) -> None:
        self.matrix: list[int] = [0xFF] * 10
        self.selected_row: int = 0

    def press(self, *keycodes: int) -> None:
        """Press one or more CPCtelera keycodes (low byte = row 0..9, high byte = bitmask)."""
        for keycode in keycodes:
            row = keycode & 0xFF
            mask = (keycode >> 8) & 0xFF
            self.matrix[row] &= (~mask) & 0xFF

    def release(self, keycode: int) -> None:
        """Release a CPCtelera keycode (low byte = row 0..9, high byte = bitmask)."""
        row = keycode & 0xFF
        mask = (keycode >> 8) & 0xFF
        self.matrix[row] = (self.matrix[row] | mask) & 0xFF

    def reset(self) -> None:
        """Release all keys across all 10 matrix rows."""
        for i in range(10):
            self.matrix[i] = 0xFF


class CPCGateArrayCapture:
    """Captures Amstrad CPC Gate Array (port 0x7F) pen selections and hardware ink writes."""

    def __init__(self) -> None:
        self.selected_pen: int = -1
        self.pens: dict[int, int] = {}
        self.writes: list[tuple[int, int]] = []

    def clear(self) -> None:
        """Clear recorded pen state and write log."""
        self.pens.clear()
        self.writes.clear()


class TradAmsVM:
    """Isolated headless Z80 machine loaded with TradAms.bin."""

    def __init__(self, bin_path: Path = BIN_PATH, noi_path: Path = NOI_PATH) -> None:
        """Load the assembled Z80 binary at LOAD_ADDR and parse SDCC symbols."""
        self.symbols = load_symbols(noi_path)
        self.cpu = z80.Z80Machine()
        self.cpu.set_memory_block(LOAD_ADDR, bin_path.read_bytes())
        # Ignore I/O writes (PSG / Gate Array) cleanly; dispatch keyed output hooks
        self._output_hooks: dict[str, Callable[[int, int], None]] = {}
        self.cpu.set_input_callback(lambda port: 0xFF)
        self.cpu.set_output_callback(self._dispatch_output)

    def _dispatch_output(self, port: int, val: int) -> None:
        for hook in self._output_hooks.values():
            hook(port, val)

    def _register_output_hook(self, name: str, handler: Callable[[int, int], None]) -> None:
        self._output_hooks[name] = handler
        self.cpu.set_output_callback(self._dispatch_output)

    def attach_keyboard(
        self,
        *,
        on_vsync: Callable[[CPCKeyboardMatrix], int | None] | None = None,
        on_row_select: Callable[[int], None] | None = None,
        on_row_read: Callable[[int, CPCKeyboardMatrix], int | None] | None = None,
    ) -> CPCKeyboardMatrix:
        """Wire CPC PPI 8255 keyboard scanning (ports 0xF6/0xF4 and optional 0xF5 VSYNC) to this VM."""
        kbd = CPCKeyboardMatrix()

        def on_out(port: int, val: int) -> None:
            if ((port >> 8) & 0xFF) == 0xF6 and (val & 0xC0) == 0x40:
                kbd.selected_row = val & 0x0F
                if on_row_select is not None:
                    on_row_select(kbd.selected_row)

        def on_in(port: int) -> int:
            hi = (port >> 8) & 0xFF
            if hi == 0xF5:
                if on_vsync is not None:
                    res = on_vsync(kbd)
                    return 0xFF if res is None else (res & 0xFF)
                return 0xFF
            if hi == 0xF4 and 0 <= kbd.selected_row < 10:
                if on_row_read is not None:
                    res = on_row_read(kbd.selected_row, kbd)
                    if res is not None:
                        return res & 0xFF
                return kbd.matrix[kbd.selected_row]
            return 0xFF

        self._register_output_hook("keyboard", on_out)
        self.cpu.set_input_callback(on_in)
        return kbd

    def attach_gate_array(self) -> CPCGateArrayCapture:
        """Capture CPC Gate Array (port 0x7F) pen selections and hardware ink writes."""
        ga = CPCGateArrayCapture()

        def on_out(port: int, val: int) -> None:
            if ((port >> 8) & 0xFF) != 0x7F:
                return
            b = val & 0xFF
            if (b & 0xC0) == 0x00:
                ga.selected_pen = b & 0x1F
            elif (b & 0xC0) == 0x40 and ga.selected_pen >= 0:
                ga.pens[ga.selected_pen] = b
                ga.writes.append((ga.selected_pen, b))

        self._register_output_hook("gate_array", on_out)
        return ga

    def attach_ay_capture(self) -> list[tuple[int, int]]:
        """Capture AY-3-8912 register writes via PPI ports 0xF4 (data) and 0xF6 (control)."""
        writes: list[tuple[int, int]] = []
        state = {"data": 0, "reg": 0}

        def on_out(port: int, val: int) -> None:
            hi = (port >> 8) & 0xFF
            if hi == 0xF4:
                state["data"] = val & 0xFF
            elif hi == 0xF6:
                b = val & 0xFF
                if b == 0xC0:
                    state["reg"] = state["data"]
                elif b == 0x80:
                    writes.append((state["reg"], state["data"]))

        self._register_output_hook("ay_capture", on_out)
        return writes

    def addr(self, symbol: str) -> int:
        """Return the 16-bit memory address for an exported Z80 symbol."""
        return self.symbols[symbol]

    def write_u8(self, addr: int, val: int) -> None:
        """Write an unsigned 8-bit value to Z80 RAM."""
        self.cpu.memory[addr & 0xFFFF] = val & 0xFF

    def read_u8(self, addr: int) -> int:
        """Read an unsigned 8-bit value from Z80 RAM."""
        return self.cpu.memory[addr & 0xFFFF]

    def write_bytes(self, addr: int, data: bytes | list[int]) -> None:
        """Write a contiguous sequence of bytes into Z80 RAM."""
        self.cpu.set_memory_block(addr & 0xFFFF, bytes(data))

    def read_bytes(self, addr: int, length: int) -> bytes:
        """Read a contiguous sequence of bytes from Z80 RAM."""
        base = addr & 0xFFFF
        return bytes(self.cpu.memory[base : base + length])

    def write_entity(self, addr: int, x: int, w: int, y: int, h: int, lx: int | None = None, ly: int | None = None) -> None:
        """Write the 6-byte entity spatial header: [x, w, last_x, y, h, last_y]."""
        lx = x if lx is None else lx
        ly = y if ly is None else ly
        self.write_bytes(addr, [x & 0xFF, w & 0xFF, lx & 0xFF, y & 0xFF, h & 0xFF, ly & 0xFF])

    def spawn_enemy(
        self,
        slot: int,
        enemy_type: int,
        x: int,
        y: int,
        w: int,
        h: int,
        sprite: str | int = 0,
        state: int = 0,
        lx: int | None = None,
        ly: int | None = None,
        skills: bytes | list[int] | tuple[int, ...] | None = None,
        rebuild: bool = False,
    ) -> int:
        """Spawn an enemy in slot 0..7, writing definition, position, and optional skills; return position addr."""
        spr_addr = self.addr(sprite) if isinstance(sprite, str) else sprite
        self.write_bytes(
            self.addr("all_defined_enemies") + slot * 5,
            [1, (spr_addr >> 8) & 0xFF, spr_addr & 0xFF, enemy_type & 0xFF, state & 0xFF],
        )
        self.call("get_enemy_position", bc=slot)
        pos_addr = self.cpu.hl
        self.write_entity(pos_addr, x=x, w=w, y=y, h=h, lx=lx, ly=ly)
        if skills is not None:
            self.call("get_enemy_skills", bc=slot)
            self.write_bytes(self.cpu.hl, bytes(skills))
        if rebuild:
            self.call("rebuild_active_enemies_asm")
        return pos_addr

    def set_overlap_aabb(self, lx: int, w: int, ly: int, h: int) -> None:
        """Populate shared AABB scratch bytes _ovl_ent_lx2.._ovl_ent_ly2 for *_aabb_asm routines."""
        self.write_bytes(
            self.addr("_ovl_ent_lx2"),
            [(lx + w) & 0xFF, lx & 0xFF, ly & 0xFF, (ly + h) & 0xFF],
        )

    def call(self, symbol: str, max_ticks: int = 2_000_000, **regs: int) -> int:
        """Call a Z80 routine by symbol name, verify clean stack return, return T-states used."""
        target = self.addr(symbol)
        # Push SENTINEL_RET below STACK_TOP so RET lands at 0xFFFF and balances SP
        sp = STACK_TOP - 2
        self.cpu.memory[sp] = SENTINEL_RET & 0xFF
        self.cpu.memory[sp + 1] = (SENTINEL_RET >> 8) & 0xFF
        self.cpu.sp = sp
        self.cpu.pc = target
        for name, val in regs.items():
            setattr(self.cpu, name, val)
        self.cpu.set_breakpoint(SENTINEL_RET)
        elapsed = 0
        while self.cpu.pc != SENTINEL_RET and elapsed < max_ticks:
            budget = max_ticks - elapsed
            self.cpu.ticks_to_stop = budget
            self.cpu.run()
            step_ticks = budget - self.cpu.ticks_to_stop
            if step_ticks <= 0:
                break
            elapsed += step_ticks
        assert self.cpu.pc == SENTINEL_RET, (
            f"{symbol} did not return within {max_ticks} ticks (PC=0x{self.cpu.pc:04X})"
        )
        assert self.cpu.sp == STACK_TOP, (
            f"{symbol} left stack unbalanced: SP=0x{self.cpu.sp:04X} (expected 0x{STACK_TOP:04X})"
        )
        return elapsed

    @staticmethod
    def cpc_vram_addr(x: int, y: int) -> int:
        """Compute the CPC Mode 1 VRAM address for byte column x and scanline y."""
        return 0xC000 + (y // 8) * 80 + (y % 8) * 0x800 + x

    def clear_playfield_vram(self) -> None:
        """Zero out the playable room area in VRAM (x=4..75, y=40..183)."""
        zero_row = b"\x00" * 72
        for y in range(40, 184):
            self.write_bytes(self.cpc_vram_addr(4, y), zero_row)

    def read_box_nonzero_count(self, x: int, y: int, w: int, h: int) -> int:
        """Count non-zero VRAM bytes inside the rectangle [x..x+w, y..y+h)."""
        nz = 0
        for yy in range(y, y + h):
            row = self.read_bytes(self.cpc_vram_addr(x, yy), w)
            nz += sum(1 for b in row if b != 0)
        return nz

    def erase_box_vram(self, x: int, y: int, w: int, h: int) -> None:
        """Zero out VRAM bytes inside the rectangle [x..x+w, y..y+h)."""
        zero_row = b"\x00" * w
        for yy in range(y, y + h):
            self.write_bytes(self.cpc_vram_addr(x, yy), zero_row)

    def find_leftover_playfield_pixels(self) -> list[tuple[int, int, int]]:
        """Return up to 8 non-zero (x, y, val) bytes remaining in the playfield VRAM."""
        leftovers: list[tuple[int, int, int]] = []
        for y in range(40, 184):
            row = self.read_bytes(self.cpc_vram_addr(4, y), 72)
            for dx, val in enumerate(row):
                if val != 0:
                    leftovers.append((4 + dx, y, val))
                    if len(leftovers) >= 8:
                        return leftovers
        return leftovers

    def read_box_vram(self, x: int, y: int, w: int, h: int) -> list[bytes]:
        """Snapshot VRAM bytes inside the rectangle [x..x+w, y..y+h) as h scanline byte rows."""
        return [self.read_bytes(self.cpc_vram_addr(x, yy), w) for yy in range(y, y + h)]

    def read_hud_row2(self) -> list[bytes]:
        """Snapshot HUD row-2 VRAM (x=2..77, y=12..17) as 6 scanline byte rows."""
        return self.read_box_vram(2, 12, 76, 6)

    @classmethod
    def render_hud_row2(cls, msg: str | bytes | list[int], *, sticky: bool = False) -> list[bytes]:
        """Render a HUD row-2 message symbol or raw glyph sequence on a fresh VM and return its VRAM snapshot."""
        vm = cls()
        if isinstance(msg, str):
            msg_addr = vm.addr(msg)
        else:
            msg_addr = 0x9000
            vm.write_bytes(msg_addr, msg)
        routine = "hud_show_sticky_msg_asm" if sticky else "hud_show_msg_asm"
        vm.call(routine, hl=msg_addr)
        return vm.read_hud_row2()

    def read_heart_bar(self, num_hearts: int) -> list[bytes]:
        """Snapshot the HUD heart bar VRAM (x=0..num_hearts*2, y=0..7) as 8 scanline byte rows."""
        return self.read_box_vram(0, 0, num_hearts * 2, 8)

    @classmethod
    def render_heart_bar(cls, life: int, max_life: int) -> list[bytes]:
        """Render the HUD heart bar on a fresh VM for (life, max_life) and return its 8-row VRAM snapshot."""
        ref = cls()
        ref.call("init_mask_lut_asm")
        ref.call("initialize_player_asm")
        ref.call("initialize_player_hud_asm")
        ref.erase_box_vram(0, 0, 20, 8)
        ref.write_u8(ref.addr("player_skills") + 2, life)
        ref.write_u8(ref.addr("player_skills") + 3, max_life)
        ref.write_u8(ref.addr("hud_changes"), 1)
        ref.call("draw_player_life_hud", hl=ref.addr("hud_changes"))
        return ref.read_box_vram(0, 0, max_life, 8)

