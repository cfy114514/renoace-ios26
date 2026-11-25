/* Included in the prepared wland.c in place of its original slurp(). */
#include <errno.h>
#define PCLM10_FW_PART_BYTES (12u * 1024 * 1024)

static uint8_t *slurp(const char *path, size_t *len)
{
	FILE *files[3] = {0};
	size_t sizes[3] = {0}, total = 0;
	unsigned count = 1;
	uint8_t *data = NULL;
	*len = 0;
	files[0] = fopen(path, "rb");
	if (!files[0]) {
		if (errno != ENOENT || strcmp(path, FW_DIR "/modem.b24"))
			return NULL;
		count = 3;
		for (unsigned i = 0; i < count; i++) {
			char part[256];
			int n = snprintf(part, sizeof(part), "%s.part%u", path, i);
			if (n < 0 || (size_t)n >= sizeof(part))
				goto done;
			files[i] = fopen(part, "rb");
			if (!files[i])
				goto done;
		}
	}
	for (unsigned i = 0; i < count; i++) {
		if (fseek(files[i], 0, SEEK_END))
			goto done;
		long size = ftell(files[i]);
		if (size <= 0 || (unsigned long)size > 48u * 1024 * 1024 - total ||
		    (count == 3 && ((unsigned long)size > PCLM10_FW_PART_BYTES ||
		    (i < 2 && (unsigned long)size != PCLM10_FW_PART_BYTES))))
			goto done;
		sizes[i] = (size_t)size;
		total += sizes[i];
		if (fseek(files[i], 0, SEEK_SET))
			goto done;
	}
	/* pm_wr reads words; odd-length signed firmware needs three zero padding bytes. */
	data = calloc(1, total + 3);
	if (!data)
		goto done;
	for (unsigned i = 0, offset = 0; i < count; i++) {
		if (fread(data + offset, 1, sizes[i], files[i]) != sizes[i]) {
			free(data);
			data = NULL;
			goto done;
		}
		offset += (unsigned)sizes[i];
	}
	*len = total;
done:
	for (unsigned i = 0; i < count; i++)
		if (files[i])
			fclose(files[i]);
	return data;
}
