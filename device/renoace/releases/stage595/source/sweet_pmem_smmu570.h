#ifndef SWEET_PMEM_SMMU570_H
#define SWEET_PMEM_SMMU570_H

#include <stdint.h>

#define PMEM_SMMU_PURPOSE_ADSP_ZERO   1u
#define PMEM_SMMU_PURPOSE_SLPI_RPC    2u
#define PMEM_SMMU_PURPOSE_ADSP_PCM    3u
#define PMEM_SMMU_PURPOSE_MAX         3u
#define PMEM_SMMU_FLAG_SLPI_16K       1u

struct pmem_smmu_acquire {
	uint32_t purpose;       /* in: fixed purpose */
	uint32_t flags;         /* in: zero or PMEM_SMMU_FLAG_SLPI_16K for SLPI */
	uint32_t lease_id;      /* out: nonzero token */
	uint32_t length;        /* out: 4096, 8192, or 16384 */
	uint32_t iova32;        /* out: 0x00100000 */
	uint32_t dma_tag_hi;    /* out: 1 for either fixed SID */
	uint64_t pa;            /* out: zero for ADSP_ZERO, data PA for SLPI / ADSP_PCM */
	uint32_t smr_slot;
	uint32_t cb_bank;
};

struct pmem_smmu_release {
	uint32_t lease_id;
	uint32_t flags;
};

#define PMEM_SMMU_ACQUIRE _IOWR('P', 6, struct pmem_smmu_acquire)
#define PMEM_SMMU_RELEASE _IOW('P', 7, struct pmem_smmu_release)

#define PMEM_SE4_OP_READ16     1u
#define PMEM_SE4_OP_WRITE16    2u
#define PMEM_SE4_OP_HARD_RESET 3u

struct pmem_se4_i2c {
	uint32_t op;
	uint32_t addr;
	uint32_t reg16;
	uint32_t val;
	int32_t  status;
	uint32_t reserved;
};
#define PMEM_SE4_I2C _IOWR('P', 8, struct pmem_se4_i2c)

struct pmem_tdm_pinctrl {
	uint32_t active;
	uint32_t flags;
	uint32_t prev_cfg[4];
	uint32_t cur_cfg[4];
};
#define PMEM_TDM_PINCTRL _IOWR('P', 9, struct pmem_tdm_pinctrl)

#ifdef KERNEL
#define SMMU542_PAGE            4096u
#define SMMU542_BYTES           (4u * SMMU542_PAGE)
#define SMMU542_ADSP_PCM_BYTES  (2u * SMMU542_PAGE)
#define SMMU542_IOVA            0x00100000u
#define SMMU542_ADSP_SID        0x1b21u
#define SMMU542_SLPI_SID        0x05a1u

static inline int
smmu542_lease_flags_valid(unsigned purpose, uint32_t flags)
{
	return (purpose == PMEM_SMMU_PURPOSE_ADSP_ZERO && !flags) ||
	    (purpose == PMEM_SMMU_PURPOSE_SLPI_RPC && !(flags & ~PMEM_SMMU_FLAG_SLPI_16K)) ||
	    (purpose == PMEM_SMMU_PURPOSE_ADSP_PCM && !flags);
}

vm_offset_t pclm10_smmu_map_va(void);

/* Both operations run under sweet_pmem_lock. A timeout pins the allocation. */
int pclm10_smmu542_install(unsigned purpose, uint64_t pa, struct pmem_smmu_acquire *out);
int pclm10_smmu542_release(unsigned purpose, uint32_t lease_id);
#endif
#endif
