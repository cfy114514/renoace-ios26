/* Reno Ace battery telemetry. PM8150B observer reads update USB power;
 * gauge I2C remains an explicit sweetbattery=1 diagnostic, gated to an
 * enumerated SDP/CDP host until VOOC read-permission handling is implemented.
 * No charging current, voltage, protection, calibration or flash is changed.
 */
#if defined(ARM64_BOARD_CONFIG_SWEET)
#include <device/device_types.h> /* io_buf_ptr_t for private OSKext headers */
#include <IOKit/IOLib.h>
#include <IOKit/IOWorkLoop.h>
#include <IOKit/IOTimerEventSource.h>
#include <IOKit/pwr_mgt/IOPMPowerSource.h>
#include <libkern/c++/OSCollectionIterator.h>
#include <pexpert/pexpert.h>
/* bsd/dev/sweet_spmi.c */
extern "C" int sweet_spmi_init(void);
extern "C" int sweet_spmi_read(unsigned sid, unsigned addr, uint8_t *out);
extern "C" vm_offset_t ml_io_map(vm_offset_t, vm_size_t);

static vm_offset_t bq_gpio;

static inline uint32_t
bq_rd(uint32_t off)
{
	uint32_t v = *(volatile uint32_t *)(bq_gpio + off);
	__asm__ volatile("dmb oshld" ::: "memory");
	return v;
}

static inline void
bq_wr(uint32_t off, uint32_t v)
{
	__asm__ volatile("dmb oshst" ::: "memory");
	*(volatile uint32_t *)(bq_gpio + off) = v;
	__asm__ volatile("dsb osh" ::: "memory");
}

#include "pclm10_battery_gpio.h"
#include "pclm10_battery_gauge.h"

class SweetBattery : public IOPMPowerSource {
	OSDeclareDefaultStructors(SweetBattery);
public:
	bool init(OSDictionary *dictionary = NULL) APPLE_KEXT_OVERRIDE;
	bool start(IOService *provider) APPLE_KEXT_OVERRIDE;
	void stop(IOService *provider) APPLE_KEXT_OVERRIDE;
	void free(void) APPLE_KEXT_OVERRIDE;
private:
	IOWorkLoop *fLoop;
	IOTimerEventSource *fTimer;
	bool fTimerAdded, fRunning, fSpmiReady, fGaugeRequested, fHaveSample;
	bool fPowerKnown, fExternal, fCapable, fCharging;
	struct pclm10_bq_sample fSample;
	int fLastMode, fLastPercent;
	void putNumber(const char *key, UInt32 value);
	void putBool(const char *key, bool value);
	void publish(unsigned percent, unsigned mv, int ma, bool external,
	    bool capable, bool charging, bool full, bool measured, bool currentValid);
	void poll(void);
	static void timerFired(OSObject *owner, IOTimerEventSource *sender);
	static IOReturn stopPolling(OSObject *owner, void *, void *, void *, void *);
};
OSDefineMetaClassAndStructors(SweetBattery, IOPMPowerSource);

bool
SweetBattery::init(OSDictionary *dictionary)
{
	/* IOCatalogue calls init(dictionary). This XNU's IOPMPowerSource only
	 * overrides init(void): explicitly run it to allocate its PS dictionary
	 * and symbols, then copy the matching personality into the registry. */
	if (!IOPMPowerSource::init()) {
		return false;
	}
	fLoop = NULL;
	fTimer = NULL;
	fTimerAdded = fRunning = fSpmiReady = fGaugeRequested = fHaveSample = false;
	fPowerKnown = fCharging = false;
	fExternal = fCapable = true;
	bzero(&fSample, sizeof(fSample));
	if (dictionary) {
		OSCollectionIterator *it = OSCollectionIterator::withCollection(dictionary);
		if (!it) {
			return false;
		}
		OSObject *object;
		bool ok = true;
		while ((object = it->getNextObject())) {
			const OSSymbol *key = OSDynamicCast(OSSymbol, object);
			if (!key || !setProperty(key, dictionary->getObject(key))) {
				ok = false;
				break;
			}
		}
		it->release();
		if (!ok) {
			return false;
		}
	}
	fLastMode = -1;
	fLastPercent = -1;
	return true;
}

void
SweetBattery::putNumber(const char *key, UInt32 value)
{
	const OSSymbol *symbol = OSSymbol::withCString(key);
	OSNumber *number = OSNumber::withNumber(value, 32);
	if (symbol && number) {
		setPSProperty(symbol, number);
	}
	OSSafeReleaseNULL(number);
	OSSafeReleaseNULL(symbol);
}

void
SweetBattery::putBool(const char *key, bool value)
{
	const OSSymbol *symbol = OSSymbol::withCString(key);
	if (symbol) {
		setPSProperty(symbol, value ? kOSBooleanTrue : kOSBooleanFalse);
		symbol->release();
	}
}

void
SweetBattery::publish(unsigned percent, unsigned mv, int ma, bool external,
    bool capable, bool charging, bool full, bool measured, bool currentValid)
{
	/* Legacy percentage scale; true pack capacity is not yet integrated. */
	const unsigned capacity = (5020u * percent + 50u) / 100u;
	setBatteryInstalled(true);
	setCurrentCapacity(capacity);
	setMaxCapacity(5020);
	setExternalConnected(external);
	setExternalChargeCapable(capable);
	setIsCharging(charging);
	setAtWarnLevel(fHaveSample && percent <= 15);
	/* Board orderly shutdown is not qualified; do not invent a critical trip. */
	setAtCriticalLevel(false);
	setVoltage(mv);
	setAmperage(ma);
	setTimeRemaining(-1); /* Unknown; never publish zero minutes on error. */
	setCycleCount(0);     /* Placeholder: cycle learning is not implemented. */
	putBool("FullyCharged", full);
	putBool("AppleRawExternalConnected", external);
	putNumber("AppleRawCurrentCapacity", capacity);
	putNumber("AppleRawMaxCapacity", 5020);
	putNumber("DesignCapacity", 5020);
	putNumber("InstantAmperage", (UInt32)ma);
	putNumber("Temperature", fHaveSample && fSample.temperature_read_valid ?
	    (UInt32)fSample.temperature_centi_c : 2500);
	putBool("SweetBatteryHardwareSampleValid", measured);
	putBool("SweetBatteryPowerSampleValid", fPowerKnown);
	putBool("SweetBatteryCurrentValid", currentValid);
	putBool("SweetBatterySOCEstimated", !fHaveSample);
	putBool("SweetBatteryTemperatureEstimated",
	    !(measured && fSample.temperature_read_valid));
	putBool("SweetBatterySampleStale", fHaveSample && !measured);
	putBool("SweetBatteryDesignCapacityEstimated", true);
	putBool("SweetBatteryFallback", !measured);
	putNumber("SweetBatteryPercent", percent);
	putNumber("SweetBatteryGaugeDeviceType", fHaveSample ? fSample.device_type : 0);
	putNumber("SweetBatteryMinCellVoltage", fHaveSample ? fSample.min_cell_mv : 0);

	/* IOPMCopyBatteryInfo's per-source compatibility dictionary. */
	OSDictionary *legacy = OSDictionary::withCapacity(7);
	if (legacy) {
		const char *keys[] = {kIOBatteryCurrentChargeKey, kIOBatteryCapacityKey,
		    kIOBatteryVoltageKey, kIOBatteryAmperageKey, kIOBatteryCycleCountKey,
		    kIOBatteryFlagsKey};
		UInt32 values[] = {capacity, 5020, mv, (UInt32)ma, 0,
		    (UInt32)(kIOBatteryInstalled | (external ? kIOBatteryChargerConnect : 0) |
		    (charging ? kIOBatteryCharge : 0))};
		for (unsigned i = 0; i < sizeof(values) / sizeof(values[0]); ++i) {
			OSNumber *number = OSNumber::withNumber(values[i], 32);
			if (number) {
				legacy->setObject(keys[i], number);
				number->release();
			}
		}
		setLegacyIOBatteryInfo(legacy);
		legacy->release();
	}
	updateStatus(); /* Flush PS properties and send 0xe0024100 on change. */
	int mode = (measured ? 1 : 0) | (fPowerKnown ? 2 : 0) |
	    (external ? 4 : 0) | (charging ? 8 : 0) | (full ? 16 : 0);
	if (mode != fLastMode || (int)percent != fLastPercent) {
		IOLog("SWEET BATTERY: %s, %u%% %umV external=%d charging=%d power-valid=%d type=0x%x\n",
		    measured ? "gauge" : (fHaveSample ? "cached gauge" : "unmeasured SOC"),
		    percent, mv, external, charging, fPowerKnown,
		    fHaveSample ? fSample.device_type : 0);
		fLastMode = mode;
		fLastPercent = (int)percent;
	}
}

void
SweetBattery::poll(void)
{
	uint8_t usb = 0, path = 0, charger = 0, error = 0, temperature = 0;
	bool usb_ok = fSpmiReady && !sweet_spmi_read(2, 0x1310, &usb);
	bool path_ok = fSpmiReady && !sweet_spmi_read(2, 0x110b, &path);
	bool charger_ok = fSpmiReady && !sweet_spmi_read(2, 0x1006, &charger);
	bool error_ok = fSpmiReady && !sweet_spmi_read(2, 0x1007, &error);
	bool temperature_ok = fSpmiReady && !sweet_spmi_read(2, 0x100d, &temperature);
	fPowerKnown = usb_ok;
	/* An unreadable USB status must not retain a connected indication. */
	fExternal = usb_ok && (usb & 0x10u) != 0;
	fCapable = usb_ok && fExternal && path_ok &&
	    (path & 0x10u) && (path & 1u) && !(path & 0x40u);
	unsigned state = charger & 7u;
	fCharging = fCapable && charger_ok && error_ok && temperature_ok &&
	    state >= 1 && state <= 4 &&
	    !(error & 2u) && !(temperature & 0x0cu);

	uint8_t apsd = 0, result = 0;
	bool apsd_ok = fGaugeRequested && usb_ok && fExternal &&
	    !sweet_spmi_read(2, 0x1307, &apsd) &&
	    !sweet_spmi_read(2, 0x1308, &result);
	/* Diagnostic host-only gate; VOOC read-permission remains unimplemented. */
	bool gate = apsd_ok && (apsd & 0x11u) == 0x11u &&
	    ((result & 0x7fu) == 1u || (result & 0x7fu) == 4u);
	struct pclm10_bq_sample sample = {};
	bool bq_ok = gate && bq_read_sample(&sample, true);
	if (bq_ok) {
		fSample = sample;
		fHaveSample = true;
	}
	putBool("SweetBatteryGaugeRequested", fGaugeRequested);
	putBool("SweetBatteryGaugeDiagnosticGate", gate);
	putNumber("SweetBatteryAPSDStatus", apsd);
	putNumber("SweetBatteryAPSDResult", result);
	unsigned percent = fHaveSample ? fSample.soc_percent : 100u;
	unsigned mv = fHaveSample ? fSample.max_cell_mv : 4200u;
	const bool measured = bq_ok;
	bool currentValid = measured && fSample.current_read_valid;
	int ma = currentValid ? fSample.raw_current_ma : 0;
	bool full = measured && percent == 100 && fExternal && charger_ok &&
	    error_ok && !(error & 2u) && state == 5;
	publish(percent, mv, ma, fExternal, fCapable, fCharging, full,
	    measured, currentValid);
}

void
SweetBattery::timerFired(OSObject *owner, IOTimerEventSource *sender)
{
	SweetBattery *self = OSDynamicCast(SweetBattery, owner);
	if (self && self->fRunning) {
		self->poll();
		sender->setTimeoutMS(5000);
	}
}

bool
SweetBattery::start(IOService *provider)
{
	if (!IOPMPowerSource::start(provider)) {
		return false;
	}
	int real = 0;
	(void)PE_parse_boot_argn("sweetbattery", &real, sizeof(real));
	fGaugeRequested = real == 1;
	fSpmiReady = sweet_spmi_init() == 0;
	/* Publish a complete source BEFORE registerService wakes powerd. */
	poll();
	if (fSpmiReady) {
		fLoop = IOWorkLoop::workLoop();
		fTimer = IOTimerEventSource::timerEventSource(this, &SweetBattery::timerFired);
		if (fLoop && fTimer && fLoop->addEventSource(fTimer) == kIOReturnSuccess) {
			fTimerAdded = true;
			fRunning = true;
			fTimer->setTimeoutMS(5000);
		} else {
			fSpmiReady = false;
			poll();
			IOLog("SWEET BATTERY: timer unavailable; power sample unavailable\n");
		}
	}
	registerService();
	return true;
}

void
SweetBattery::stop(IOService *provider)
{
	if (fLoop && fTimerAdded) {
		/* Serialize against a running timer callback, including rearming. */
		(void)fLoop->runAction(&SweetBattery::stopPolling, this);
		fLoop->removeEventSource(fTimer);
		fTimerAdded = false;
	}
	IOPMPowerSource::stop(provider);
}

IOReturn
SweetBattery::stopPolling(OSObject *owner, void *, void *, void *, void *)
{
	SweetBattery *self = OSDynamicCast(SweetBattery, owner);
	if (!self) {
		return kIOReturnBadArgument;
	}
	self->fRunning = false;
	self->fTimer->cancelTimeout();
	self->fTimer->disable();
	return kIOReturnSuccess;
}

void
SweetBattery::free(void)
{
	OSSafeReleaseNULL(fTimer);
	OSSafeReleaseNULL(fLoop);
	IOPMPowerSource::free();
}
#endif /* ARM64_BOARD_CONFIG_SWEET */
