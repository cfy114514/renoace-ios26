/* Included at the end of vfs_syscalls.c: its rename/mkdir helpers stay private. */
#if defined(ARM64_BOARD_CONFIG_SWEET)
#include <pexpert/device_tree.h>
#include <pexpert/pexpert.h>
#include <libkern/crypto/sha2.h>
#include <libkern/zlib.h>
#include <kern/kalloc.h>

static const struct {
	const char *property, *path;
	int mode;
} pclm10_bootfiles[] = {
	{"bootfile,cache-original", "/System/Library/xpc/launchd.plist.renoace-original", 0644},
	{"bootfile,btctl", "/private/var/local/bin/btctl", 0755},
	{"bootfile,wland", "/private/var/local/bin/wland", 0755},
	{"bootfile,btprobe", "/System/Library/LaunchDaemons/org.renoace.btprobe.plist", 0644},
	{"bootfile,metal", "/System/Library/Extensions/SweetMetal2.bundle/SweetMetal2", 0755},
	{"bootfile,turnip", "/System/Library/Extensions/SweetMetal2.bundle/libvulkan_freedreno.dylib", 0755},
	{"bootfile,metal-info", "/System/Library/Extensions/SweetMetal2.bundle/Info.plist", 0644},
	{"bootfile,metal-seal", "/System/Library/Extensions/SweetMetal2.bundle/_CodeSignature/CodeResources", 0644},
	{"bootfile,m2vtest", "/private/var/local/bin/m2vtest", 0755},
	{"bootfile,m2vprobe", "/System/Library/LaunchDaemons/org.renoace.m2vprobe.plist", 0644},
	{"bootfile,fw-bdwlan-pclm10.bin", "/private/var/local/fw/modem/bdwlan-pclm10.bin", 0644},
	{"bootfile,fw-modem.b00", "/private/var/local/fw/modem/modem.b00", 0644},
	{"bootfile,fw-modem.b01", "/private/var/local/fw/modem/modem.b01", 0644},
	{"bootfile,fw-modem.b02", "/private/var/local/fw/modem/modem.b02", 0644},
	{"bootfile,fw-modem.b03", "/private/var/local/fw/modem/modem.b03", 0644},
	{"bootfile,fw-modem.b04", "/private/var/local/fw/modem/modem.b04", 0644},
	{"bootfile,fw-modem.b05", "/private/var/local/fw/modem/modem.b05", 0644},
	{"bootfile,fw-modem.b06", "/private/var/local/fw/modem/modem.b06", 0644},
	{"bootfile,fw-modem.b07", "/private/var/local/fw/modem/modem.b07", 0644},
	{"bootfile,fw-modem.b08", "/private/var/local/fw/modem/modem.b08", 0644},
	{"bootfile,fw-modem.b09", "/private/var/local/fw/modem/modem.b09", 0644},
	{"bootfile,fw-modem.b10", "/private/var/local/fw/modem/modem.b10", 0644},
	{"bootfile,fw-modem.b11", "/private/var/local/fw/modem/modem.b11", 0644},
	{"bootfile,fw-modem.b12", "/private/var/local/fw/modem/modem.b12", 0644},
	{"bootfile,fw-modem.b13", "/private/var/local/fw/modem/modem.b13", 0644},
	{"bootfile,fw-modem.b14", "/private/var/local/fw/modem/modem.b14", 0644},
	{"bootfile,fw-modem.b15", "/private/var/local/fw/modem/modem.b15", 0644},
	{"bootfile,fw-modem.b17", "/private/var/local/fw/modem/modem.b17", 0644},
	{"bootfile,fw-modem.b18", "/private/var/local/fw/modem/modem.b18", 0644},
	{"bootfile,fw-modem.b19", "/private/var/local/fw/modem/modem.b19", 0644},
	{"bootfile,fw-modem.b20", "/private/var/local/fw/modem/modem.b20", 0644},
	{"bootfile,fw-modem.b21", "/private/var/local/fw/modem/modem.b21", 0644},
	{"bootfile,fw-modem.b23", "/private/var/local/fw/modem/modem.b23", 0644},
	{"bootfile,fw-modem.b24.part0", "/private/var/local/fw/modem/modem.b24.part0", 0644},
	{"bootfile,fw-modem.b24.part1", "/private/var/local/fw/modem/modem.b24.part1", 0644},
	{"bootfile,fw-modem.b24.part2", "/private/var/local/fw/modem/modem.b24.part2", 0644},
	{"bootfile,fw-modem.b25", "/private/var/local/fw/modem/modem.b25", 0644},
	{"bootfile,fw-modem.b26", "/private/var/local/fw/modem/modem.b26", 0644},
	{"bootfile,fw-modem.b27", "/private/var/local/fw/modem/modem.b27", 0644},
	{"bootfile,fw-modem.b28", "/private/var/local/fw/modem/modem.b28", 0644},
	{"bootfile,fw-modem.b29", "/private/var/local/fw/modem/modem.b29", 0644},
	{"bootfile,fw-modem.b30", "/private/var/local/fw/modem/modem.b30", 0644},
	{"bootfile,fw-modem.b31", "/private/var/local/fw/modem/modem.b31", 0644},
	{"bootfile,fw-modem.mdt", "/private/var/local/fw/modem/modem.mdt", 0644},
	{"bootfile,fw-modemr.jsn", "/private/var/local/fw/modem/modemr.jsn", 0644},
	{"bootfile,fw-modemuw.jsn", "/private/var/local/fw/modem/modemuw.jsn", 0644},
	{"bootfile,fw-wlanmdsp.mbn", "/private/var/local/fw/modem/wlanmdsp.mbn", 0644},
	{"bootfile,fw-crbtfw11.tlv", "/private/var/local/fw/qca/crbtfw11.tlv", 0644},
	{"bootfile,fw-crbtfw20.tlv", "/private/var/local/fw/qca/crbtfw20.tlv", 0644},
	{"bootfile,fw-crbtfw21.tlv", "/private/var/local/fw/qca/crbtfw21.tlv", 0644},
	{"bootfile,fw-crnv11.bin", "/private/var/local/fw/qca/crnv11.bin", 0644},
	{"bootfile,fw-crnv20.bin", "/private/var/local/fw/qca/crnv20.bin", 0644},
	{"bootfile,fw-crnv21.b44", "/private/var/local/fw/qca/crnv21.b44", 0644},
	{"bootfile,fw-crnv21.b46", "/private/var/local/fw/qca/crnv21.b46", 0644},
	{"bootfile,fw-crnv21.b47", "/private/var/local/fw/qca/crnv21.b47", 0644},
	{"bootfile,fw-crnv21.b55", "/private/var/local/fw/qca/crnv21.b55", 0644},
	{"bootfile,fw-crnv21.b71", "/private/var/local/fw/qca/crnv21.b71", 0644},
	{"bootfile,fw-crnv21.bin", "/private/var/local/fw/qca/crnv21.bin", 0644},
	{"bootfile,fw-fsc.img", "/private/var/local/fw/rmtfs/fsc.img", 0600},
	{"bootfile,fw-fsg.img", "/private/var/local/fw/rmtfs/fsg.img", 0600},
	{"bootfile,fw-modemst1.img", "/private/var/local/fw/rmtfs/modemst1.img", 0600},
	{"bootfile,fw-modemst2.img", "/private/var/local/fw/rmtfs/modemst2.img", 0600},
	{"bootfile,wlan-conf", "/private/var/local/wlan.conf", 0600},
	{"bootfile,wifi-policy125", "/private/var/local/lib/wifi-policy125.dylib", 0755},
	{"bootfile,bluetool-bootstrap90", "/private/var/local/bin/BlueTool-bootstrap90", 0755},
	{"bootfile,gpu-profiler95", "/private/var/local/bin/gpu-profiler95", 0755},
	{"bootfile,gpu-profiler95-job", "/System/Library/LaunchDaemons/local.renoace.gpu-profiler95.once.plist", 0644},
	{"bootfile,autojoin-status56", "/private/var/local/bin/autojoin-status56", 0755},
	{"bootfile,autojoin-observer67", "/System/Library/LaunchDaemons/org.renoace.autojoin-observer67.plist", 0644},
	{"bootfile,bt-once68-job", "/System/Library/LaunchDaemons/org.renoace.bt-once68.plist", 0644},
	/* Committing the launchd cache starts jobs only after every program is durable. */
	{"bootfile,launchd-cache", "/System/Library/xpc/launchd.plist", 0644},
};

static int
pclm10_file_digest(const char *path, unsigned char digest[32])
{
	vfs_context_t ctx = vfs_context_kernel();
	vnode_t vp = NULLVP;
	int error = vnode_open(path, FREAD | O_NOFOLLOW, 0, 0, &vp, ctx);
	if (error) return error;
	struct vnode_attr va;
	VATTR_INIT(&va);
	VATTR_WANTED(&va, va_uid);
	VATTR_WANTED(&va, va_nlink);
	VATTR_WANTED(&va, va_data_size);
	error = vnode_getattr(vp, &va, ctx);
	if (!error && (vnode_vtype(vp) != VREG || va.va_uid != 0 || va.va_nlink != 1 ||
	    va.va_data_size > 48 * 1024 * 1024)) error = EPERM;
	SHA256_CTX hash;
	SHA256_Init(&hash);
	char block[4096];
	for (off_t off = 0; !error && off < (off_t)va.va_data_size;) {
		int count = (int)MIN((off_t)sizeof(block), (off_t)va.va_data_size - off), resid = 0;
		error = vn_rdwr(UIO_READ, vp, block, count, off, UIO_SYSSPACE, IO_UNIT,
		    vfs_context_ucred(ctx), &resid, vfs_context_proc(ctx));
		if (!error && resid) error = EIO;
		if (!error) SHA256_Update(&hash, block, count);
		off += count;
	}
	SHA256_Final(digest, &hash);
	vnode_close(vp, FREAD, ctx);
	return error;
}

static int
pclm10_bootfile_write(const char *path, const unsigned char *blob, unsigned size, int mode)
{
	vfs_context_t ctx = vfs_context_kernel();
	char temporary[MAXPATHLEN];
	if (snprintf(temporary, sizeof(temporary), "%s.renoace-new", path) >= (int)sizeof(temporary)) return ENAMETOOLONG;
	vnode_t vp = NULLVP;
	int error = vnode_open(temporary, FWRITE | O_CREAT | O_EXCL | O_NOFOLLOW, mode, 0, &vp, ctx);
	if (error) return error;
	struct vnode_attr va;
	VATTR_INIT(&va);
	VATTR_SET(&va, va_uid, 0);
	VATTR_SET(&va, va_gid, 0);
	VATTR_SET(&va, va_mode, mode);
	error = vnode_setattr(vp, &va, ctx);
	for (unsigned off = 0; !error && off < size;) {
		int count = (int)MIN(65536u, size - off), resid = 0;
		error = vn_rdwr(UIO_WRITE, vp, (caddr_t)(blob + off), count, off, UIO_SYSSPACE, IO_UNIT,
		    vfs_context_ucred(ctx), &resid, vfs_context_proc(ctx));
		if (!error && resid) error = EIO;
		off += count;
	}
	if (!error) error = VNOP_FSYNC(vp, MNT_WAIT, ctx);
	int close_error = vnode_close(vp, FWRITE, ctx);
	if (!error) error = close_error;
	unsigned char actual[32], expected[32];
	SHA256_CTX hash;
	SHA256_Init(&hash);
	SHA256_Update(&hash, blob, size);
	SHA256_Final(expected, &hash);
	if (!error) error = pclm10_file_digest(temporary, actual);
	if (!error && memcmp(actual, expected, 32)) error = EIO;
	if (!error) error = renameat_internal(ctx, AT_FDCWD, CAST_USER_ADDR_T(temporary),
	    AT_FDCWD, CAST_USER_ADDR_T(path), UIO_SYSSPACE, 0);
	if (error) {
		/* This pathname was exclusively created above, never a pre-existing file. */
		(void)unlink1(ctx, NULLVP, CAST_USER_ADDR_T(temporary), UIO_SYSSPACE, 0);
	}
	return error;
}

static void *
pclm10_zalloc(void *opaque, unsigned items, unsigned size)
{
	(void)opaque;
	uint64_t bytes = (uint64_t)items * size;
	/* Inflate needs a state object and a 32KiB window, not file-sized workspace. */
	if (!bytes || bytes > 1024 * 1024 - sizeof(uint64_t)) return NULL;
	size_t total = (size_t)bytes + sizeof(uint64_t);
	uint64_t *allocation = kalloc_data(total, Z_WAITOK | Z_ZERO);
	if (!allocation) return NULL;
	*allocation = total;
	return allocation + 1;
}

static void
pclm10_zfree(void *opaque, void *data)
{
	(void)opaque;
	if (!data) return;
	uint64_t *allocation = (uint64_t *)data - 1;
	kfree_data(allocation, (size_t)*allocation);
}

static int
pclm10_bootfile_expand(const unsigned char *value, unsigned bytes, unsigned remaining,
    const unsigned char **file, unsigned *size, unsigned char **allocation)
{
	*allocation = NULL;
	if (bytes <= 64 || bytes > 16 * 1024 * 1024 || remaining <= 64) return EINVAL;
	*file = value;
	*size = bytes - 64;
	if (bytes < 76 || memcmp(value + 64, "PCLMZ001", 8))
		return bytes <= remaining ? 0 : EINVAL;
	uint32_t expanded;
	memcpy(&expanded, value + 72, sizeof(expanded));
	if (!expanded || expanded > remaining - 64) return EINVAL;
	unsigned char *buffer = kalloc_data(expanded + 64, Z_WAITOK);
	if (!buffer) return ENOMEM;
	memcpy(buffer, value, 64);
	/* XNU defines NO_ZCFUNCS: uncompress() would call a null allocator. */
	z_stream stream = {
		.next_in = (Bytef *)(value + 76), .avail_in = bytes - 76,
		.next_out = buffer + 64, .avail_out = expanded,
		.zalloc = pclm10_zalloc, .zfree = pclm10_zfree,
	};
	int status = inflateInit(&stream);
	if (status == Z_OK) {
		status = inflate(&stream, Z_FINISH);
		int complete = status == Z_STREAM_END && stream.total_out == expanded &&
		    stream.total_in == bytes - 76;
		int end_status = inflateEnd(&stream);
		if (complete && end_status == Z_OK) status = Z_OK;
		else if (status != Z_MEM_ERROR) status = Z_DATA_ERROR;
	}
	if (status != Z_OK) {
		kfree_data(buffer, expanded + 64);
		return status == Z_MEM_ERROR ? ENOMEM : EINVAL;
	}
	*file = buffer;
	*allocation = buffer;
	*size = expanded;
	return 0;
}

static int
pclm10_commit_bootfiles(const unsigned char *const *files, const unsigned *sizes,
    unsigned nfiles, unsigned count)
{
	unsigned char zero[32] = {0};
	if (files[nfiles - 1] && (!files[0] || !files[1] || !files[3])) return EINVAL;
	if (files[9] && !files[8]) return EINVAL;
	/* Optional slots do not change legacy ADTs; each new job requires its program and cache. */
	if ((files[nfiles - 4] || files[nfiles - 3]) &&
	    (!files[nfiles - 4] || !files[nfiles - 3] || !files[nfiles - 1])) return EINVAL;
	if (files[nfiles - 2] && (!files[1] || !files[nfiles - 1])) return EINVAL;
	if ((files[4] || files[5] || files[6] || files[7]) &&
	    (!files[4] || !files[5] || !files[6] || !files[7])) return EINVAL;
	if ((files[nfiles - 6] || files[nfiles - 5]) &&
	    (!files[nfiles - 6] || !files[nfiles - 5] || !files[nfiles - 1])) return EINVAL;
	if ((files[nfiles - 8] || files[nfiles - 7]) && !files[nfiles - 1]) return EINVAL;
	/* Check all current files before making any changes, including the launchd cache. */
	for (unsigned i = 0; i < nfiles; i++) {
		if (!files[i]) continue;
		unsigned char actual[32];
		int error = pclm10_file_digest(pclm10_bootfiles[i].path, actual);
		if (error == ENOENT && !memcmp(files[i], zero, 32)) continue;
		if (error) return error;
		if (memcmp(actual, files[i], 32) && memcmp(actual, files[i] + 32, 32)) return EBUSY;
	}
	int firmware = 0;
	for (unsigned i = 10; i + 9 < nfiles; i++)
		if (files[i]) firmware = 1;
	const struct { const char *path; int mode, needed; } directories[] = {
		{"/private/var/local", 0755, 1}, {"/private/var/local/bin", 0755, 1},
		{"/private/var/local/lib", 0755, files[nfiles - 8] != NULL},
		{"/System/Library/Extensions/SweetMetal2.bundle", 0755, files[4] != NULL},
		{"/System/Library/Extensions/SweetMetal2.bundle/_CodeSignature", 0755, files[4] != NULL},
		{"/private/var/local/fw", 0755, firmware},
		{"/private/var/local/fw/modem", 0755, firmware},
		{"/private/var/local/fw/qca", 0755, firmware},
		{"/private/var/local/fw/rmtfs", 0700, firmware},
	};
	for (unsigned i = 0; i < sizeof(directories) / sizeof(directories[0]); i++) {
		if (!directories[i].needed) continue;
		struct vnode_attr va;
		VATTR_INIT(&va);
		VATTR_SET(&va, va_type, VDIR);
		VATTR_SET(&va, va_mode, directories[i].mode);
		VATTR_SET(&va, va_uid, 0);
		VATTR_SET(&va, va_gid, 0);
		int error = mkdir1at(vfs_context_kernel(), CAST_USER_ADDR_T(directories[i].path), &va, AT_FDCWD, UIO_SYSSPACE);
		if (error && error != EEXIST) return error;
		vnode_t vp = NULLVP;
		error = vnode_open(directories[i].path, FREAD | O_DIRECTORY | O_NOFOLLOW, 0, 0, &vp, vfs_context_kernel());
		if (error) return error;
		VATTR_INIT(&va);
		VATTR_WANTED(&va, va_uid);
		VATTR_WANTED(&va, va_mode);
		error = vnode_getattr(vp, &va, vfs_context_kernel());
		if (!error && (vnode_vtype(vp) != VDIR || va.va_uid != 0 || (va.va_mode & 0022))) error = EPERM;
		vnode_close(vp, FREAD, vfs_context_kernel());
		if (error) return error;
	}
	for (unsigned i = 0; i < nfiles; i++) {
		if (!files[i]) continue;
		unsigned char actual[32];
		int error = pclm10_file_digest(pclm10_bootfiles[i].path, actual);
		if (!error && !memcmp(actual, files[i] + 32, 32)) continue;
		error = pclm10_bootfile_write(pclm10_bootfiles[i].path, files[i] + 64, sizes[i], pclm10_bootfiles[i].mode);
		printf("PCLM10 INSTALL: %s bytes=%u result=%d\n", pclm10_bootfiles[i].path, sizes[i], error);
		if (error) return error;
	}
	(void)sync_internal();
	printf("PCLM10 INSTALL: COMMITTED %u files; calibration/GPT untouched\n", count);
	return 0;
}

int pclm10_install_bootfiles(void);
int
pclm10_install_bootfiles(void)
{
	int enabled = 0;
	if (!PE_parse_boot_argn("pclm10-install", &enabled, sizeof(enabled)) || enabled != 1) return 0;
	DTEntry chosen;
	if (SecureDTLookupEntry(NULL, "/chosen", &chosen) != kSuccess) return ENOENT;
	const unsigned char *files[sizeof(pclm10_bootfiles) / sizeof(pclm10_bootfiles[0])] = {0};
	unsigned char *allocated[sizeof(files) / sizeof(files[0])] = {0};
	unsigned sizes[sizeof(files) / sizeof(files[0])] = {0};
	unsigned total = 0, count = 0;
	int error = 0;
	for (unsigned i = 0; i < sizeof(files) / sizeof(files[0]); i++) {
		const void *value = NULL;
		unsigned bytes = 0;
		if (SecureDTGetProperty(chosen, pclm10_bootfiles[i].property, &value, &bytes) != kSuccess) continue;
		printf("PCLM10 INSTALL: preparing %s bytes=%u\n", pclm10_bootfiles[i].property, bytes);
		/* Bound both raw and inflated new optional payloads before allocation. */
		unsigned remaining = 48 * 1024 * 1024 - total;
		unsigned nfiles = sizeof(files) / sizeof(files[0]);
		if (i == nfiles - 6 || i == nfiles - 4) remaining = MIN(remaining, 128 * 1024 + 64);
		if (i == nfiles - 5 || i == nfiles - 3 || i == nfiles - 2) remaining = MIN(remaining, 8192 + 64);
		if (i == nfiles - 8) remaining = MIN(remaining, 256 * 1024 + 64);
		if (i == nfiles - 7) remaining = MIN(remaining, 128 * 1024 + 64);
		error = pclm10_bootfile_expand(value, bytes, remaining,
		    &files[i], &sizes[i], &allocated[i]);
		if (error) break;
		total += sizes[i] + 64;
		count++;
		unsigned char actual[32];
		SHA256_CTX hash;
		SHA256_Init(&hash);
		SHA256_Update(&hash, files[i] + 64, sizes[i]);
		SHA256_Final(actual, &hash);
		if (memcmp(actual, files[i] + 32, 32)) { error = EINVAL; break; }
	}
	if (!error) error = count ? pclm10_commit_bootfiles(files, sizes,
	    sizeof(files) / sizeof(files[0]), count) : ENOENT;
	for (unsigned i = 0; i < sizeof(files) / sizeof(files[0]); i++) {
		if (allocated[i]) kfree_data(allocated[i], sizes[i] + 64);
	}
	return error;
}
#endif
