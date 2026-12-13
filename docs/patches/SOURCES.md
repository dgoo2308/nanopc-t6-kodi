# Source revisions: exact commit of every tree the box was built from

Collected from the box on 2026-12-13 (`git rev-parse HEAD`, `git status` in each tree). "Local
changes" means uncommitted working-tree edits; the matching diff is in this folder (see `README.md`).

| Component | Upstream | Commit (full) | Branch / tag | Commit date | Box path | Local changes |
|---|---|---|---|---|---|---|
| Kodi | https://github.com/xbmc/xbmc.git | `718914024eab69cb88818b496a83a2352b6e65a6` (= master `ecd0b7797be2118886506d822597220eae40a1a4` + our `kodi/0001`) | `fix/egl-async-sync` (`known-good-20260517-1-g718914024e`) | 2026-05-25 | `/home/pi/kodi-build/kodi-22` (built in `build-22-unified` against `/opt/ffmpeg-unified`) | 2 files → `kodi/0002-…UNCOMMITTED.diff` |
| Kernel (running) | local tree on top of the base below | `b261d539b9d9` (= base + `kernel-vepu580/0001…0007`; the tree also has `7e3ed64e2`, rcawston's original files under `patches/`, not built) | `feat/vepu580-hevc-encoder` | 2026-12-13 | `/home/pi/kodi-build/linux-vepu580` (worktree, out dirs `out-vepu580`, `out-vepu580-dbg`) | clean |
| Kernel base | https://github.com/chewitt/linux (tarball of `05f7e89ab9731565d8a62e3b5d1ec206485eeb0b`, "6.19.0") + the 187 LibreELEC `packages/linux/patches/rockchip/` patches; local git snapshot `f2db1ae62539e29fc45d1fb370655d66a2e3b837` | `05f7e89ab9…` + LibreELEC `7374d38131` | `main` (local) | 2026-09-12 (snapshot) | `/home/pi/kodi-build/linux-rockchip-hdr` | clean |
| ffmpeg-rockchip (base of the one build; `/opt/ffmpeg-rkmpp` retired 2026-12-13) | https://github.com/nyanmisaka/ffmpeg-rockchip.git | `f66f2f804627e4464c2d1b10181772b5437bb991` | `8.1` | 2026-04-23 | `/home/pi/src/ffmpeg-rockchip` | clean |
| ffmpeg-unified (`/opt/ffmpeg-unified`, the ONLY ffmpeg: Kodi + kodi-stream) | worktree of ffmpeg-rockchip above | `ac8fb1cd3c` (= `f66f2f8046` + `ffmpeg-unified/0001…0016`) | `unified-v4l2-rkrga` | 2026-12-13 | `/home/pi/src/ffmpeg-unified` | clean |
| ffmpeg mainline 8.1 (RETIRED 2026-12-13; was Kodi's `/usr/local/lib/libav*.so.62`) | https://ffmpeg.org/releases/ffmpeg-8.1.tar.xz (tarball, not git) | sha256 `b072aed6871998cce9b36e7774033105ca29e33632be5b6347f3206898e0756a` | release 8.1 | – | `/home/pi/src/v4l2-ffmpeg/ffmpeg-8.1` | + 6 LibreELEC patches (next row) |
| LibreELEC.tv (source of the ffmpeg patches) | https://github.com/LibreELEC/LibreELEC.tv.git | `7374d38131eef0f8209f29cf5a7ace6d5fb71a53` | `master` | 2026-05-16 | `/home/pi/kodi-build/hdr-staging/LibreELEC.tv` | clean |
| MPP (`/opt/rkmpp`) | https://github.com/nyanmisaka/mpp.git | `437bfbeb9567cca9cd9080e3f6954aa9d6a94f18` | `develop` | 2025-11-10 | `/home/pi/src/mpp` | experiment diff, **not** in the installed build |
| Mesa (`/usr/local`) | https://gitlab.freedesktop.org/mesa/mesa | `742a20f48c59e8649533c84c4d49dd95b403f5da` | tag `mesa-25.0.7` | 2025-05-28 | `/home/pi/src/mesa-stack/mesa` | panfrost fix → `mesa-25.0.7-panfrost-linear-convert-bo-overflow.patch` |
| libdrm (`/usr/local`) | https://gitlab.freedesktop.org/mesa/drm | `38ec7dbd4df3141441afafe5ac62dfc9df36a77e` | tag `libdrm-2.4.124` | 2024-12-04 | `/home/pi/src/mesa-stack/libdrm` | clean |
| libcec (`/usr/local`, 7.1.1) | https://github.com/Pulse-Eight/libcec.git | `c7c4c82dc171c49decfbfe5d2959706d3e2ea47c` | `master` | 2026-03-10 | `/root/build/libcec` | clean |

## Non-git inputs

| Input | Identity | Notes |
|---|---|---|
| rcawston VEPU580 series (source of `kernel-vepu580/0001`) | repo `rcawston/rockchip-rk3588-mainline-patches`, tree `e13a311d8ee5e8ed92ec3d4a57c21f766c61d660`, file `0001-rockchip-rk3588-vepu580-encoder-support-v3.patch` blob `00a42f93a7e189f44c2a50f5d1cb16f57c0dd47f` (121075 bytes) | applied as-is, then our fixes 0002/0003 |
| LibreELEC ffmpeg patches | `packages/multimedia/ffmpeg/patches/{postproc,libreelec,v4l2-request,detlev,v4l2-drmprime,vf-deinterlace-v4l2m2m}` at the LibreELEC commit above (`rpi` not used) | `package.mk` pins `PKG_VERSION="8.1"`, `PKG_SHA256` = the tarball sha256 above (matches) |
| Mali CSF firmware | `/lib/firmware/arm/mali/arch10.8/mali_csffw.bin` sha256 `ad91511a77fa110af46a2a29cad9e225524d9cfa9fe35bdce96606d354e607de` | copied from the FriendlyElec image's `/usr/lib/firmware/mali_csffw.bin` |
| RGA3 vendor driver source | https://github.com/rockchip-linux/kernel branch `develop-6.1` commit `77168c8d5ab82399f65a80e9f807b50ba37cf483` (2026-07-29), sparse checkout of `drivers/video/rockchip/rga3` at `/home/pi/src/rga-vendor-77168c8d` | our module tree `/home/pi/src/rga3-stats` = this + `rga3-vendor-77168c8d-to-6.19-full-port.patch` (verified) |
| Kernel source tarball | `/home/pi/kodi-build/hdr-staging/chewitt-linux-6.19.0.tar.gz` sha256 `9e2cf7d100fba5c8a8d4f68f8a4926e8ae2a9d47ed6506a8796a19b1fb103b09` (= `git get-tar-commit-id` `05f7e89ab9…`) | equals LibreELEC `packages/linux/package.mk` `rockchip)` `PKG_SHA256`, URL `https://github.com/chewitt/linux/archive/05f7e89ab9731565d8a62e3b5d1ec206485eeb0b.tar.gz` |

## How the kernel base was traced (2026-12-13)
The baseline commit message says "Collabora rockchip-v6.19 + HDR patches"; that was wrong. Verified:
1. Extract `chewitt-linux-6.19.0.tar.gz` (commit `05f7e89ab9`, LibreELEC's pinned Rockchip kernel).
2. Apply `LibreELEC.tv/packages/linux/patches/rockchip/*.patch` in sorted order (`patch -p1`): 187 patches,
   0 failures. The last three are the `WIP-HDR` patches, hence "hdr".
3. `git diff HEAD` of `f2db1ae62` against that tree → **identical** apart from two local leftovers that
   are not source: the generated `hdr-install/` folder (`make headers_install`, used for the ffmpeg
   build) and a stray `dw-hdmi-qp.c.bak-tmdscap-20260526-205645` (the TMDS-cap experiment, reverted).

LibreELEC's `PKG_PATCH_DIRS` for Rockchip is `default rockchip`; the `default` set (ntfs, imon, i915,
pm-async) was **not** applied to our tree. None of them matter on this box.

To rebuild elsewhere: download the chewitt tarball above, apply the LibreELEC `rockchip` patches at
LibreELEC `7374d38131`, then `kernel-vepu580/0001…0004`, and use `kernel-vepu580/config-6.19.0-vepu580`.

## Remaining notes
- LibreELEC ffmpeg `package.mk`'s second `PKG_VERSION` (`272ffca8790f4a333d06d5ad0a7c503709f1735f`) is the
  **Amlogic** project's source (jc-kynesim/rpi-ffmpeg, branch `dev/8.1/rpi_import_1`). Not used here:
  Rockchip takes the default 8.1 release tarball, whose sha256 matches ours.
- The shell histories on the box (all users) hold none of these fetches; the sources were
  traced from the artifacts themselves (tar commit id, `.git` in the RGA checkout, LibreELEC pins).
