# Rebuild the box from upstream sources

Verified against the live box 2026-12-13 (kernel `6.19.0-vepu580-dbg+`). Every patch in
`docs/patches/` was checked by applying it to its upstream base and comparing with the box's
source tree. The results are in "Verification" at the bottom. Exact upstream commits:
[`patches/SOURCES.md`](patches/SOURCES.md). Box config files: [`../system/`](../system/README.md).

Build on the box itself (aarch64, gcc 11.4, Ubuntu 22.04 jammy) with **`-j4`**. The board has
3.8 GB RAM and `-j8` thrashes it. Stop Kodi during big builds.

## 0. Base system
- FriendlyElec Ubuntu 22.04 image (p8 rootfs) with the **overlay root**: lower = p8, upper = p9
  `root/`, work = p9 `work/`. The initramfs (p6) assembles it when the cmdline carries `data=/dev/mmcblk0p9`.
  `/home` = NVMe (fstab, `nofail`).
- apt mirror `ports.ubuntu.com`. Build deps: meson ≥1.4 (pip, `/usr/local/bin/meson`), ninja,
  cmake, nasm, libudev-dev, libdav1d-dev, libdrm deps, Kodi's documented deps.

## 1. Kernel `6.19.0-vepu580+` / `-dbg+`
1. Base: chewitt/linux tarball `05f7e89ab9` + LibreELEC `7374d38131`
   `packages/linux/patches/rockchip/*.patch` (187, sorted, `patch -p1`). See `patches/SOURCES.md`.
2. Our series on top: `git am patches/kernel-vepu580/0001…0007`:
   VEPU580 driver (rcawston v3), buffer-size fix, `max_cores`, `qos_priority`,
   session pinning per core, busy counters (v4l2-mem2mem debugfs + rkvenc `load_stats`), per-core session pids.
3. Config: `patches/kernel-vepu580/config-6.19.0-vepu580` (or `-dbg`, which adds netconsole and
   lockup/hung-task detectors). `make O=out-… olddefconfig Image modules dtbs`.
4. `make headers_install INSTALL_HDR_PATH=…/hdr-install`: **ffmpeg must be configured against these
   6.19 UAPI headers**. With jammy's 5.15 headers the HEVC v4l2request hwaccel is silently disabled.
5. Install: `modules_install`, then flash p5 (`mkkrnlimg Image → KRNL`) and p6 (initramfs with
   `overlay-<release>.ko`). The script is [`scripts/deploy-dbg-kernel.sh`](scripts/deploy-dbg-kernel.sh) and does backups, size checks and read-back.
   - The initramfs is the BSP ramdisk plus our `scripts/local` (`../system/boot/initramfs-scripts-local`).
     Pack it as an **uncompressed** newc cpio, because mainline lacks `RD_GZIP`. It also needs an `insmod → kmod` symlink.
6. Device tree (p4): `../system/boot/rk3588-nanopc-t6-6.19-live.dts` → `dtc` →
   replace the `rk3588-nanopi6-rev01.dtb` entry in the BSP resource image, updating its SHA1
   (`patches/coherent-pool/build-resource-6.19-coherent-pool.py`; SRC = BSP p4 `partition-backups-2026-06-14/
   mmcblk2p4.img`). Bootargs live in this DTS: `… data=/dev/mmcblk0p9 cma=1024M coherent_pool=2M`.
7. Out-of-tree **RGA3** (`rga3.ko`, both cores): vendor `rockchip-linux/kernel` `develop-6.1`
   `77168c8d`, folder `drivers/video/rockchip/rga3` + `patches/rga3-vendor-77168c8d-to-6.19-full-port.patch`
   (6.19 port, fault handler dropped, 10-bit stride fix, `/proc/rkrga/load`).
   Build with `make -C <kernel out> M=<dir> modules` **per kernel release** → `/lib/modules/<rel>/extra/`, then `depmod`.
8. Mali firmware: `mali_csffw.bin` → `/lib/firmware/arm/mali/arch10.8/` (sha256 in SOURCES.md).

## 2. Graphics: libdrm 2.4.124 + Mesa 25.0.7 → `/usr/local`
Both are needed: panthor (the mainline Mali G610 driver) requires Mesa ≥ 24.2 and libdrm ≥ 2.4.119.
Nothing for jammy/arm64 ships them.
- **libdrm** tag `libdrm-2.4.124`: `meson setup build -Dbuildtype=release -Dprefix=/usr/local
  -Dintel=disabled -Dradeon=disabled -Damdgpu=disabled -Dnouveau=disabled -Dvmwgfx=disabled
  -Domap=disabled -Dexynos=disabled -Dfreedreno=disabled -Dtegra=disabled -Dvc4=disabled
  -Detnaviv=disabled -Dcairo-tests=disabled -Dman-pages=disabled -Dvalgrind=disabled -Dtests=false`
- **Mesa** tag `mesa-25.0.7` + `patches/mesa-25.0.7-panfrost-linear-convert-bo-overflow.patch`
  (otherwise software-decoded video shows junk rows and Kodi can crash):
  `meson setup build -Dbuildtype=release -Dprefix=/usr/local -Dlibdir=lib/aarch64-linux-gnu
  -Dgallium-drivers=panfrost -Dvulkan-drivers= -Dplatforms= -Dglx=disabled -Degl=enabled -Dgbm=enabled
  -Dgles2=enabled -Dopengl=true -Dllvm=disabled -Dvideo-codecs= -Dgallium-va=disabled -Dgallium-vdpau=disabled`
- Disable the image's panfork Mesa: rename `/etc/ld.so.conf.d/0-panfrost.conf` → `.disabled-mesaswap`, `ldconfig`.
  Check: Kodi's log says `GL_RENDERER = Mali-G610 (Panfrost)`, `OpenGL ES 3.1 Mesa 25.0.7`.

## 3. ffmpeg: ONE build for Kodi and kodi-stream → `/opt/ffmpeg-unified`
Since 2026-12-13 the box has a single ffmpeg. It is ffmpeg-rockchip `8.1` `f66f2f8046` +
`patches/ffmpeg-unified/0001…0016`:
- LibreELEC `libreelec`, `v4l2-request`, `v4l2-drmprime`, `detlev` (conflicts resolved) and `postproc` (0016:
  brings back libpostproc, which FFmpeg 8 removed and Kodi needs);
- a configure fix, NV15 reporting, and `-hwaccel_device /dev/mediaN` decoder selection.

It provides:
- `libav*.so.62`, `libpostproc.so.59`: the exact versions Kodi master pins in `FindFFMPEG.cmake`;
- v4l2request HW decode (Kodi and streams), `h264_rkmpp`/`hevc_rkmpp` encoders (VEPU580), `scale_rkrga`
  (RGA3), `libx264` (software encodes), the HLS muxer.

Build script: [`scripts/build-ffmpeg-unified.sh`](scripts/build-ffmpeg-unified.sh) (configure + `make -j4`,
`make install` as root). Configure:
```
--prefix=/opt/ffmpeg-unified --enable-shared --disable-static --enable-gpl --enable-version3
--enable-libdrm --enable-libudev --enable-libdav1d --enable-postproc --enable-libx264
--enable-rkmpp --enable-rkrga --enable-v4l2-request --disable-v4l2_m2m
--extra-cflags=-I<kernel>/hdr-install/include
--extra-ldflags='-Wl,-rpath,/opt/ffmpeg-unified/lib:/opt/rkmpp/lib'
```
Needs `libx264-dev` (apt) and `PKG_CONFIG_PATH=/opt/rkmpp/lib/pkgconfig`. `--disable-v4l2_m2m` stops Kodi
from picking the stateful `hevc_v4l2m2m` wrapper.

The system loader finds it through [`/etc/ld.so.conf.d/00-ffmpeg-unified.conf`](../system/etc/ld.so.conf.d/00-ffmpeg-unified.conf)
(`/opt/ffmpeg-unified/lib`, then `ldconfig`). `/usr/local/bin/ffmpeg` and `ffprobe` are symlinks to it. No
other `libav*.so.62` may exist on the system.

Not carried over from the old mainline build: LibreELEC's `vf-deinterlace-v4l2m2m` filter (Kodi doesn't use
it). Kodi first tries the `*_rkmpp` decoders that are now in the library for codecs without a V4L2 decoder
(e.g. MPEG-4/XviD). They can't open on this kernel (no vendor decoder), so Kodi falls back to software as
before.

**History:** until 2026-12-13 there were four:
- mainline 8.1 tarball + LibreELEC patches in `/usr/local` (Kodi);
- `/opt/ffmpeg-unified` (HW transcode);
- `/opt/ffmpeg-rkmpp` (remux / older encoder chain);
- the apt ffmpeg 6.0.1 `/usr/bin/ffmpeg` (libx264).

The old `/usr/local` files are parked on the box in `/home/pi/usrlocal-ffmpeg-retired-20261213.todelete/`
(`RESTORE.sh` puts them back with the old Kodi binary).

**MPP** (`/opt/rkmpp`, encoder userspace for VEPU580): nyanmisaka/mpp `develop` `437bfbe`, unmodified:
`cmake .. -DCMAKE_INSTALL_PREFIX=/opt/rkmpp -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON -DBUILD_TEST=ON -DBUILD_TEST_DEMO=ON`.
**librga** comes from apt: `librga2` + `librga-dev` 2.2.0 (`git20231208.a9fc19e6`, liujianfeng1994 rockchip-multimedia PPA). ffmpeg-rockchip links it for `scale_rkrga`.

## 4. Kodi → `/usr/local/lib/kodi/kodi-gbm`
xbmc/xbmc master `ecd0b7797b` + `patches/kodi/0001` (sync GUI commits) + `patches/kodi/0002`
(DRMPRIME: `extra_hw_frames = 6`, reopen on Reset, SW fallback for codecs without a HW decoder).
Build script [`scripts/build-kodi-unified.sh`](scripts/build-kodi-unified.sh) (build dir `build-22-unified`):
```
PKG_CONFIG_PATH=/opt/ffmpeg-unified/lib/pkgconfig:/opt/rkmpp/lib/pkgconfig \
cmake ../kodi-22 -DCMAKE_BUILD_TYPE=Release -DCORE_PLATFORM_NAME=gbm -DAPP_RENDER_SYSTEM=gles \
  -DCMAKE_INSTALL_PREFIX=/usr/local -DCMAKE_PREFIX_PATH=/opt/ffmpeg-unified \
  -DENABLE_INTERNAL_EXIV2=ON -DENABLE_INTERNAL_FMT=ON -DENABLE_INTERNAL_NLOHMANNJSON=ON
make -j4     # then as root: cp kodi-gbm /usr/local/lib/kodi/kodi-gbm (or make install)
```
Compile against the unified **headers**: ffmpeg-rockchip adds pixel formats, so a binary built against
another 8.1 tree must not be run on these libraries. The binary gets no RUNPATH to `/opt/ffmpeg-unified`;
it finds the libraries through the `ld.so.conf.d` entry. **libcec** 7.1.1: Pulse-Eight `c7c4c82`, plain cmake
build to `/usr/local` (hold the apt `libcec6`/`libcec-dev` packages).

## 5. Config and services
Copy `../system/` into place (see its README), then `systemctl enable` the units. The app services:
- `services/hw-status/` → `/opt/hw-status` (status page, Kodi overlay add-on, nginx snippet)
- [kodi-stream](https://github.com/dgoo2308/kodi-stream) → `/opt/kodi-stream` (streaming app, own repo, own runbook)
- Kodi: `guisettings.xml` essentials: `videoplayer.useprimedecoder=true`, `useprimerenderer=0` (direct to
  plane, required for 4K), `videoscreen.screenmode=0384002160060.00000pstd`, `limitguisize=0`,
  `adjustrefreshrate=2`, audio device ALSA HDMI (PulseAudio/PipeWire user services masked).
  Set these with Kodi **stopped**, never by toggling display settings live.

## Verification (2026-12-13)
| Part | Check | Result |
|---|---|---|
| Kernel | base `f2db1ae62` + `0001…0006` vs box tree `HEAD` | identical source. Only difference: `patches/vepu580-rcawston/` (rcawston's original files kept in the tree, not built) |
| Kernel config | repo configs vs `out-vepu580{,-dbg}/.config` and running `/proc/config.gz` | identical |
| RGA3 | vendor `77168c8d` + full-port patch vs `/home/pi/src/rga3-stats` | identical; running `rga3.ko` = this build |
| Device tree | p4 on eMMC vs staged image built from the DTS | identical (sha256) |
| ffmpeg (the one build) | `f66f2f8046` + `0001…0016` vs box tree `HEAD` `ac8fb1cd3c` | identical (0016 exported from the tree) |
| MPP, libdrm, libcec | `git status` | clean upstream commits |
| Mesa | `mesa-25.0.7` + our patch vs box tree | identical; installed `libgallium-25.0.7.so` = build |
| Kodi | `ecd0b7797b` + 0001 + 0002 vs box tree | identical; installed binary = `build-22-unified/kodi-gbm` (md5 `b5baab27…`), maps only `/opt/ffmpeg-unified` libs |
| One-ffmpeg playback | Kodi: 4K HEVC 10-bit (rkvdec, NV15 plane, real time, 0 drops), 1080p H.264 + subtitles (VPU121), XviD (SW), seeks. kodi-stream: HW transcode 4K→720p and 1080p→720p, x264 (XviD), remux | all OK, 0 kernel codec errors |

## Other ways to get a player (decided against for this box)
**LibreELEC** ships the same decode stack (it is where our ffmpeg patches and kernel come from) as a
maintained, read-only appliance. It suits a **pure player**. It is the wrong choice here, because this box is
also the server (Transmission, PostgreSQL, Outline, frpc, kodi-stream, VEPU580/RGA3 streaming), and
LibreELEC has neither our encoder/RGA3 drivers nor apt.
