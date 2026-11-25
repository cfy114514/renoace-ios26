/* SPDX-License-Identifier: MIT */
#ifndef PCLM10_ADRENO_ABI_H
#define PCLM10_ADRENO_ABI_H
#include "../../../references/ios-flame/phone/turnip/NativeAdrenoABI.h"

/* Optional declarations from Adreno740@6fa7bae2. The SWEET kernel returns Unsupported.
 * shortcut: no GPU priority scheduling or notes; replace with the shared ABI when the kernel implements them. */
enum {
    NativeAdrenoMethodSetPriority = 17,
    NativeAdrenoMethodNote = 18,
    NativeAdrenoParamsOwnedCoherent = 2,
    NativeAdrenoNoteWords = 30
};
struct NativeAdrenoAbiPriority {
    uint32_t foreground, background;
};
struct NativeAdrenoAbiNote {
    uint32_t kind, count, words[NativeAdrenoNoteWords];
};
static_assert(NativeAdrenoAbiVersion == 1 && NativeAdrenoAbiMaxBuffers == 16, "SWEET wire ABI");
static_assert(sizeof(NativeAdrenoAbiSubmit) == 416, "SWEET submission layout");
static_assert(sizeof(NativeAdrenoAbiPriority) == 8 && sizeof(NativeAdrenoAbiNote) == 128, "optional wire records");

/* Optional IOSurface writer protocol; advertised explicitly by Query.flags.
 * Records fit the existing tunnel. No v1 record layout changes. */
enum {
    NativeAdrenoParamsSurfaceWriter = 4,
    NativeAdrenoMethodSurfaceWriterBegin = 19,
    NativeAdrenoMethodSurfaceWriterEnd = 20,
    NativeAdrenoWriterComplete = 2,
    NativeAdrenoWriterFailed = 3,
    NativeAdrenoWriterCancel = 4
};
struct NativeAdrenoAbiSurfaceWriterBegin {
    uint32_t port, reserved; /* send right in the calling task, not a reusable SID */
};
struct NativeAdrenoAbiSurfaceWriterReply { uint64_t token; };
struct NativeAdrenoAbiSurfaceWriterEnd {
    uint64_t token;
    uint32_t phase, reserved;
};
static_assert(sizeof(NativeAdrenoAbiSurfaceWriterBegin) == 8, "writer begin layout");
static_assert(sizeof(NativeAdrenoAbiSurfaceWriterEnd) == 16, "writer end layout");
#endif
