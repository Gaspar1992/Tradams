;;===============================================================================
;; SHARED SCREEN CONSTANTS
;;===============================================================================
SCREEN_W           = #80
SCREEN_H           = #200
Min_screen_W       = #4
Max_screen_W       = #80 - Min_screen_W
Min_screen_H       = #32 + #8
Max_screen_H       = #200 - #17

Screen_Start       = #0xC000  ;; Screen Start
pvideomem          = #0xC000  ;; First byte of video memory
palette_size       = #4       ;; Number of Colors
