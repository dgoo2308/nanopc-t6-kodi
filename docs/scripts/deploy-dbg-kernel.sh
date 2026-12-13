#!/bin/bash
# Deploy the debug kernel 6.19.0-vepu580-dbg (= running 6.19.0-vepu580+ source + netconsole, lockup
# and hung-task detectors). Run ON THE BOX as root after `make O=out-vepu580-dbg Image modules`.
# Does NOT reboot. Rollback: write the p5 backup back (p6 v5 boots both kernels):
#   cat $BK/p5-live-before-dbg.img > /dev/mmcblk0p5 && sync && reboot
set -euo pipefail
SRC=/home/pi/kodi-build/linux-vepu580; O=/home/pi/kodi-build/out-vepu580-dbg
RGA=/home/pi/src/rga3-stats   # vendor rga3, built with CONFIG_ROCKCHIP_RGA_PROC_FS (/proc/rkrga/load, hw-status)
IR=/home/pi/initramfs-6.19-build/rootfs; P6OUT=/home/pi/scratch/p6-final
BK=/home/pi/partition-flash-backup-20261213; STAGE=/home/pi/migration-stage/vepu580-dbg
MKKRNL=/home/pi/src/rktools/mkkrnlimg; CPIO=/usr/local/bin/cpio
REL=$(cat $O/include/config/kernel.release)   # not `make kernelrelease`: as root git refuses the pi-owned tree and drops the "+"
echo "== release $REL"
[ "$REL" = "6.19.0-vepu580-dbg+" ] || { echo "unexpected release"; exit 1; }
[ -f $O/arch/arm64/boot/Image ] && [ -f $O/drivers/net/netconsole.ko ] && [ -f $O/fs/overlayfs/overlay.ko ] || { echo "build incomplete"; exit 1; }
mkdir -p $BK $STAGE

echo "== modules_install -> /lib/modules/$REL"
if [ -e /lib/modules/$REL/kernel ]; then echo "already installed - skipping"; else
  make -s -C $SRC O=$O INSTALL_MOD_STRIP=1 modules_install > $STAGE/modules_install.log 2>&1; fi
echo "== rga3.ko for $REL"
[ -e $STAGE/rga3.ko.for-vepu580+ ] || cp -a $RGA/rga3.ko $STAGE/rga3.ko.for-vepu580+   # the running kernel keeps its copy in /lib/modules/6.19.0-vepu580+/extra
sudo -u pi make -s -C $O M=$RGA clean >/dev/null 2>&1 || true
sudo -u pi make -s -C $O M=$RGA modules
mkdir -p /lib/modules/$REL/extra && cp $RGA/rga3.ko /lib/modules/$REL/extra/
modinfo -F vermagic /lib/modules/$REL/extra/rga3.ko
depmod $REL
ls /lib/modules/$REL/kernel/drivers/net/netconsole.ko* /lib/modules/$REL/kernel/drivers/media/platform/rockchip/rkvenc/rkvenc.ko*

echo "== p5 image"
$MKKRNL $O/arch/arm64/boot/Image $STAGE/kernel-6.19-vepu580-dbg-p5.krnl >/dev/null
P5SZ=$(blockdev --getsize64 /dev/mmcblk0p5); K5=$(stat -c %s $STAGE/kernel-6.19-vepu580-dbg-p5.krnl)
echo "p5 image $K5 / partition $P5SZ"; [ $K5 -le $P5SZ ] || { echo "too big for p5"; exit 1; }

echo "== p6 v5 initramfs (adds overlay-$REL.ko)"
cp $O/fs/overlayfs/overlay.ko $IR/overlay-$REL.ko
ls -la $IR/overlay*.ko
grep -q 'insmod "/overlay-$(uname -r).ko"' $IR/scripts/local || { echo "loader line missing"; exit 1; }
(cd $IR && find . | $CPIO -o -H newc --quiet > $P6OUT/initramfs-6.19-v5.cpio)
$MKKRNL $P6OUT/initramfs-6.19-v5.cpio $P6OUT/boot-6.19-v5-p6.krnl >/dev/null
P6SZ=$(blockdev --getsize64 /dev/mmcblk0p6); K6=$(stat -c %s $P6OUT/boot-6.19-v5-p6.krnl)
echo "p6 image $K6 / partition $P6SZ"; [ $K6 -le $P6SZ ] || { echo "too big for p6"; exit 1; }
$CPIO -itv --quiet < $P6OUT/initramfs-6.19-v5.cpio | grep -E "overlay.*\.ko" | awk '{print $5, $NF}'

echo "== backup live p5/p6"
cat /dev/mmcblk0p5 > $BK/p5-live-before-dbg.img
cat /dev/mmcblk0p6 > $BK/p6-live-before-dbg.img
(cd $BK && sha256sum p5-live-before-dbg.img p6-live-before-dbg.img > SHA256SUMS)
echo "== flash p5 + p6"
cat $STAGE/kernel-6.19-vepu580-dbg-p5.krnl > /dev/mmcblk0p5
cat $P6OUT/boot-6.19-v5-p6.krnl > /dev/mmcblk0p6
sync
cmp -n $K5 $STAGE/kernel-6.19-vepu580-dbg-p5.krnl /dev/mmcblk0p5 && echo "p5 read-back OK"
cmp -n $K6 $P6OUT/boot-6.19-v5-p6.krnl /dev/mmcblk0p6 && echo "p6 read-back OK"
(cd $STAGE && sha256sum kernel-6.19-vepu580-dbg-p5.krnl > SHA256SUMS; sha256sum $P6OUT/boot-6.19-v5-p6.krnl >> SHA256SUMS)
echo "DONE - reboot when ready. Rollback: cat $BK/p5-live-before-dbg.img > /dev/mmcblk0p5 && sync"
