/*
 * /dev/pmem: physical memory for userland hardware experiments (the GPU
 * bring-up in work/userland/gpu runs on it over SSH, no reboot per try).
 * Root only (0600); boot-arg sweetpmem=0 leaves the node out.
 *
 *   pread/pwrite at offset = physical address.
 *     Managed DRAM goes through the physical aperture with the lines
 *     cleaned+invalidated to the point of coherency before and after, so
 *     data a device wrote is seen and CPU writes reach memory (IO is not
 *     coherent here). Anything else (MMIO, carve-outs such as the panel
 *     framebuffer) is mapped as device memory and accessed with 32-bit
 *     loads/stores only: offset and length must be multiples of 4.
 *     Reading an unclocked block hangs the SoC, as with poke scripts.
 *   ioctl PMEM_ALLOC   {size, align} -> {pa}: zeroed, physically contiguous
 *                      kernel memory (stays until PMEM_FREE, survives exit)
 *   ioctl PMEM_FREE    {pa}
 *   ioctl PMEM_SMC     x0..x7 in, x0..x3 out (SMCCC; e.g. SCM PAS calls)
 *   ioctl PMEM_LIST    allocation table, for tools that lost their state
 *   ioctl PMEM_RPMH    one RPMh active vote: resource name, 1-4 (offset, value) commands
 *                      (ARC levels, VRM rails; bsd/dev/sweet_rpmh.c)
 *
 * Userland side: work/userland/gpu/pmem.h (same structs and numbers).
 */
#if defined(ARM64_BOARD_CONFIG_SWEET) || defined(SWEET_PMEM_HOST_TEST)
#ifndef SWEET_PMEM_HOST_TEST
#include <sys/param.h>
#include <sys/systm.h>
#include <sys/conf.h>
#include <sys/errno.h>
#include <sys/ioccom.h>
#include <sys/kauth.h>
#include <sys/proc.h>
#include <sys/uio.h>
#include <miscfs/devfs/devfs.h>
#include <kern/clock.h>
#include <kern/locks.h>
#include <machine/machine_routines.h>
#include <arm/caches_internal.h>
#include <vm/pmap.h>
#include <vm/vm_kern.h>
#include <pexpert/pexpert.h>
#include <libkern/libkern.h>
#include "sweet_pmem_smmu570.h"
#endif

#ifndef SWEET_PMEM_HOST_TEST
extern ppnum_t pmap_find_phys(pmap_t pmap, addr64_t va);
extern boolean_t pmap_valid_address(uint64_t pa);
extern vm_map_address_t phystokv(uint64_t pa);
extern vm_offset_t ml_io_map_unmappable(vm_offset_t phys_addr, vm_size_t size, unsigned int flags);
extern void ml_io_unmap(vm_offset_t addr, vm_size_t sz);
extern void _disable_preemption(void);
extern void _enable_preemption(void);
void sweet_pmem_init(void);
extern void sweet_se4_boot_probe509(void);
extern void sweet_cci_boot_probe519(void);
extern void sweet_se4_boot_probe509_replay(void);
void sweet_boot_replay513(void);
extern int sweet_audio_dev509_init(void);
extern int sweet_sensor_dev578_init(void);
void sweet_smc(uint64_t x[8]);
int sweet_pmem_bluetooth_claim(void);
void sweet_pmem_bluetooth_release(void);
int sweet_wrap2_clock_vote(uint32_t set, uint32_t clear);
extern int se4_570_codec_read16(uint8_t addr, uint16_t reg16, uint8_t *val_out);
extern int se4_570_codec_write16(uint8_t addr, uint16_t reg16, uint8_t val);
extern int se4_570_tdm_pinctrl(bool active, uint32_t prev_cfg[4], uint32_t cur_cfg[4]);
extern int se4_570_codec_hard_reset(void);
#endif

struct pmem_alloc {
	uint64_t size;          /* in: bytes (rounded up to pages) */
	uint64_t align;         /* in: bytes, power of 2, 0 = page */
	uint64_t pa;            /* out */
};
struct pmem_smc {
	uint64_t x[8];
};
#define PMEM_LIST_MAX   64
struct pmem_list {
	uint32_t count;
	uint32_t pad;
	struct {
		uint64_t pa, size;
	} ent[PMEM_LIST_MAX];
};
#define PMEM_ALLOC      _IOWR('P', 1, struct pmem_alloc)
#define PMEM_FREE       _IOW('P', 2, uint64_t)
#define PMEM_SMC        _IOWR('P', 3, struct pmem_smc)
#define PMEM_LIST       _IOR('P', 4, struct pmem_list)
struct pmem_rpmh {
	char res[16];           /* cmd-db name, e.g. "mss.lvl", "ldoa1" */
	uint32_t n;             /* 1..4 commands */
	uint32_t offset[4];     /* from the resource address */
	uint32_t value[4];
};
#define PMEM_RPMH       _IOW('P', 5, struct pmem_rpmh)
extern int sweet_rpmh_write(const char *res, unsigned n, const uint32_t *offsets, const uint32_t *values);

#define PMEM_MAPS       16              /* 2 MB device windows, round robin */
#define PMEM_WIN        0x200000ULL

#ifndef SWEET_PMEM_HOST_TEST
static struct {
	vm_offset_t va;
	uint64_t pa, size;
} pm_alloc[PMEM_LIST_MAX];
static struct {
	vm_offset_t va;
	uint64_t win;
} pm_map[PMEM_MAPS];
static unsigned pm_map_next;
static uint32_t pm_bounce[PAGE_SIZE / 4];
#endif /* !SWEET_PMEM_HOST_TEST */

static struct {
	bool in_use;
} pm_fds[64];
#define PMEM_MAX_FDS    64u
#define PMEM_AGG_CX     0u
#define PMEM_AGG_MX     1u
#define PMEM_AGG_MMCX   2u
#define PMEM_AGG_MAX    3u
static const char *const pm_rpmh_rail[PMEM_AGG_MAX] = {
	[PMEM_AGG_CX] = "cx.lvl",
	[PMEM_AGG_MX] = "mx.lvl",
	[PMEM_AGG_MMCX] = "mmcx.lvl",
};
/* MX and MMCX also supply the display controller when temporary camera votes end. */
static const uint32_t pm_rpmh_floor[PMEM_AGG_MAX] = {
	[PMEM_AGG_CX] = 0u,
	[PMEM_AGG_MX] = 3u,
	[PMEM_AGG_MMCX] = 3u,
};
static unsigned pm_clone_cursor;

#ifndef SWEET_PMEM_HOST_TEST
static LCK_GRP_DECLARE(sweet_pmem_grp, "sweet_pmem");
static LCK_MTX_DECLARE(sweet_pmem_lock, &sweet_pmem_grp);
static LCK_MTX_DECLARE(rpmh_vote_mtx, &sweet_pmem_grp);
#endif

static struct {
	bool active;
	uint32_t level;
} pm_rpmh_votes[PMEM_MAX_FDS][PMEM_AGG_MAX];
static uint32_t pm_rpmh_hw_level[PMEM_AGG_MAX];
static bool pm_rpmh_hw_valid[PMEM_AGG_MAX];

static int
pmem_rpmh_agg_kind(const char *res)
{
	/* cmd-db compares eight-byte resource IDs. */
	for (unsigned kind = 0u; kind < PMEM_AGG_MAX; kind++) {
		if (strncmp(res, pm_rpmh_rail[kind], 8u) == 0) {
			return (int)kind;
		}
	}
	return -1;
}

static uint32_t
pmem_rpmh_compute_max_locked(unsigned kind)
{
	uint32_t agg_max = pm_rpmh_floor[kind];
	for (unsigned i = 0u; i < PMEM_MAX_FDS; i++) {
		if (pm_rpmh_votes[i][kind].active && pm_rpmh_votes[i][kind].level > agg_max) {
			agg_max = pm_rpmh_votes[i][kind].level;
		}
	}
	return agg_max;
}

static int
pmem_rpmh_write_aggregated(unsigned slot, struct pmem_rpmh *r)
{
	int kind;
	unsigned uk;
	bool prev_active;
	uint32_t prev_level;
	uint32_t req_val;
	uint32_t agg_max;
	int err = 0;

	r->res[sizeof(r->res) - 1] = 0;
	kind = pmem_rpmh_agg_kind(r->res);
	bool aggregate = kind >= 0 && r->n == 1u && r->offset[0] == 0u && slot < PMEM_MAX_FDS;
	if (!aggregate && kind >= 0 && pm_rpmh_floor[kind] != 0u)
		return EINVAL;
	if (!aggregate) {
		err = sweet_rpmh_write(r->res, r->n, r->offset, r->value);
		printf("SWEET PMEM: rpmh %s %u cmds (%#x=%u ...) -> %d\n",
		    r->res, r->n, r->offset[0], r->value[0], err);
		return err;
	}

	lck_mtx_lock(&rpmh_vote_mtx);
	uk = (unsigned)kind;
	prev_active = pm_rpmh_votes[slot][uk].active;
	prev_level = pm_rpmh_votes[slot][uk].level;
	req_val = r->value[0];

	pm_rpmh_votes[slot][uk].active = (req_val != 0u);
	pm_rpmh_votes[slot][uk].level = req_val;

	agg_max = pmem_rpmh_compute_max_locked(uk);
	if (!pm_rpmh_hw_valid[uk] || agg_max != pm_rpmh_hw_level[uk]) {
		uint32_t off0 = 0u;
		uint32_t prev_hw = pm_rpmh_hw_valid[uk] ? pm_rpmh_hw_level[uk] : 0u;
		err = sweet_rpmh_write(pm_rpmh_rail[uk], 1u, &off0, &agg_max);
		if (err != 0) {
			pm_rpmh_votes[slot][uk].active = prev_active;
			pm_rpmh_votes[slot][uk].level = prev_level;
		} else {
			pm_rpmh_hw_level[uk] = agg_max;
			pm_rpmh_hw_valid[uk] = true;
			printf("SWEET PMEM: rpmh %s agg %u->%u (fd=%u req=%u) -> 0\n",
			    r->res, prev_hw, agg_max, slot, req_val);
		}
	} else if (req_val != agg_max) {
		printf("SWEET PMEM: rpmh %s keep %u (fd=%u req=%u) -> 0\n",
		    r->res, agg_max, slot, req_val);
	}
	lck_mtx_unlock(&rpmh_vote_mtx);
	return err;
}

#include "sweet_pmem_camera592.inc"

#ifndef SWEET_PMEM_HOST_TEST
/* Bluetooth ownership begins. Serialized with the complete pm_rw request. */
static bool bluetooth_owned;

int
sweet_pmem_bluetooth_claim(void)
{
	lck_mtx_lock(&sweet_pmem_lock);
	int error = bluetooth_owned ? EBUSY : 0;
	if (!error) {
		bluetooth_owned = true;
	}
	lck_mtx_unlock(&sweet_pmem_lock);
	return error;
}

void
sweet_pmem_bluetooth_release(void)
{
	/* Only the resident owner may release, after real UART quiesce/power-off. */
	lck_mtx_lock(&sweet_pmem_lock);
	bluetooth_owned = false;
	lck_mtx_unlock(&sweet_pmem_lock);
}

static int
bluetooth_pmem_guard(uint64_t pa, uint64_t size, bool write)
{
	if (!size) {
		return 0;
	}
	if (size > UINT64_MAX - pa) {
		return EINVAL;
	}
	uint64_t end = pa + size;
	/* Raw writes bypass rh_lock; RPMh clients must use PMEM_RPMH. */
	if (write && ((pa < 0x18220100ull && end > 0x18220000ull) ||
	    (pa < 0x18223d00ull && end > 0x18220d00ull))) {
		return EPERM;
	}
	if (!bluetooth_owned) {
		return 0;
	}
	if (pa < 0x00c90000ull && end > 0x00c8c000ull) {
		return EBUSY;
	}
	if (write) {
		/* S3 root/DFS, wrapper clocks/vote and the four live-DT UART pins. */
		const uint64_t ranges[][2] = {
			{0x0011e4d4ull, 0x0011e604ull},
			{0x0011e000ull, 0x0011e00cull},
			{0x00152014ull, 0x00152018ull},
			{0x0352b000ull, 0x0352f000ull},
			{0x00cc0000ull, 0x00cc6000ull},
		};
		for (unsigned i = 0; i < sizeof(ranges) / sizeof(ranges[0]); i++) {
			if (pa < ranges[i][1] && end > ranges[i][0]) {
				return EBUSY;
			}
		}
	}
	return 0;
}
/* Bluetooth ownership ends. */

/*
 * Device mapping of the 2 MB window holding pa, from a small round-robin
 * cache. ml_io_map's mappings are permanent (unmapping one panics) and come
 * from the small io_submap (a 2 MB one panicked "kmem_alloc failed"), so
 * windows use ml_io_map_unmappable: kernel_map, freed by ml_io_unmap.
 */
static volatile uint32_t *
pm_io(uint64_t pa)
{
	uint64_t win = pa & ~(PMEM_WIN - 1);
	for (unsigned i = 0; i < PMEM_MAPS; i++) {
		if (pm_map[i].va && pm_map[i].win == win) {
			return (volatile uint32_t *)(pm_map[i].va + (pa - win));
		}
	}
	unsigned i = pm_map_next++ % PMEM_MAPS;
	if (pm_map[i].va) {
		ml_io_unmap(pm_map[i].va, PMEM_WIN);
	}
	pm_map[i].va = ml_io_map_unmappable((vm_offset_t)win, PMEM_WIN, VM_WIMG_IO);
	pm_map[i].win = win;
	return pm_map[i].va ? (volatile uint32_t *)(pm_map[i].va + (pa - win)) : NULL;
}

static bool sweet_wrap2_boot_captured;
static uint32_t sweet_wrap2_boot_inherited;
static uint32_t sweet_wrap2_touch_shared;
static uint32_t sweet_wrap2_bluetooth_shared;
static uint32_t sweet_wrap2_se15_shared;
static bool sweet_wrap2_se15_active;
static uint32_t sweet_wrap2_se15_prior;
static uint32_t sweet_wrap2_other_shared;

int
sweet_wrap2_clock_vote(uint32_t set, uint32_t clear)
{
	const uint32_t shared = (1u << 1) | (1u << 2);
	const uint32_t touch = 1u << 4;
	const uint32_t bluetooth = 1u << 7;
	const uint32_t se15_s5 = 1u << 9;
	const uint32_t allowed_set = shared | touch | bluetooth | se15_s5;
	const uint32_t allowed_clear = bluetooth | se15_s5;
	if ((set & ~allowed_set) || (clear & ~allowed_clear) || (set & clear)) {
		return EINVAL;
	}
	lck_mtx_lock(&sweet_pmem_lock);
	volatile uint32_t *reg = pm_io(0x00152014ull);
	int error = reg ? 0 : ENOMEM;
	if (reg) {
		uint32_t cur = *reg;
		__asm__ volatile ("dmb oshld" ::: "memory");
		if (!sweet_wrap2_boot_captured) {
			sweet_wrap2_boot_inherited = cur & (shared | touch | bluetooth);
			sweet_wrap2_boot_captured = true;
		}
		uint32_t released_shared = 0;
		if (clear & bluetooth) {
			released_shared |= sweet_wrap2_bluetooth_shared;
			sweet_wrap2_bluetooth_shared = 0;
			sweet_wrap2_boot_inherited &= ~bluetooth;
		}
		if ((set & se15_s5) && !sweet_wrap2_se15_active) {
			sweet_wrap2_se15_prior = cur & se15_s5;
			sweet_wrap2_se15_active = true;
		}
		bool unowned_se15_release = (clear & se15_s5) && !sweet_wrap2_se15_active;
		uint32_t restore_s5 = 0;
		if (clear & se15_s5) {
			if (sweet_wrap2_se15_active) {
				released_shared |= sweet_wrap2_se15_shared;
				sweet_wrap2_se15_shared = 0;
				restore_s5 = sweet_wrap2_se15_prior;
				sweet_wrap2_se15_active = false;
			} else {
				clear &= ~se15_s5;
			}
		}
		uint32_t req_shared = set & shared;
		if (req_shared) {
			if (set & touch) {
				sweet_wrap2_touch_shared |= req_shared;
			}
			if (set & bluetooth) {
				sweet_wrap2_bluetooth_shared |= req_shared;
			}
			if (set & se15_s5) {
				sweet_wrap2_se15_shared |= req_shared;
			}
			if (!(set & (touch | bluetooth | se15_s5))) {
				sweet_wrap2_other_shared |= req_shared;
			}
		}
		/* Preserve boot-inherited and remaining callers' shared/client bits. */
		uint32_t shared_keep =
		    (sweet_wrap2_boot_inherited & shared) |
		    sweet_wrap2_touch_shared |
		    sweet_wrap2_bluetooth_shared |
		    sweet_wrap2_se15_shared |
		    sweet_wrap2_other_shared;
		uint32_t caller_keep =
		    (sweet_wrap2_boot_inherited & (touch | bluetooth));
		uint32_t clear_mask = clear | (released_shared & ~shared_keep & ~req_shared);
		uint32_t next = (cur & ~clear_mask) | set | shared_keep | caller_keep | restore_s5;
		if (!unowned_se15_release || next != cur || set || clear) {
			*reg = next;
			__asm__ volatile ("dsb osh" ::: "memory");
		}
	}
	lck_mtx_unlock(&sweet_pmem_lock);
	return error;
}

static int
pm_rw(dev_t dev, struct uio *uio, bool write)
{
	int err = 0;
	lck_mtx_lock(&sweet_pmem_lock);
	uint64_t start = (uint64_t)uio_offset(uio);
	user_ssize_t remaining = uio_resid(uio);
	if (remaining > 0 && start >= PMEM_CAMERA592_WINDOW) {
		vm_offset_t va;
		uint64_t pa;
		err = cam592_buffer((unsigned)minor(dev), start - PMEM_CAMERA592_WINDOW,
		    (uint64_t)remaining, &va, &pa);
		if (!err) {
			if (!write)
				flush_dcache64((addr64_t)pa, (unsigned)remaining, TRUE);
			err = uiomove((caddr_t)va, (int)remaining, uio);
			if (write)
				flush_dcache64((addr64_t)pa, (unsigned)remaining, TRUE);
			cam592_barrier();
		}
		lck_mtx_unlock(&sweet_pmem_lock);
		return err;
	}
	if (uio_resid(uio) > 0) {
		err = bluetooth_pmem_guard((uint64_t)uio_offset(uio), (uint64_t)uio_resid(uio), write);
	}
	while (!err && uio_resid(uio) > 0) {
		uint64_t pa = (uint64_t)uio_offset(uio);
		uint64_t off = pa & PAGE_MASK;
		unsigned n = (unsigned)MIN((user_ssize_t)(PAGE_SIZE - off), uio_resid(uio));
		if (pmap_valid_address(pa)) {
			caddr_t va = (caddr_t)phystokv(pa);
			flush_dcache64((addr64_t)pa, n, TRUE);
			err = uiomove(va, (int)n, uio);
			flush_dcache64((addr64_t)pa, n, TRUE);
			continue;
		}
		if ((pa | n) & 3) {
			err = EINVAL;
			break;
		}
		volatile uint32_t *r = pm_io(pa);
		if (r == NULL) {
			err = ENOMEM;
			break;
		}
		if (write) {
			err = uiomove((caddr_t)pm_bounce, (int)n, uio);
			__asm__ volatile ("dmb oshst" ::: "memory");
			for (unsigned i = 0; !err && i < n / 4; i++) {
				r[i] = pm_bounce[i];
			}
			__asm__ volatile ("dsb osh" ::: "memory");
		} else {
			for (unsigned i = 0; i < n / 4; i++) {
				pm_bounce[i] = r[i];
			}
			__asm__ volatile ("dmb oshld" ::: "memory");
			err = uiomove((caddr_t)pm_bounce, (int)n, uio);
		}
	}
	lck_mtx_unlock(&sweet_pmem_lock);
	return err;
}

static int
pm_read(dev_t dev, struct uio *uio, __unused int ioflag)
{
	return pm_rw(dev, uio, false);
}

static int
pm_write(dev_t dev, struct uio *uio, __unused int ioflag)
{
	return pm_rw(dev, uio, true);
}
#endif /* !SWEET_PMEM_HOST_TEST */

static int
pm_dev_clone(__unused dev_t dev, int action)
{
	int chosen = -1;

	if (action == DEVFS_CLONE_ALLOC) {
		lck_mtx_lock(&sweet_pmem_lock);
		for (unsigned step = 0u; step < PMEM_MAX_FDS; step++) {
			unsigned idx = (pm_clone_cursor + step) % PMEM_MAX_FDS;
			if (!pm_fds[idx].in_use) {
				chosen = (int)idx;
				pm_clone_cursor = (idx + 1u) % PMEM_MAX_FDS;
				break;
			}
		}
		lck_mtx_unlock(&sweet_pmem_lock);
		return chosen;
	}
	if (action == DEVFS_CLONE_FREE) {
		return 0;
	}
	return -1;
}

static int
pm_open(dev_t dev, __unused int flags, __unused int devtype, __unused struct proc *p)
{
	unsigned slot = (unsigned)minor(dev);
	int err = 0;

	if (slot >= PMEM_MAX_FDS) {
		return ENXIO;
	}
	lck_mtx_lock(&sweet_pmem_lock);
	if (pm_fds[slot].in_use) {
		err = EBUSY;
	} else {
		pm_fds[slot].in_use = true;
	}
	lck_mtx_unlock(&sweet_pmem_lock);
	return err;
}

static int
pm_close(dev_t dev, __unused int flags, __unused int devtype, __unused struct proc *p)
{
	unsigned slot = (unsigned)minor(dev);

	if (slot >= PMEM_MAX_FDS) {
		return 0;
	}
	lck_mtx_lock(&rpmh_vote_mtx);
	for (unsigned uk = 0u; uk < PMEM_AGG_MAX; uk++) {
		uint32_t agg_max;
		if (!pm_rpmh_votes[slot][uk].active) {
			continue;
		}
		pm_rpmh_votes[slot][uk].active = false;
		pm_rpmh_votes[slot][uk].level = 0u;
		agg_max = pmem_rpmh_compute_max_locked(uk);
		if (!pm_rpmh_hw_valid[uk] || agg_max != pm_rpmh_hw_level[uk]) {
			const char *res = pm_rpmh_rail[uk];
			uint32_t off0 = 0u;
			uint32_t prev_hw = pm_rpmh_hw_valid[uk] ? pm_rpmh_hw_level[uk] : 0u;
			int cerr = sweet_rpmh_write(res, 1u, &off0, &agg_max);
			if (cerr == 0) {
				pm_rpmh_hw_level[uk] = agg_max;
				pm_rpmh_hw_valid[uk] = true;
			}
			printf("SWEET PMEM: rpmh %s close_agg %u->%u (fd=%u) -> %d\n",
			    res, prev_hw, agg_max, slot, cerr);
		}
	}
	lck_mtx_unlock(&rpmh_vote_mtx);

	lck_mtx_lock(&sweet_pmem_lock);
	if (pmem_camera592.token && pmem_camera592.owner == slot)
		(void)cam592_release(slot, false);
	pm_fds[slot].in_use = false;
	lck_mtx_unlock(&sweet_pmem_lock);
	return 0;
}

#ifndef SWEET_PMEM_HOST_TEST
static void
pm_smc_once(uint64_t x[8])
{
	register uint64_t x0 __asm__("x0") = x[0];
	register uint64_t x1 __asm__("x1") = x[1];
	register uint64_t x2 __asm__("x2") = x[2];
	register uint64_t x3 __asm__("x3") = x[3];
	register uint64_t x4 __asm__("x4") = x[4];
	register uint64_t x5 __asm__("x5") = x[5];
	register uint64_t x6 __asm__("x6") = x[6];
	register uint64_t x7 __asm__("x7") = x[7];
	__asm__ volatile ("smc #0"
            : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3), "+r"(x4), "+r"(x5), "+r"(x6), "+r"(x7)
            :
            : "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "memory");
	x[0] = x0;
	x[1] = x1;
	x[2] = x2;
	x[3] = x3;
	x[6] = x6;
}

/*
 * Qualcomm TZ returns QCOM_SCM_INTERRUPTED (1) when a non-secure interrupt
 * arrives during a call (the shim never saw it: interrupts off). Like
 * Linux's __scm_smc_do_quirk: call again with x0 = 1, the same arguments
 * and the x6 TZ handed back (ARM_SMCCC_QUIRK_QCOM_A6), on the same CPU,
 * until a final result.
 */
#define QCOM_SCM_INTERRUPTED    1

static void
pm_smc(struct pmem_smc *s)
{
	uint64_t x[8], fn = s->x[0];
	unsigned resumes = 0;
	memcpy(x, s->x, sizeof(x));
	_disable_preemption();
	for (;;) {
		pm_smc_once(x);
		if (x[0] != QCOM_SCM_INTERRUPTED || resumes >= 100000) {
			break;
		}
		uint64_t a6 = x[6];
		memcpy(x, s->x, sizeof(x));
		x[0] = QCOM_SCM_INTERRUPTED;
		x[6] = a6;
		resumes++;
	}
	_enable_preemption();
	memcpy(s->x, x, 4 * sizeof(uint64_t));
	if (resumes) {
		printf("SWEET PMEM: smc %llx resumed %u times -> %llx\n", fn, resumes, x[0]);
	}
}

/* For bsd/dev/sweet_gpu.c (zap shader): x0..x7 in, x0..x3 out. */
void
sweet_smc(uint64_t x[8])
{
	struct pmem_smc s;
	memcpy(s.x, x, sizeof(s.x));
	pm_smc(&s);
	memcpy(x, s.x, 4 * sizeof(uint64_t));
}

static int
pm_do_alloc(struct pmem_alloc *a)
{
	vm_size_t size = round_page(a->size);
	uint64_t align = a->align > PAGE_SIZE ? a->align : PAGE_SIZE;
	if (size == 0 || (align & (align - 1))) {
		return EINVAL;
	}
	int slot = -1;
	for (int i = 0; i < PMEM_LIST_MAX; i++) {
		if (!pm_alloc[i].va) {
			slot = i;
			break;
		}
	}
	if (slot < 0) {
		return ENOSPC;
	}
	vm_offset_t va = 0;
	if (kmem_alloc_contig(kernel_map, &va, size, PAGE_MASK, (ppnum_t)atop_64(0xffffffffULL), (ppnum_t)(atop_64(align) - 1),
	    KMA_DATA | KMA_ZERO, VM_KERN_MEMORY_IOKIT) != KERN_SUCCESS) {
		return ENOMEM;
	}
	ppnum_t pn = pmap_find_phys(kernel_pmap, (addr64_t)va);
	if (!pn || ptoa_64(pn) + size > 0x100000000ULL) {
		kmem_free(kernel_map, va, size);
		return ENOMEM;
	}
	a->pa = ptoa_64(pn);
	flush_dcache64((addr64_t)a->pa, (unsigned)size, TRUE);
	pm_alloc[slot].va = va;
	pm_alloc[slot].pa = a->pa;
	pm_alloc[slot].size = size;
	printf("SWEET PMEM: alloc %llu bytes at 0x%llx (pid %d)\n", (uint64_t)size, a->pa, proc_selfpid());
	return 0;
}
#endif /* !SWEET_PMEM_HOST_TEST */

_Static_assert(sizeof(struct pmem_smmu_acquire) == 40 && PMEM_SMMU_ACQUIRE == 0xc0285006u,
    "PMEM_SMMU_ACQUIRE ABI");
_Static_assert(sizeof(struct pmem_smmu_release) == 8 && PMEM_SMMU_RELEASE == 0x80085007u,
    "PMEM_SMMU_RELEASE ABI");
_Static_assert(sizeof(struct pmem_se4_i2c) == 24 && PMEM_SE4_I2C == 0xc0185008u,
    "PMEM_SE4_I2C ABI");
_Static_assert(sizeof(struct pmem_tdm_pinctrl) == 40 && PMEM_TDM_PINCTRL == 0xc0285009u,
    "PMEM_TDM_PINCTRL ABI");

static struct pmem_smmu_lease {
	vm_offset_t va;
	uint64_t pa;
	uint32_t id;
	uint32_t bytes;
} pm_smmu_leases[PMEM_SMMU_PURPOSE_MAX];
static uint32_t pm_smmu_last_id;

static void
smmu542_publish_tables(void)
{
#ifndef SWEET_PMEM_HOST_TEST
	__asm__ volatile("dsb sy" ::: "memory");
#endif
}

static int
pm_smmu_acquire(struct pmem_smmu_acquire *a)
{
	const unsigned purpose = a->purpose;
	struct pmem_smmu_lease *lease;
	vm_offset_t va = 0;
	uint64_t pa, data_pa, *table, pte_attrs;
	ppnum_t pn;
	int err;
	unsigned length, bytes, sid;

	if (!smmu542_lease_flags_valid(purpose, a->flags))
		return EINVAL;
	if (purpose == PMEM_SMMU_PURPOSE_ADSP_PCM) {
		length = SMMU542_ADSP_PCM_BYTES;
		bytes = 2u * SMMU542_BYTES;
	} else {
		length = a->flags ? SMMU542_BYTES : SMMU542_PAGE;
		bytes = a->flags ? 2u * SMMU542_BYTES : SMMU542_BYTES;
	}
	lease = &pm_smmu_leases[purpose - 1u];
	if (lease->va)
		return EBUSY;
	if (pm_smmu_last_id == UINT32_MAX)
		return EOVERFLOW;
	if (kmem_alloc_contig(kernel_map, &va, bytes, PAGE_MASK, (ppnum_t)atop_64(0xffffffffULL),
	    0, KMA_DATA | KMA_ZERO, VM_KERN_MEMORY_IOKIT) != KERN_SUCCESS)
		return ENOMEM;
	pn = pmap_find_phys(kernel_pmap, (addr64_t)va);
	pa = ptoa_64(pn);
	if (!pn || pa > 0x100000000ULL - bytes ||
	    ((a->flags || purpose == PMEM_SMMU_PURPOSE_ADSP_PCM) && (pa & (SMMU542_BYTES - 1u)))) {
		kmem_free(kernel_map, va, bytes);
		return ENOMEM;
	}

	data_pa = pa + bytes - length;
	table = (uint64_t *)va;
	pte_attrs = (purpose == PMEM_SMMU_PURPOSE_SLPI_RPC) ?
	    0x0060000000000f43ULL : 0x0060000000000fc3ULL;
	/* AttrIndx 0 (WBWA), inner shareable, AF, nG, PXN/UXN, AP=11 (ADSP RO) or 01 (SLPI RW). */
	bzero(table, bytes);
	table[0] = (pa + SMMU542_PAGE) | 3u;
	if (purpose == PMEM_SMMU_PURPOSE_SLPI_RPC) {
		/* The SLPI wire address carries bit 32. Both aliases share L2/L3. */
		table[4] = table[0];
	}
	table[512u + ((SMMU542_IOVA >> 21) & 511u)] = (pa + 2u * SMMU542_PAGE) | 3u;
	for (unsigned off = 0; off < length; off += SMMU542_PAGE) {
		table[1024u + (((SMMU542_IOVA + off) >> 12) & 511u)] = (data_pa + off) | pte_attrs;
	}
	flush_dcache64((addr64_t)pa, bytes, TRUE);
	smmu542_publish_tables();
	err = pclm10_smmu542_install(purpose, pa, a);
	if (err && err != ETIMEDOUT) {
		bzero((void *)va, bytes);
		flush_dcache64((addr64_t)pa, bytes, TRUE);
		kmem_free(kernel_map, va, bytes);
		return err;
	}
	lease->va = va;
	lease->pa = pa;
	lease->bytes = bytes;
	if (err)
		return err;
	lease->id = ++pm_smmu_last_id;
	sid = (purpose == PMEM_SMMU_PURPOSE_SLPI_RPC) ? SMMU542_SLPI_SID : SMMU542_ADSP_SID;
	a->lease_id = lease->id;
	a->length = length;
	a->iova32 = SMMU542_IOVA;
	a->pa = (purpose == PMEM_SMMU_PURPOSE_ADSP_ZERO) ? 0 : data_pa;
	a->dma_tag_hi = (purpose == PMEM_SMMU_PURPOSE_SLPI_RPC) ? (SMMU542_SLPI_SID & 0x3u) : (SMMU542_ADSP_SID & 0xfu);
	printf("PCLM10 SMMU542: acq purpose=%u sid=0x%x slot=%u bank=%u iova=0x%x lease=%u rc=0\n",
	    purpose, sid, a->smr_slot, a->cb_bank, a->iova32, a->lease_id);
	return 0;
}

static int
pm_smmu_release(const struct pmem_smmu_release *r)
{
	if (r->flags)
		return EINVAL;
	for (unsigned i = 0; r->lease_id && i < PMEM_SMMU_PURPOSE_MAX; i++) {
		struct pmem_smmu_lease *lease = &pm_smmu_leases[i];
		int err;
		if (lease->id != r->lease_id)
			continue;
		err = pclm10_smmu542_release(i + 1u, lease->id);
		if (err == EBUSY)
			return err;
		lease->id = 0;
		if (!err) {
			bzero((void *)lease->va, lease->bytes);
			if (lease->pa)
				flush_dcache64((addr64_t)lease->pa, lease->bytes, TRUE);
			kmem_free(kernel_map, lease->va, lease->bytes);
			*lease = (struct pmem_smmu_lease){0};
		}
		return err;
	}
	return ENOENT;
}

static int
pm_ioctl(dev_t dev, u_long cmd, caddr_t data, __unused int flag, __unused struct proc *p)
{
	int err = 0;
	lck_mtx_lock(&sweet_pmem_lock);
	switch (cmd) {
	case PMEM_SMMU_ACQUIRE: {
		struct pmem_smmu_acquire *a = (struct pmem_smmu_acquire *)data;
		err = a->purpose == PMEM_CAMERA592_PURPOSE ?
		    cam592_acquire(a, (unsigned)minor(dev), &pm_smmu_last_id) : pm_smmu_acquire(a);
		break;
	}
	case PMEM_SMMU_RELEASE: {
		const struct pmem_smmu_release *r = (const struct pmem_smmu_release *)data;
		if (r->lease_id && r->lease_id == pmem_camera592.token) {
			if (r->flags)
				err = EINVAL;
			else if (kauth_cred_getuid(kauth_cred_get()) != 0)
				err = EPERM;
			else
				err = cam592_release((unsigned)minor(dev), true);
		} else {
			err = pm_smmu_release(r);
		}
		break;
	}
	case PMEM_SE4_I2C: {
		struct pmem_se4_i2c *s = (struct pmem_se4_i2c *)data;
		int rc = 0;
		uint8_t val = 0;
		if (kauth_cred_getuid(kauth_cred_get()) != 0) {
			err = EPERM;
			break;
		}
		lck_mtx_unlock(&sweet_pmem_lock);
		switch (s->op) {
		case PMEM_SE4_OP_READ16:
			if (s->addr > 0x7fu || s->reg16 > 0xffffu) {
				rc = -EINVAL;
			} else {
				rc = se4_570_codec_read16((uint8_t)s->addr, (uint16_t)s->reg16, &val);
				if (rc == 0)
					s->val = val;
			}
			break;
		case PMEM_SE4_OP_WRITE16:
			if (s->addr > 0x7fu || s->reg16 > 0xffffu || s->val > 0xffu) {
				rc = -EINVAL;
			} else {
				rc = se4_570_codec_write16((uint8_t)s->addr, (uint16_t)s->reg16, (uint8_t)s->val);
			}
			break;
		case PMEM_SE4_OP_HARD_RESET:
			rc = se4_570_codec_hard_reset();
			break;
		default:
			rc = -EINVAL;
			break;
		}
		s->status = rc;
		return (rc < 0) ? -rc : rc;
	}
	case PMEM_TDM_PINCTRL: {
		struct pmem_tdm_pinctrl *t = (struct pmem_tdm_pinctrl *)data;
		int rc;
		if (kauth_cred_getuid(kauth_cred_get()) != 0) {
			err = EPERM;
			break;
		}
		lck_mtx_unlock(&sweet_pmem_lock);
		if (t->flags != 0u)
			return EINVAL;
		rc = se4_570_tdm_pinctrl(t->active != 0u, t->prev_cfg, t->cur_cfg);
		return (rc < 0) ? -rc : rc;
	}
#ifndef SWEET_PMEM_HOST_TEST
	case PMEM_ALLOC:
		err = pm_do_alloc((struct pmem_alloc *)data);
		break;
	case PMEM_FREE: {
		uint64_t pa = *(uint64_t *)data;
		err = ENOENT;
		for (int i = 0; i < PMEM_LIST_MAX; i++) {
			if (pm_alloc[i].va && pm_alloc[i].pa == pa) {
				kmem_free(kernel_map, pm_alloc[i].va, (vm_size_t)pm_alloc[i].size);
				pm_alloc[i].va = 0;
				err = 0;
				break;
			}
		}
		break;
	}
	case PMEM_SMC:
		pm_smc((struct pmem_smc *)data);
		break;
	case PMEM_LIST: {
		struct pmem_list *l = (struct pmem_list *)data;
		bzero(l, sizeof(*l));
		for (int i = 0; i < PMEM_LIST_MAX; i++) {
			if (pm_alloc[i].va) {
				l->ent[l->count].pa = pm_alloc[i].pa;
				l->ent[l->count].size = pm_alloc[i].size;
				l->count++;
			}
		}
		break;
	}
#endif /* !SWEET_PMEM_HOST_TEST */
	case PMEM_RPMH: {
		lck_mtx_unlock(&sweet_pmem_lock);       /* waits up to 100 ms; not under sweet_pmem_lock */
		return pmem_rpmh_write_aggregated((unsigned)minor(dev), (struct pmem_rpmh *)data);
	}
	default:
		err = ENOTTY;
	}
	lck_mtx_unlock(&sweet_pmem_lock);
	return err;
}

#ifndef SWEET_PMEM_HOST_TEST

static const struct cdevsw sweet_pmem_cdevsw = {
	.d_open       = pm_open,
	.d_close      = pm_close,
	.d_read       = pm_read,
	.d_write      = pm_write,
	.d_ioctl      = pm_ioctl,
	.d_stop       = eno_stop,
	.d_reset      = eno_reset,
	.d_ttys       = NULL,
	.d_select     = eno_select,
	.d_mmap       = eno_mmap,
	.d_strategy   = eno_strat,
	.d_reserved_1 = eno_getc,
	.d_reserved_2 = eno_putc,
	.d_type       = 0,
};

static bool boot513_cached;
static struct {
	bool pmem_ready;
	int pmem_major;
	int audio_init_rc;
} boot513_snapshot;

void
sweet_pmem_init(void)
{
	sweet_se4_boot_probe509();
	sweet_cci_boot_probe519();
	int audio_rc = sweet_audio_dev509_init();
	if (audio_rc != 0) {
		printf("SWEET AUDIO509: init failed (%d)\n", audio_rc);
	}
	int sensor_rc = sweet_sensor_dev578_init();
	if (sensor_rc != 0) {
		printf("SENSOR578: init failed (%d)\n", sensor_rc);
	}
	uint32_t on = 0;
	int major = -1;
	bool ready = false;
	PE_parse_boot_argn("sweetpmem", &on, sizeof(on));
	if (on) {
		major = cdevsw_add(-1, &sweet_pmem_cdevsw);
		if (major < 0) {
			printf("SWEET PMEM: cdevsw_add failed (%d)\n", major);
		} else {
			ready = devfs_make_node_clone(makedev(major, 0), DEVFS_CHAR, UID_ROOT, GID_WHEEL,
			    0600, pm_dev_clone, "pmem") != NULL;
			printf("SWEET PMEM: /dev/pmem ready (major %d)\n", major);
		}
	}
	boot513_snapshot.pmem_ready = ready;
	boot513_snapshot.pmem_major = major;
	boot513_snapshot.audio_init_rc = audio_rc;
	__atomic_store_n(&boot513_cached, true, __ATOMIC_RELEASE);
}

void
sweet_boot_replay513(void)
{
	sweet_se4_boot_probe509_replay();
	if (!__atomic_load_n(&boot513_cached, __ATOMIC_ACQUIRE)) {
		printf("PCLM10 BOOT513: pmem_ready=%d pmem_major=%d audio_init_rc=%d\n", 0, -1, EINPROGRESS);
		return;
	}
	printf("PCLM10 BOOT513: pmem_ready=%d pmem_major=%d audio_init_rc=%d\n",
	    boot513_snapshot.pmem_ready, boot513_snapshot.pmem_major, boot513_snapshot.audio_init_rc);
}
#endif /* !SWEET_PMEM_HOST_TEST */
#endif /* ARM64_BOARD_CONFIG_SWEET || SWEET_PMEM_HOST_TEST */
