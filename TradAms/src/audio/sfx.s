;; ============================================================================
;; Module: audio/sfx.s
;; Description:
;;   AY-3-8912 hardware sound effect driver using Channel A and the shared
;;   noise generator. Leaves Channels B and C enabled in mixer register 7 so
;;   background music continues uninterrupted.
;;
;; Data Layouts:
;;   - sfx_active: 0 = idle, 1 = descending laser shot, 2 = noise explosion.
;;   - sfx_timer, sfx_period_lo/hi, sfx_vol: active effect envelope state.
;;
;; Engine Integration:
;;   - sfx_update_asm is called from interruption_function (options.s).
;;   - ay_write_reg provides low-level PPI port 0xF4/0xF6 AY register writes.
;; ============================================================================

.area _DATA

sfx_active:     .db #0          ;; 0 = idle, 1 = shot, 2 = explosion
sfx_timer:      .db #0
sfx_period_lo:  .db #0
sfx_period_hi:  .db #0
sfx_vol:        .db #0

.area _CODE

;; ============================================================================
;; sfx_play_shot_asm
;;   Triggers a short descending laser sound on AY Channel A. Ignored if an
;;   explosion (sfx_active == 2) is currently playing.
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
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

;; ============================================================================
;; sfx_play_explosion_asm
;;   Triggers a low-frequency tone + noise explosion on AY Channel A,
;;   overriding any active shot sound.
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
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

;; ============================================================================
;; sfx_update_asm
;;   Advances the active Channel A sound effect by one tick, updating pitch
;;   sweep, mixer register 7, and volume decay. Silences Channel A on expiry.
;; Inputs: None.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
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

;; ============================================================================
;; ay_write_reg
;;   Writes a byte to an AY-3-8912 PSG register via Amstrad CPC PPI ports
;;   0xF4 (data) and 0xF6 (control: 0xC0 latch register, 0x80 write data).
;; Inputs: A = AY register index (0..13), E = value to write.
;; Outputs: None.
;; Preserves: C, DE, HL, IX, IY (clobbers A, B).
;; ============================================================================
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
