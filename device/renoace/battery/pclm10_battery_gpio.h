/*
 * Reno Ace SE15 gauge bus, GPIO27/28 at TLMM EAST.
 * Requires the surrounding kernel's bq_gpio/bq_rd/bq_wr/ml_io_map/IODelay.
 * Shared-bus hardware ownership still requires real-device qualification.
 */
#ifndef PCLM10_BATTERY_GPIO_H
#define PCLM10_BATTERY_GPIO_H

class Pclm10GaugeTransfer {
	unsigned saved_cfg[2], saved_out[2];
	bool claimed, owns, fault;

	static unsigned offset(unsigned index) { return 0x1000u * (27u + index); }
	static bool high(unsigned index) { return (bq_rd(offset(index) + 4u) & 1u) != 0; }
	static void pin(unsigned index, bool low)
	{
		unsigned off = offset(index);
		unsigned cfg = bq_rd(off);
		if (low) {
			bq_wr(off + 4u, bq_rd(off + 4u) & ~2u);
		}
		bq_wr(off, (cfg & ~0x3ffu) | 3u | (1u << 6) | (low ? 0x200u : 0u));
	}
	bool clock_high(void)
	{
		pin(1, false);
		for (unsigned i = 0; i < 2000; ++i) {
			if (high(1)) {
				IODelay(5);
				return true;
			}
			IODelay(1);
		}
		fault = true;
		return false;
	}
	bool released_data_high(void)
	{
		if (high(0)) {
			return true;
		}
		/* Another master won arbitration: release, without issuing STOP. */
		fault = true;
		owns = false;
		return false;
	}
	void stop(void)
	{
		pin(0, true);
		IODelay(4);
		(void)clock_high();
		pin(0, false);
		IODelay(5);
	}
public:
	Pclm10GaugeTransfer() : claimed(false), owns(false), fault(false)
	{
		if (!bq_gpio) {
			bq_gpio = ml_io_map(0x03500000u, 0x30000u);
		}
		if (!bq_gpio) {
			return;
		}
		/* A busy bus is unavailable, not a reason to pulse other devices. */
		for (unsigned i = 0; i < 20; ++i) {
			if (!high(0) || !high(1)) {
				return;
			}
			IODelay(5);
		}
		for (unsigned i = 0; i < 2; ++i) {
			saved_cfg[i] = bq_rd(offset(i));
			saved_out[i] = bq_rd(offset(i) + 4u) & 2u;
		}
		claimed = true;
		pin(0, false);
		pin(1, false);
		if (!high(0) || !high(1)) {
			fault = true;
		}
	}
	~Pclm10GaugeTransfer()
	{
		if (!claimed) {
			return;
		}
		if (owns && !fault) {
			stop();
		}
		pin(0, false);
		pin(1, false);
		for (unsigned i = 0; i < 2; ++i) {
			unsigned off = offset(i);
			bq_wr(off + 4u, (bq_rd(off + 4u) & ~2u) | saved_out[i]);
			bq_wr(off, saved_cfg[i]);
		}
	}
	bool start(void)
	{
		if (!claimed || fault) {
			return false;
		}
		pin(0, false);
		IODelay(4);
		if (!clock_high() || !released_data_high()) {
			return false;
		}
		pin(0, true);
		owns = true;
		IODelay(5);
		pin(1, true);
		IODelay(4);
		return true;
	}
	bool send(uint8_t byte)
	{
		for (int bit = 7; bit >= 0; --bit) {
			bool one = (byte & (1u << bit)) != 0;
			pin(0, !one);
			IODelay(4);
			if (!clock_high() || (one && !released_data_high())) {
				return false;
			}
			pin(1, true);
			IODelay(4);
		}
		pin(0, false);
		IODelay(4);
		if (!clock_high()) {
			return false;
		}
		bool ack = !high(0);
		pin(1, true);
		IODelay(4);
		return ack;
	}
	bool receive(bool ack, uint8_t *out)
	{
		uint8_t value = 0;
		pin(0, false);
		for (unsigned i = 0; i < 8; ++i) {
			IODelay(4);
			if (!clock_high()) {
				return false;
			}
			value = (uint8_t)((value << 1) | (high(0) ? 1u : 0u));
			pin(1, true);
			IODelay(4);
		}
		pin(0, ack);
		IODelay(4);
		if (!clock_high() || (!ack && !released_data_high())) {
			return false;
		}
		pin(1, true);
		IODelay(4);
		pin(0, false);
		*out = value;
		return true;
	}
	bool finish(void)
	{
		if (!owns || fault) {
			return false;
		}
		stop();
		owns = false;
		return !fault;
	}
};

static bool
bq_read_block(uint8_t reg, uint8_t *out, unsigned count)
{
	if (!out || !count || count > 4) {
		return false;
	}
	uint8_t bytes[4] = {};
	Pclm10GaugeTransfer bus;
	if (!bus.start() || !bus.send(0xaau) || !bus.send(reg) ||
	    !bus.start() || !bus.send(0xabu)) {
		return false;
	}
	for (unsigned i = 0; i < count; ++i) {
		if (!bus.receive(i + 1 < count, &bytes[i])) {
			return false;
		}
	}
	if (!bus.finish()) {
		return false;
	}
	for (unsigned i = 0; i < count; ++i) {
		out[i] = bytes[i];
	}
	return true;
}

static bool
bq_read_word(uint8_t reg, uint16_t *out)
{
	if (!out) {
		return false;
	}
	uint8_t bytes[2];
	if (!bq_read_block(reg, bytes, sizeof(bytes))) {
		return false;
	}
	*out = (uint16_t)bytes[0] | ((uint16_t)bytes[1] << 8);
	return true;
}

static bool
bq_write_word(uint8_t reg, uint16_t value)
{
	/* Only the OEM device-ID and cell-voltage read selectors are permitted. */
	if (!((reg == 0x00u && value == 0x0001u) ||
	    (reg == 0x3eu && value == 0x0071u))) {
		return false;
	}
	Pclm10GaugeTransfer bus;
	return bus.start() && bus.send(0xaau) && bus.send(reg) &&
	       bus.send((uint8_t)value) && bus.send((uint8_t)(value >> 8)) && bus.finish();
}

#endif
