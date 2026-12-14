import pytest
from z80_harness import TradAmsVM


@pytest.fixture()
def vm() -> TradAmsVM:
    return TradAmsVM()


def test_extra_object_sprites_decompress_all_16_distinct(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("ext_obj_sprites_ready"), 0)
    vm.write_bytes(0x9100, [0] * 1024)
    vm.call("init_extra_objects_sprites_asm")
    assert vm.read_u8(vm.addr("ext_obj_sprites_ready")) == 1

    sprites = [vm.read_bytes(0x9100 + i * 64, 64) for i in range(16)]
    for spr in sprites:
        assert any(spr)
    assert len(set(sprites)) == 16


def test_get_object_by_id_o1_lookup_for_all_tiers(vm: TradAmsVM) -> None:
    base = vm.addr("defined_objects_id")
    for obj_id in (1, 16, 17, 25, 32):
        vm.call("get_object_by_id", de=(obj_id << 8))
        assert vm.cpu.hl == base + (obj_id - 1) * 8
        assert vm.read_u8(vm.cpu.hl) == obj_id


def test_pick_unlocked_item_id_respects_tier_caps(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("max_unlocked_tier"), 0)
    seen_t0 = set()
    for _ in range(30):
        vm.call("pick_unlocked_item_id_asm")
        item_id = vm.cpu.d
        assert 6 <= item_id <= 16
        seen_t0.add(item_id)
    assert len(seen_t0) > 1

    vm.write_u8(vm.addr("max_unlocked_tier"), 4)
    seen_t4 = set()
    for _ in range(60):
        vm.call("pick_unlocked_item_id_asm")
        item_id = vm.cpu.d
        assert 6 <= item_id <= 24
        seen_t4.add(item_id)
    assert any(item_id >= 17 for item_id in seen_t4)


def test_run_boss_pool_shuffles_without_duplicates(vm: TradAmsVM) -> None:
    vm.call("init_run_boss_pool_asm")
    picked = []
    for _ in range(8):
        vm.call("pick_boss_item_id_asm")
        picked.append(vm.cpu.d)
    assert sorted(picked) == list(range(25, 33))


def test_boss_shot_relics_stack_player_shot_flags(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0

    for obj_id, expected_flags in ((25, 0x01), (26, 0x03), (27, 0x07)):
        vm.call("set_object_screen_asm", de=(obj_id << 8), bc=0x5028)
        pos_hl = vm.addr("all_position_objects")
        vm.call("use_object_asm", de=(obj_id << 8), bc=0, hl=pos_hl)
        assert vm.read_u8(vm.addr("player_shot_flags")) == expected_flags


def test_boss_room_clear_drops_exclusive_boss_relic(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 0])  # BOSSES_ROOM
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    dropped_id = vm.read_u8(vm.addr("all_objects"))
    assert 25 <= dropped_id <= 32
