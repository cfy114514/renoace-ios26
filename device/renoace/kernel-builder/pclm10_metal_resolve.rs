// Resolve target bindings for the existing runtime; its render-pass validation remains authoritative.
#[repr(C)]
pub struct NmbPassResolve {
    pub texture: *mut NmbTexture,
    pub level: u64,
    pub slice: u64,
    pub depth_plane: u64,
    pub filter: u64,
}

#[repr(C)]
pub struct NmbRenderPassResolves {
    pub colors: [NmbPassResolve; 8],
    pub depth: NmbPassResolve,
    pub stencil: NmbPassResolve,
}

const _: () = assert!(std::mem::size_of::<NmbPassResolve>() == 40);
const _: () = assert!(std::mem::size_of::<NmbRenderPassResolves>() == 400);

fn pclm10_resolve_texture(a: &NmbPassResolve) -> Result<Option<Texture>, String> {
    if a.texture.is_null() { Ok(None) } else { Ok(Some(get(a.texture)?.0.clone())) }
}

fn pclm10_apply_resolves(pass: &mut RenderPassDescriptor, resolves: &NmbRenderPassResolves) -> Result<(), String> {
    for (slot, r) in pass.color_attachments.iter_mut().zip(resolves.colors.iter()) {
        slot.resolve_texture = pclm10_resolve_texture(r)?;
        slot.resolve_level = r.level;
        slot.resolve_slice = r.slice;
        slot.resolve_depth_plane = r.depth_plane;
    }
    let depth = &mut pass.depth_attachment;
    depth.resolve_texture = pclm10_resolve_texture(&resolves.depth)?;
    depth.resolve_level = resolves.depth.level;
    depth.resolve_slice = resolves.depth.slice;
    depth.resolve_depth_plane = resolves.depth.depth_plane;
    depth.depth_resolve_filter = metal2vulkan_runtime::MultisampleDepthResolveFilter::from_raw(
        resolves.depth.filter).map_err(e("depth resolve filter"))?;
    let stencil = &mut pass.stencil_attachment;
    stencil.resolve_texture = pclm10_resolve_texture(&resolves.stencil)?;
    stencil.resolve_level = resolves.stencil.level;
    stencil.resolve_slice = resolves.stencil.slice;
    stencil.resolve_depth_plane = resolves.stencil.depth_plane;
    stencil.stencil_resolve_filter = metal2vulkan_runtime::MultisampleStencilResolveFilter::from_raw(
        resolves.stencil.filter).map_err(e("stencil resolve filter"))?;
    Ok(())
}

#[unsafe(no_mangle)]
pub extern "C" fn nmb_render_encoder_new(command_buffer: *mut NmbCommandBuffer, descriptor: *const NmbRenderPassDescriptor)
                                         -> *mut NmbEncoder {
    nmb_render_encoder_new_with_resolves(command_buffer, descriptor, std::ptr::null())
}

#[repr(C)]
pub struct NmbIOSurfacePlane {
    pub offset: u64,
    pub bytes_per_row: u64,
    pub pixel_format: u32,
    pub plane: u32,
    pub width: u64,
    pub height: u64,
    pub alpha_offset: u64,
    pub alpha_bytes_per_row: u64,
}

#[unsafe(no_mangle)]
pub extern "C" fn nmb_texture_new_on_iosurface_plane(buffer: *mut NmbBuffer, descriptor: *const NmbTextureDescriptor,
                                                    layout: *const NmbIOSurfacePlane) -> *mut NmbTexture {
    guard(std::ptr::null_mut(), || {
        let descriptor = texture_descriptor(descriptor)?;
        let layout = get(layout)?;
        let mut plane = IoSurfacePlane::new(layout.offset, layout.bytes_per_row, true);
        if layout.alpha_bytes_per_row != 0 {
            // The runtime uses these facts for RGB10A8_2P_XR10's alpha plane too.
            plane = plane.with_ycbcr(metal2vulkan_runtime::IoSurfaceYCbCr::new(
                layout.pixel_format, u64::from(layout.plane), [layout.width, layout.height],
                layout.alpha_offset, layout.alpha_bytes_per_row));
        }
        let texture = get(buffer)?.0.new_texture_with_iosurface_plane(
            &descriptor, plane);
        Ok(boxed(NmbTexture(texture.map_err(e("texture over IOSurface plane"))?)))
    })
}
