.area _DATA
;;===============================================================================
;; DEFINED CONSTANTS
;;===============================================================================

keys:
    .dw #0x0407 ;; KEY_E	| 7
    .dw #0x0408 ;; KEY_ESC	| 6
    .dw #0x8005 ;; KEY_SPACE| 5
	.dw #0x2008 ;; KEY_A	| 4
	.dw #0x2007 ;; KEY_D	| 3
    .dw #0x0807 ;; KEY_W	| 2
    .dw #0x1007 ;; KEY_S	| 1

number_actions 	= #7		  ;; Number of Used Keys



;;===============================================================================
;; CODE SECTION
;;===============================================================================

.area _CODE 

.globl cpct_scanKeyboard_asm
.globl cpct_isKeyPressed_asm

.globl actual_action



;;===============================================================================
;; FUNCTION KEYBOARD_FUNCTION
;;
;; Input parameters :   B => Iterator
;;                     HL => Pointer to Keys
;;===============================================================================
keyboard_function::
	call cpct_scanKeyboard_asm  ;; Read KeyBoard
	ld hl , #keys			    ;; Keys
	ld b , #number_actions		;; Prepare to KeyBoard Function
	ld c , #0					;; Bitmask accumulator
	call key_check				;; Check all Keys
	ld hl , #actual_action		;; Actual_Action
	ld (hl) , c					;; Store bitmask
	ld a , c
	or a						;; Z/NZ flag for interruption handler
ret

key_check:
	ld e , (hl)					;; First Part of Key (16 bit)
	inc hl						;; Increment to Next Part of Key
	ld d , (hl)					;; Second Part of key 
	inc hl 						;; Increment to Next Key
	sla c						;; Shift bitmask left
	push hl						;; Save next key pointer
	push bc						;; Save B (counter) & C (bitmask)
	ex de , hl					;; HL = key code
	call cpct_isKeyPressed_asm	;; Check Key hl
	pop bc						;; Recover B & C
	pop hl						;; Recover next key pointer
	or a						;; Active Flags
	jr z , _key_not_pressed
	set 0 , c
_key_not_pressed:
	djnz key_check
ret
