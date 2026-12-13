#!/bin/bash

# toggle hdmi to enable frame buffer device

drm_base=/sys/class/drm
hdmi_status=$drm_base/card0-HDMI-A-1/status

if ! grep "^connected" $drm_base/card0-*/status >/dev/null; then
	if [ -f $hdmi_status ]; then
		echo on > $hdmi_status

		for n in $(seq 10); do
			[ -d /sys/class/graphics/fb0 ] && break
			[ -c /dev/fb0 ] && break
			sleep .5
		done

		sleep .5
		if systemctl is-active gdm; then
			for n in $(seq 5); do
				[ -e /run/user/1000/wayland-0.lock ] && break
				sleep .5
			done
		fi

		echo detect > $hdmi_status
	fi
fi

echo "DRM setup:  Completed" > /dev/kmsg

