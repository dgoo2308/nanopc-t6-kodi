# system/: box configuration (copied from the live box 2026-12-13)

Paths mirror the box (`system/etc/...` → `/etc/...`). Everything here lives in the p9 overlay upper
on the box. No secrets here: tunnel/torrent/Kodi credentials live in files that are not part of this copy.
Services that only concern the owner's own setup (backups, tunnel, other web apps) are left out.

| File | What |
|---|---|
| `etc/systemd/system/kodi.service` | Kodi autostart (`kodi-gbm --standalone --windowing=gbm`, user pi) |
| `etc/systemd/system/gpu-performance.service` | panthor devfreq `performance` (850 MHz) + `profiling=3` (GPU busy per process for hw-status) |
| `etc/systemd/system/kodi-cec-wake.service`, `usr/local/bin/kodi-cec-wake` | restart Kodi when the TV comes back on (CEC) |
| `etc/udev/rules.d/99-kodi-hdmi-hotplug.rules`, `usr/local/bin/kodi-hdmi-hotplug`, `hdmi-on.sh` | HDMI hotplug handling |
| `etc/systemd/system/netconsole-*.{service,timer}`, `usr/local/bin/netconsole-setup` | kernel messages → a log server (set `NETCONSOLE_HOST` in `/etc/default/netconsole-setup`; `netconsole-receiver/` is the receiving end) |
| `etc/sysctl.d/90-lockup-debug.conf` | lockup/hung-task backtraces, `printk = 7 4 1 7` |
| `etc/sysctl.d/90-kodi-stability.conf` | `kernel.panic = 10` (reboot 10 s after a panic) |
| `etc/watchdog.conf` | hardware watchdog (self-reboot after a hard lockup) |
| `etc/smartd.conf` | SMART health + temperature monitoring of the USB library disk |
| `etc/ld.so.conf.d/00-ffmpeg-unified.conf` | the one ffmpeg (`/opt/ffmpeg-unified/lib`) for Kodi and every tool; run `ldconfig` after copying |
| `etc/modprobe.d/rkvenc.conf` | VEPU580: `max_cores=2 pin_sessions=1` |
| `etc/modules-load.d/rga3.conf` | load the out-of-tree `rga3.ko` at boot |
| `etc/systemd/network/20-lan{0,1}.link` | stable NIC names by PCI path (cabled jack = lan0) |
| `etc/systemd/system/{nvme-no-apst,pcie-aspm-off}.service` | NVMe/PCIe power-saving off (stability) |
| `etc/systemd/system/{hw-status,kodi-stream}.service` | services (sources: `services/hw-status/`, [kodi-stream](https://github.com/dgoo2308/kodi-stream)) |
| `etc/security/limits.d/99-kodi-core.conf` | core dumps for Kodi |
| `etc/pulse/client.conf` | `autospawn = no` (Kodi talks to ALSA HDMI directly) |
| `usr/local/bin/cputemp.sh`, `setup-net-smp.sh` | temperature for Kodi, NIC IRQ spreading |
| `home-pi-kodi-userdata/advancedsettings.xml` | Kodi advanced settings (CPU/GPU temperature commands, cache) |
| `boot/rk3588-nanopc-t6-6.19-live.dts` | **the device tree in p4 now** (decompiled; bootargs incl. `data=/dev/mmcblk0p9 cma=1024M coherent_pool=2M`, VEPU580 + both RGA3 cores). p4 sha256 `be617588…` (2026-12-13) |
| `boot/initramfs-scripts-local` | the initramfs `scripts/local` (BSP original + loading `overlay-$(uname -r).ko`) that assembles the overlay root |
| `netconsole-receiver/netconsole-recv{,.service}` | netconsole receiver for the log server → `/var/log/netconsole/kodi.log` |

Not copied: NetworkManager profile (static IP on lan0), fstab (NVMe `/home`, LaCie
`nofail`), Kodi `guisettings.xml` (settings listed in `docs/REPRODUCE-6.19-stack.md`).
