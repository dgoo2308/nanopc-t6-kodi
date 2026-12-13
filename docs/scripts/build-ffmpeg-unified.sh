#!/bin/bash
# Build the ONE ffmpeg (ffmpeg-rockchip 8.1 + LibreELEC v4l2-request/postproc) into /opt/ffmpeg-unified: Kodi + kodi-stream.
# Runs as pi; install step is done separately as root. Logs in the worktree.
set -u
WT=/home/pi/src/ffmpeg-unified
cd $WT
export PKG_CONFIG_PATH=/opt/rkmpp/lib/pkgconfig
{
  echo "=== configure $(date)"
  ./configure \
    --prefix=/opt/ffmpeg-unified \
    --enable-shared --disable-static \
    --enable-gpl --enable-version3 \
    --enable-libdrm --enable-libudev --enable-libdav1d --enable-postproc --enable-libx264 \
    --enable-rkmpp --enable-rkrga \
    --enable-v4l2-request --disable-v4l2_m2m \
    --extra-cflags=-I/home/pi/kodi-build/linux-rockchip-hdr/hdr-install/include \
    --extra-ldflags='-Wl,-rpath,/opt/ffmpeg-unified/lib:/opt/rkmpp/lib'
  echo "configure rc=$?"
  grep -E "^#define CONFIG_(HEVC_V4L2REQUEST_HWACCEL|H264_V4L2REQUEST_HWACCEL|V4L2_REQUEST|RKMPP|RKRGA|SCALE_RKRGA_FILTER|H264_RKMPP_ENCODER|HEVC_RKMPP_ENCODER|POSTPROC|LIBX264_ENCODER) " config.h config_components.h 2>/dev/null
  echo "=== make $(date)"
  nice -n 15 make -j4
  echo "make rc=$? $(date)"
} > build-unified.log 2>&1
