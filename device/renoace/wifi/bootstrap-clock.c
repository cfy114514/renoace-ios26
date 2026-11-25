/* Bootstrap the missing RTC before TLS; run only in the bounded network child. */
#include <arpa/inet.h>
#include <errno.h>
#include <netdb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define PCLM10_CLOCK_MINIMUM 1735689600LL /* 2025-01-01 UTC */

int pclm10_wifi_bootstrap_clock(void)
{
    if (time(NULL) >= PCLM10_CLOCK_MINIMUM)
        return 0;
    static const char *const servers[] = {
        "time.apple.com", "ntp.aliyun.com", "time.windows.com"
    };
    for (size_t i = 0; i < sizeof(servers) / sizeof(servers[0]); i++) {
        struct addrinfo hints = {0}, *address = NULL;
        hints.ai_family = AF_INET;
        hints.ai_socktype = SOCK_DGRAM;
        if (getaddrinfo(servers[i], "123", &hints, &address))
            continue;
        int fd = socket(address->ai_family, address->ai_socktype, address->ai_protocol);
        struct timeval timeout = {.tv_sec = 2};
        if (fd < 0)
            goto next;
        if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) ||
            setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout)) ||
            connect(fd, address->ai_addr, address->ai_addrlen))
            goto next;
        unsigned char request[48] = {0}, reply[512];
        request[0] = 0x23; /* NTPv4 client */
        arc4random_buf(request + 40, 8); /* Match the server's originate timestamp. */
        if (send(fd, request, sizeof(request), 0) != (ssize_t)sizeof(request))
            goto next;
        ssize_t bytes = recv(fd, reply, sizeof(reply), 0);
        unsigned version = bytes > 0 ? (reply[0] >> 3) & 7 : 0;
        if (bytes < 48 || (reply[0] & 7) != 4 || reply[0] >> 6 == 3 ||
            (version != 3 && version != 4) || !reply[1] || reply[1] > 15 ||
            memcmp(reply + 24, request + 40, 8))
            goto next;
        uint32_t seconds, fraction;
        memcpy(&seconds, reply + 40, 4);
        memcpy(&fraction, reply + 44, 4);
        uint64_t ntp_seconds = ntohl(seconds);
        /* shortcut: era zero only; add NTP era unfolding before February 2036. */
        if (ntp_seconds < 2208988800ULL + PCLM10_CLOCK_MINIMUM)
            goto next;
        struct timeval utc = {
            .tv_sec = (time_t)(ntp_seconds - 2208988800ULL),
            .tv_usec = (suseconds_t)(((uint64_t)ntohl(fraction) * 1000000) >> 32)
        };
        close(fd);
        freeaddrinfo(address);
        if (time(NULL) >= PCLM10_CLOCK_MINIMUM)
            return 0; /* A native clock update won the race. */
        if (settimeofday(&utc, NULL)) {
            printf("PCLM10 CLOCK: settimeofday failed errno=%d\n", errno);
            return 1;
        }
        printf("PCLM10 CLOCK: cold-boot UTC set from %s epoch=%lld\n",
               servers[i], (long long)utc.tv_sec);
        return 0;
next:
        if (fd >= 0)
            close(fd);
        freeaddrinfo(address);
    }
    printf("PCLM10 CLOCK: bootstrap failed; clock and TLS verification unchanged\n");
    return 1;
}
