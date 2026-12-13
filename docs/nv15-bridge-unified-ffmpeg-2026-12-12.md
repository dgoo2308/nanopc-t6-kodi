# NV15 bridge: one ffmpeg for HW decode → RGA3 → HW encode (2026-12-12)

**Result: WORKING.** A single ffmpeg binary now runs these stages, all in hardware:
1. HW-decodes 10-bit HEVC through mainline V4L2 (rkvdec, `v4l2request`) to NV15 DRM_PRIME.
2. Converts NV15 → NV12 and scales on **RGA3** (`scale_rkrga` via vendor `/dev/rga`).
3. Encodes with the VEPU580 (`h264_rkmpp`).

The output picture matches a pure software decode+scale (41.9 dB PSNR, visually identical).

Prerequisite: RGA3 core 0 + `rga3.ko` (see `rga3-10bit-convert-2026-12-12.md`). `/dev/rga` must
exist; after a reboot run `insmod /home/pi/migration-stage/rga3/rga3.ko` first.

## Why one binary

Before this, two builds split the pipeline:
- **Mainline ffmpeg 8.1 + LibreELEC patches** (`/usr/local`, also Kodi's libs): v4l2request decode.
- **ffmpeg-rockchip 8.1** (`/opt/ffmpeg-rkmpp`): rkmpp encoders + `*_rkrga` filters.

10-bit frames couldn't cross from one to the other:
- `hwdownload` of NV15 fails with EINVAL in the mainline build.
- A DRM_PRIME frame can't be piped between processes.

The owner's call: "we should not have 2 different ffmpeg builds, why not one?"

## The build: `/opt/ffmpeg-unified`

- **Tree:** git worktree `/home/pi/src/ffmpeg-unified`, branch `unified-v4l2-rkrga`, made from
  `/home/pi/src/ffmpeg-rockchip` at `f66f2f8046` (ffmpeg-rockchip 8.1). The live
  `/home/pi/src/ffmpeg-rockchip` checkout is untouched.
- **Patches on top (in order):**
  1. **LibreELEC `libreelec`:** applied clean.
  2. **LibreELEC `v4l2-request`** (52 files): 3-way. Three files had keep-both list conflicts where
     rkmpp and v4l2request both register a hw device type:
     - `libavutil/Makefile` (headers, OBJS, SKIPHEADERS);
     - `libavutil/hwcontext.h` (enum: `…RKMPP, …V4L2REQUEST`);
     - `libavutil/hwcontext.c` (table: each entry in its own `#if … #endif`).

     **Also `configure`:** git did NOT flag it, but it had a nested conflict in
     `HWACCEL_LIBRARY_LIST` that broke `./configure` ("eval: Syntax error: redirection
     unexpected"). Resolved to `rkmpp` only, because `v4l2_request` belongs in the autodetect list
     as in mainline+LibreELEC. **Always grep the tree for `<<<<<<<` after a 3-way apply.**
  3. **LibreELEC `v4l2-drmprime`:** `git am -3`, clean (stateful m2m; built with
     `--disable-v4l2_m2m` anyway).
  4. **LibreELEC `detlev`** (HEVC `sps_st_rps` control): `git am` couldn't build a fake ancestor, so
     it was applied with `patch -p1` (fuzz 2 on a hunk that only inserts a new function).
  5. **Ours:** `hwcontext_v4l2request.c` now reports `V4L2_PIX_FMT_NV15` as `AV_PIX_FMT_NV15`, which
     ffmpeg-rockchip has. It used to be `AV_PIX_FMT_YUV420P10`, the mainline placeholder that
     `scale_rkrga` can't map.
- **Integrity check:** the V4L2 decode sources are **byte-identical** to the proven mainline build
  (`/home/pi/src/v4l2-ffmpeg/ffmpeg-8.1`): `v4l2_request{,_hevc,_h264}.c`,
  `hwcontext_v4l2request.c`, `hevc/{ps.c,ps.h,hevcdec.c}`, `h264dec.c`.
  (`hwcontext_v4l2request.c` was compared before step 5.)
- **Patches saved:** `docs/patches/ffmpeg-unified/`.
  - 0003: configure fix.
  - 0004: the NV15 mapping.
  - 0001/0002: the merged result for the conflicted files, for reference. Rebuild = LibreELEC sets
    above + these.
- **Configure:** `PKG_CONFIG_PATH=/opt/rkmpp/lib/pkgconfig` (otherwise the stale system MPP 1.3.9 is
  found), then:
  ```
  ./configure --prefix=/opt/ffmpeg-unified --enable-shared --disable-static --enable-gpl --enable-version3
    --enable-libdrm --enable-libudev --enable-libdav1d --enable-rkmpp --enable-rkrga
    --enable-v4l2-request --disable-v4l2_m2m
    --extra-cflags=-I/home/pi/kodi-build/linux-rockchip-hdr/hdr-install/include
    --extra-ldflags='-Wl,-rpath,/opt/ffmpeg-unified/lib:/opt/rkmpp/lib'
  ```
  The 6.19 kernel headers are needed for the HEVC stateless controls. Script:
  `/home/pi/src/ffmpeg-unified/build-unified.sh`. Built `nice -n 15 make -j4` (~6 min), installed as
  root.
- **Isolation:** RUNPATH `/opt/ffmpeg-unified/lib:/opt/rkmpp/lib`. It loads only its own libav*,
  MPP from `/opt/rkmpp`, and system `librga.so.2`. It never loads the `/usr/local` libs that Kodi
  uses. Kodi, `/usr/local/bin/ffmpeg` and `/opt/ffmpeg-rkmpp` are unchanged.

## Test results (Beau Is Afraid, 1920x1040 x265 10-bit, from 10:00; script `nv15-bridge-test.sh`)

| Test | Pipeline | Result |
|---|---|---|
| T0 | capabilities | hwaccels `drm rkmpp v4l2request`; filters `scale/vpp/overlay_rkrga`; encoders `h264/hevc/mjpeg_rkmpp`; hevc HW devices incl. `v4l2request` |
| T1 | v4l2request decode → null | 240 frames, **16.8x** realtime, rc 0 |
| T2 | decode → `scale_rkrga=w=1280:h=720:format=nv12` → hwdownload → raw | 250 frames, **8x**, rc 0, exact size for 1280x694 |
| T3 | one frame: HW bridge vs pure SW decode+bilinear scale | **PSNR 41.9 dB** (R 41.2 / G 44.9 / B 40.7), visually identical, correct colour, no shear |
| T4 | decode → `scale_rkrga` → **`h264_rkmpp`** 3 Mb/s | rc 0, valid H.264 1280x694, 240 frames |
| — | dmesg during all tests | **no rga / iommu / rkvdec faults or errors** |

- `scale_rkrga w=1280:h=720` on a 2.4:1 source gives 1280x694 (it keeps the aspect ratio).
- MPP prints harmless `mpp_platform: client N driver is not ready` lines (no MPP decoders on 6.19)
  and `mpp_mem_pool_put invalid` lines at teardown.

### Example command (full HW 10-bit → 720p H.264)
```
/opt/ffmpeg-unified/bin/ffmpeg -init_hw_device rkmpp=rk -filter_hw_device rk \
  -hwaccel v4l2request -hwaccel_output_format drm_prime -i IN \
  -vf scale_rkrga=w=1280:h=720:format=nv12 -c:v h264_rkmpp -b:v 3M OUT.mp4
```

### Why RGA3 can take NV15 even though the table says "RGA2 only"

- ffmpeg-rockchip's `rkrga_common.c` comments NV15 as "RGA2 only input". In practice the core is
  chosen from what librga reports, and our `/dev/rga` has only RGA3.
- RGA3's read window has a `YUV10B_COMPACT` bit (vendor `rga3_reg_info.c`, from
  `is_10b_compact`).
- The test shows RGA3 reads compact NV15 correctly; P010 also works on it.

## Smear test under load (2026-12-12): 0 streaks

Same method as September (`streak.py`: top-96-row vertical/horizontal gradient ratio > 8 = streaky
frame), plus per-frame Y-PSNR against a software reference (SW decode, bilinear scale to the same
size, x264 crf 18, made on the Mac) and a motion score (mean |ΔY| between frames).
- **Load:** background 4K 10-bit HEVC HW decoders (In The Grey 2160p, `/usr/local/bin/ffmpeg
  -hwaccel v4l2request`).
- **Encode:** full chain at 4 Mb/s.
- **Scripts:** `smear-load-test.sh`, `smear-motion-test.sh` (box) and `smear-motion-analyse.sh` (Mac;
  numpy in a throwaway venv because the box no longer has numpy).

| Clip (60 s) | Load | Motion mean / frames>8 | Streaky | Y-PSNR mean / min |
|---|---|---|---|---|
| Beau Is Afraid @10:00 | none (x2 runs) | 0.87 / 9 | 0 | 45.5 / 43.3 |
| Beau Is Afraid | 1x 4K decode | 0.87 / 9 | 0 | 45.5 / 43.3 |
| Beau Is Afraid | 2x 4K decode | 0.87 / 9 | 0 | 45.5 / 43.3 |
| Novocaine @30% | 2x 4K decode | 4.39 / 183 | 0 | 45.8 / >43 |
| Novocaine @55% | 2x 4K decode | 1.72 / 17 | 0 | 44.9 / 41.6 |
| Novocaine @80% | 2x 4K decode | 4.86 / 144 | 0 | 46.2 / >43 |

- The only frames under 35 dB were the last frame of two clips. Those HW clips have 1438 frames
  against 1439 in the reference, so the PSNR filter compares a repeat. That's an artefact of the
  comparison, not damage.
- dmesg is clean: no rkvdec resets, no IOMMU faults.
- The 1x and 2x 4K runs on Beau gave **byte-identical** output. The unloaded runs differ slightly
  from each other but score the same.
- **For comparison, September** (old two-binary pipe chain, different clip): stream's own decoder
  10–17, Kodi 4K 152, Kodi + 2 decoders 281 streaky frames.
- **Likely reason (inferred, not proven):** RGA3 now does the convert+scale and feeds the encoder a
  DMA-BUF directly. Before, frames were hwdownloaded to RAM and piped between two processes, so the
  memory-traffic pattern has changed.
- **Kodi-4K case, re-tested the same day: also 0.** Kodi re-enabled and playing In The Grey 2160p
  10-bit:
  - HW decode on `/dev/video1`;
  - NV15 3828x1596 plane scanned out on `video_port0`, HDMI connected.

  Then the Novocaine 30% and 80% clips:

  | Load | Streaky | Y-PSNR mean / min (excl. last frame) |
  |---|---|---|
  | E: Kodi 4K playback | 0 / 0 | 45.8 / 42.3 and 46.2 / 41.0 |
  | F: Kodi 4K + 2 extra 4K decoders (September: 281) | 0 / 0 | same |

  F's files are **byte-identical** (md5) to the run under 2x 4K decode without Kodi.

  Kodi itself was unaffected: speed 1 throughout, 0 `dropped in output`, 0 decode errors. dmesg was
  clean. Script: `smear-kodi-test.sh` (`NLOAD=0|2 TAG=E|F`).
- **Conclusion:** the HW encode smear does not occur on the unified chain under any load we tested,
  so kodi-stream can switch to HW encode for this path.

## In production (2026-12-12)

- **`rga3.ko` loads at boot:**
  - installed as `/lib/modules/6.19.0-vepu580+/extra/rga3.ko`, then `depmod`;
  - listed in `/etc/modules-load.d/rga3.conf`;
  - `modprobe --dry-run` resolves it.
  - The module is out-of-tree and built against this exact kernel, so it must be **rebuilt for any
    other kernel**. A missing `/dev/rga` makes kodi-stream fall back to x264; it doesn't break.
  - **Boot load confirmed** by the 15:25 reboot: probed 2.5 s into boot, `/dev/rga` present, IOMMU bound, no
    WARN. A 10 s 10-bit clip ran through the full chain cleanly afterwards.
- **kodi-stream switched** ([kodi-stream](https://github.com/dgoo2308/kodi-stream) commit `7b76fc4`, deployed with
  `scripts/deploy.sh`; backup at `/root/kodi-stream-backup-20261212-151000`):
  - The default encoder is now `auto`: H.264/HEVC 8/10-bit 4:2:0 sources go through this unified
    chain; other sources fall back to x264.
  - Matrix tested before the switch (exact service command, 60 s each, 0 streaks, no dmesg):

    | Source | Speed |
    |---|---|
    | H.264 1080p | 6.0x |
    | H.264 1912-wide | 5.0x |
    | H.264 720p | 12x |
    | 4K 10-bit HEVC → 720p | 5.6x |
    | two sessions at once | 4x each |

    One flagged frame turned out to be content: the software reference scores 9.4 on the same frame.
  - `scale_rkrga` keeps the source aspect by default (1912x796 → 1278 wide). The service passes
    `force_original_aspect_ratio=0` so the output matches its computed geometry.
  - End-to-end through `/api/play`:
    - Beau Is Afraid 10-bit → `unified`, 416 s produced in 25 s.
    - 2 Fast 2 Furious H.264 → `unified`.
    - 4 Minute Mile XviD → `x264`.
    - Served segments: 0 streaks.

## Open / next

1. ~~Boot load~~ confirmed. ~~Downloads~~ switched too (kodi-stream `1db9b11`).
2. **RGA3 core 1** (second DT change) for throughput, if needed.
