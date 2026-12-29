;; ============================================================================
;; Module: audio/music.s
;; Description:
;;   AY-3-8912 background music sequencer and track data. Uses hardware
;;   channels B (bass) and C (lead), leaving channel A and noise free for SFX.
;;
;; Data Layouts:
;;   - music_periods: 50 16-bit AY tone period entries (0 = rest, 1..49 = C2..C6).
;;   - Track format: 1-byte step duration (in 50Hz frames), followed by 2-byte
;;     steps (channel B note, channel C note), terminated by 0xFF.
;;   - Fade state: music_fade_state (0=idle, 1=fading out, 2=fading in) with
;;     attenuation music_fade_vol (0..15).
;;
;; Engine Integration:
;;   - music_update_asm is invoked at 50Hz from interruption_function (after
;;     its 6-tick divider).
;;   - Theme changes use DI/EI around state updates shared with the ISR.
;; ============================================================================

.area _DATA

music_periods:
    .dw #0                      ;; note 0 = rest
    .dw #956                  ;;  1 C2
    .dw #902                  ;;  2 Cs2
    .dw #851                  ;;  3 D2
    .dw #804                  ;;  4 Ds2
    .dw #758                  ;;  5 E2
    .dw #716                  ;;  6 F2
    .dw #676                  ;;  7 Fs2
    .dw #638                  ;;  8 G2
    .dw #602                  ;;  9 Gs2
    .dw #568                  ;; 10 A2
    .dw #536                  ;; 11 As2
    .dw #506                  ;; 12 B2
    .dw #478                  ;; 13 C3
    .dw #451                  ;; 14 Cs3
    .dw #426                  ;; 15 D3
    .dw #402                  ;; 16 Ds3
    .dw #379                  ;; 17 E3
    .dw #358                  ;; 18 F3
    .dw #338                  ;; 19 Fs3
    .dw #319                  ;; 20 G3
    .dw #301                  ;; 21 Gs3
    .dw #284                  ;; 22 A3
    .dw #268                  ;; 23 As3
    .dw #253                  ;; 24 B3
    .dw #239                  ;; 25 C4
    .dw #225                  ;; 26 Cs4
    .dw #213                  ;; 27 D4
    .dw #201                  ;; 28 Ds4
    .dw #190                  ;; 29 E4
    .dw #179                  ;; 30 F4
    .dw #169                  ;; 31 Fs4
    .dw #159                  ;; 32 G4
    .dw #150                  ;; 33 Gs4
    .dw #142                  ;; 34 A4
    .dw #134                  ;; 35 As4
    .dw #127                  ;; 36 B4
    .dw #119                  ;; 37 C5
    .dw #113                  ;; 38 Cs5
    .dw #106                  ;; 39 D5
    .dw #100                  ;; 40 Ds5
    .dw #95                  ;; 41 E5
    .dw #89                  ;; 42 F5
    .dw #84                  ;; 43 Fs5
    .dw #80                  ;; 44 G5
    .dw #75                  ;; 45 Gs5
    .dw #71                  ;; 46 A5
    .dw #67                  ;; 47 As5
    .dw #63                  ;; 48 B5
    .dw #60                  ;; 49 C6

music_themes:
    .dw music_track_normal , music_track_special , music_track_boss
    .dw music_track_title , music_track_gameover , music_track_victory

music_track_normal:
    .db #7                      ;; frames per step
    .db #10 , #34
    .db #0 , #37
    .db #10 , #41
    .db #0 , #37
    .db #10 , #34
    .db #0 , #37
    .db #17 , #41
    .db #0 , #46
    .db #6 , #30
    .db #0 , #34
    .db #6 , #37
    .db #0 , #34
    .db #6 , #30
    .db #0 , #34
    .db #13 , #37
    .db #0 , #42
    .db #1 , #25
    .db #0 , #29
    .db #1 , #32
    .db #0 , #29
    .db #1 , #25
    .db #0 , #29
    .db #8 , #32
    .db #0 , #37
    .db #8 , #32
    .db #0 , #36
    .db #8 , #39
    .db #0 , #36
    .db #8 , #32
    .db #0 , #36
    .db #15 , #39
    .db #0 , #44
    .db #0xFF

music_track_special:
    .db #14                      ;; frames per step
    .db #3 , #27
    .db #0 , #0
    .db #0 , #30
    .db #0 , #0
    .db #3 , #34
    .db #0 , #0
    .db #0 , #30
    .db #0 , #0
    .db #11 , #27
    .db #0 , #0
    .db #0 , #30
    .db #0 , #0
    .db #11 , #35
    .db #0 , #0
    .db #0 , #30
    .db #0 , #0
    .db #8 , #27
    .db #0 , #0
    .db #0 , #32
    .db #0 , #0
    .db #8 , #35
    .db #0 , #0
    .db #0 , #32
    .db #0 , #0
    .db #10 , #26
    .db #0 , #0
    .db #0 , #29
    .db #0 , #0
    .db #10 , #34
    .db #0 , #0
    .db #0 , #29
    .db #0 , #26
    .db #0xFF

music_track_boss:
    .db #5                      ;; frames per step
    .db #5 , #29
    .db #5 , #32
    .db #17 , #36
    .db #5 , #32
    .db #5 , #41
    .db #5 , #36
    .db #17 , #32
    .db #5 , #36
    .db #1 , #25
    .db #1 , #29
    .db #13 , #32
    .db #1 , #29
    .db #1 , #37
    .db #1 , #32
    .db #13 , #29
    .db #1 , #32
    .db #10 , #22
    .db #10 , #25
    .db #22 , #29
    .db #10 , #25
    .db #10 , #34
    .db #10 , #29
    .db #22 , #25
    .db #10 , #29
    .db #12 , #24
    .db #12 , #28
    .db #24 , #31
    .db #12 , #28
    .db #12 , #36
    .db #12 , #31
    .db #24 , #28
    .db #12 , #34
    .db #0xFF

music_track_title:
    .db #8                      ;; frames per step (32-step heroic title loop)
    .db #15 , #27
    .db #0 , #30
    .db #15 , #34
    .db #0 , #39
    .db #15 , #37
    .db #0 , #34
    .db #22 , #30
    .db #0 , #27
    .db #11 , #35
    .db #0 , #34
    .db #11 , #30
    .db #0 , #27
    .db #13 , #25
    .db #0 , #29
    .db #13 , #32
    .db #0 , #37
    .db #15 , #39
    .db #0 , #37
    .db #15 , #34
    .db #0 , #30
    .db #18 , #30
    .db #0 , #34
    .db #18 , #37
    .db #0 , #42
    .db #20 , #32
    .db #0 , #35
    .db #20 , #39
    .db #0 , #35
    .db #22 , #34
    .db #0 , #32
    .db #22 , #29
    .db #0 , #34
    .db #0xFF

music_track_gameover:
    .db #10                     ;; frames per step (12-step one-shot)
    .db #10 , #34
    .db #0 , #32
    .db #8 , #30
    .db #0 , #29
    .db #6 , #27
    .db #0 , #25
    .db #5 , #24
    .db #0 , #22
    .db #10 , #22
    .db #0 , #0
    .db #10 , #22
    .db #0 , #0
    .db #0xFE

music_track_victory:
    .db #7                      ;; frames per step (12-step one-shot)
    .db #13 , #25
    .db #0 , #29
    .db #13 , #32
    .db #0 , #37
    .db #20 , #36
    .db #0 , #37
    .db #20 , #39
    .db #0 , #41
    .db #25 , #44
    .db #0 , #49
    .db #25 , #49
    .db #0 , #0
    .db #0xFE

music_theme::     .db #0xFF      ;; Current theme (0xFF = none)
music_on::        .db #0         ;; 0 = off, 1 = playing, 2 = silence request, 3 = start request
music_step_cnt::  .db #1
music_step_len::  .db #8
music_ptr::       .dw #0
music_start::     .dw #0
music_vol_b::     .db #0
music_vol_c::     .db #0
music_last_vol_b:: .db #0xFF     ;; Cached AY Reg 9 value (0xFF = invalidated)
music_last_vol_c:: .db #0xFF     ;; Cached AY Reg 10 value (0xFF = invalidated)
music_fade_state::   .db #0     ;; 0 = idle, 1 = fading out, 2 = fading in
music_fade_vol::     .db #0     ;; 0 = full volume .. 15 = silent
music_pause_duck::   .db #0     ;; Extra attenuation while paused (0 or 6)
music_fade_tick:     .db #0
music_pending_theme:: .db #0xFF

MUSIC_VOL_BASS   = #13
MUSIC_VOL_LEAD   = #11
MUSIC_VOL_FLOOR  = #5           ;; Volume decays to this level while a note is held
MUSIC_MIXER      = #0x39        ;; Tone B + C on, tone A + all noise off (SFX owns A)
MUSIC_FADE_SPEED = #3           ;; 50Hz ticks per fade step (~0.9s out + ~0.9s in)

.globl ay_write_reg
.globl actual_room
.globl sfx_active
.globl audio_muted
.globl audio_mute_silenced
.globl audio_silence_once_asm

.area _CODE

;; ============================================================================
;; music_room_theme_asm
;;   Selects and fades to the appropriate music theme for the current room ID
;;   (normal=0, special=1, boss=2 if boss room is not yet finished).
;; Inputs: None (reads actual_room+2 and actual_room+3).
;; Outputs: None.
;; Preserves: None (clobbers A, B, DE, HL).
;; ============================================================================
music_room_theme_asm::
    ld hl , #actual_room
    inc hl
    inc hl                      ;; HL = Room ID
    ld a  , (hl)
    cp #9                       ;; BOSSES_ROOM
    jr z  , _mrt_check_boss
    cp #1                       ;; CONNECTOR_ROOM
    jr z  , _mrt_normal
    cp #4                       ;; SURVIVE_ROOM
    jr z  , _mrt_normal
    cp #10                      ;; INITIAL_ROOM
    jr z  , _mrt_normal
    ld a  , #1                  ;; Any other room is special
    jr music_fade_to_theme_asm
_mrt_check_boss:
    inc hl                      ;; HL = actual_room + 3 (finished flag)
    ld a  , (hl)
    or a
    jr nz , _mrt_normal         ;; Boss already defeated -> normal theme
    ld a  , #2
    jr music_fade_to_theme_asm
_mrt_normal:
    xor a

;; ============================================================================
;; music_fade_to_theme_asm
;;   Transitions to a target theme by fading out the active track, swapping
;;   tracks at silence, and fading back in. Falls back to an instant load
;;   when music_on != 1.
;; Inputs: A = target theme index (0=normal, 1=special, 2=boss).
;; Outputs: None.
;; Preserves: None (clobbers A, B, DE, HL).
;; ============================================================================
music_fade_to_theme_asm::
    ld b  , a
    ld a  , (music_fade_state)
    or a
    jr nz , _mft_chk_pending
_mft_chk_same:
    ld a  , (music_theme)
    cp b
    ret z
    jr _mft_chk_active
_mft_chk_pending:
    cp #1
    jr nz , _mft_chk_same
    ld a  , (music_pending_theme)
    cp b
    ret z
_mft_chk_active:
    ld a  , (music_on)
    cp #1
    jr z  , _mft_start_fade
    ld a  , b
    jr music_set_theme_asm
_mft_start_fade:
    di
    ld a  , b
    ld (music_pending_theme) , a
    ld a  , #1
    ld (music_fade_state) , a
    ld a  , #MUSIC_FADE_SPEED
    ld (music_fade_tick) , a
    ei
ret

;; ============================================================================
;; music_set_theme_asm
;;   Immediately loads and starts a music theme if it differs from music_theme.
;;   Disables interrupts while updating sequencer pointers read by the 300Hz ISR.
;; Inputs: A = target theme index (0=normal, 1=special, 2=boss).
;; Outputs: None.
;; Preserves: None (clobbers A, DE, HL).
;; ============================================================================
music_set_theme_asm::
    ld hl , #music_theme
    cp (hl)
    ret z
    di                          ;; Interrupt reads this state at 300Hz
    call _music_load_track_di
    xor a
    ld (music_fade_state) , a
    ld (music_fade_vol) , a
    dec a
    ld (music_pending_theme) , a
    ei
ret

;; Internal: loads track A with interrupts disabled.
_music_load_track_di:
    ld (music_theme) , a
    add a , a
    ld e  , a
    ld d  , #0
    ld hl , #music_themes
    add hl , de
    ld e  , (hl)
    inc hl
    ld d  , (hl)                ;; DE = track pointer
    ld a  , (de)                ;; A = frames per step
    inc de                      ;; DE = first step
    ld hl , #music_step_len
    ld (hl) , a
    ld hl , #music_ptr
    ld (hl) , e
    inc hl
    ld (hl) , d
    ld hl , #music_start
    ld (hl) , e
    inc hl
    ld (hl) , d
    ld hl , #music_step_cnt
    ld (hl) , #1
    ld hl , #music_vol_b
    ld (hl) , #0
    ld hl , #music_vol_c
    ld (hl) , #0
    ld a  , #0xFF
    ld (music_last_vol_b) , a
    ld (music_last_vol_c) , a
    ld hl , #music_on
    ld (hl) , #3
ret

;; ============================================================================
;; music_stop_asm
;;   Clears fade state, resets music_theme to 0xFF, and schedules channel B/C
;;   silence on the next ISR tick if music was active.
;; Inputs: None.
;; Outputs: None.
;; Preserves: BC, DE, IX, IY (clobbers A, HL).
;; ============================================================================
music_stop_asm::
    di
    xor a
    ld (music_fade_state) , a
    ld (music_fade_vol) , a
    dec a
    ld (music_pending_theme) , a
    ld hl , #music_theme
    ld (hl) , #0xFF
    ld hl , #music_on
    ld a  , (hl)
    or a
    jr z  , _ms_done
    ld (hl) , #2
_ms_done:
    ei
ret

;; ============================================================================
;; music_update_asm
;;   50Hz interrupt-driven music tick. Handles start/silence requests, steps
;;   fade attenuation, advances track notes, and applies per-frame volume decay
;;   down to MUSIC_VOL_FLOOR (skipping unchanged AY Reg 9/10 writes).
;; Inputs: None.
;; Outputs: None.
;; Preserves: IX, IY (clobbers A, BC, DE, HL).
;; ============================================================================
music_update_asm::
    ld hl , #music_on
    ld a  , (hl)
    cp #2
    jp z  , _mu_silence
    ld a  , (audio_muted)
    or a
    jr z  , _mu_not_muted
    ld a  , (audio_mute_silenced)
    or a
    ret nz
    jp audio_silence_once_asm
_mu_not_muted:
    ld (audio_mute_silenced) , a ;; A == 0 -> re-arm mute silence latch
    ld a  , (hl)
    or a
    ret z
    cp #3
    jr nz , _mu_run
    ld (hl) , #1                ;; Start request: set the mixer once
    ld a  , (sfx_active)
    or a
    jr nz , _mu_run             ;; Keep Channel A SFX active until _sfx_stop restores 0x39
    ld e  , #MUSIC_MIXER
    ld a  , #7
    call ay_write_reg
_mu_run:
    call _mu_fade_step
    ld hl , #music_step_cnt
    dec (hl)
    jr nz , _mu_decay
    ld hl , #music_step_len
    ld a  , (hl)
    ld hl , #music_step_cnt
    ld (hl) , a
    ld hl , #music_ptr
    ld e  , (hl)
    inc hl
    ld d  , (hl)                ;; DE = step pointer
    ld a  , (de)
    cp #0xFE
    jr nz , _mu_chk_loop
    ld hl , #music_on
    jp _mu_silence              ;; One-shot track end: stop cleanly
_mu_chk_loop:
    cp #0xFF
    jr nz , _mu_have_step
    ld hl , #music_start        ;; End of track: loop
    ld e  , (hl)
    inc hl
    ld d  , (hl)
    ld a  , (de)
_mu_have_step:
    inc de
    ld hl , #music_vol_b
    ld b  , #MUSIC_VOL_BASS
    push de
    ld d  , #2                  ;; Channel B tone fine register
    call _mu_note
    pop de
    ld a  , (de)                ;; A = lead note
    inc de
    ld hl , #music_ptr
    ld (hl) , e
    inc hl
    ld (hl) , d
    ld hl , #music_vol_c
    ld b  , #MUSIC_VOL_LEAD
    ld d  , #4                  ;; Channel C tone fine register
    call _mu_note
_mu_decay:
    ld a  , (music_fade_vol)
    ld hl , #music_pause_duck
    add a , (hl)
    ld c  , a                   ;; C = music_fade_vol + music_pause_duck
    ld hl , #music_vol_b
    call _mu_vol_step
    sub c
    jr nc , _mu_vb_ok
    xor a
_mu_vb_ok:
    ld hl , #music_last_vol_b
    cp (hl)
    jr z  , _mu_vc
    ld (hl) , a
    ld e  , a
    ld a  , #9                  ;; Channel B volume
    call ay_write_reg
_mu_vc:
    ld hl , #music_vol_c
    call _mu_vol_step
    sub c
    jr nc , _mu_vc_ok
    xor a
_mu_vc_ok:
    ld hl , #music_last_vol_c
    cp (hl)
    ret z
    ld (hl) , a
    ld e  , a
    ld a  , #10                 ;; Channel C volume
    jp ay_write_reg

_mu_fade_step:
    ld a  , (music_fade_state)
    or a
    ret z
    ld hl , #music_fade_tick
    dec (hl)
    ret nz
    ld (hl) , #MUSIC_FADE_SPEED
    cp #1
    jr nz , _mfs_in
    ;; Fade out: increment music_fade_vol up to 15, then swap track
    ld hl , #music_fade_vol
    inc (hl)
    ld a  , (hl)
    cp #15
    ret c
    ld (hl) , #15
    ld a  , (music_pending_theme)
    cp #0xFF
    jr z  , _mfs_done
    call _music_load_track_di
    ld a  , #1
    ld (music_on) , a
    ld a  , #2
    ld (music_fade_state) , a
    ld a  , #0xFF
    ld (music_pending_theme) , a
ret
_mfs_in:
    ld hl , #music_fade_vol
    ld a  , (hl)
    or a
    jr z  , _mfs_done
    dec (hl)
    ret nz
_mfs_done:
    xor a
    ld (music_fade_state) , a
ret
_mu_silence:
    ld (hl) , #0
    ld hl , #music_vol_b
    ld (hl) , #0
    ld hl , #music_vol_c
    ld (hl) , #0
    ld a  , #0xFF
    ld (music_last_vol_b) , a
    ld (music_last_vol_c) , a
    ld e  , #0
    ld a  , #9
    call ay_write_reg
    ld e  , #0
    ld a  , #10
    jp ay_write_reg

;; Input: A = note (0 = rest), D = tone fine register, HL = volume var, B = start volume
_mu_note:
    or a
    jr nz , _mn_play
    ld (hl) , a                 ;; Rest: silence the channel
ret
_mn_play:
    ld (hl) , b
    ld l  , a
    ld h  , #0
    add hl , hl
    ld bc , #music_periods
    add hl , bc
    ld e  , (hl)
    inc hl
    ld c  , (hl)                ;; C = coarse (ay_write_reg keeps C)
    ld a  , d
    call ay_write_reg
    ld a  , d
    inc a
    ld e  , c
    call ay_write_reg
ret

;; Input: HL = volume var. Output: A = volume to write (decays to MUSIC_VOL_FLOOR)
_mu_vol_step:
    ld a  , (hl)
    cp #MUSIC_VOL_FLOOR + 1
    ret c
    dec a
    ld (hl) , a
ret
