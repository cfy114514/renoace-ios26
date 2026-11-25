/* Reuse the pinned upstream DNS/TCP/NSURLSession test with read-only state diagnostics. */
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
#include <dlfcn.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOSurface/IOSurfaceRef.h>
#define main pclm10_upstream_nettest
#include "nettest-upstream.m"
#undef main
#define main pclm10_upstream_openapp
#include "openapp-upstream.m"
#undef main
#define main pclm10_upstream_psx
#include "psx-upstream.c"
#undef main

static uint32_t
pclm10_cg_surface_pixel(IOSurfaceRef surface)
{
	uint32_t pixel = 0;
	size_t pitch = IOSurfaceGetBytesPerRow(surface), length = IOSurfaceGetAllocSize(surface);
	void *base = IOSurfaceGetBaseAddress(surface);
	if (!base || pitch < 12 || length / pitch < 3 ||
	    IOSurfaceLock(surface, kIOSurfaceLockReadOnly, NULL) != 0)
		return 0;
	for (unsigned i = 0; i < 2000; i++) {
		memcpy(&pixel, (const uint8_t *)base + pitch * 2 + 8, sizeof(pixel));
		if (pixel == 0xffff0000u)
			break;
		usleep(1000);
	}
	if (IOSurfaceUnlock(surface, kIOSurfaceLockReadOnly, NULL) != 0)
		return 0;
	return pixel;
}

/* Compare the actual CG image bridge with the independently verified surface pixels. */
static int
pclm10_wifi_cg_image_probe(void)
{
	const char *previous = getprogname(), *stage = "symbols";
	setprogname("MobileSafari"); /* Same isolated child policy as the explicit EGL probe. */
	CGContextRef (*create)(IOSurfaceRef, size_t, size_t, size_t, size_t, CGColorSpaceRef, CGBitmapInfo) =
	    (void *)dlsym(RTLD_DEFAULT, "CGIOSurfaceContextCreate");
	CGImageRef (*copyImage)(CGContextRef) = (void *)dlsym(RTLD_DEFAULT, "CGIOSurfaceContextCreateImage");
	CGImageRef (*referenceImage)(CGContextRef) = (void *)dlsym(RTLD_DEFAULT, "CGIOSurfaceContextCreateImageReference");
	IOSurfaceRef source = NULL, destination = NULL;
	CGContextRef drawing = NULL, receiving = NULL, bitmap = NULL;
	CGImageRef image = NULL, reference = NULL;
	CGColorSpaceRef space = NULL;
	uint32_t sourcePixel = 0, bitmapPixel = 0, destinationPixel = 0, referencePixel = 0;
	uint32_t initialSeed = 0;
	enum { probeWidth = 240, probeHeight = 80, probePitch = 960, probeAllocation = 81920 };
	uint8_t bytes[probePitch * probeHeight] = {0};
	CGBitmapInfo info = kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little;
	CGRect rect = CGRectMake(0, 0, probeWidth, probeHeight);
	int result = 1;
	NSDictionary *attributes = @{
	    (__bridge NSString *)kIOSurfaceWidth: @(probeWidth),
	    (__bridge NSString *)kIOSurfaceHeight: @(probeHeight),
	    (__bridge NSString *)kIOSurfaceBytesPerElement: @4,
	    (__bridge NSString *)kIOSurfaceBytesPerRow: @(probePitch),
	    (__bridge NSString *)kIOSurfaceAllocSize: @(probeAllocation),
	    (__bridge NSString *)kIOSurfacePixelFormat: @(0x42475241u)
	};
	if (!create || !copyImage || !referenceImage)
		goto done;
	stage = "contexts";
	source = IOSurfaceCreate((__bridge CFDictionaryRef)attributes);
	destination = IOSurfaceCreate((__bridge CFDictionaryRef)attributes);
	space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
	if (!source || !destination || !space)
		goto done;
	drawing = create(source, probeWidth, probeHeight, 8, 32, space, info);
	receiving = create(destination, probeWidth, probeHeight, 8, 32, space, info);
	bitmap = CGBitmapContextCreate(bytes, probeWidth, probeHeight, 8, probePitch, space, info);
	if (!drawing || !receiving || !bitmap)
		goto done;
	initialSeed = IOSurfaceGetSeed(source);
	stage = "snapshot";
	CGContextSetRGBFillColor(drawing, 1, 0, 0, 1);
	CGContextFillRect(drawing, rect);
	CGContextSetRGBFillColor(drawing, 0, 0, 1, 1);
	CGContextFillRect(drawing, CGRectMake(80, 16, 80, 48));
	CGContextFlush(drawing);
	/* Snapshot before our polling readback can hide a missing GPU/CPU dependency. */
	image = copyImage(drawing);
	if (!image)
		goto done;
	stage = "image-draw";
	CGContextDrawImage(bitmap, rect, image);
	CGContextFlush(bitmap);
	memcpy(&bitmapPixel, bytes + 2 * probePitch + 8, sizeof(bitmapPixel));
	CGContextDrawImage(receiving, rect, image);
	CGContextFlush(receiving);
	destinationPixel = pclm10_cg_surface_pixel(destination);
	reference = referenceImage(drawing);
	if (!reference)
		goto done;
	memset(bytes, 0, sizeof(bytes));
	CGContextDrawImage(bitmap, rect, reference);
	CGContextFlush(bitmap);
	memcpy(&referencePixel, bytes + 2 * probePitch + 8, sizeof(referencePixel));
	sourcePixel = pclm10_cg_surface_pixel(source);
	result = !(sourcePixel == 0xffff0000u && bitmapPixel == 0xffff0000u &&
	           destinationPixel == 0xffff0000u && referencePixel == 0xffff0000u);
	stage = "readback";
done:
	printf("PCLM10 CG IMAGE: stage=%s result=%d image=%d reference=%d source=%08x bitmap=%08x destination=%08x referenced=%08x seed=%u->%u\n",
	       stage, result, image != NULL, reference != NULL, sourcePixel, bitmapPixel, destinationPixel, referencePixel,
	       initialSeed, source ? IOSurfaceGetSeed(source) : 0);
	if (reference) CGImageRelease(reference);
	if (image) CGImageRelease(image);
	if (bitmap) CGContextRelease(bitmap);
	if (receiving) CGContextRelease(receiving);
	if (drawing) CGContextRelease(drawing);
	if (space) CGColorSpaceRelease(space);
	if (destination) CFRelease(destination);
	if (source) CFRelease(source);
	setprogname(previous);
	return result;
}

typedef const struct __SCDynamicStore *SCDynamicStoreRef;
extern SCDynamicStoreRef SCDynamicStoreCreate(CFAllocatorRef, CFStringRef, void *, void *);
extern CFPropertyListRef SCDynamicStoreCopyValue(SCDynamicStoreRef, CFStringRef);

/* Read-only ABI from pinned flame 0123, including the 24-byte CURRENT_NETWORK prefix. */
struct pclm10_apple80211_req {
	char interface[16];
	int32_t type, value;
	uint32_t length;
	uint64_t data __attribute__((aligned(8)));
};
struct pclm10_apple80211_rssi {
	uint32_t version, radios, unit;
	int32_t each[4], all, each_ext[4], all_ext;
};
struct pclm10_apple80211_network {
	uint32_t version, channel_version, channel, flags;
	uint16_t noise_known;
	int16_t noise, snr, rssi;
};
_Static_assert(sizeof(struct pclm10_apple80211_req) == 40 &&
               offsetof(struct pclm10_apple80211_req, data) == 32, "Apple80211 request ABI");
_Static_assert(sizeof(struct pclm10_apple80211_rssi) == 52, "Apple80211 RSSI ABI");
_Static_assert(sizeof(struct pclm10_apple80211_network) == 24 &&
               offsetof(struct pclm10_apple80211_network, rssi) == 22, "Apple80211 network prefix");

static int
pclm10_wifi_signal_status(void)
{
	int fd = socket(AF_INET, SOCK_DGRAM, 0);
	if (fd < 0) {
		printf("PCLM10 WIFI STATE: socket errno=%d\n", errno);
		return 1;
	}
	struct pclm10_apple80211_rssi rssi = {0};
	struct pclm10_apple80211_network network = {0};
	struct pclm10_apple80211_req queries[] = {
		{ .interface = "en0", .type = 13 },
		{ .interface = "en0", .type = 16, .length = sizeof(rssi), .data = (uintptr_t)&rssi },
		{ .interface = "en0", .type = 103, .length = sizeof(network), .data = (uintptr_t)&network }
	};
	int failed = 0;
	for (unsigned i = 0; i < sizeof(queries) / sizeof(queries[0]); ++i) {
		struct pclm10_apple80211_req *query = &queries[i];
		if (ioctl(fd, 0xc02869c9UL, query) < 0) {
			printf("PCLM10 WIFI STATE: get type=%d errno=%d\n", query->type, errno);
			failed = 1;
			continue;
		}
		if (query->type == 13)
			printf("PCLM10 WIFI STATE: state=%d (4=RUN)\n", query->value);
		else if (query->type == 16)
			printf("PCLM10 WIFI STATE: RSSI version=%u radios=%u unit=%u all=%d all_ext=%d\n",
			       rssi.version, rssi.radios, rssi.unit, rssi.all, rssi.all_ext);
		else
			printf("PCLM10 WIFI STATE: CURRENT_NETWORK version=%u channel=%u flags=%#x rssi=%d noise_known=%u noise=%d snr=%d\n",
			       network.version, network.channel, network.flags, network.rssi,
			       network.noise_known, network.noise, network.snr);
	}
	close(fd);
	return failed;
}

@interface LSApplicationWorkspace : NSObject
+ (instancetype)defaultWorkspace;
- (BOOL)openURL:(NSURL *)url withOptions:(NSDictionary *)options;
@end

int pclm10_wifi_nettest(int argc, char **argv);
int pclm10_wifi_open_safari(void);
int pclm10_wifi_browser_probe(void);
int pclm10_wifi_bootstrap_clock(void);
int pclm10_wifi_angle_probe(void);

static void pclm10_wifi_prepare_safari(void)
{
	char *mode = getenv("PCLM10_SAFARI_METAL");
	if (!mode)
		return;
	/* Isolate the mobile identity switch from the root clock/network child. */
	signal(SIGCHLD, SIG_DFL);
	char *args[] = { "/var/local/bin/wland", "safari-gpu", mode, NULL };
	extern char **environ;
	pid_t child;
	int error = posix_spawn(&child, args[0], NULL, NULL, args, environ);
	if (error) {
		printf("PCLM10 SAFARI PREF: spawn failed error=%d\n", error);
		return;
	}
	int status = 0;
	pid_t waited;
	do {
		waited = waitpid(child, &status, 0);
	} while (waited < 0 && errno == EINTR);
	printf("PCLM10 SAFARI PREF: helper finished waited=%d status=%d\n",
	       waited == child, status);
	if (waited == child && WIFEXITED(status) && !WEXITSTATUS(status) &&
	    !strcmp(mode, "enable")) {
		char *restart[] = { "psx", "-k", "MobileSafari", NULL };
		int result = pclm10_upstream_psx(3, restart);
		printf("PCLM10 SAFARI PREF: Safari termination result=%d; reopen after network test\n", result);
	}
}

static const char *
pclm10_wifi_browser_url(void)
{
	const char *test = getenv("PCLM10_NETTEST");
	if (test && !strcmp(test, "local"))
		return "http://127.0.0.1:47680/";
	if (test && !strcmp(test, "baidu"))
		return "https://www.baidu.com/";
	return test && !strcmp(test, "bing") ? "https://www.bing.com/" :
		"https://www.apple.com/library/test/success.html";
}

static void
pclm10_wifi_browser_network_test(void)
{
	@autoreleasepool {
		NSURL *url = [NSURL URLWithString:@(pclm10_wifi_browser_url())];
		NSURLSessionConfiguration *config = NSURLSessionConfiguration.ephemeralSessionConfiguration;
		config.timeoutIntervalForRequest = 12;
		config.timeoutIntervalForResource = 12;
		config.HTTPCookieAcceptPolicy = NSHTTPCookieAcceptPolicyNever;
		NSURLSession *session = [NSURLSession sessionWithConfiguration:config];
		NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url
			cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:12];
		[request setValue:@"Mozilla/5.0 (iPhone; CPU iPhone OS 16_7 like Mac OS X) AppleWebKit/605.1.15 Version/16.6 Mobile/15E148 Safari/604.1"
			forHTTPHeaderField:@"User-Agent"];
		dispatch_semaphore_t done = dispatch_semaphore_create(0);
		NSURLSessionDataTask *task = [session dataTaskWithRequest:request
			completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
				NSHTTPURLResponse *http = [response isKindOfClass:NSHTTPURLResponse.class] ? (id)response : nil;
				printf("PCLM10 BROWSER NET: host=%s HTTP=%ld bytes=%lu MIME=%s error=%s/%ld\n",
					response.URL.host.UTF8String ?: "(none)", (long)http.statusCode,
					(unsigned long)data.length, response.MIMEType.UTF8String ?: "(none)",
					error.domain.UTF8String ?: "(none)", (long)error.code);
				dispatch_semaphore_signal(done);
			}];
		[task resume];
		if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC))) {
			[task cancel];
			printf("PCLM10 BROWSER NET: deadline expired\n");
		}
		[session invalidateAndCancel];
	}
}

static void
pclm10_wifi_store_status(void)
{
	@autoreleasepool {
		SCDynamicStoreRef store = SCDynamicStoreCreate(NULL, CFSTR("PCLM10 network test"), NULL, NULL);
		if (store) {
			NSMutableArray<NSString *> *keys = [@[
				@"State:/Network/Global/IPv4", @"State:/Network/Global/DNS",
				@"State:/Network/Interface/en0/IPv4", @"State:/Network/Interface/en0/Link"
			] mutableCopy];
			NSDictionary *ipv4 = CFBridgingRelease(SCDynamicStoreCopyValue(store,
				CFSTR("State:/Network/Global/IPv4")));
			id service = [ipv4 isKindOfClass:[NSDictionary class]] ? ipv4[@"PrimaryService"] : nil;
			if ([service isKindOfClass:[NSString class]]) {
				[keys addObject:[NSString stringWithFormat:@"State:/Network/Service/%@/IPv4", service]];
				[keys addObject:[NSString stringWithFormat:@"State:/Network/Service/%@/DNS", service]];
			}
			for (NSString *key in keys) {
				id value = CFBridgingRelease(SCDynamicStoreCopyValue(store, (__bridge CFStringRef)key));
				printf("PCLM10 NETTEST: %s = %s\n", key.UTF8String,
				       value ? [[value description] UTF8String] : "(none)");
			}
			CFRelease(store);
		} else {
			printf("PCLM10 NETTEST: dynamic store unavailable\n");
		}
	}
}

static void
pclm10_wifi_preferences_permissions(void)
{
	static const char *const paths[] = {
		"/private/var/mobile",
		"/private/var/mobile/Library",
		"/private/var/mobile/Library/Preferences",
		"/private/var/mobile/Library/Preferences/ByHost"
	};
	printf("PCLM10 WIFI STATE: preferences euid=%lu egid=%lu\n",
	       (unsigned long)geteuid(), (unsigned long)getegid());
	for (unsigned i = 0; i < sizeof(paths) / sizeof(paths[0]); i++) {
		struct stat info;
		if (stat(paths[i], &info) == 0)
			printf("PCLM10 WIFI STATE: stat %s uid=%lu gid=%lu mode=%04o\n",
			       paths[i], (unsigned long)info.st_uid, (unsigned long)info.st_gid,
			       (unsigned)(info.st_mode & 07777));
		else
			printf("PCLM10 WIFI STATE: stat %s errno=%d\n", paths[i], errno);
	}
}

int
pclm10_wifi_netstatus(void)
{
	alarm(10);
	setvbuf(stdout, NULL, _IONBF, 0);
	int result = pclm10_wifi_signal_status();
	pclm10_wifi_preferences_permissions();
	pclm10_wifi_store_status();
	return result;
}

void
pclm10_wifi_netstatus_once(void)
{
	static int attempted;
	if (attempted)
		return;
	attempted = 1;
	/* The radio already ignores SIGCHLD; this bounded child is automatically reaped. */
	extern char **environ;
	char *args[] = { "/var/local/bin/wland", "net-status", NULL };
	pid_t child;
	int error = posix_spawn(&child, args[0], NULL, NULL, args, environ);
	printf("PCLM10 WIFI STATE: first association net-status spawn error=%d; DHCP may still be pending\n",
	       error);
}

int
pclm10_wifi_nettest(int argc, char **argv)
{
	/* Bound even a stalled getaddrinfo; this is a separate child, never the radio poller. */
	int clock_only = argc > 0 && !strcmp(argv[0], "net-clock");
	alarm(clock_only ? 30 : 100);
	setvbuf(stdout, NULL, _IONBF, 0);
	int clock_result = pclm10_wifi_bootstrap_clock();
	if (clock_only)
		return clock_result;
	pclm10_wifi_prepare_safari();
	@autoreleasepool {
		NSDate *now = [NSDate date];
		printf("PCLM10 NETTEST: UTC=%s epoch=%.0f\n",
		       now.description.UTF8String, now.timeIntervalSince1970);
	}
	pclm10_wifi_signal_status();
	pclm10_wifi_store_status();
	int result = pclm10_upstream_nettest(argc, argv);
	printf("PCLM10 NETTEST: completed result=%d; inspect DNS/TCP/HTTPS results individually\n", result);
	const char *angle = getenv("PCLM10_ANGLE_PROBE");
	if (angle && !strcmp(angle, "1")) {
		pclm10_wifi_angle_probe();
		pclm10_wifi_cg_image_probe();
	}
	if (!strcmp(pclm10_wifi_browser_url(), "http://127.0.0.1:47680/"))
		return pclm10_wifi_browser_probe();
	pclm10_wifi_browser_network_test();
	pclm10_wifi_open_safari();
	return result;
}

int
pclm10_wifi_open_safari(void)
{
	alarm(45);
	setvbuf(stdout, NULL, _IONBF, 0);
	char *safari[] = { "openapp", "com.apple.mobilesafari",
	                  (char *)pclm10_wifi_browser_url(), NULL };
	int opened = pclm10_upstream_openapp(3, safari);
	printf("PCLM10 NETTEST: Safari launch result=%d; screen contents require a phone snapshot\n", opened);
	@autoreleasepool {
		/* Activating an existing Safari scene can ignore FrontBoard's payload URL. */
		dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices", RTLD_NOW);
		Class workspaceClass = NSClassFromString(@"LSApplicationWorkspace");
		LSApplicationWorkspace *workspace = [workspaceClass respondsToSelector:@selector(defaultWorkspace)]
			? [workspaceClass defaultWorkspace] : nil;
		if ([workspace respondsToSelector:@selector(openURL:withOptions:)]) {
			BOOL accepted = [workspace openURL:[NSURL URLWithString:@(safari[2])] withOptions:@{}];
			printf("PCLM10 NETTEST: Safari URL dispatch accepted=%d; verify page pixels separately\n", accepted);
		} else {
			printf("PCLM10 NETTEST: LaunchServices URL dispatch unavailable\n");
		}
	}
	return opened;
}
