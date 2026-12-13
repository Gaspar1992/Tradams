.area _DATA

;;===============================================================================
;; AY-3-8912 HARDWARE SFX (CHANNEL A + NOISE)
;;===============================================================================

sfx_active:     .db #0          ;; 0 = idle, 1 = shot, 2 = explosion
sfx_timer:      .db #0
sfx_period_lo:  .db #0
sfx_period_hi:  .db #0
sfx_vol:        .db #0

.area _CODE

;;===============================================================================
;; SFX_PLAY_SHOT_ASM (Crisp descending laser pew on Channel A)
;;===============================================================================
sfx_play_shot_asm::
    ld hl , #sfx_active
    ld a  , (hl)
    cp #2
    ret z                       ;; Explosion has priority over shot
    ld (hl) , #0
    ld hl , #sfx_period_lo
    ld (hl) , #0x50
    ld hl , #sfx_period_hi
    ld (hl) , #0x00
    ld hl , #sfx_vol
    ld (hl) , #13
    ld hl , #sfx_timer
    ld (hl) , #6
    ld hl , #sfx_active
    ld (hl) , #1
ret

;;===============================================================================
;; SFX_PLAY_EXPLOSION_ASM (Noise + low bass rumble on Channel A)
;;===============================================================================
sfx_play_explosion_asm::
    ld hl , #sfx_active
    ld (hl) , #0
    ld hl , #sfx_period_lo
    ld (hl) , #0x20
    ld hl , #sfx_period_hi
    ld (hl) , #0x03
    ld hl , #sfx_vol
    ld (hl) , #15
    ld hl , #sfx_timer
    ld (hl) , #16
    ld hl , #sfx_active
    ld (hl) , #2
ret

;;===============================================================================
;; SFX_UPDATE_ASM (Called at 50Hz from interruption_function)
;;===============================================================================
sfx_update_asm::
    ld hl , #sfx_active
    ld a  , (hl)
    or a
    ret z
    ld c  , a                   ;; C = sfx type (1=shot, 2=explosion)
    ld hl , #sfx_timer
    ld a  , (hl)
    or a
    jr z  , _sfx_stop
    dec (hl)
    ld a  , c
    cp #2
    jr z  , _sfx_upd_exp
_sfx_upd_shot:
    ;; Tone period += 0x18 each tick (descending pitch)
    ld hl , #sfx_period_lo
    ld a  , (hl)
    add #0x18
    ld (hl) , a
    ld e  , a
    xor a                       ;; Reg 0 = Channel A Tone Fine
    call ay_write_reg
    ld hl , #sfx_period_hi
    ld a  , (hl)
    adc #0
    and #0x0F
    ld (hl) , a
    ld e  , a
    ld a  , #1                  ;; Reg 1 = Channel A Tone Coarse
    call ay_write_reg
    ld e  , #0x38               ;; Reg 7 = Tone A ON, Noise OFF (tone B+C stay on for music)
    ld a  , #7
    call ay_write_reg
    jr _sfx_apply_vol
_sfx_upd_exp:
    ld hl , #sfx_period_lo
    ld e  , (hl)
    xor a
    call ay_write_reg
    ld hl , #sfx_period_hi
    ld e  , (hl)
    ld a  , #1
    call ay_write_reg
    ld e  , #0x1B               ;; Reg 6 = Noise period (deep rumble)
    ld a  , #6
    call ay_write_reg
    ld e  , #0x30               ;; Reg 7 = Tone A + Noise A ON (tone B+C stay on for music)
    ld a  , #7
    call ay_write_reg
_sfx_apply_vol:
    ld hl , #sfx_vol
    ld e  , (hl)
    ld a  , (hl)
    or a
    jr z  , _sfx_vol_min
    dec (hl)
_sfx_vol_min:
    ld a  , #8                  ;; Reg 8 = Channel A Volume
    call ay_write_reg
ret
_sfx_stop:
    xor a
    ld hl , #sfx_active
    ld (hl) , a
    ld e  , #0
    ld a  , #8                  ;; Channel A Volume = 0
    call ay_write_reg
    ld e  , #0x39               ;; Only tone B+C on (music mixer); channel A volume is 0
    ld a  , #7
    call ay_write_reg
ret

;; Input: A = AY register (0..13), E = value
ay_write_reg::
    ld b  , #0xF4
    out (c) , a
    ld b  , #0xF6
    ld a  , #0xC0
    out (c) , a
    xor a
    out (c) , a
    ld b  , #0xF4
    out (c) , e
    ld b  , #0xF6
    ld a  , #0x80
    out (c) , a
    xor a
    out (c) , a
ret
