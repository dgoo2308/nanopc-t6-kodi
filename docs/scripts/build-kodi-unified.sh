#!/bin/bash
# Kodi (kodi-22 tree, same options as build-22-v4l2) linked against the ONE ffmpeg in /opt/ffmpeg-unified.
set -u
B=/home/pi/kodi-build/build-22-unified; mkdir -p $B; cd $B
export PKG_CONFIG_PATH=/opt/ffmpeg-unified/lib/pkgconfig:/opt/rkmpp/lib/pkgconfig
{
echo "=== cmake $(date)"
cmake ../kodi-22 -DCMAKE_BUILD_TYPE=Release -DCORE_PLATFORM_NAME=gbm -DAPP_RENDER_SYSTEM=gles \
  -DCMAKE_INSTALL_PREFIX=/usr/local -DCMAKE_PREFIX_PATH=/opt/ffmpeg-unified \
  -DCMAKE_INSTALL_RPATH=/opt/ffmpeg-unified/lib \
  -DENABLE_INTERNAL_EXIV2=ON -DENABLE_INTERNAL_FMT=ON -DENABLE_INTERNAL_NLOHMANNJSON=ON
echo "cmake rc=$?"
grep -E "FFMPEG|ffmpeg" CMakeCache.txt | grep -i -E "include|libdir|_LIBRARY|prefix" | head -12
echo "=== make $(date)"
nice -n 10 make -j4
echo "make rc=$? $(date)"
} > /home/pi/kodi-build/build-22-unified.log 2>&1
