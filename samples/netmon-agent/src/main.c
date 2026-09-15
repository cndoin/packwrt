/* SPDX-License-Identifier: GPL-2.0-only
 * Copyright (C) 2026 Qihuolin <dev@example.com>
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>

static volatile int keep_running = 1;

static void handle_signal(int sig)
{
	(void)sig;
	keep_running = 0;
}

static void usage(const char *prog)
{
	fprintf(stderr,
		"Usage: %s [--interval N] [--log-level L] [--version]\n", prog);
}

int main(int argc, char **argv)
{
	int interval = 60;
	const char *log_level = "info";
	int i;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--version")) {
			/* Keep --version working: the OpenWrt CI version check
			 * runs the binary with --version and greps PKG_VERSION. */
			printf("netmon-agent 1.0.0\n");
			return 0;
		} else if (!strcmp(argv[i], "--interval") && i + 1 < argc) {
			interval = atoi(argv[++i]);
		} else if (!strcmp(argv[i], "--log-level") && i + 1 < argc) {
			log_level = argv[++i];
		} else {
			usage(argv[0]);
			return 1;
		}
	}

	/* procd sends SIGTERM on stop/reload - exit cleanly so it does not respawn. */
	signal(SIGTERM, handle_signal);
	signal(SIGINT, handle_signal);

	fprintf(stderr, "netmon-agent starting (interval=%d, log-level=%s)\n",
		interval, log_level);

	while (keep_running) {
		/* TODO: real work goes here */
		sleep(interval);
	}

	fprintf(stderr, "netmon-agent stopping\n");
	return 0;
}
