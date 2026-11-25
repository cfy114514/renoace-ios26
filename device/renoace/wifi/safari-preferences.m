/* Safari reapplies its experimental preferences after WebKit's initial defaults. */
#import <Foundation/Foundation.h>
#include <CoreFoundation/CoreFoundation.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <dlfcn.h>

@interface NSUserDefaults (PCLM10SafariDefaults)
+ (instancetype)safari_browserDefaults;
@end

static int update_preferences(const char *mode, NSArray<NSString *> *keys,
                              NSString *backupPath, NSUserDefaults *defaults)
{
    CFStringRef domain = CFSTR("com.apple.mobilesafari");
    CFStringRef user = CFSTR("mobile");
    NSMutableDictionary *before = [NSMutableDictionary dictionary];
    for (NSString *key in keys) {
        id value = defaults ? [defaults objectForKey:key] : CFBridgingRelease(CFPreferencesCopyValue(
            (__bridge CFStringRef)key, domain, user, kCFPreferencesAnyHost));
        if (value && ![value isKindOfClass:[NSNumber class]]) {
            printf("PCLM10 SAFARI PREF: unexpected original type; no mutation\n");
            return 1;
        }
        before[key] = value ?: @"absent";
    }
    NSDictionary *original = nil;
    int fd = open(backupPath.fileSystemRepresentation, O_RDONLY | O_NOFOLLOW);
    if (fd >= 0) {
        struct stat info;
        char bytes[4097];
        size_t used = 0;
        if (fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != 501 ||
            (info.st_mode & 077) || info.st_size <= 0 || info.st_size > 4096) {
            close(fd);
            printf("PCLM10 SAFARI PREF: invalid backup ownership or size; no mutation\n");
            return 1;
        }
        while (used < sizeof(bytes)) {
            ssize_t count = read(fd, bytes + used, sizeof(bytes) - used);
            if (count < 0 && errno == EINTR)
                continue;
            if (count <= 0)
                break;
            used += (size_t)count;
        }
        int closed = close(fd);
        if (closed || used != (size_t)info.st_size)
            return 1;
        original = [NSPropertyListSerialization propertyListWithData:
            [NSData dataWithBytes:bytes length:used] options:0 format:NULL error:NULL];
    } else if (errno == ENOENT && !strcmp(mode, "enable")) {
        NSData *data = [NSPropertyListSerialization dataWithPropertyList:before
            format:NSPropertyListBinaryFormat_v1_0 options:0 error:NULL];
        if (!data || !data.length || data.length > 4096)
            return 1;
        fd = open(backupPath.fileSystemRepresentation,
                  O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
        if (fd < 0)
            return 1;
        size_t used = 0;
        while (used < data.length) {
            ssize_t count = write(fd, (const char *)data.bytes + used, data.length - used);
            if (count < 0 && errno == EINTR)
                continue;
            if (count <= 0)
                break;
            used += (size_t)count;
        }
        int synced = fsync(fd), closed = close(fd);
        if (used != data.length || synced || closed) {
            unlink(backupPath.fileSystemRepresentation);
            return 1;
        }
        original = before;
    }
    if (![original isKindOfClass:[NSDictionary class]] || original.count != keys.count)
        return 1;
    for (NSString *key in keys) {
        id value = original[key];
        if (![value isKindOfClass:[NSNumber class]] && ![value isEqual:@"absent"])
            return 1;
    }
    for (NSString *key in keys) {
        id value = !strcmp(mode, "enable") ? @YES : original[key];
        if (defaults) {
            if ([value isEqual:@"absent"])
                [defaults removeObjectForKey:key];
            else
                [defaults setObject:value forKey:key];
        } else {
            CFPreferencesSetValue((__bridge CFStringRef)key,
                [value isEqual:@"absent"] ? NULL : (__bridge CFPropertyListRef)value,
                domain, user, kCFPreferencesAnyHost);
        }
    }
    if (defaults ? ![defaults synchronize] :
        !CFPreferencesSynchronize(domain, user, kCFPreferencesAnyHost))
        return 1;
    BOOL verified = YES;
    for (NSString *key in keys) {
        id expected = !strcmp(mode, "enable") ? @YES : original[key];
        id actual = defaults ? [defaults objectForKey:key] : CFBridgingRelease(CFPreferencesCopyValue(
            (__bridge CFStringRef)key, domain, user, kCFPreferencesAnyHost));
        BOOL matches = [expected isEqual:@"absent"] ? actual == nil : [expected isEqual:actual];
        verified &= matches;
        printf("PCLM10 SAFARI PREF: %s before=%d after=%d verified=%d\n",
            key.UTF8String, [before[key] isEqual:@"absent"] ? -1 : [before[key] boolValue],
            actual ? [actual boolValue] : -1, matches);
    }
    printf("PCLM10 SAFARI PREF: mode=%s readback=%d\n", mode, verified);
    return verified ? 0 : 1;
}

int pclm10_wifi_safari_preferences(const char *mode)
{
    if (!mode || (strcmp(mode, "enable") && strcmp(mode, "restore")))
        return 2;
    alarm(15);
    setvbuf(stdout, NULL, _IONBF, 0);
    if (setgroups(0, NULL) || setgid(501) || setuid(501) ||
        getuid() != 501 || geteuid() != 501 || getgid() != 501) {
        printf("PCLM10 SAFARI PREF: cannot select mobile identity errno=%d\n", errno);
        return 1;
    }
    @autoreleasepool {
        NSString *legacyBackup = @"/private/var/mobile/Library/pclm10-safari-gpu-original.plist";
        if (!access(legacyBackup.fileSystemRepresentation, F_OK) &&
            update_preferences("restore", @[
                @"WebKitDebugWebGLUsingMetal",
                @"WebKitDebugUseGPUProcessForWebGLEnabled"
            ], legacyBackup, nil))
            return 1;
        if (!dlopen("/System/Library/PrivateFrameworks/SafariCore.framework/SafariCore", RTLD_NOW) ||
            ![NSUserDefaults respondsToSelector:@selector(safari_browserDefaults)]) {
            printf("PCLM10 SAFARI PREF: Safari defaults factory unavailable\n");
            return 1;
        }
        NSUserDefaults *defaults = [NSUserDefaults safari_browserDefaults];
        if (![defaults isKindOfClass:NSUserDefaults.class])
            return 1;
        printf("PCLM10 SAFARI PREF: native Safari defaults factory ready\n");
        return update_preferences(mode, @[
            @"WebKitExperimentalWebGLUsingMetal",
            @"WebKitExperimentalUseGPUProcessForWebGLEnabled"
        ], @"/private/var/mobile/Library/pclm10-safari-experimental-original.plist", defaults);
    }
}
