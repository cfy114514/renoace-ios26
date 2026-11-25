/* Included in prepared wland.c before main; commit the latch before any MMIO. */
#include <fcntl.h>
#ifndef PCLM10_WLAND_ONCE_DIR
#define PCLM10_WLAND_ONCE_DIR "/var/local"
#endif

static int pclm10_wifi_claim(const char *attempt)
{
	size_t length = strlen(attempt);
	if (!length || length > 32 ||
	    strspn(attempt, "abcdefghijklmnopqrstuvwxyz0123456789-") != length) {
		fprintf(stderr, "PCLM10 WLAN: invalid attempt identifier\n");
		return -1;
	}
	char path[128];
	int n = snprintf(path, sizeof(path), PCLM10_WLAND_ONCE_DIR "/wland.once.%s", attempt);
	if (n < 0 || (size_t)n >= sizeof(path))
		return -1;
	int fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
	if (fd < 0) {
		if (errno == EEXIST) {
			fprintf(stderr, "PCLM10 WLAN: attempt %s already claimed; skipping hardware\n", attempt);
			return 0;
		}
		fprintf(stderr, "PCLM10 WLAN: cannot claim attempt: %s\n", strerror(errno));
		return -1;
	}
	int failed = write(fd, "1\n", 2) != 2 || fsync(fd);
	if (close(fd))
		failed = 1;
	/* Retain a failed latch too: another boot must not repeat a possible bus fault. */
	if (failed) {
		fprintf(stderr, "PCLM10 WLAN: attempt latch was not committed; refusing hardware\n");
		return -1;
	}
	sync();
	printf("PCLM10 WLAN: committed single-attempt latch %s\n", attempt);
	return 1;
}
