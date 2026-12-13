# RGA3 on mainline 6.19: hardware 10-bit NV15→NV12 conversion (Phase 1)

Status 2026-12-13: **both cores are working** (see "Core 1 enabled"). 2026-12-12: **core 0 is working on the live box. `/dev/rga` is up and 10-bit→8-bit conversion
passes a hardware test.** See "Bring-up result" below. Kodi was disabled for the clean reboot and still
needs re-enabling.

## 10-bit stride check fixed (2026-12-13)

kodi-stream failed on "You Can See Everything" (HEVC 10-bit 1440x1080): `RGA blit failed: -22`, dmesg
`no core match`. The decoder hands NV15 with its **byte** pitch (`ALIGN(w,64)*10/8`: 1920 → 2400,
1440 → 1840) and the RGA3 programs `vir_w` as bytes for 10-bit raster, but the driver's
`rga_check_align` multiplied it by 10 bits as if it were pixels. Only 3840/1280-wide sources passed by
luck; **every 1920-wide 10-bit film (36 in the library) failed**. Fix: count 10-bit semi-planar strides
as bytes (`docs/patches/rga3-10bit-stride-check-and-procfs.patch`, source `/home/pi/src/rga3-stats`,
both kernels). Verified after reboot: You Can See Everything and A Haunting in Venice, 30 s each,
rc 0, 720 frames, 0 streaky frames, correct picture. Debug: `echo msg > /proc/rkrga/debug` (toggle)
logs each job's src/dst rect, stride and format.

## Core 1 enabled (2026-12-13)

- **DT:** the live DTB with `status = "okay"` on `rga3_core1` and `rga3_1_mmu`, nothing else (decompiled
  diff = those 2 lines). p4 built with `docs/patches/rga3-core1/build-resource-6.19-vepu580-rga3-core1.py`;
  only the rev01 entry changed. Box: `/home/pi/migration-stage/rga3-core1/` (p4 sha256 `f3893c56…`).
- **Flash:** live p4 backed up to `/home/pi/partition-flash-backup-20261213/p4-live-before-rga3-core1.img`
  (sha256 `62ae9fe5…`, the core-0 image), written with `cat`, read-back OK, rebooted.
- **Boot:** both cores probe (`fdb60000.rga` irq 33, `fdb70000.rga` irq 34, hw 3.0.76831), each in its own
  IOMMU group; `rga: IOMMU binding successfully, default mapping core[0x1]`.
- **Tests** (v4l2 10-bit HW decode → `scale_rkrga` 720p → `h264_rkmpp` 4 Mb/s, 60 s each, kernel
  `6.19.0-vepu580-dbg+`, encoder `max_cores=2 pin_sessions=1`):
  | Chains at once | RGA3 core 0 / core 1 jobs | Encoder core 0 / 1 | Result |
  |---|---|---|---|
  | 1 | 749 / 693 | 1439 / 0 | 10 s, 0 errors |
  | 2 | 1653 / 1231 | 1439 / 1438 | 12 s, 0 errors |
  | 3 | 2490 / 1837 | 2877 / 1440 | 14 s, 0 errors, 0 streaky frames |
- The RGA driver spreads jobs of **one** stream over both cores (each job is independent, unlike the
  encoder's frame-parallel mode) and that works: no IOMMU faults, no RGA errors in dmesg.
- **Rollback:** `cat /home/pi/partition-flash-backup-20261213/p4-live-before-rga3-core1.img > /dev/mmcblk0p4`,
  sync, reboot.

## Bring-up result (2026-12-12, flash approved)

- **Flash:**
  - Kodi disabled and stopped for a clean reboot.
  - Live p4 backed up to `/home/pi/partition-flash-backup-20261212-143717/p4-live-before-rga3.img`
    (sha256 `9529e90c…`, the same as the VEPU580 image).
  - New image written with `cat` to `/dev/mmcblk0p4`; read-back sha256 `62ae9fe5…` **OK**.
  - Rebooted.
- **Boot:**
  - Normal (overlay root, `6.19.0-vepu580+`, watchdog/kodi-stream running).
  - `platform fdb60000.rga: Adding to iommu group 1`; `fdb60000.rga` → `fdb60f00.iommu`.
  - `rga@fdb70000` is `disabled` as planned.
  - RGA2 still registers `/dev/video0`. No new errors in the kernel log.
  - One harmless line: `power-controller: sync_state() pending due to fdb60000.rga` until the driver
    binds.
- **`insmod rga3.ko`:** `rga3 fdb60000.rga: probe successfully, irq = 33, hw_version:3.0.76831`,
  `rga: IOMMU binding successfully, default mapping core[0x1]`, `rga: Module initialized. v1.3.13`.
  `/dev/rga` (char 10,258, root:video) exists. **No WARN** (the fault-handler fix works).
- **Functional test** (`/opt/ffmpeg-rkmpp/bin/ffmpeg`, librga `rga_api 1.10.0`, timeout-guarded;
  script `/home/pi/scratch/rga3-test/`):
  - 8-bit: NV12 1080p → `scale_rkrga` → NV12 720p, 50 frames, rc 0, exact byte count.
  - **10-bit: P010 1080p → `scale_rkrga` → NV12 720p, 50 frames, rc 0**, exact byte count.
  - Against a software bilinear conversion of the same frames: PSNR Y 43.7 / U 38.7 / V 34.2 dB
    (avg 39.4). That's the expected difference between two scalers, so the picture is correct.
  - No dmesg errors or IOMMU faults.
  - (The `mpp_platform: client N driver is not ready` lines are MPP probing decoders that don't
    exist on 6.19. Expected.)
- **Not yet proven:** NV15 straight from the rkvdec decoder. These tests uploaded *software* P010.
  The real pipeline also needs the decoder's NV15 DRM_PRIME frames to reach `scale_rkrga`, and the
  decoder (mainline `/usr/local/bin/ffmpeg`, v4l2request) and `scale_rkrga` (`/opt/ffmpeg-rkmpp`)
  are still two different ffmpeg builds. Bridging them is the next piece of work.
- **The module doesn't persist:** after a reboot, `/dev/rga` is gone until `insmod` is run again (by
  design for now).

## Why

Streaming re-encode of 10-bit HEVC needs NV15 (10-bit, what rkvdec outputs) converted to NV12
(8-bit, what the VEPU580 encoder takes), plus a downscale. Today that falls back to software decode.

- The decoder can't do it: mainline `rkvdec.c` locks the capture bit depth to the stream's, so
  10-bit HEVC always comes out as NV15.
- `scale_rkrga` (ffmpeg-rockchip, the encoder build) uses vendor librga, which needs `/dev/rga`.
  Mainline doesn't have it. Mainline exposes only RGA2 as a V4L2 M2M node (`/dev/video0`, 8-bit).
- The RK3588's two RGA3 cores (the 10-bit-capable ones) weren't described in our device tree.
- The upstream RGA3 series (v7) is 8-bit only.

Chosen path: port the Rockchip vendor `multi_rga` driver out of tree (same approach as the VEPU580
`rkvenc` module). That gives `/dev/rga`, so librga and `scale_rkrga` work unchanged, including 10-bit.

## The driver (rga3.ko)

- Source: `rockchip-linux/kernel` branch `develop-6.1` (HEAD 77168c8), `drivers/video/rockchip/rga3/`.
- Out-of-tree build dir: `/home/pi/scratch/rga-porttest-20260929-213330/`,
  `KDIR=/home/pi/kodi-build/out-vepu580`, vermagic `6.19.0-vepu580+`.
- Port fixes (2026-09-29): `hrtimer_init` → `hrtimer_setup`; `MODULE_IMPORT_NS` string literal;
  `rga_mm.c` page walk replaced with the exported `follow_pfnmap_start/end` (`__pte_offset_map_lock`
  isn't exported). Script: `/home/pi/scratch/patch_rga_mm.py`.
- **6.19 IOMMU fix (2026-12-12):** `rga_iommu_bind()` called `iommu_set_fault_handler()` on the
  device's default DMA domain. In 6.19 that function does `WARN_ON(domain->cookie_type !=
  IOMMU_COOKIE_NONE)` and returns, so we'd get a kernel warning and no handler. The call is removed.
  Patch: `docs/patches/rga3-vendor-6.19-drop-fault-handler.patch`.
  - Effect: IOMMU faults are still logged by `rk_iommu`'s own report path.
  - Effect: a faulting RGA job times out instead of failing immediately.
- Staged module: `/home/pi/migration-stage/rga3/rga3.ko`.
- The module is **not** in `/lib/modules` and has no `alias` lines, so it can't autoload at boot.
  It's loaded by hand with `insmod` for bring-up.

## IOMMU decision: mainline rockchip-iommu, no vendor IOMMU port

The vendor device tree pairs the RGA3 cores with `rockchip,iommu-v2` (the vendor IOMMU driver).
We use the mainline `rockchip-iommu` instead. Evidence:

- **Generic API only:** the vendor `rga_iommu.c` uses only generic IOMMU calls (`iommu_group_get`,
  `iommu_get_domain_for_dev`, `iommu_attach_group`, `iommu_set_fault_handler`). Mapping uses the DMA
  API on `default_dev`. Nothing ties it to the vendor IOMMU driver.
- **Registers:** the core maps its registers with plain `devm_ioremap` (no `request_mem_region`). So
  the IOMMU driver can claim `+0xf00` inside the same 4 KiB block without a conflict.
  - `rga3_soft_reset()` saves and restores `DTE_ADDR` and sets `ENABLE_PAGING` directly. It writes
    back the same values rk_iommu programmed, so this is benign.
- **Shared interrupt:** the core and its MMU share one SPI (114 for core 0, 115 for core 1). The
  vendor core (`devm_request_threaded_irq`) and mainline rk_iommu (`devm_request_irq`) both pass
  `IRQF_SHARED`.
- **Mainline node template:** the MMU nodes copy the existing mainline RK3588 MMUs:
  compatible `"rockchip,rk3588-iommu", "rockchip,rk3568-iommu"`, clocks `aclk`/`iface`,
  `power-domains`, `#iommu-cells = <0>`.
- **Core 1 is untested:** to use both cores, the driver attaches core 1's IOMMU group to core 0's
  DMA domain. 6.19's `__iommu_attach_group` allows that (the group is on its default domain, same
  ops), and rk_iommu domains support several IOMMUs. But nobody has run it. Same lesson as `rkvenc`
  (`max_cores=1`, its core-1 IOMMU page-faulted). **So bring-up uses core 0 only**; core 1 and its
  MMU stay `status = "disabled"`.

## Device-tree nodes

Fragment: `docs/patches/rga3-nodes-rk3588-6.19.dtsi`. It goes before the mainline RGA2 node
`rga@fdb80000`.

| Node | compatible | reg | IRQ | clocks (cru ids) | power domain | status |
|---|---|---|---|---|---|---|
| `rga@fdb60000` | `rockchip,rga3_core0` | 0xfdb60000 / 0x1000 | SPI 114 | ACLK/HCLK/CLK_CORE RGA3_0 = 427/426/428 | RK3588_PD_RGA30 (22) | okay |
| `iommu@fdb60f00` | rk3588/rk3568-iommu | 0xfdb60f00 / 0x100 | SPI 114 | 427/426 (`aclk`,`iface`) | PD_RGA30 | okay |
| `rga@fdb70000` | `rockchip,rga3_core1` | 0xfdb70000 / 0x1000 | SPI 115 | 379/378/380 | RK3588_PD_RGA31 (30) | disabled |
| `iommu@fdb70f00` | rk3588/rk3568-iommu | 0xfdb70f00 / 0x100 | SPI 115 | 379/378 | PD_RGA31 | disabled |

- Every referenced resource already exists in our tree: cru clocks, power-domain nodes, and
  `qos_rga3_0/1` (`pm_qos` on the power domains).
- The register ranges were free.
- Vendor-only `pm_shaping` properties are omitted.
- No `resets` or `assigned-clocks`, the same as the vendor nodes.

## How the DTB was built (minimal diff against what's live)

The new DTB is the **live p4 DTB plus these four nodes, nothing else**. It isn't rebuilt from the
kernel tree, so the result can't drift from what boots today.

1. Extracted the rev01 DTB blob from live `/dev/mmcblk0p4`.
   - sha256 `96f2100f…` = the staged `migration-stage/vepu580/rk3588-nanopc-t6-6.19-vepu580.dtb`.
   - The ENTR SHA1 checks out.
   - (`/sys/firmware/fdt` differs because U-Boot patches it at boot; don't use it as a base.)
2. Decompiled with `dtc` and inserted the fragment before `rga@fdb80000` (exactly one anchor). In
   the decompiled source `cru` = phandle `0x21` and `power` = `0x22`. Recompiled.
3. Round-trip check: decompiled the base and the new DTB, then diffed them.
   - **The only change is the four added nodes.** dtc assigned the new MMU phandles `0x152`/`0x153`.
   - `/chosen/bootargs` is unchanged: `root=PARTUUID=b2af085d-… data=/dev/mmcblk0p9 cma=1024M`.
4. Built p4 with `build-resource-6.19-vepu580-rga3.py`, a copy of the VEPU580 builder.
   - SRC = BSP `/home/pi/partition-backups-2026-06-14/mmcblk2p4.img`.
   - In-place rev01 ENTR blob replace plus SHA1 update.
   - Results:
     - rev01 slot 270218, new size 107645, SHA1 `4f5b648c…` → **verify PASS**.
     - Other entries not touched.
     - Compared with **live p4: 0 bytes differ outside the rev01 entry**.

Artifacts: `/home/pi/migration-stage/rga3/` (`SHA256SUMS` alongside):

| File | What |
|---|---|
| `base-live-p4-rev01.dtb/.dts` | Live DTB (base) |
| `rga3-nodes.dtsi` | The fragment |
| `rk3588-nanopc-t6-6.19-vepu580-rga3.dts/.dtb` | New DTB, sha256 `4fe90c49…` |
| `resource-6.19-p4-vepu580-rga3.img` | New p4, sha256 `62ae9fe5…` |
| `rga3.ko` | Patched module, sha256 `67e93f3f…` |
| `rga_iommu.c.patched` | Patched source |
| `roundtrip-{base,new}.dts` | The diff evidence |

## Rollback

Live p4 today (sha256 `9529e90c…`) is **byte-identical** to
`/home/pi/migration-stage/vepu580/resource-6.19-p4-vepu580.img`. Rollback means writing that file
back to `/dev/mmcblk0p4` and rebooting.

If the box won't boot at all, restore from the maskrom backups:
- `/home/pi/partition-flash-backup-20260912/`
- the Stage-0 backups (see `REPRODUCE-6.19-stack.md`)

The new DTB only adds nodes, and nothing binds the RGA3 cores until `rga3.ko` is loaded by hand. So
the realistic boot-time effect is limited to:
- rk_iommu probing two new MMUs (core 1's is disabled, so in practice just core 0's);
- the core0 power domain being attached.

## Next steps (each needs a go)

1. **Flash p4** (from the running box, as root). Nothing needs to be playing; Kodi is stopped by the
   reboot anyway.
   - Write `resource-6.19-p4-vepu580-rga3.img` to `/dev/mmcblk0p4`.
   - Read it back and check the sha256 (`62ae9fe5…`).
   - Reboot.
2. **After boot**, check:
   - the `iommu@fdb60f00` probe (`dmesg | grep -i fdb6`);
   - `/sys/kernel/iommu_groups` has a group for `fdb60000.rga`;
   - normal services (Kodi decode, encoder) are unaffected.
3. **Load the module by hand:** `insmod /home/pi/migration-stage/rga3/rga3.ko`. Expect:
   - "IOMMU binding successfully, default mapping core[...]";
   - `/dev/rga` to appear;
   - no WARN in dmesg.
   - Never live-reload it. If something's wrong, reboot (the `rkvenc` lesson).
4. **Functional test:** NV15 → NV12 with `/opt/ffmpeg-rkmpp/bin/ffmpeg` and `scale_rkrga`, first on
   one frame, then a 10-bit clip. Guard everything with `timeout`.
5. **Enable core 1** (second DT change) only after core 0 is proven.
6. **Then** wire it into the streaming pipeline (the kodi-stream repo) and decide whether to install
   the module into `/lib/modules` with a modprobe config.

## Mainline outlook (checked 2026-12-12)

- Nothing upstream for RGA3 10-bit or the VEPU580 encoder, so the out-of-tree path stays.
- A Phase 2 "mainline-clean" option remains: add 10-bit to the upstream RGA3 V4L2 driver, using the
  vendor `rga3_reg_info.c` as register reference.
- rkvdec dual-core support has a v2 patch series on linux-media (2026-08), not confirmed merged.
- HEVC/H.264 rkvdec is upstream as of 7.0.
