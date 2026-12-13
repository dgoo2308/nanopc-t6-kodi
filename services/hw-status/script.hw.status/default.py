"""Hardware Status: overlay with the live load of the video hardware, GPU and CPU (reads hw-status.service)."""
import json
import os
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui

STATUS = "/run/hw-status/status.json"
ADDON = xbmcaddon.Addon()
WHITE = os.path.join(ADDON.getAddonInfo("path"), "resources", "media", "white.png")
CLOSE_ACTIONS = (9, 10, 92, 13, 7)   # parent dir, previous menu, back, stop, select
SHORT = {"rkvdec": "rkvdec", "vpu121dec": "VPU121", "av1": "AV1", "vepu580c0": "VEPU580 #0",
         "vepu580c1": "VEPU580 #1", "vepu121": "VEPU121", "rga3c0": "RGA3 #0", "rga3c1": "RGA3 #1", "rga2": "RGA2"}


def col(pct, text):
    if pct is None:
        return "[COLOR grey]%s[/COLOR]" % text
    c = "FF3ECF8E" if pct < 50 else ("FFE0C44A" if pct < 80 else "FFFF6B6B")
    return "[COLOR %s]%s[/COLOR]" % (c, text)


def pct(v):
    return "-" if v is None else "%d%%" % round(v)


def block_line(b):
    users = ", ".join(sorted({u["name"] for u in b["users"]}))
    parts = []
    if b["busy"] is not None:
        parts.append(col(b["busy"], pct(b["busy"])))
    if b["rate"]:
        parts.append("%.0f %s" % (b["rate"], "jobs/s" if b["kind"] == "scale" else "fps"))
    if b.get("sessions"):
        parts.append("%d session%s" % (b["sessions"], "s" if b["sessions"] > 1 else ""))
    busy = (b["busy"] or 0) >= 0.5 or b["rate"] or users
    txt = "%-11s %s" % (SHORT.get(b["id"], b["id"]), "  ".join(parts) if busy else "[COLOR grey]idle[/COLOR]")
    if users:
        txt += "  [COLOR grey]%s[/COLOR]" % users
    return txt


def render(s):
    L = []
    k = s.get("kodi") or {}
    if k.get("playing"):
        L.append("[B]Kodi[/B]  %s  [COLOR grey]%s / %s[/COLOR]" % (k.get("title"), k.get("time"), k.get("duration")))
        L.append("   %s @ %s fps   %s %s   audio %s" % (k.get("size"), k.get("fps"),
                 "[COLOR FF3ECF8E]HW[/COLOR]" if k.get("hw") else "[COLOR FFE0C44A]SW[/COLOR]",
                 k.get("decoder"), k.get("audio")))
    else:
        L.append("[B]Kodi[/B]  [COLOR grey]nothing playing[/COLOR]")
    for p in s.get("pipelines") or []:
        L.append("[B]%s[/B]  %s" % (p["owner"], (p["input"] or "")[:48]))
        L.append("   decode %s  scale %s  encode %s  CPU %s" % (p["decode"], p["scale"], p["encode"], pct(p["cpu"])))
    L.append("")
    for kind, title in (("decode", "Decoders"), ("encode", "Encoders"), ("scale", "Scalers")):
        L.append("[B]%s[/B]" % title)
        for b in s["blocks"]:
            if b["kind"] == kind:
                L.append("   " + block_line(b))
    g, c, t = s["gpu"], s["cpu"], s.get("temps", {})
    L.append("")
    gu = ", ".join("%s %s" % (u["name"], pct(u["busy"])) for u in g.get("users", []))
    L.append("[B]GPU[/B]  %s  %s MHz  [COLOR grey]%s[/COLOR]" % (col(g["busy"], pct(g["busy"])), g.get("freq_mhz"), gu))
    L.append("[B]CPU[/B]  %s  [COLOR grey]%s[/COLOR]" % (col(c["total"], pct(c["total"])),
             " ".join(pct(v) for v in c["cores"])))
    top = ", ".join("%s %s" % (p["name"], pct(p["cpu"])) for p in (s.get("top") or [])[:4])
    L.append("   [COLOR grey]%s[/COLOR]" % top)
    m = s.get("mem", {})
    L.append("[B]Temp[/B]  SoC %s C  GPU %s C    [B]Memory[/B]  %s MB free, swap %s MB" % (
        t.get("package", "-"), t.get("gpu", "-"), m.get("available_mb"), m.get("swap_used_mb")))
    return "\n".join(L)


class Overlay(xbmcgui.WindowDialog):
    def __init__(self):
        super().__init__()
        x, y, w, h = 690, 20, 575, 520          # python windows use 1280x720 coordinates
        self.addControl(xbmcgui.ControlImage(x, y, w, h, WHITE, colorDiffuse="D8101418"))
        self.addControl(xbmcgui.ControlLabel(x + 14, y + 8, w - 28, 24, "[B]Hardware status[/B]", font="font13"))
        self.box = xbmcgui.ControlTextBox(x + 14, y + 38, w - 28, h - 48, font="font10")
        self.addControl(self.box)
        self.running = True

    def onAction(self, action):
        if action.getId() in CLOSE_ACTIONS:
            self.running = False
            self.close()

    def loop(self):
        mon = xbmc.Monitor()
        while self.running and not mon.abortRequested():
            try:
                if not os.path.exists(STATUS):
                    text = "No data: is hw-status.service running?"
                else:
                    with open(STATUS) as fh:
                        s = json.load(fh)
                    text = render(s)
                    if time.time() - s.get("time", 0) > 5:
                        text = "[COLOR FFFF6B6B]stale data (hw-status.service stopped?)[/COLOR]\n" + text
            except Exception as e:
                text = "Could not read status: %s" % e
            self.box.setText(text)
            mon.waitForAbort(1)


if __name__ == "__main__":
    w = Overlay()
    t = threading.Thread(target=w.loop, daemon=True)
    t.start()
    w.doModal()
    w.running = False
    del w
