# Patches: everything the box runs that isn't upstream

These are exported from the source trees on the box (NVMe `/home/pi`). The trees themselves are not
pushed anywhere, so these files are what you need to rebuild from upstream sources.
- Each `BASE` file names the upstream commit its patches apply to. `SOURCES.md` lists the exact
  commit (upstream URL, branch/tag, date, local state) of every source tree the box was built from.
- `*-UNCOMMITTED.diff` files are working-tree changes on the box (`git diff`, apply with `git apply`).
  `*.patch` files are commits (apply with `git am`).

| Dir / file | Applies to | What | In use |
|---|---|---|---|
| `kodi/0001-…panfork.patch` | xbmc/xbmc master `ecd0b7797b` | GBM: synchronous GUI commits (`async = false`; the EGL fence storm on panfork) | built in, still harmless on Mesa 25 |
| `kodi/0002-DVDVideoCodecDRMPRIME-…UNCOMMITTED.diff` | same | DRMPRIME: `extra_hw_frames = 6` (V4L2 32-buffer limit), reopen-on-Reset, SW fallback for codecs without a HW decoder (the black-XviD fix) | ✅ `/usr/local/lib/kodi/kodi-gbm` |
| `kernel-vepu580/0001…0008` | linux-rockchip-hdr `f2db1ae62` (= chewitt/linux `05f7e89ab9` + LibreELEC rockchip patches) | VEPU580 encoder driver (rcawston v3), buffer-size fix, `max_cores`, `qos_priority`, one session per core (`pin_sessions`), busy counters for hw-status (v4l2-mem2mem debugfs, rkvenc `load_stats`), per-core `pids` in `load_stats` (0007), **dw-hdmi-qp CEC fix (0008)**: no CEC register access while `CEC_SWDISABLE` is set. Without it an HDMI hotplug while no CEC client held an address (e.g. Kodi starting) wrote `CEC_ADDR` into the disabled block → asynchronous SError → kernel panic | ✅ `6.19.0-vepu580+` and `-dbg+` |
| `kernel-vepu580/config-6.19.0-vepu580{,-dbg}` | – | kernel `.config` for both kernels (dbg = + netconsole, lockup/hung-task detectors) | ✅ dbg running |
| `rga3-vendor-77168c8d-to-6.19-full-port.patch` + `rga3-nodes-rk3588-6.19.dtsi` | vendor `rockchip-linux/kernel` `develop-6.1` `77168c8d`, folder `drivers/video/rockchip/rga3` (`patch -p1` inside it) | **the complete RGA3 module as built**: 6.19 port, fault handler dropped, 10-bit stride fix, `/proc/rkrga/load`. The older `rga3-vendor-6.19-drop-fault-handler.patch` and `rga3-10bit-stride-check-and-procfs.patch` are parts of it, kept for their explanations | ✅ `rga3.ko` (both kernels), p4 |
| `ffmpeg-unified/0001…0016` | nyanmisaka/ffmpeg-rockchip `8.1` `f66f2f8046` | the box's one ffmpeg (Kodi + kodi-stream), per patch below | ✅ `/opt/ffmpeg-unified` |
| `mesa-25.0.7-panfrost-linear-convert-bo-overflow.patch` | Mesa 25.0.7 | panfrost tiled→linear conversion overflowing the BO (SW video junk rows / SIGSEGV) | ✅ `/usr/local` libgallium |
| `mpp/mpp-task_cnt-1-EXPERIMENT-NOT-IN-USE.diff` | nyanmisaka/mpp develop `437bfbe` | forces a single encoder task slot. **Harmful** (0 → 158 smeared frames on an idle encode). Kept only as a record; the installed `/opt/rkmpp` is the unmodified build. | ❌ |

## ffmpeg-unified: what each patch solves
Base: ffmpeg-rockchip 8.1 (has the `rkmpp` encoders and `rkrga` filters). The LibreELEC patches come from
LibreELEC.tv `7374d38131` `packages/multimedia/ffmpeg/patches/`.

| Patch | Origin | Solves |
|---|---|---|
| 0001 libdav1d get_format | LibreELEC `libreelec` | AV1: lets Kodi try a HW decoder first and fall back to libdav1d cleanly |
| 0002 yuv2rgb logging | LibreELEC `libreelec` | removes swscale's "No accelerated colorspace conversion" warning, which floods Kodi's log |
| 0003 v4l2-request | LibreELEC `v4l2-request`, conflicts resolved | **the HW decoding itself**: V4L2 stateless decode (rkvdec HEVC/H.264/VP9, hantro/VPU121 H.264/MPEG-2, AV1) emitting DRM PRIME frames for Kodi's zero-copy video plane. Keeps both the rkmpp and v4l2request hwcontexts |
| 0004…0011 v4l2m2m DRM PRIME | LibreELEC `v4l2-drmprime` | stateful V4L2 decoders with DRM PRIME output. Carried with the series; not built here (`--disable-v4l2_m2m`) |
| 0012 detlev HEVC st_rps | LibreELEC `detlev` | fills the extended HEVC SPS reference-set controls (`EXT_SPS_ST_RPS`, `EXT_SPS_RPS`) that the RK3588 rkvdec driver uses for HEVC decoding |
| 0013 configure HWACCEL list | ours | merge conflict in configure's `HWACCEL_LIBRARY_LIST`: only `rkmpp` goes there, v4l2_request stays auto-detected (as in mainline + LibreELEC), so both get enabled |
| 0014 NV15 reporting | ours | 10-bit frames from rkvdec are reported as `NV15` (not `YUV420P10`), so RGA3 `scale_rkrga` can convert them: 10-bit HW streaming |
| 0015 `-hwaccel_device /dev/mediaN` | ours | upstream always takes the first capable decoder (VPU121 for H.264); this lets kodi-stream steer H.264 to rkvdec when VPU121 is busy |
| 0016 postproc | LibreELEC `postproc`, configure hunk rebased | restores libpostproc (removed in FFmpeg 8), which Kodi requires |

The device tree flashed to p4 is in `../../system/boot/` (decompiled). Every patch here was verified on 2026-12-13
by applying it to its base and comparing with the box tree (table in `../REPRODUCE-6.19-stack.md`).
