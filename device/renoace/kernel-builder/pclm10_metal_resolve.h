/* Resolve targets extend the bridge through a new entry point, preserving its original C ABI. */
#ifndef PCLM10_METAL_RESOLVE_H
#define PCLM10_METAL_RESOLVE_H
#ifdef __cplusplus
extern "C" {
#endif
struct NmbPassResolve {
    NmbTexture *texture;
    uint64_t level, slice, depth_plane, filter;
};
struct NmbRenderPassResolves {
    struct NmbPassResolve colors[8], depth, stencil;
};
NmbEncoder *nmb_render_encoder_new_with_resolves(
    NmbCommandBuffer *, const struct NmbRenderPassDescriptor *, const struct NmbRenderPassResolves *);
/* Planar IOSurfaces use the runtime's plane rules; keep the original buffer ABI. */
struct NmbIOSurfacePlane {
    uint64_t offset, bytes_per_row;
    uint32_t pixel_format, plane;
    uint64_t width, height, alpha_offset, alpha_bytes_per_row;
};
NmbTexture *nmb_texture_new_on_iosurface_plane(
    NmbBuffer *, const struct NmbTextureDescriptor *, const struct NmbIOSurfacePlane *);
#ifdef __cplusplus
}
static_assert(sizeof(NmbPassResolve) == 40 && sizeof(NmbRenderPassResolves) == 400,
              "resolve bridge layout must match Rust");
static_assert(sizeof(NmbIOSurfacePlane) == 56, "surface plane layout must match Rust");
#endif
#endif
