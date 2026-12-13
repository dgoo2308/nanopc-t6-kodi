# Mesa 25.0.7 panfrost: tiled->linear texture conversion overflows the BO (2026-09-12)

Symptom on the NanoPC-T6 / Mali-G610 (panthor) box: any SOFTWARE-decoded video rendered by
Kodi's LinuxRendererGLES (XviD/MPEG-4, VC-1, raw, ...) shows flashing/moving junk in the bottom
2-6 source rows, and Kodi periodically dies with SIGSEGV in memcpy <- util_copy_rect <-
u_default_texture_subdata / panfrost_ptr_unmap <- CLinuxRendererGLES::LoadPlane (glTexSubImage2D).
Hardware-decoded video (DRMPRIME, direct-to-plane) is never affected.

Root cause (src/gallium/drivers/panfrost/pan_resource.c, panfrost_ptr_unmap, CPU-staging path):
after LAYOUT_CONVERT_THRESHOLD (8) full-texture overwrites panfrost converts a streamed texture
from 16x16 u-interleaved tiled to linear layout, re-runs panfrost_resource_setup() for LINEAR and
copies the frame into the EXISTING BO, guarded only by
`assert(layout.data_size <= panfrost_bo_size(bo))` which is compiled out in release builds.
Linear row stride is padded to 64 bytes (720 -> 768) while tiling only pads height to 16, so for
e.g. 720x302 the linear image (768*302) is larger than the tiled image (45*19 tiles*256) the BO was
sized for -> the copy runs past the BO (junk in the last rows; SIGSEGV when the next page is
unmapped). Widths that are multiples of 64 (960/1280/1920) do not pad and are unaffected.
Reproduced standalone (`texsub_repro2.c` in this session's notes: rotating GL_LUMINANCE 720x302
textures, upload+draw per frame -> first corrupt frame = 8th upload of a texture). Present unchanged
in upstream mesa main / 25.1 / 25.3 (checked 2026-09-12).

Fix: when the linear layout does not fit the BO, switch the layout back to tiled and store tiled
(the explicit-modifier setup also marks the modifier constant, so the conversion is not retried).
Apply to the mesa tree at /home/pi/src/mesa-stack/mesa (git tag mesa-25.0.7) with `git apply`,
then `ninja -C build && ninja -C build install` (prefix /usr/local, libdir lib/aarch64-linux-gnu).
