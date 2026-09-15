# SPDX-License-Identifier: GPL-2.0-only
# Local source Makefile. The OpenWrt package Makefile invokes this with
# CC/CFLAGS/LDFLAGS pointing at the cross toolchain, so never hardcode a compiler.

CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra
LDFLAGS ?=
BIN := netmon-agent

all: $(BIN)

$(BIN): main.o
	$(CC) $(LDFLAGS) -o $@ $^

main.o: main.c
	$(CC) $(CFLAGS) -c -o $@ $<

clean:
	rm -f *.o $(BIN)

.PHONY: all clean
