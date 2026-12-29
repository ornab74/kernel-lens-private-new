# SPDX-License-Identifier: GPL-2.0-only
all: fixdep unifdef
fixdep: /fixture/host/fixdep.c
	gcc -I/fixture/host -O1 -o $@ $<
unifdef: /fixture/host/unifdef.c
	gcc -O1 -o $@ $<
