;; ============================================================================
;; Module: audio/sfx.s
;; Description:
;;   AY-3-8912 hardware sound effect driver using Channel A and the shared
;;   noise generator. Leaves Channels B and C enabled in mixer register 7 so
;;   background music continues uninterrupted.
;;
;; Data Layouts:
;;   - audio_muted: 0 = unmuted, 1 = muted (silences AY regs 8, 9, 10 once).
;;   - audio_mute_silenced: 0 = needs PSG silence pass, 1 = muted PSG latched.
;;   - sfx_table: 10 x 8-byte descriptors:
;;       [priority (1..4), period_lo, period_hi, signed pitch_delta,
;;        noise_period, mixer (reg 7, bits 1-2 always 0), start_vol, duration]
;;   - sfx_active: 0 = idle, 1..10 = active effect ID.
;;
;; Engine Integration:
;;   - sfx_update_asm is called from interruption_function (options.s).
;;   - ay_write_reg provides low-level PPI port 0xF4/0xF6 AY register writes.
;; ============================================================================

.area _DATA

audio_muted::           .db #0  ;; 0 = active audio, 1 = muted
audio_mute_silenced::   .db #0  ;; 0 = needs PSG silence pass, 1 = muted PSG latched

sfx_active::    .db #0          ;; 0 = idle, 1..10 = active SFX ID
sfx_prio::      .db #0          ;; Active effect priority (1..4)
sfx_period_lo:  .db #0
sfx_period_hi:  .db #0
sfx_delta:      .db #0          ;; Signed per-tick pitch delta
sfx_noise:      .db #0          ;; Reg 6 noise period (0 = unused)
sfx_mixer:      .db #0          ;; Reg 7 mixer byte (bits 1-2 always 0)
sfx_vol:        .db #0          ;; Current Channel A volume
sfx_timer:      .db #0          ;; Remaining duration ticks
sfx_init:       .db #0          ;; 1 = first tick (write all PSG regs), 0 = steady tick

.globl music_last_vol_b
.globl music_last_vol_c

;; 8-byte SFX descriptors: prio, per_lo, per_hi, delta, noise, mixer, vol, dur
sfx_table::
    .db #1 , #0x50 , #0x00 , #0x18 , #0x00 , #0x38 , #13 , #6   ;; 1: Shot
    .db #4 , #0x20 , #0x03 , #0x00 , #0x1B , #0x30 , #15 , #16  ;; 2: Explosion
    .db #4 , #0xE0 , #0x00 , #0x20 , #0x10 , #0x30 , #15 , #12  ;; 3: Player hurt
    .db #2 , #0x80 , #0x00 , #0xF8 , #0x08 , #0x30 , #11 , #8   ;; 4: Dash whoosh
    .db #2 , #0x90 , #0x00 , #0x14 , #0x0C , #0x30 , #13 , #7   ;; 5: Enemy hit
    .db #3 , #0xC0 , #0x00 , #0xF0 , #0x00 , #0x38 , #13 , #10  ;; 6: Pickup chime
    .db #3 , #0x20 , #0x01 , #0xEC , #0x0A , #0x30 , #13 , #10  ;; 7: Door unlock
    .db #4 , #0xE0 , #0x00 , #0xF4 , #0x00 , #0x38 , #14 , #16  ;; 8: Room clear / breach
    .db #2 , #0x30 , #0x00 , #0xF8 , #0x04 , #0x30 , #13 , #5   ;; 9: Armored clink
    .db #2 , #0x80 , #0x02 , #0x10 , #0x00 , #0x38 , #12 , #8   ;; 10: Action denied buzz

.area _CODE

;; ============================================================================
;; sfx_play_shot_asm
;;   Thin compatibility wrapper for SFX ID 1 (descending laser shot).
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
sfx_play_shot_asm::
    ld a  , #1
    jr sfx_play_id_asm

;; ============================================================================
;; sfx_play_explosion_asm
;;   Thin compatibility wrapper for SFX ID 2 (tone + noise explosion).
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
sfx_play_explosion_asm::
    ld a  , #2

;; ============================================================================
;; sfx_play_id_asm
;;   Triggers a data-driven Channel A SFX from sfx_table (ID 1..10) if its
;;   priority is >= the currently playing SFX priority.
;; Inputs: A = effect ID (1..10).
;; Outputs: None.
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
sfx_play_id_asm::
    or a
    ret z                       ;; Ignore ID 0
    cp #11
    ret nc                      ;; Ignore ID > 10
    ld l  , a                   ;; Preserve effect ID while checking mute flag
    ld a  , (audio_muted)
    or a
    ret nz                      ;; Ignore SFX triggers while muted
    ld a  , l                   ;; Restore effect ID (1..10)
    push bc
    push de
    ld c  , a                   ;; C = effect ID (1..10)
    dec a
    add a , a                   ;; * 2
    add a , a                   ;; * 4
    add a , a                   ;; * 8
    ld e  , a
    ld d  , #0
    ld hl , #sfx_table
    add hl , de                 ;; HL = &sfx_table[(id - 1) * 8]
    ld a  , (sfx_active)
    or a
    jr z  , _spi_load
    ld a  , (hl)                ;; A = candidate priority
    ex de , hl                  ;; DE = descriptor pointer
    ld hl , #sfx_prio
    cp (hl)                     ;; Carry set iff candidate < active priority
    jr c  , _spi_done
    ex de , hl                  ;; HL = descriptor pointer
_spi_load:
    xor a
    ld (sfx_active) , a         ;; Pause ISR while copying descriptor
    ld a  , c                   ;; A = effect ID
    ld de , #sfx_prio
    ld bc , #8
    ldir
    ld hl , #sfx_init
    ld (hl) , #1                ;; Write tone/noise/mixer on first active tick
    ld (sfx_active) , a         ;; Activate effect
_spi_done:
    pop de
    pop bc
ret

;; ============================================================================
;; sfx_stop_asm
;;   Schedules immediate Channel A silence on the next sfx_update_asm tick
;;   by zeroing sfx_timer under DI/EI when an SFX is active.
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, HL, IX, IY (clobbers A).
;; ============================================================================
sfx_stop_asm::
    di
    ld a  , (sfx_active)
    or a
    jr z  , _ss_done
    xor a
    ld (sfx_timer) , a
_ss_done:
    ei
ret

;; ============================================================================
;; sfx_update_asm
;;   Advances the active Channel A sound effect by one tick, updating pitch
;;   sweep, noise period, mixer register 7, and volume decay. Forces Reg 8 = 0
;;   when audio_muted != 0 and silences Channel A on expiry.
;; Inputs: None.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
sfx_update_asm::
    ld a  , (audio_muted)
    or a
    jp nz , _sfx_muted
    ld (audio_mute_silenced) , a ;; A == 0 -> re-arm mute silence latch
    ld hl , #sfx_active
    ld a  , (hl)
    or a
    ret z
    ld hl , #sfx_timer
    ld a  , (hl)
    or a
    jp z  , _sfx_stop
    dec (hl)
    ;; Apply signed 8-bit sfx_delta to 12-bit period
    ld a  , (sfx_delta)
    or a
    jr z  , _sfx_no_delta
    ld e  , a
    ld d  , #0
    rla
    jr nc , _sfx_delta_pos
    dec d                       ;; Sign-extend negative delta
_sfx_delta_pos:
    ld hl , (sfx_period_lo)
    ld c  , h                   ;; C = previous sfx_period_hi (preserved by ay_write_reg)
    add hl , de
    bit 7 , h
    jr z  , _sfx_per_nonneg
    ld hl , #1                  ;; Clamp underflow to min period 1
_sfx_per_nonneg:
    ld a  , h
    and #0x0F
    ld h  , a
    ld (sfx_period_lo) , hl
    ld a  , (sfx_init)
    or a
    jr nz , _sfx_full_init
    ld e  , l
    xor a                       ;; Reg 0 = Channel A Tone Fine
    call ay_write_reg
    ld a  , h
    cp c                        ;; Skip Reg 1 when sfx_period_hi is unchanged
    jr z  , _sfx_write_vol
    ld e  , h
    ld a  , #1                  ;; Reg 1 = Channel A Tone Coarse
    call ay_write_reg
    jr _sfx_write_vol
_sfx_no_delta:
    ld a  , (sfx_init)
    or a
    jr z  , _sfx_write_vol      ;; Steady tick with delta == 0: skip regs 0, 1, 6, 7
    ld hl , (sfx_period_lo)
_sfx_full_init:
    xor a
    ld (sfx_init) , a
    ld e  , l
    ;; A == 0 -> Reg 0 = Channel A Tone Fine
    call ay_write_reg
    ld e  , h
    ld a  , #1                  ;; Reg 1 = Channel A Tone Coarse
    call ay_write_reg
    ld a  , (sfx_noise)
    or a
    jr z  , _sfx_skip_noise
    ld e  , a
    ld a  , #6                  ;; Reg 6 = Noise period
    call ay_write_reg
_sfx_skip_noise:
    ld a  , (sfx_mixer)
    ld e  , a
    ld a  , #7                  ;; Reg 7 = Mixer (bits 1-2 always 0)
    call ay_write_reg
_sfx_write_vol:
    ld hl , #sfx_vol
    ld e  , (hl)
    ld a  , e
    or a
    jr z  , _sfx_vol_min
    dec (hl)
_sfx_vol_min:
    ld a  , #8                  ;; Reg 8 = Channel A Volume
    jp ay_write_reg
_sfx_muted:
    ld a  , (audio_mute_silenced)
    or a
    ret nz
    jp audio_silence_once_asm

;; ============================================================================
;; audio_silence_once_asm
;;   Clears active SFX state, silences AY volume registers 8, 9, and 10 once,
;;   and latches audio_mute_silenced = 1 so subsequent muted ISR ticks return
;;   immediately without performing PSG I/O.
;; Inputs: None.
;; Outputs: None.
;; Preserves: C, D, HL, IX, IY (clobbers A, B, E).
;; ============================================================================
audio_silence_once_asm::
    xor a
    ld (sfx_active) , a
    ld (sfx_prio) , a
    ld e  , a
    ld a  , #8                  ;; Channel A Volume = 0
    call ay_write_reg
    ld a  , #9                  ;; Channel B Volume = 0 (E still 0)
    call ay_write_reg
    ld a  , #10                 ;; Channel C Volume = 0 (E still 0)
    call ay_write_reg
    ld a  , #0xFF
    ld (music_last_vol_b) , a
    ld (music_last_vol_c) , a
    ld a  , #1
    ld (audio_mute_silenced) , a
ret
_sfx_stop:
    xor a
    ld (sfx_active) , a
    ld (sfx_prio) , a
    ld e  , a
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
