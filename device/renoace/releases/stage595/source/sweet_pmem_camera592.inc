/* Camera IFE-lite0. All entry points are serialized by sweet_pmem_lock. */
#define PMEM_CAMERA592_PURPOSE  4u
#define PMEM_CAMERA592_IOVA     0x08000000u
#define PMEM_CAMERA592_BYTES    4980736u
#define PMEM_CAMERA592_WINDOW   0x4000000000000000ULL
#define PMEM_CAMERA592_SID      0x0840u
#define PMEM_CAMERA592_MASK     0x0620u
#define PMEM_CAMERA592_ACTLR     0x0103u
#define PMEM_CAMERA592_S2CR_NSH  (3u << 8)
#define PMEM_CAMERA592_PAGES    5u
#define PMEM_CAMERA592_TABLES   32768u
#define PMEM_CAMERA592_TOTAL    (PMEM_CAMERA592_TABLES + PMEM_CAMERA592_BYTES)
#define PMEM_CAMERA592_SMR      (0x80000000u | (PMEM_CAMERA592_MASK << 16) | PMEM_CAMERA592_SID)

_Static_assert(PMEM_CAMERA592_BYTES == 1216u * SMMU542_PAGE, "camera DMA geometry");
_Static_assert(PMEM_CAMERA592_IOVA >= 0x07400000u &&
    PMEM_CAMERA592_IOVA + PMEM_CAMERA592_BYTES <= 0xe0000000u, "camera DT IOVA region");
_Static_assert((PMEM_CAMERA592_IOVA & ((2u << 20) - 1u)) == 0, "camera IOVA alignment");
_Static_assert(PMEM_CAMERA592_TABLES >= PMEM_CAMERA592_PAGES * SMMU542_PAGE, "camera table reserve");

static struct pmem_camera592_lease {
	vm_offset_t va;
	uint64_t pa;
	uint32_t token;
	unsigned owner, slot, bank, cb_off;
	uint32_t idle_smr, idle_s2cr, idle_actlr;
	bool routed;
} pmem_camera592;

#ifdef SWEET_PMEM_HOST_TEST
#define cam592_rd32 smmu542_read32
#define cam592_wr32 smmu542_write32
#define cam592_wr64 smmu542_write64
#define cam592_rd64 smmu542_read64
#define cam592_barrier smmu542_barrier
#else
static uint32_t
cam592_rd32(vm_offset_t base, unsigned offset)
{
	uint32_t value = *(volatile uint32_t *)(base + offset);
	__asm__ volatile("dmb oshld" ::: "memory");
	return value;
}

static uint64_t
cam592_rd64(vm_offset_t base, unsigned offset)
{
	uint64_t value = *(volatile uint64_t *)(base + offset);
	__asm__ volatile("dmb oshld" ::: "memory");
	return value;
}

static void
cam592_wr32(vm_offset_t base, unsigned offset, uint32_t value)
{
	__asm__ volatile("str %w0, [%1]" :: "r"(value), "r"(base + offset) : "memory");
}

static void
cam592_wr64(vm_offset_t base, unsigned offset, uint64_t value)
{
	__asm__ volatile("str %0, [%1]" :: "r"(value), "r"(base + offset) : "memory");
}

static void
cam592_barrier(void)
{
	__asm__ volatile("dsb sy; isb" ::: "memory");
}
#endif

static bool
cam592_sync(vm_offset_t cb, unsigned bank)
{
	cam592_wr32(cb, 0x610u, 0x10u + bank);
	cam592_barrier();
	cam592_wr32(cb, 0x7f0u, 0);
	cam592_barrier();
	for (unsigned i = 0; i < 1000u; i++) {
		if (!(cam592_rd32(cb, 0x7f4u) & 1u)) {
			cam592_barrier();
			return true;
		}
		delay(1);
	}
	return false;
}

static void
cam592_log_context(const char *phase, vm_offset_t cb, const struct pmem_camera592_lease *lease)
{
	uint32_t actlr = cam592_rd32(cb, 0x4u);
	uint32_t fsr = cam592_rd32(cb, 0x58u);
	uint64_t far = cam592_rd64(cb, 0x60u);
	printf("PCLM10 CAM592: %s lease=%u slot=%u bank=%u actlr=%#x inherited=%#x fsr=%#x far=%#llx\n",
	    phase, lease->token, lease->slot, lease->bank, actlr, lease->idle_actlr,
	    fsr, (unsigned long long)far);
}

static int
cam592_find_context(vm_offset_t base, struct pmem_camera592_lease *lease, unsigned *oas_out)
{
	uint32_t idr0 = cam592_rd32(base, 0x20u);
	uint32_t idr1 = cam592_rd32(base, 0x24u);
	uint32_t idr2 = cam592_rd32(base, 0x28u);
	unsigned nsmr = idr0 & 0xffu, ncb = idr1 & 0xffu, s2 = (idr1 >> 16) & 0xffu;
	unsigned pages = 1u << (((idr1 >> 28) & 7u) + 1u);
	unsigned oas = (idr2 >> 4) & 0xfu;
	bool used[256] = {false};

	if ((cam592_rd32(base, 0) & 0x409u) != 0x400u || (cam592_rd32(base, 8) & 0xa0000000u) ||
	    (idr0 & 0x48000000u) != 0x48000000u || (idr1 >> 31) || !(idr2 & (1u << 12)) ||
	    (idr2 & 0xfu) > 5u || oas > 5u || !nsmr || s2 >= ncb ||
	    (pages + ncb) * SMMU542_PAGE > 0xd0000u)
		return ENOTSUP;

	for (unsigned i = 0; i < nsmr; i++) {
		uint32_t smr = cam592_rd32(base, 0x800u + 4u * i);
		uint32_t s2cr = cam592_rd32(base, 0xc00u + 4u * i);
		if (smr & 0x80000000u) {
			uint32_t combined_mask = ((smr >> 16) & 0x7fffu) | PMEM_CAMERA592_MASK;
			if (((smr ^ PMEM_CAMERA592_SID) & 0x7fffu & ~combined_mask) == 0)
				return EBUSY;
			if (((s2cr >> 16) & 3u) == 0)
				used[s2cr & 0xffu] = true;
		} else if (!lease->slot && i >= 2u && i != 5u) {
			lease->slot = i;
			lease->idle_smr = smr;
			lease->idle_s2cr = s2cr;
		}
	}
	if (!lease->slot)
		return ENOSPC;
	for (unsigned bank = s2 > 4u ? s2 : 4u; bank < ncb && bank <= 0xefu; bank++) {
		unsigned cb_off = (pages + bank) * SMMU542_PAGE;
		if (!used[bank] && !cam592_rd32(base, 0x1000u + 4u * bank) &&
		    !cam592_rd32(base, 0x1800u + 4u * bank) && !(cam592_rd32(base, cb_off) & 1u)) {
			lease->bank = bank;
			lease->cb_off = cb_off;
			lease->idle_actlr = cam592_rd32(base, cb_off + 0x4u);
			*oas_out = oas;
			return 0;
		}
	}
	return ENOSPC;
}

static void
cam592_free(struct pmem_camera592_lease *lease)
{
	bzero((void *)lease->va, PMEM_CAMERA592_TOTAL);
	if (lease->pa)
		flush_dcache64((addr64_t)lease->pa, PMEM_CAMERA592_TOTAL, TRUE);
	kmem_free(kernel_map, lease->va, PMEM_CAMERA592_TOTAL);
	*lease = (struct pmem_camera592_lease){0};
}

static int
cam592_detach(struct pmem_camera592_lease *lease, const char *phase)
{
	vm_offset_t base = pclm10_smmu_map_va();
	if (!base || (cam592_rd32(base, 0) & 0x409u) != 0x400u)
		return EIO;
	unsigned smr_off = 0x800u + 4u * lease->slot;
	unsigned s2cr_off = 0xc00u + 4u * lease->slot;
	unsigned cbar_off = 0x1000u + 4u * lease->bank;
	unsigned cba2r_off = 0x1800u + 4u * lease->bank;
	vm_offset_t cb = base + lease->cb_off;
	if (cam592_rd32(base, cbar_off) != 0x1f300u || cam592_rd32(base, cba2r_off) != 1u)
		return EBUSY;
	cam592_log_context(phase, cb, lease);
	if (lease->routed) {
		if (cam592_rd32(base, smr_off) != PMEM_CAMERA592_SMR ||
		    cam592_rd32(base, s2cr_off) != (lease->bank | PMEM_CAMERA592_S2CR_NSH))
			return EBUSY;
		cam592_wr32(base, s2cr_off, 2u << 16); /* fault before removing the match */
		cam592_barrier();
		cam592_wr32(base, smr_off, lease->idle_smr);
		cam592_barrier();
		if (cam592_rd32(base, smr_off) != lease->idle_smr)
			return EIO;
		cam592_wr32(base, s2cr_off, lease->idle_s2cr);
		cam592_barrier();
		if (cam592_rd32(base, s2cr_off) != lease->idle_s2cr)
			return EIO;
		lease->routed = false;
	}
	cam592_wr32(cb, 0, 0);
	cam592_barrier();
	if ((cam592_rd32(cb, 0) & 1u) || !cam592_sync(cb, lease->bank))
		return ETIMEDOUT;
	cam592_wr64(cb, 0x20u, 0);
	cam592_wr64(cb, 0x28u, 0);
	cam592_wr32(cb, 0x4u, lease->idle_actlr);
	cam592_barrier();
	if (cam592_rd32(cb, 0x4u) != lease->idle_actlr)
		return EIO;
	cam592_wr32(base, cbar_off, 0);
	cam592_wr32(base, cba2r_off, 0);
	cam592_barrier();
	if (cam592_rd32(base, cbar_off) || cam592_rd32(base, cba2r_off))
		return EIO;
	return 0;
}

static int
cam592_acquire(struct pmem_smmu_acquire *a, unsigned slot, uint32_t *last_token)
{
	if (kauth_cred_getuid(kauth_cred_get()) != 0)
		return EPERM;
	if (a->flags || a->pa || slot >= PMEM_MAX_FDS || !pm_fds[slot].in_use)
		return EINVAL;
	if (pmem_camera592.va)
		return EBUSY;
	if (*last_token == UINT32_MAX)
		return EOVERFLOW;
	vm_offset_t base = pclm10_smmu_map_va();
	if (!base)
		return ENOMEM;
	struct pmem_camera592_lease lease = {.owner = slot};
	unsigned oas;
	int err = cam592_find_context(base, &lease, &oas);
	if (err)
		return err;
	if (kmem_alloc_contig(kernel_map, &lease.va, PMEM_CAMERA592_TOTAL, PAGE_MASK,
	    (ppnum_t)atop_64(0xffffffffULL), 0, KMA_DATA | KMA_ZERO, VM_KERN_MEMORY_IOKIT) != KERN_SUCCESS)
		return ENOMEM;
	lease.pa = ptoa_64(pmap_find_phys(kernel_pmap, (addr64_t)lease.va));
	if (!lease.pa || (lease.pa & PAGE_MASK) || lease.pa > 0x100000000ULL - PMEM_CAMERA592_TOTAL) {
		cam592_free(&lease);
		return ENOMEM;
	}
	uint64_t *table = (uint64_t *)lease.va;
	bzero(table, PMEM_CAMERA592_TOTAL);
	table[0] = (lease.pa + SMMU542_PAGE) | 3u;
	for (unsigned i = 0; i < 3u; i++)
		table[512u + (PMEM_CAMERA592_IOVA >> 21) + i] = (lease.pa + (2u + i) * SMMU542_PAGE) | 3u;
	for (unsigned i = 0; i < PMEM_CAMERA592_BYTES / SMMU542_PAGE; i++)
		table[1024u + i] = (lease.pa + PMEM_CAMERA592_TABLES + i * SMMU542_PAGE) | 0x0060000000000f43ULL;
	flush_dcache64((addr64_t)lease.pa, PMEM_CAMERA592_TOTAL, TRUE);
	cam592_barrier();

	vm_offset_t cb = base + lease.cb_off;
	cam592_log_context("acq-before", cb, &lease);
	cam592_wr32(cb, 0x4u, PMEM_CAMERA592_ACTLR);
	cam592_barrier();
	if (cam592_rd32(cb, 0x4u) != PMEM_CAMERA592_ACTLR) {
		cam592_log_context("acq-actlr-rejected", cb, &lease);
		cam592_wr32(cb, 0x4u, lease.idle_actlr);
		cam592_barrier();
		if (cam592_rd32(cb, 0x4u) != lease.idle_actlr) {
			pmem_camera592 = lease;
			return EIO;
		}
		cam592_free(&lease);
		return ENOTSUP;
	}
	cam592_wr32(cb, 0, 0);
	cam592_barrier();
	cam592_wr32(base, 0x1000u + 4u * lease.bank, 0x1f300u);
	cam592_wr32(base, 0x1800u + 4u * lease.bank, 1);
	cam592_barrier();
	cam592_wr32(cb, 0x58u, 0xffffffffu);
	cam592_wr32(cb, 0x38u, 0xffu);
	cam592_wr32(cb, 0x3cu, 0);
	cam592_wr32(cb, 0x30u, 0x803520u);
	cam592_wr32(cb, 0x10u, oas);
	cam592_wr64(cb, 0x20u, ((uint64_t)(0x10u + lease.bank) << 48) | lease.pa);
	cam592_wr64(cb, 0x28u, 0);
	cam592_barrier();
	pmem_camera592 = lease; /* Pin the table as soon as the context references it. */
	if (!cam592_sync(cb, lease.bank)) {
		printf("PCLM10 CAM592: install TLBI timeout, allocation pinned\n");
		return ETIMEDOUT;
	}
	cam592_wr32(cb, 0, 0x27u);
	cam592_barrier();
	cam592_wr32(base, 0xc00u + 4u * lease.slot, lease.bank | PMEM_CAMERA592_S2CR_NSH);
	cam592_barrier();
	cam592_wr32(base, 0x800u + 4u * lease.slot, PMEM_CAMERA592_SMR);
	cam592_barrier();
	if (!(cam592_rd32(cb, 0) & 1u) || cam592_rd32(base, 0x800u + 4u * lease.slot) != PMEM_CAMERA592_SMR ||
	    cam592_rd32(base, 0xc00u + 4u * lease.slot) != (lease.bank | PMEM_CAMERA592_S2CR_NSH)) {
		/* Do not free possibly live memory following an unexpected readback. */
		printf("PCLM10 CAM592: route readback failed, allocation pinned\n");
		return EIO;
	}
	pmem_camera592.routed = true;
	pmem_camera592.token = ++*last_token;
	cam592_log_context("acq-ready", cb, &pmem_camera592);
	a->lease_id = pmem_camera592.token;
	a->length = PMEM_CAMERA592_BYTES;
	a->iova32 = PMEM_CAMERA592_IOVA;
	a->dma_tag_hi = 0;
	a->pa = 0;
	a->smr_slot = lease.slot;
	a->cb_bank = lease.bank;
	printf("PCLM10 CAM592: acq lease=%u sid=%#x mask=%#x slot=%u bank=%u bytes=%u\n",
	    a->lease_id, PMEM_CAMERA592_SID, PMEM_CAMERA592_MASK, lease.slot, lease.bank, a->length);
	return 0;
}

static int
cam592_release(unsigned slot, bool idle_confirmed)
{
	struct pmem_camera592_lease *lease = &pmem_camera592;
	if (!lease->token || lease->owner != slot)
		return ENOENT;
	int err = cam592_detach(lease, idle_confirmed ? "detach" : "close");
	lease->token = 0;
	if (!err && idle_confirmed) {
		printf("PCLM10 CAM592: rel slot=%u bank=%u tlb=1 freed=1\n", lease->slot, lease->bank);
		cam592_free(lease);
	} else {
		/* Device termination or close alone is not an in-flight DMA fence. */
		printf("PCLM10 CAM592: rel detach=%d idle=%u, allocation pinned\n", err, (unsigned)idle_confirmed);
	}
	return err;
}

static int
cam592_buffer(unsigned slot, uint64_t offset, uint64_t length, vm_offset_t *va, uint64_t *pa)
{
	if (kauth_cred_getuid(kauth_cred_get()) != 0)
		return EPERM;
	const struct pmem_camera592_lease *lease = &pmem_camera592;
	if (!lease->token || slot != lease->owner)
		return ENOENT;
	if (offset >= PMEM_CAMERA592_BYTES || length > PMEM_CAMERA592_BYTES - offset)
		return EINVAL;
	*va = lease->va + PMEM_CAMERA592_TABLES + offset;
	*pa = lease->pa + PMEM_CAMERA592_TABLES + offset;
	return 0;
}
