#!/bin/bash
# v4: fix the overlay loader line in the p6 initramfs. The v3 line called "/bin/kmod insmod ..."
# but this kmod only accepts insmod via the /bin/insmod symlink ("invalid command 'insmod'"),
# so NEITHER module was loaded and the box fell back to the bare p8 root again (no kernel message).
# Run ON THE BOX as pi (sudo asks for the password once):
#   scp docs/scripts/p6-finalize-vepu580-v4.sh pi@<box>:/home/pi/scratch/
#   ssh pi@<box> bash /home/pi/scratch/p6-finalize-vepu580-v4.sh
#   ssh pi@<box> sudo reboot
set -e
B=/home/pi/initramfs-6.19-build; R=$B/rootfs; OUT=/home/pi/scratch/p6-final; BK=/home/pi/partition-flash-backup-20260912
mkdir -p "$OUT" "$BK"
sudo -v
F="$R/scripts/local"
sudo cp -p "$F" "$F.bak-v3"
# replace the whole patched loader line with the symlink form (versioned module first, generic fallback)
sudo sed -i 's#^\t( \[ -f "/overlay-$(uname -r).ko" \] .*$#\t( [ -f "/overlay-$(uname -r).ko" ] \&\& insmod "/overlay-$(uname -r).ko" ) || insmod /overlay.ko 2>/dev/null#' "$F"
echo "--- loader line(s) (must say 'insmod', not 'kmod insmod') ---"; grep -n "insmod" "$F" | grep overlay
grep -q 'kmod insmod' "$F" && { echo "ERROR: kmod insmod still present"; exit 1; }
ls -la "$R"/overlay*.ko
echo "--- pack + wrap as root ---"
cd "$R" && sudo sh -c "find . | /usr/local/bin/cpio -o -H newc --quiet > $OUT/initramfs-6.19-v4.cpio"
sudo /home/pi/src/rktools/mkkrnlimg "$OUT/initramfs-6.19-v4.cpio" "$OUT/boot-6.19-v4-p6.krnl"
ls -la "$OUT" | awk '{print $5, $9}'
echo "--- contents check ---"
/usr/local/bin/cpio -itv --quiet < "$OUT/initramfs-6.19-v4.cpio" | grep -E "overlay|dev/console|scripts/local$" | awk '{print $1, $3, $4, $NF}'
[ "$(stat -c %s "$OUT/boot-6.19-v4-p6.krnl")" -le 33554432 ] || { echo "too big for p6"; exit 1; }
echo "--- backup live p6 (v3), flash v4, read-back ---"
sudo sh -c "cat /dev/mmcblk0p6 > $BK/p6-live-v3.img"
sudo sh -c "cat $OUT/boot-6.19-v4-p6.krnl > /dev/mmcblk0p6 && sync"
sudo cmp -n "$(stat -c %s "$OUT/boot-6.19-v4-p6.krnl")" "$OUT/boot-6.19-v4-p6.krnl" /dev/mmcblk0p6 && echo "p6 read-back OK"
sha256sum "$OUT/boot-6.19-v4-p6.krnl" | tee -a "$OUT/SHA256SUMS"
echo; echo "DONE. Now:  sudo reboot"
echo "Rollback to the pre-vepu580 p6: sudo sh -c \"cat $BK/p6-live-before-v3.img > /dev/mmcblk0p6\""
