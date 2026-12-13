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
| `kernel-vepu580/0001…0007` | linux-rockchip-hdr `f2db1ae62` (= chewitt/linux `05f7e89ab9` + LibreELEC rockchip patches) | VEPU580 encoder driver (rcawston v3), buffer-size fix, `max_cores`, `qos_priority`, one session per core (`pin_sessions`), busy counters for hw-status (v4l2-mem2mem debugfs, rkvenc `load_stats`), per-core `pids` in `load_stats` (0007, installed, active after reboot) | ✅ `6.19.0-vepu580+` and `-dbg+` |
| `kernel-vepu580/config-6.19.0-vepu580{,-dbg}` | – | kernel `.config` for both kernels (dbg = + netconsole, lockup/hung-task detectors) | ✅ dbg running |
| `rga3-vendor-77168c8d-to-6.19-full-port.patch` + `rga3-nodes-rk3588-6.19.dtsi` | vendor `rockchip-linux/kernel` `develop-6.1` `77168c8d`, folder `drivers/video/rockchip/rga3` (`patch -p1` inside it) | **the complete RGA3 module as built**: 6.19 port, fault handler dropped, 10-bit stride fix, `/proc/rkrga/load`. The older `rga3-vendor-6.19-drop-fault-handler.patch` and `rga3-10bit-stride-check-and-procfs.patch` are parts of it, kept for their explanations | ✅ `rga3.ko` (both kernels), p4 |
| `ffmpeg-unified/0001…0015` | nyanmisaka/ffmpeg-rockchip `8.1` `f66f2f8046` | the full series as committed in the box tree: LibreELEC libreelec/v4l2-request/v4l2-drmprime/detlev (conflicts resolved), configure fix, NV15 reporting, `-hwaccel_device /dev/mediaN` decoder selection. See `../nv15-bridge-unified-ffmpeg-2026-12-12.md` | ✅ `/opt/ffmpeg-unified` |
| `mesa-25.0.7-panfrost-linear-convert-bo-overflow.patch` | Mesa 25.0.7 | panfrost tiled→linear conversion overflowing the BO (SW video junk rows / SIGSEGV) | ✅ `/usr/local` libgallium |
| `mpp/mpp-task_cnt-1-EXPERIMENT-NOT-IN-USE.diff` | nyanmisaka/mpp develop `437bfbe` | forces a single encoder task slot. **Harmful** (0 → 158 smeared frames on an idle encode). Kept only as a record; the installed `/opt/rkmpp` is the unmodified build. | ❌ |

The mainline ffmpeg 8.1 that Kodi links against (`/usr/local/lib/libav*.so.62`) is the release tarball
plus the six LibreELEC patches (postproc, libreelec, v4l2-request, detlev, v4l2-drmprime,
vf-deinterlace-v4l2m2m). Those come from LibreELEC.tv and are not copied here; see
`../REPRODUCE-6.19-stack.md`.

The device tree flashed to p4 is in `../../system/boot/` (decompiled). Every patch here was verified on 2026-12-13
by applying it to its base and comparing with the box tree (table in `../REPRODUCE-6.19-stack.md`).
