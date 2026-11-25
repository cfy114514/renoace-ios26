/* iOS exports these SC APIs privately; signatures match the pinned iOS16 SDK. */
#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <stdbool.h>
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <spawn.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <time.h>

static int pclm10_wifi_network_config(void)
{
	typedef CFTypeRef SCRef;
	void *library = dlopen("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration", RTLD_NOW);
	SCRef prefs = NULL, service = NULL, set = NULL, protocol = NULL;
	CFArrayRef interfaces = NULL, services = NULL, members = NULL;
	CFDictionaryRef config = NULL;
	Boolean (*unlock)(SCRef) = NULL;
	int result = -1, locked = 0;
	const char *stage = "load SystemConfiguration";
	if (!library)
		goto done;
#define SC_FN(ret, name, args) \
	ret (*name) args = (ret (*) args)dlsym(library, #name); \
	if (!name) { stage = #name; goto done; }
	SC_FN(SCRef, SCPreferencesCreate, (CFAllocatorRef, CFStringRef, CFStringRef));
	SC_FN(Boolean, SCPreferencesLock, (SCRef, Boolean));
	SC_FN(Boolean, SCPreferencesUnlock, (SCRef));
	unlock = SCPreferencesUnlock;
	SC_FN(Boolean, SCPreferencesCommitChanges, (SCRef));
	SC_FN(Boolean, SCPreferencesApplyChanges, (SCRef));
	SC_FN(void, SCPreferencesSynchronize, (SCRef));
	SC_FN(CFArrayRef, SCNetworkInterfaceCopyAll, (void));
	SC_FN(CFStringRef, SCNetworkInterfaceGetBSDName, (SCRef));
	SC_FN(CFArrayRef, SCNetworkServiceCopyAll, (SCRef));
	SC_FN(SCRef, SCNetworkServiceGetInterface, (SCRef));
	SC_FN(CFStringRef, SCNetworkServiceGetServiceID, (SCRef));
	SC_FN(SCRef, SCNetworkServiceCreate, (SCRef, SCRef));
	SC_FN(Boolean, SCNetworkServiceEstablishDefaultConfiguration, (SCRef));
	SC_FN(Boolean, SCNetworkServiceSetEnabled, (SCRef, Boolean));
	SC_FN(SCRef, SCNetworkServiceCopyProtocol, (SCRef, CFStringRef));
	SC_FN(Boolean, SCNetworkServiceAddProtocolType, (SCRef, CFStringRef));
	SC_FN(Boolean, SCNetworkProtocolSetConfiguration, (SCRef, CFDictionaryRef));
	SC_FN(Boolean, SCNetworkProtocolSetEnabled, (SCRef, Boolean));
	SC_FN(CFDictionaryRef, SCNetworkProtocolGetConfiguration, (SCRef));
	SC_FN(SCRef, SCNetworkSetCopyCurrent, (SCRef));
	SC_FN(SCRef, SCNetworkSetCreate, (SCRef));
	SC_FN(Boolean, SCNetworkSetSetCurrent, (SCRef));
	SC_FN(CFArrayRef, SCNetworkSetCopyServices, (SCRef));
	SC_FN(Boolean, SCNetworkSetAddService, (SCRef, SCRef));
#undef SC_FN
	stage = "open preferences";
	prefs = SCPreferencesCreate(NULL, CFSTR("PCLM10 WLAN DHCP"), NULL);
	if (!prefs)
		goto done;
	stage = "lock preferences";
	if (!SCPreferencesLock(prefs, false))
		goto done;
	locked = 1;
	interfaces = SCNetworkInterfaceCopyAll();
	SCRef interface = NULL;
	for (CFIndex i = 0; interfaces && i < CFArrayGetCount(interfaces); ++i) {
		SCRef candidate = CFArrayGetValueAtIndex(interfaces, i);
		CFStringRef name = SCNetworkInterfaceGetBSDName(candidate);
		if (name && CFEqual(name, CFSTR("en0"))) {
			interface = candidate;
			break;
		}
	}
	stage = "find en0 interface";
	if (!interface)
		goto done;
	services = SCNetworkServiceCopyAll(prefs);
	for (CFIndex i = 0; services && i < CFArrayGetCount(services); ++i) {
		SCRef candidate = CFArrayGetValueAtIndex(services, i);
		SCRef iface = SCNetworkServiceGetInterface(candidate);
		CFStringRef name = iface ? SCNetworkInterfaceGetBSDName(iface) : NULL;
		if (name && CFEqual(name, CFSTR("en0"))) {
			service = CFRetain(candidate);
			break;
		}
	}
	printf("PCLM10 NET: existing services=%ld en0=%s\n",
	       services ? (long)CFArrayGetCount(services) : 0, service ? "present" : "missing");
	stage = "create en0 service";
	if (!service) {
		service = SCNetworkServiceCreate(prefs, interface);
		if (!service || !SCNetworkServiceEstablishDefaultConfiguration(service))
			goto done;
	}
	stage = "enable en0 service";
	if (!SCNetworkServiceSetEnabled(service, true))
		goto done;
	set = SCNetworkSetCopyCurrent(prefs);
	stage = "create current network set";
	if (!set) {
		set = SCNetworkSetCreate(prefs);
		if (!set || !SCNetworkSetSetCurrent(set))
			goto done;
	}
	members = SCNetworkSetCopyServices(set);
	int member = 0;
	for (CFIndex i = 0; members && i < CFArrayGetCount(members); ++i)
		if (CFEqual(SCNetworkServiceGetServiceID(CFArrayGetValueAtIndex(members, i)),
		            SCNetworkServiceGetServiceID(service)))
			member = 1;
	stage = "add en0 to current set";
	if (!member && !SCNetworkSetAddService(set, service))
		goto done;
	stage = "configure DHCP";
	protocol = SCNetworkServiceCopyProtocol(service, CFSTR("IPv4"));
	if (!protocol && SCNetworkServiceAddProtocolType(service, CFSTR("IPv4")))
		protocol = SCNetworkServiceCopyProtocol(service, CFSTR("IPv4"));
	if (!protocol)
		goto done;
	const void *key = CFSTR("ConfigMethod"), *method = CFSTR("DHCP");
	config = CFDictionaryCreate(NULL, &key, &method, 1,
	                            &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
	if (!config || !SCNetworkProtocolSetConfiguration(protocol, config) ||
	    !SCNetworkProtocolSetEnabled(protocol, true))
		goto done;
	stage = "commit DHCP";
	if (!SCPreferencesCommitChanges(prefs))
		goto done;
	stage = "apply DHCP";
	if (!SCPreferencesApplyChanges(prefs))
		goto done;
	SCPreferencesSynchronize(prefs);
	stage = "read back DHCP";
	CFDictionaryRef readback = SCNetworkProtocolGetConfiguration(protocol);
	CFTypeRef actual = readback ? CFDictionaryGetValue(readback, key) : NULL;
	if (!actual || !CFEqual(actual, method))
		goto done;
	printf("PCLM10 NET: en0 DHCP preferences committed, applied and read back\n");
	result = 0;
done:
	if (result) {
		int (*sc_error)(void) = library ? (int (*)(void))dlsym(library, "SCError") : NULL;
		fprintf(stderr, "PCLM10 NET: failed at %s (SCError=%d); radio remains running\n",
		        stage, sc_error ? sc_error() : -1);
	}
	if (locked && !unlock(prefs))
		fprintf(stderr, "PCLM10 NET: preferences unlock failed\n");
	if (config) CFRelease(config);
	if (protocol) CFRelease(protocol);
	if (members) CFRelease(members);
	if (set) CFRelease(set);
	if (service) CFRelease(service);
	if (services) CFRelease(services);
	if (interfaces) CFRelease(interfaces);
	if (prefs) CFRelease(prefs);
	if (library) dlclose(library);
	return result;
}

/* A bounded child keeps DNS/HTTPS waits out of the modem and WLAN polling loop. */
static void pclm10_wifi_nettest_poll(void)
{
	/* Normal networking must not activate Safari at boot. */
	if (!getenv("PCLM10_NETTEST") && time(NULL) >= 1735689600LL)
		return;
	static pid_t child;
	static unsigned attempts;
	static uint64_t next_check, address_since;
	uint64_t now = link_ms();
	if (now < next_check)
		return;
	next_check = now + 2000;
	if (child > 0) {
		int status;
		pid_t reaped = waitpid(child, &status, WNOHANG);
		if (reaped == child || (reaped < 0 && errno == ECHILD)) {
			if (reaped == child)
				printf("PCLM10 NETTEST: child finished status=%d\n", status);
			else
				printf("PCLM10 NETTEST: child auto-reaped; exit status unavailable\n");
			child = -1;
		}
		return;
	}
	if (child < 0 || attempts >= 3)
		return;
	struct ifaddrs *addresses = NULL;
	if (getifaddrs(&addresses))
		return;
	int ready = 0;
	for (struct ifaddrs *a = addresses; a; a = a->ifa_next) {
		if (!a->ifa_name || strcmp(a->ifa_name, "en0"))
			continue;
		if (!a->ifa_addr || a->ifa_addr->sa_family != AF_INET)
			continue;
		uint32_t ip = ntohl(((struct sockaddr_in *)a->ifa_addr)->sin_addr.s_addr);
		if (ip && ip != 0xffffffffU && (ip >> 16) != 0xa9fe && (ip >> 24) != 127)
			ready = 1;
	}
	freeifaddrs(addresses);
	if (!ready) {
		address_since = 0;
		return;
	}
	if (!address_since) {
		address_since = now;
		return;
	}
	if (now - address_since < 3000)
		return;
	/* The child sets the network clock before starting the browser. */
	const char *command = getenv("PCLM10_NETTEST") ? "nettest" : "net-clock";
	extern char **environ;
	char *args[] = { "/var/local/bin/wland", (char *)command, NULL };
	pid_t spawned;
	int error = posix_spawn(&spawned, args[0], NULL, NULL, args, environ);
	attempts++;
	if (!error)
		child = spawned;
	printf("PCLM10 NETTEST: spawn command=%s attempt=%u error=%d\n", command, attempts, error);
}
