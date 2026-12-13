# hw-status: live load of the video hardware, GPU and CPU

Once a second: how busy each hardware block is, and who uses it (Kodi, kodi-stream transcodes,
library-health checks). Added 2026-12-13.

| Piece | On the box | Here |
|---|---|---|
| Collector (root, nice 10, ~25 ms per sample) | `/opt/hw-status/hw-status.py`, `hw-status.service` | `hw-status.py`, `hw-status.service` |
| Output | `/run/hw-status/status.json` (RAM, rewritten every second, 120 s history) | – |
| Web page | `http://kodi.local/status/` (and behind the streaming site's sign-in) | `www/index.html`, `nginx-hw-status.conf` → `/etc/nginx/snippets/hw-status.conf`, included by both kodi-stream vhosts |
| Kodi overlay "Hardware Status" (Favourites; Back closes) | `~/.kodi/addons/script.hw.status` | `script.hw.status/` |

## Where the numbers come from
| Block | Busy % | Rate | Users |
|---|---|---|---|
| rkvdec, VPU121 decode, AV1 decode, VEPU121 encode, RGA2 (V4L2 mem2mem) | debugfs `v4l2-m2m-stats` (kernel patch 0006) | jobs (= frames) | processes holding the `/dev/videoN` |
| VEPU580 core 0/1 | `/sys/bus/platform/devices/fdb{d,e}0000.rkvenc-core/load_stats` (patch 0006) | frames | processes pinned to that core (`pids` line, patch 0007); older module: all `/dev/mpp_service` holders |
| RGA3 core 0/1 | `/proc/rkrga/load` (vendor driver built with `CONFIG_ROCKCHIP_RGA_PROC_FS`, `/home/pi/src/rga3-stats`) | IRQs | `/dev/rga` holders |
| GPU | `drm-engine-panthor` ns per process in `/proc/<pid>/fdinfo` (panthor `profiling=3`, set by `gpu-performance.service`) | – | per process |
| CPU | `/proc/stat`, cpufreq, thermal zones | – | top processes |

Busy = time from handing a job (frame) to the hardware until its done interrupt, so waiting on the
memory bus counts as busy. If a counter is missing (old module), the page falls back to interrupt
rates and says "no busy counter".

Kodi: decoder name, HW/SW and resolution come from JSON-RPC (`Player.Process(...)`). ffmpeg
pipelines are classified from their command lines (decode `-hwaccel` = HW, `scale_rkrga` = RGA3,
`h264_rkmpp` = VEPU580, `libx264` = SW).

Kodi JSON-RPC login: environment `KODI_USER` / `KODI_PASS` of `hw-status.service` (default `kodi`, no password).

## Memory card (2026-12-13)
RAM is the limit for parallel 4K (one 4K 10-bit decode holds ~340 MB of frames in Kodi, ~500 MB in a stream
with `extra_hw_frames 12`). The card shows: available + history; a stacked bar (video buffers = all dma-bufs
from `/sys/kernel/debug/dma_buf/bufinfo` by exporter: `videobuf2_dma_contig` decoder frames, `drm` display/GPU,
others encoder/RGA; programs = AnonPages + non-GPU shmem; cache; kernel = the rest; free); swap; CMA; and per
holder RAM (`RssAnon`) + video buffers (dma-buf fds in `/proc/<pid>/fdinfo`, each buffer counted once):
Kodi (film), each stream (title), stream muxers, server services, other programs.

