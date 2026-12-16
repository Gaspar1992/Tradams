;; ============================================================================
;; item_pools.s - Item Definitions, Tier Pools & Boss Relic Shuffle
;;
;; Responsibilities:
;;   - Defines all 40 collectible/upgrade object descriptors (8-byte stride
;;     records in defined_objects_id: id, sprite, size, affects, objective, value).
;;   - Provides O(1) ID lookup (get_object_by_id), tier-gated random item
;;     selection (pick_unlocked_item_id_asm), and a Fisher-Yates shuffled
;;     non-repeating boss relic pool (init_run_boss_pool_asm, pick_boss_item_id_asm).
;; ============================================================================

.area _DATA

.macro defineObjectAction name , id , sprite , size , affects , objective , value  
    name'_object_action::
        name'_id:           .db id          ;; Entity ID
        name'_sprite:       .dw sprite      ;; Entity Sprite
        name'_size:         .dw size        ;; Size of Entity
        name'_affects:      .db affects     ;; Entity Player Affects (Skills , Bag , ...)
        name'_objective:    .db objective   ;; Entity Objective
        name'_value:        .db value       ;; Entity Value
.endm

defined_objects_id::
;; SKILLS OBJECTS
defineObjectAction half_life , 1 , #player_life_2 , #0x0802 , 0 , 2 , 1
defineObjectAction life , 2 , #player_life_3 , #0x0802 , 0 , 2 , 2
;; BAG OBJECTS
defineObjectAction bits , 3 , #bit_coin , #0x0803 , 1 , 0 , 1
defineObjectAction keys , 4 , #TradamsKeys , #0x0802 , 1 , 1 , 1
defineObjectAction mina , 5 , #TradamsMina_0 , #0x0802 , 1 , 2 , 1
;; SKILLS OBJECTS_2
defineObjectAction more_life , 6 , #TradamsLife , #0x1004 , 0 , 3 , 2
defineObjectAction more_dmg  , 7 , #TradamsDMG , #0x0802 , 0 , 4 , 1
defineObjectAction more_frrt , 8 , #TradamsFireRate , #0x0802 , 0 , 5 ,-3
defineObjectAction attack_sp , 9 , #Tradams3_5 , #0x1004 , 0 , 6 , 1
defineObjectAction heal_all , 10 , #Tradams256Kbs , #0x1004 , 0 , 2 , 20
defineObjectAction cdisk    , 11 , #CDisk         , #0x1004 , 0 , 3 , 4
defineObjectAction usb      , 12 , #usb           , #0x1004 , 0 , 7 , 2
defineObjectAction jostick_a  , 13 , #jostick       , #0x1004 , 0 , 1 , 2
defineObjectAction jostick_b  , 14 , #jostick       , #0x1004 , 0 , 0 , 1
defineObjectAction glitch   , 15 , #glitch        , #0x1004 , 1 , 1 , 10
defineObjectAction symbol_a , 16 , #symbol_a      , #0x1004 , 0 , 6 , 2
;; TIER-UNLOCKED ITEMS (17..24)
defineObjectAction cpu_overclock , 17 , #SPR_CPU_OVERCLOCK , #0x1004 , 0 , 4 , 2
defineObjectAction turbo_bus     , 18 , #SPR_TURBO_BUS     , #0x1004 , 0 , 5 , -4
defineObjectAction cap_bank      , 19 , #SPR_CAP_BANK      , #0x1004 , 0 , 3 , 6
defineObjectAction long_trace    , 20 , #SPR_LONG_TRACE    , #0x1004 , 0 , 7 , 4
defineObjectAction q_keyring     , 21 , #SPR_Q_KEYRING     , #0x1004 , 1 , 1 , 5
defineObjectAction mine_cluster  , 22 , #SPR_MINE_CLUSTER  , #0x1004 , 1 , 2 , 5
defineObjectAction hyper_clock   , 23 , #SPR_HYPER_CLOCK   , #0x1004 , 0 , 6 , 2
defineObjectAction bit_vault     , 24 , #SPR_BIT_VAULT     , #0x1004 , 1 , 0 , 8
;; EXCLUSIVE BOSS RELICS (25..32)
defineObjectAction railgun_core   , 25 , #SPR_RAILGUN_CORE   , #0x1004 , 2 , 0 , 1
defineObjectAction mortar_arc     , 26 , #SPR_MORTAR_ARC     , #0x1004 , 2 , 0 , 2
defineObjectAction ricochet_coil  , 27 , #SPR_RICOCHET_COIL  , #0x1004 , 2 , 0 , 4
defineObjectAction titan_core     , 28 , #SPR_TITAN_CORE     , #0x1004 , 0 , 3 , 8
defineObjectAction plasma_amp     , 29 , #SPR_PLASMA_AMP     , #0x1004 , 0 , 4 , 3
defineObjectAction zerowait_bus   , 30 , #SPR_ZEROWAIT_BUS   , #0x1004 , 0 , 5 , -5
defineObjectAction prism_lens     , 31 , #SPR_PRISM_LENS     , #0x1004 , 2 , 0 , 5
defineObjectAction artillery_core , 32 , #SPR_ARTILLERY_CORE , #0x1004 , 2 , 0 , 3
;; EXCLUSIVE BOSS RELICS EXTENDED (33..36)
defineObjectAction omega_cap      , 33 , #SPR_OMEGA_CAP      , #0x1004 , 0 , 3 , 10
defineObjectAction nova_driver    , 34 , #SPR_NOVA_DRIVER    , #0x1004 , 0 , 4 , 4
defineObjectAction quantum_bus    , 35 , #SPR_QUANTUM_BUS    , #0x1004 , 2 , 0 , 6
defineObjectAction phantom_core   , 36 , #SPR_PHANTOM_CORE   , #0x1004 , 2 , 0 , 7
;; TIER-UNLOCKED ITEMS EXTENDED (37..40)
defineObjectAction sync_crystal   , 37 , #SPR_SYNC_CRYSTAL   , #0x1004 , 0 , 5 , -4
defineObjectAction surge_cell     , 38 , #SPR_SURGE_CELL     , #0x1004 , 0 , 6 , 2
defineObjectAction hex_cache      , 39 , #SPR_HEX_CACHE      , #0x1004 , 1 , 0 , 12
defineObjectAction apex_shield    , 40 , #SPR_APEX_SHIELD    , #0x1004 , 0 , 2 , 20

number_of_defined_objects_id = #40
number_of_parameters = #8

TIER_POOL_SIZES:  .db #11 , #14 , #17 , #20 , #23
UNLOCKED_ITEM_IDS:
    .db #6 , #7 , #8 , #9 , #10 , #11 , #12 , #13 , #14 , #15 , #16
    .db #17 , #18 , #19 , #20 , #21 , #22 , #23 , #24 , #37 , #38 , #39 , #40
run_boss_pool::   .db #25 , #26 , #27 , #28 , #29 , #30 , #31 , #32 , #33 , #34 , #35 , #36
run_boss_pool_idx:: .db #0



.globl player_life_2
.globl player_life_3
.globl bit_coin
.globl TradamsKeys
.globl TradamsMina_0
.globl TradamsDMG
.globl TradamsFireRate
.globl TradamsLife
.globl Tradams3_5
.globl Tradams256Kbs
.globl CDisk
.globl usb
.globl jostick
.globl glitch
.globl symbol_a
.globl SPR_CPU_OVERCLOCK
.globl SPR_TURBO_BUS
.globl SPR_CAP_BANK
.globl SPR_LONG_TRACE
.globl SPR_Q_KEYRING
.globl SPR_MINE_CLUSTER
.globl SPR_HYPER_CLOCK
.globl SPR_BIT_VAULT
.globl SPR_RAILGUN_CORE
.globl SPR_MORTAR_ARC
.globl SPR_RICOCHET_COIL
.globl SPR_TITAN_CORE
.globl SPR_PLASMA_AMP
.globl SPR_ZEROWAIT_BUS
.globl SPR_PRISM_LENS
.globl SPR_ARTILLERY_CORE
.globl SPR_OMEGA_CAP
.globl SPR_NOVA_DRIVER
.globl SPR_QUANTUM_BUS
.globl SPR_PHANTOM_CORE
.globl SPR_SYNC_CRYSTAL
.globl SPR_SURGE_CELL
.globl SPR_HEX_CACHE
.globl SPR_APEX_SHIELD
.globl max_unlocked_tier
.globl get_indexed_ptr_asm
.globl cpct_getRandom_lcg_u8_asm
.globl cpct_getRandom_xsp40_u8_asm

.area _CODE

;; FUNCTION GET OBJECT BY ID (O(1) 8-byte stride lookup)
;;  Input Parameters :  D = Id Object (1..32)
;; Output Parameters : HL = Action Object
;; Preserves: BC, DE, IX, IY
;;=============================================================
get_object_by_id::
    ld a  , d
    or a
    jr z  , _gobi_clamp1
    cp #number_of_defined_objects_id + 1
    jr c  , _gobi_ok
_gobi_clamp1:
    ld a  , #1
_gobi_ok:
    dec a
    ld l  , a
    ld h  , #0
    add hl , hl
    add hl , hl
    add hl , hl
    push de
    ld de , #defined_objects_id
    add hl , de
    pop de
ret

;;=============================================================
;; PICK_UNLOCKED_ITEM_ID_ASM
;; Output: D = random unlocked item ID in [6 .. 5 + TIER_POOL_SIZES[tier]]
;;=============================================================
pick_unlocked_item_id_asm::
    ld a  , (max_unlocked_tier)
    cp #5
    jr c  , _pui_tier_ok
    ld a  , #4
_pui_tier_ok:
    ld hl , #TIER_POOL_SIZES
    call get_indexed_ptr_asm
    ld b  , (hl)
    push bc
    call cpct_getRandom_xsp40_u8_asm
    pop bc
_pui_mod:
    cp b
    jr c  , _pui_done
    sub b
    jr _pui_mod
_pui_done:
    ld hl , #UNLOCKED_ITEM_IDS
    call get_indexed_ptr_asm
    ld d  , (hl)
ret

;;=============================================================
;; INIT_RUN_BOSS_POOL_ASM
;; Resets and Fisher-Yates shuffles exclusive boss drops (25..36).
;;=============================================================
init_run_boss_pool_asm::
    xor a
    ld (run_boss_pool_idx) , a
    ld hl , #run_boss_pool
    ld a  , #25
    ld b  , #12
_irbp_fill:
    ld (hl) , a
    inc hl
    inc a
    djnz _irbp_fill

    ld b  , #11                     ;; i = 11 down to 1
_irbp_shuffle:
    push bc
    call cpct_getRandom_xsp40_u8_asm
    pop bc
    ld c  , b
    inc c                           ;; C = i + 1
_irbp_mod:
    cp c
    jr c  , _irbp_swap
    sub c
    jr _irbp_mod
_irbp_swap:
    ;; Swap run_boss_pool[b] with run_boss_pool[a]
    ld c  , a
    ld a  , b
    ld hl , #run_boss_pool
    call get_indexed_ptr_asm
    ex de , hl                      ;; DE = &pool[i]
    ld a  , c
    ld hl , #run_boss_pool
    call get_indexed_ptr_asm        ;; HL = &pool[j]
    ld a  , (de)
    ld c  , (hl)
    ld (hl) , a
    ld a  , c
    ld (de) , a
    djnz _irbp_shuffle
ret

;;=============================================================
;; PICK_BOSS_ITEM_ID_ASM
;; Output: D = next non-repeating boss item ID (25..36)
;;=============================================================
pick_boss_item_id_asm::
    ld a  , (run_boss_pool_idx)
    cp #12
    jr c  , _pbi_idx_ok
    xor a
_pbi_idx_ok:
    ld c  , a
    ld hl , #run_boss_pool
    call get_indexed_ptr_asm
    ld d  , (hl)
    ld a  , c
    inc a
    cp #12
    jr c  , _pbi_wrap_ok
    xor a
_pbi_wrap_ok:
    ld (run_boss_pool_idx) , a
ret

;;=============================================================
