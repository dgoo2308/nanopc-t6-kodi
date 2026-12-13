#!/usr/bin/env python3
# Build the 6.19 p4 resource with the OVERLAY DTB (adds data=/dev/mmcblk0p9 bootarg,
# which triggers the initramfs overlay assembly). Same in-place ENTR blob-replace +
# SHA1 update as build-resource-6.19.py; SRC = BSP original p4 (rev01 slot ~270K).
import struct, hashlib, sys, re

SRC = '/home/pi/partition-backups-2026-06-14/mmcblk2p4.img'
DTB = 'rk3588-nanopc-t6-6.19-vepu580-rga3-core1.dtb'
OUT = 'resource-6.19-p4-vepu580-rga3-core1.img'
TARGET = b'rk3588-nanopi6-rev01.dtb'

data = bytearray(open(SRC, 'rb').read())
pos = data.find(TARGET); e = pos - 4
assert data[e:e+4] == b'ENTR', 'ENTR tag not found'
so   = struct.unpack('<I', data[e+0x104:e+0x108])[0]
size = struct.unpack('<I', data[e+0x108:e+0x10c])[0]
old_sha1 = data[e+0xe0:e+0xf4].hex()
blob_off = so*512
assert hashlib.sha1(bytes(data[blob_off:blob_off+size])).hexdigest() == old_sha1, 'pre-check SHA1 mismatch'

new = open(DTB, 'rb').read()
if len(new) > size:
    sys.exit('overlay DTB (%d) bigger than slot (%d)' % (len(new), size))
new_sha1 = hashlib.sha1(new).hexdigest()

data[blob_off:blob_off+size] = new + (b'\x00' * (size - len(new)))
data[e+0x108:e+0x10c] = struct.pack('<I', len(new))
data[e+0xe0:e+0xf4]   = bytes.fromhex(new_sha1)
open(OUT, 'wb').write(bytes(data))

# verify
v = bytearray(open(OUT, 'rb').read())
vp = v.find(TARGET); ve = vp-4
vso = struct.unpack('<I', v[ve+0x104:ve+0x108])[0]
vsz = struct.unpack('<I', v[ve+0x108:ve+0x10c])[0]
vblob = bytes(v[vso*512:vso*512+vsz])
ok = (v[ve+0xe0:ve+0xf4].hex() == hashlib.sha1(vblob).hexdigest()) and (vblob == new) and (len(v) == len(data))
print('rev01 entry: slot=%d new_size=%d' % (size, vsz))
print('  old_sha1=%s' % old_sha1)
print('  new_sha1=%s' % new_sha1)
print('verify (ENTR-sha1==blob-sha1 AND blob==overlayDTB AND len-unchanged): %s' % ('PASS' if ok else 'FAIL'))

src = open(SRC, 'rb').read()
changed = []
for m in re.finditer(rb'[a-z0-9._-]+\.(dtb|bmp)', src):
    nm = m.group().decode(); ep = m.start()-4
    if src[ep:ep+4] != b'ENTR': continue
    if nm == 'rk3588-nanopi6-rev01.dtb': continue
    if src[ep+0xe0:ep+0xf4] != v[ep+0xe0:ep+0xf4] or src[ep+0x104:ep+0x10c] != v[ep+0x104:ep+0x10c]:
        changed.append(nm)
print('other entries disturbed: %s' % (changed if changed else 'NONE (good)'))
import os
print('OUT: %s (%d bytes)' % (OUT, os.path.getsize(OUT)))
