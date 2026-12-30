##-----------------------------LICENSE NOTICE------------------------------------
##  This file is part of CPCtelera: An Amstrad CPC Game Engine 
##  Copyright (C) 2015 ronaldo / Fremos / Cheesetea / ByteRealms (@FranGallegoBR)
##
##  This program is free software: you can redistribute it and/or modify
##  it under the terms of the GNU Lesser General Public License as published by
##  the Free Software Foundation, either version 3 of the License, or
##  (at your option) any later version.
##
##  This program is distributed in the hope that it will be useful,
##  but WITHOUT ANY WARRANTY; without even the implied warranty of
##  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
##  GNU Lesser General Public License for more details.
##
##  You should have received a copy of the GNU Lesser General Public License
##  along with this program.  If not, see <http://www.gnu.org/licenses/>.
##------------------------------------------------------------------------------

###########################################################################
##                          CPCTELERA ENGINE                             ##
##                  Main Building Makefile for Projects                  ##
##-----------------------------------------------------------------------##
## This file contains the rules for building a CPCTelera project. These  ##
## These rules work generically for every CPCTelera project.             ##
## Usually, this file should be left unchanged:                          ##
##  * Project's build configuration is to be found in build_config.mk    ##
##  * Global paths and tool configuration is located at $(CPCT_PATH)/cfg/##
###########################################################################

##
## PROJECT CONFIGURATION (you may change things there to setup this project)
##
include cfg/build_config.mk

##
## USE GLOBAL MAKEFILE (general rules for building CPCtelera projects)
##
include $(CPCT_PATH)/cfg/global_main_makefile.mk

.PHONY: check-ceiling
all: check-ceiling

check-ceiling: $(BINFILE)
	@bin_size=$$(wc -c < "$(BINFILE)" | tr -d '[:space:]'); \
	load_addr=$$(( $(Z80CODELOC) )); \
	ceiling=$$(( $(LOW_RAM_CEILING) )); \
	min_headroom=$$(( $(LOW_RAM_HEADROOM_MIN) )); \
	strict_floor=$$(( $(STRICT_HEADROOM_FLOOR) )); \
	end_addr=$$(( load_addr + bin_size )); \
	highest_addr=$$(( end_addr - 1 )); \
	headroom=$$(( ceiling - end_addr )); \
	printf '[%s] Binary size: %d B | Highest addr: 0x%04X | End addr: 0x%04X | Low-RAM ceiling: 0x%04X | Headroom: %d B (floor: %d B)\n' \
		"$(PROJNAME)" "$$bin_size" "$$highest_addr" "$$end_addr" "$$ceiling" "$$headroom" "$$min_headroom"; \
	if [ "$$end_addr" -ge "$$ceiling" ]; then \
		printf 'ERROR: %s end address 0x%04X (highest 0x%04X) reached/crossed Low-RAM ceiling 0x%04X (overflow by %d B)\n' \
			"$(BINFILE)" "$$end_addr" "$$highest_addr" "$$ceiling" "$$(( end_addr - ceiling ))" >&2; \
		exit 1; \
	fi; \
	if [ "$$headroom" -lt "$$min_headroom" ]; then \
		if [ "$$strict_floor" -ne 0 ]; then \
			printf 'ERROR: %s Low-RAM headroom %d B dropped below minimum floor %d B (DEBUG=%s)\n' \
				"$(BINFILE)" "$$headroom" "$$min_headroom" "$(DEBUG)" >&2; \
			exit 1; \
		else \
			printf 'WARNING: %s Low-RAM headroom %d B is below recommended floor %d B (DEBUG=%s)\n' \
				"$(BINFILE)" "$$headroom" "$$min_headroom" "$(DEBUG)" >&2; \
		fi; \
	fi
