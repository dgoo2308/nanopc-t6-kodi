# Kodi media center on a NanoPC-T6 (RK3588), every video block in hardware

A FriendlyElec NanoPC-T6 drives an LG 4K TV with Kodi. It also streams the film library to browsers
anywhere ([kodi-stream](https://github.com/dgoo2308/kodi-stream)) and runs a few home-server services next to it. The box runs a
**mainline 6.19 kernel**, not the vendor BSP. On that kernel every RK3588 video block is used for
what it is good at:

| Block | Job | Driver / userspace |
|---|---|---|
| **rkvdec** | HEVC, VP9, H.264 decode up to 4K 10-bit (Kodi films, 10-bit streams) | mainline V4L2 stateless, ffmpeg `v4l2request` |
| **VPU121** (Hantro) | H.264, MPEG-2 decode | mainline V4L2 stateless |
| **AV1 decoder** | AV1 decode | mainline V4L2 stateless |
| **RGA3 ×2 cores** | scale 4K/1080p 10-bit (NV15) → 720p 8-bit for streaming | vendor `rga3.ko` ported to 6.19 (+ our 10-bit stride fix) |
| **VEPU580 ×2 cores** | H.264/HEVC encode for streaming, one session per core | rcawston's VEPU580 driver + our fixes, MPP + `h264_rkmpp` |
| **Mali G610** | Kodi GUI (GLES 3.1), video on its own display plane | `panthor` + Mesa 25.0.7 (patched) |
| **VOP2 + DW HDMI QP** | 4K HDR (HLG/HDR10) output | mainline |

![Hardware status page: Kodi playing a 4K film while four browser streams transcode, two of them 4K](docs/status_kodi4k_and_4streams.png)

*Everything at once: Kodi plays The Mandalorian and Grogu in 4K HDR on the TV while four films stream to
browsers: two 4K 10-bit HEVC (Planet Earth III, In The Grey) and two 1080p H.264 (The Forge, How to
Train Your Dragon 2). Both decoders are full (rkvdec 99 % at 125 fps for the three 4K decodes, VPU121
99 % at 117 fps for the two H.264), both RGA3 cores scale (53/41 %), both VEPU580 cores encode two
streams each (16/14 %), and the CPU only muxes audio: 31 %, GPU 2 %, 48 °C. Decoder frames take 1.0 GB
(a 4K stream holds ~250–360 MB with 4 spare frames, a 1080p stream ~60 MB).*

![Hardware status page: Kodi playing a film while three browser streams transcode](docs/status_hardware.png)

*The status page (`http://kodi.local/status/`, through the streaming site's reverse proxy, and as a Kodi
overlay): busy %, frame rate and sessions of every decoder, scaler and encoder core, plus the GPU,
CPU, temperatures and memory, and which film is using each block. Here Kodi plays a 10-bit HEVC
film while three browser streams decode (rkvdec + VPU121), scale (both RGA3 cores) and encode (both
VEPU580 cores) in parallel: CPU 20 %, GPU 4 %, 44 °C.*

![Hardware status page: Kodi playing a 4K film while two 4K streams and one 1080p stream transcode](docs/status_3x4k_and_1x1080p.png)

*Three 4K 10-bit HEVC decodes at once: Kodi plays The Mandalorian and Grogu in 4K on the TV while two
4K films and one 1080p film stream to browsers. rkvdec runs at 100 % (121 fps: Kodi's 24 plus ~50 per
4K stream), VPU121 decodes the 1080p H.264, both RGA3 cores scale and both VEPU580 cores encode, at
CPU 27 % and 47 °C. The memory card shows the real limit: the 4K decodes hold 1.2 GB of decoder frames
(Kodi 338 MB, the streams 494 and 365 MB) and only 262 MB of the 1 GB reserved video memory (CMA) is
left, so two 4K streams next to a 4K film in Kodi is the maximum (`max_4k_streams_with_kodi_4k`).*

## Where things are

| Path | What |
|---|---|
| [`docs/REPRODUCE-6.19-stack.md`](docs/REPRODUCE-6.19-stack.md) | **Rebuild the whole box from upstream sources**: build order, flags, flashing |
| [`docs/patches/`](docs/patches/README.md) | Every patch the box runs, with [`SOURCES.md`](docs/patches/SOURCES.md) (exact upstream commits) |
| [`system/`](system/README.md) | Box config: systemd units, modprobe/sysctl, udev, nginx, scripts, device tree, initramfs loader |
| [`services/hw-status/`](services/hw-status/README.md) | Status page, collector, Kodi overlay |
| [`docs/vepu580-encoder-2026-09-12.md`](docs/vepu580-encoder-2026-09-12.md) | VEPU580 HW encoder on mainline: bring-up, driver fixes, dual-core pinning |
| [`docs/rga3-10bit-convert-2026-12-12.md`](docs/rga3-10bit-convert-2026-12-12.md) | RGA3 10-bit (NV15) → 8-bit scaling: vendor driver ported to 6.19, stride fix, both cores |
| [`docs/nv15-bridge-unified-ffmpeg-2026-12-12.md`](docs/nv15-bridge-unified-ffmpeg-2026-12-12.md) | One ffmpeg for V4L2 decode → RGA3 → `h264_rkmpp` |

## Related
- [kodi-stream](https://github.com/dgoo2308/kodi-stream): the streaming web app (on-demand HLS of the Kodi library,
  HW transcode through the chain above).
- [kodi-h265-nanopi-t6](https://github.com/dgoo2308/kodi-h265-nanopi-t6) (archived): the earlier BSP 6.1 + rkmpp
  approach. Superseded: the vendor rkvdec2 path hung on 10-bit HEVC roughly every 24 s.

This repository is a curated public copy of a private working notebook; dates in file names are when the work was done.

## Status in one line per area
- **Playback:** 4K 10-bit HEVC HDR decoded by rkvdec with 0 decoder resets. SD codecs without a HW decoder
  (XviD and others) fall back to software cleanly.
- **Streaming:** up to 4 browser sessions: v4l2request decode → RGA3 → VEPU580 H.264 → HLS, paced at 3× real time.
- **Debugging:** `6.19.0-vepu580-dbg+` kernel with netconsole to a log server and lockup detectors. Live busy counters in the
  kernel (patch 0006) and in the RGA3 driver.
