#ifndef PCLM10_BATTERY_GAUGE_H
#define PCLM10_BATTERY_GAUGE_H

/* Types, bq_read_word/write_word/read_block and IODelay must precede this header.
 * The caller owns bus arbitration and the hardware read-permission gate.
 * Register provenance and the deliberately restricted writes: SOURCE-NOTES.md.
 */
struct pclm10_bq_sample {
	uint16_t device_type;
	uint16_t soc_percent;
	uint16_t max_cell_mv;
	uint16_t min_cell_mv;
	int32_t temperature_centi_c;
	int32_t raw_current_ma;
	bool temperature_read_valid;
	bool current_read_valid;
};

/* Success validates required protocol reads, not physical measurement accuracy. */
static bool
bq_read_sample(struct pclm10_bq_sample *out, bool dual_cell)
{
	struct pclm10_bq_sample sample = {};
	if (!out) {
		return false;
	}
	*out = sample;

	if (!bq_write_word(0x00u, 0x0001u)) {
		return false;
	}
	IODelay(66);
	if (!bq_read_word(0x00u, &sample.device_type)) {
		return false;
	}
	IODelay(66);

	uint8_t temp_reg, volt_reg, current_reg, soc_reg;
	switch (sample.device_type) {
	case 0x0421u: /* BQ27411 */
		temp_reg = 0x02u;
		volt_reg = 0x04u;
		current_reg = 0x10u;
		soc_reg = 0x1cu;
		break;
	case 0x0541u: /* BQ27541 */
	case 0x0602u: /* ZY0602 */
	case 0xffa5u: /* BQ28Z610: vendor selects TI, not AI. */
		temp_reg = 0x06u;
		volt_reg = 0x08u;
		current_reg = sample.device_type == 0xffa5u ? 0x0cu : 0x14u;
		soc_reg = 0x2cu;
		break;
	default:
		return false;
	}

	if (!bq_read_word(soc_reg, &sample.soc_percent) ||
	    sample.soc_percent > 100u) {
		return false;
	}
	if (dual_cell) {
		uint8_t cells[4] = {};
		if (!bq_write_word(0x3eu, 0x0071u)) {
			return false;
		}
		IODelay(1000);
		if (!bq_read_block(0x40u, cells, sizeof(cells))) {
			return false;
		}
		uint16_t cell1 = (uint16_t)(cells[0] | ((uint16_t)cells[1] << 8));
		uint16_t cell2 = (uint16_t)(cells[2] | ((uint16_t)cells[3] << 8));
		sample.max_cell_mv = cell1 > cell2 ? cell1 : cell2;
		sample.min_cell_mv = cell1 < cell2 ? cell1 : cell2;
	} else {
		if (!bq_read_word(volt_reg, &sample.max_cell_mv)) {
			return false;
		}
		sample.min_cell_mv = sample.max_cell_mv;
	}
	/* Measurement validity window only; this changes no protection threshold. */
	if (sample.min_cell_mv < 2500u || sample.max_cell_mv > 5500u) {
		return false;
	}

	uint16_t raw = 0;
	if (bq_read_word(temp_reg, &raw)) {
		sample.temperature_centi_c = ((int32_t)raw - 2731) * 10;
		sample.temperature_read_valid = true;
	}
	if (bq_read_word(current_reg, &raw)) {
		/* Preserve the signed raw value; IOPM charge direction is unverified. */
		sample.raw_current_ma = (int32_t)raw - ((raw & 0x8000u) ? 65536 : 0);
		sample.current_read_valid = true;
	}
	*out = sample;
	return true;
}

#endif /* PCLM10_BATTERY_GAUGE_H */
