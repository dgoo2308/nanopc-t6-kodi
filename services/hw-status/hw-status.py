#!/usr/bin/env python3
"""hw-status: once a second, sample how busy the box's video hardware, GPU and CPU are and who uses them.

Writes /run/hw-status/status.json (RAM). Read by the /status/ web page and the Kodi add-on script.hw.status.

Sources (all read-only):
  CPU          /proc/stat, cpufreq policies, thermal zones
  GPU          panthor devfreq + per-process drm-engine-panthor in /proc/<pid>/fdinfo (needs profiling=3,
               set by gpu-performance.service)
  V4L2 blocks  debugfs v4l2-m2m-stats (busy ns / jobs per device, our v4l2-mem2mem patch);
               rkvdec, VPU121 decode, VEPU121 encode, AV1 decode, RGA2
  VEPU580      /sys/bus/platform/devices/<core>/load_stats (our rkvenc driver)
  RGA3         /proc/rkrga/load (vendor driver, built with CONFIG_ROCKCHIP_RGA_PROC_FS)
  Fallback     /proc/interrupts per device (jobs/s only) when a busy counter is missing
  Users        processes holding /dev/video*, /dev/mpp_service, /dev/rga, /dev/dri/renderD128
  Kodi         JSON-RPC (decoder, HW/SW, resolution) while playing
  Pipelines    ffmpeg command lines: input, decode HW/SW, RGA scale, encoder
"""
import base64
import glob
import json
import os
import re
import time
import urllib.request

OUT_DIR = "/run/hw-status"
OUT = OUT_DIR + "/status.json"
INTERVAL = 1.0
HISTORY = 120
KODI_RPC = "http://127.0.0.1:8080/jsonrpc"
KODI_AUTH = "Basic " + base64.b64encode(("%s:%s" % (os.environ.get("KODI_USER", "kodi"),
                                               os.environ.get("KODI_PASS", ""))).encode()).decode()
M2M_STATS = "/sys/kernel/debug/v4l2-m2m-stats"
RGA_LOAD = "/proc/rkrga/load"

# Hardware blocks of the RK3588 as used on this box. dev = platform device name.
BLOCKS = [
    dict(id="rkvdec", dev="fdc38100.video-codec", kind="decode", label="Decoder rkvdec",
         what="HEVC, H.264, VP9 (incl. 10-bit, 4K)", src="m2m"),
    dict(id="vpu121dec", dev="fdb50000.video-codec", kind="decode", label="Decoder VPU121",
         what="H.264, MPEG-2, VP8", src="m2m"),
    dict(id="av1", dev="fdc70000.video-codec", kind="decode", label="Decoder AV1", what="AV1", src="m2m"),
    dict(id="vepu580c0", dev="fdbd0000.rkvenc-core", kind="encode", label="Encoder VEPU580 core 0",
         what="H.264, HEVC (kodi-stream)", src="rkvenc"),
    dict(id="vepu580c1", dev="fdbe0000.rkvenc-core", kind="encode", label="Encoder VEPU580 core 1",
         what="H.264, HEVC (kodi-stream)", src="rkvenc"),
    dict(id="vepu121", dev="fdba0000.video-codec", kind="encode", label="Encoder VEPU121", what="JPEG, H.264",
         src="m2m"),
    dict(id="rga3c0", dev="fdb60000.rga", kind="scale", label="RGA3 core 0", what="scale, 10->8-bit", src="rga3",
         irq="fdb60f00.iommu"),
    dict(id="rga3c1", dev="fdb70000.rga", kind="scale", label="RGA3 core 1", what="scale, 10->8-bit", src="rga3",
         irq="fdb70f00.iommu"),
    dict(id="rga2", dev="fdb80000.rga", kind="scale", label="RGA2", what="scale/convert (V4L2)", src="m2m"),
]


def rd(path, default=""):
    try:
        with open(path) as fh:
            return fh.read()
    except OSError:
        return default


def comm(pid):
    return rd("/proc/%s/comm" % pid).strip() or "?"


_YEAR = re.compile(r"[ ._(\[]+((?:19|20)\d\d)(?=[ ._)\]]|$)")


def short_title(path):
    """'Nuts.1987.1080p.WEBRip...mp4' -> 'Nuts (1987)'. The LAST year-like token is the year, so
    'Blade Runner 2049 (2017)' keeps 2049 in the title. Falls back to the file name."""
    base = os.path.splitext(os.path.basename(path.rstrip("/")))[0]
    years = [m for m in _YEAR.finditer(base) if m.start() > 0]
    if years:
        m = years[-1]
        title = re.sub(r"\s+", " ", base[:m.start()].replace(".", " ").replace("_", " ")).strip(" -([")
        if title:
            return "%s (%s)" % (title, m.group(1))
    return base.replace(".", " ")


def cmdline(pid):
    return [a for a in rd("/proc/%s/cmdline" % pid).split("\0") if a]


class Sampler:
    def __init__(self):
        self.prev = {}          # key -> (value, time)
        self.history = {}       # key -> list
        self.kodi_cache = (0, None)
        self.dev_nodes = self.map_dev_nodes()

    # ---- helpers -------------------------------------------------------------------------------------
    def rate(self, key, value, now, scale=1.0):
        """Per-second rate of a cumulative counter (None on the first sample)."""
        p = self.prev.get(key)
        self.prev[key] = (value, now)
        if not p or now <= p[1] or value < p[0]:
            return None
        return (value - p[0]) / (now - p[1]) * scale

    def push(self, key, v):
        h = self.history.setdefault(key, [])
        h.append(None if v is None else round(v, 1))
        del h[:-HISTORY]

    @staticmethod
    def map_dev_nodes():
        """platform device name -> [/dev/videoN, ...] and the V4L2 names."""
        m = {}
        for v in glob.glob("/sys/class/video4linux/video*"):
            dev = os.path.basename(os.path.realpath(v + "/device"))
            m.setdefault(dev, []).append("/dev/" + os.path.basename(v))
        return m

    # ---- CPU / memory / temperatures -------------------------------------------------------------------
    def cpu(self, now):
        cores, total = [], None
        for line in rd("/proc/stat").splitlines():
            if not line.startswith("cpu"):
                break
            f = line.split()
            vals = list(map(int, f[1:8]))
            idle = vals[3] + vals[4]
            busy = sum(vals) - idle
            p = self.prev.get("cpu:" + f[0])
            self.prev["cpu:" + f[0]] = (busy, idle)
            pct = None
            if p and (busy - p[0]) + (idle - p[1]) > 0:
                pct = 100.0 * (busy - p[0]) / ((busy - p[0]) + (idle - p[1]))
            if f[0] == "cpu":
                total = pct
            else:
                cores.append(None if pct is None else round(pct))
        freqs = {}
        for pol, name in (("policy0", "A55"), ("policy4", "A76a"), ("policy6", "A76b")):
            khz = rd("/sys/devices/system/cpu/cpufreq/%s/scaling_cur_freq" % pol).strip()
            if khz:
                freqs[name] = int(khz) // 1000
        self.push("cpu", total)
        return {"total": None if total is None else round(total, 1), "cores": cores, "freq_mhz": freqs}

    @staticmethod
    def temps():
        t = {}
        for z in glob.glob("/sys/class/thermal/thermal_zone*"):
            name = rd(z + "/type").strip().replace("-thermal", "")
            v = rd(z + "/temp").strip()
            if v:
                t[name] = round(int(v) / 1000.0, 1)
        return t

    SERVICES = {"postgres": "PostgreSQL", "node": "Outline", "transmission-da": "Transmission", "redis-server": "Redis",
                "samba": "Samba", "smbd": "Samba", "nginx": "nginx", "frpc": "frpc",
                "git": "GitHub backup", "git-remote-https": "GitHub backup"}

    def mem(self):
        """RAM split (MB): video buffers (dma-buf, by exporter), programs, cache, kernel, free; plus who holds it."""
        m = {}
        for line in rd("/proc/meminfo").splitlines():
            k, v = line.split(":", 1)
            m[k] = int(v.split()[0]) // 1024
        exp = {}
        for line in rd("/sys/kernel/debug/dma_buf/bufinfo").splitlines():
            f = line.split()
            if len(f) >= 5 and f[0].isdigit():
                exp[f[4]] = exp.get(f[4], 0) + int(f[0])
        mb = lambda b: int(b / 1048576)
        video = {"decoder frames": mb(exp.get("videobuf2_dma_contig", 0)), "display / GPU": mb(exp.get("drm", 0)),
                 "encoder / RGA": mb(sum(v for k, v in exp.items() if k not in ("videobuf2_dma_contig", "drm")))}
        video_total = sum(video.values())
        total, free = m.get("MemTotal", 0), m.get("MemFree", 0)
        shmem_other = max(0, m.get("Shmem", 0) - video["display / GPU"])   # drm buffers are shmem pages
        programs = m.get("AnonPages", 0) + shmem_other
        cache = max(0, m.get("Cached", 0) + m.get("Buffers", 0) - m.get("Shmem", 0) + m.get("SReclaimable", 0))
        kernel = max(0, total - free - video_total - programs - cache)
        # who: Kodi, each stream, muxers, services, everything else
        rss, dmabuf = getattr(self, "proc_mem", ({}, {}))
        groups, svc, mux, other = [], {}, [0, 0], 0
        for pid, r in rss.items():
            name = comm(pid)
            v = mb(dmabuf.get(pid, 0))
            if name == "kodi-gbm":
                k = self.kodi_cache[1] or {}
                groups.append({"name": "Kodi", "what": (k.get("title") or "") if k.get("playing") else "menu",
                               "ram_mb": r, "video_mb": v, "pid": pid})
            elif name == "ffmpeg":
                u = self.users([pid])[0]
                if u["what"]:
                    groups.append({"name": u["name"], "what": u["what"], "ram_mb": r, "video_mb": v, "pid": pid})
                else:
                    mux[0] += 1; mux[1] += r
            elif name in self.SERVICES:
                svc[self.SERVICES[name]] = svc.get(self.SERVICES[name], 0) + r
            else:
                other += r
        groups.sort(key=lambda g: -(g["ram_mb"] + g["video_mb"]))
        if mux[0]:
            groups.append({"name": "stream muxers (%d)" % mux[0], "what": "", "ram_mb": mux[1], "video_mb": 0})
        if svc:
            groups.append({"name": "server", "what": ", ".join("%s %d" % (k, v) for k, v in
                                                            sorted(svc.items(), key=lambda kv: -kv[1])),
                           "ram_mb": sum(svc.values()), "video_mb": 0})
        groups.append({"name": "other programs", "what": "", "ram_mb": other, "video_mb": 0})
        used_pct = 100.0 * (total - m.get("MemAvailable", 0)) / total if total else None
        self.push("mem", used_pct)
        return {"total_mb": total, "available_mb": m.get("MemAvailable"), "free_mb": free,
                "swap_used_mb": m.get("SwapTotal", 0) - m.get("SwapFree", 0), "swap_total_mb": m.get("SwapTotal"),
                "cma_free_mb": m.get("CmaFree"), "cma_total_mb": m.get("CmaTotal"),
                "split": {"video": video_total, "programs": programs, "cache": cache, "kernel": kernel, "free": free},
                "video": video, "groups": groups, "used_pct": None if used_pct is None else round(used_pct, 1)}

    # ---- who holds which device ------------------------------------------------------------------------
    def scan_procs(self, now):
        """One pass over /proc: device holders, GPU engine time, ffmpeg pipelines, CPU per process."""
        holders = {}            # device path -> set(pid)
        gpu_ns = {}             # pid -> engine ns (dedup by drm-client-id)
        seen_clients = set()
        dmabuf, seen_bufs = {}, set()   # pid -> bytes of dma-bufs it holds (each buffer counted once)
        rss = {}                        # pid -> anonymous RSS MB (from /proc/<pid>/status)
        procs = []
        ticks = os.sysconf("SC_CLK_TCK")
        ncpu = os.cpu_count() or 1
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            st = rd("/proc/%s/stat" % pid)
            if st:
                try:
                    f = st.rsplit(")", 1)[1].split()
                    cpu_t = (int(f[11]) + int(f[12])) / ticks
                    r = self.rate("pcpu:" + pid, cpu_t, now, 100.0)
                    if r is not None and r >= 0.5:
                        procs.append({"pid": int(pid), "name": comm(pid), "cpu": round(r, 1)})
                except (IndexError, ValueError):
                    pass
            m_ = re.search(r"RssAnon:\s*(\d+)", rd("/proc/%s/status" % pid))
            if m_ and int(m_.group(1)) >= 1024:
                rss[int(pid)] = int(m_.group(1)) // 1024
            try:
                fds = os.listdir("/proc/%s/fd" % pid)
            except OSError:
                continue
            for fd in fds:
                try:
                    target = os.readlink("/proc/%s/fd/%s" % (pid, fd))
                except OSError:
                    continue
                if "dmabuf" in target:           # exported video/GPU buffer held by this process
                    info = rd("/proc/%s/fdinfo/%s" % (pid, fd))
                    sz = re.search(r"^size:\s*(\d+)", info, re.M)
                    ino = re.search(r"^ino:\s*(\d+)", info, re.M)
                    if sz and ino and ino.group(1) not in seen_bufs:
                        seen_bufs.add(ino.group(1))
                        dmabuf[int(pid)] = dmabuf.get(int(pid), 0) + int(sz.group(1))
                    continue
                if not target.startswith("/dev/"):
                    continue
                if target.startswith(("/dev/video", "/dev/mpp_service", "/dev/rga", "/dev/dri/renderD", "/dev/dri/card1")):
                    holders.setdefault(target, set()).add(int(pid))
                if target.startswith(("/dev/dri/renderD", "/dev/dri/card1")):
                    info = rd("/proc/%s/fdinfo/%s" % (pid, fd))
                    cid = re.search(r"drm-client-id:\s*(\d+)", info)
                    eng = re.search(r"drm-engine-panthor:\s*(\d+)", info)
                    if cid and eng and cid.group(1) not in seen_clients:
                        seen_clients.add(cid.group(1))
                        gpu_ns[int(pid)] = gpu_ns.get(int(pid), 0) + int(eng.group(1))
        # purge CPU counters of dead processes
        live = {"pcpu:" + p for p in os.listdir("/proc") if p.isdigit()}
        for k in [k for k in self.prev if k.startswith("pcpu:") and k not in live]:
            del self.prev[k]
        procs.sort(key=lambda p: -p["cpu"])
        self.proc_mem = (rss, dmabuf)
        return holders, gpu_ns, procs

    def users(self, pids):
        """Who holds a block: name + what it is working on (film title), pid kept for the tooltip."""
        out = []
        for pid in sorted(pids):
            name = comm(pid)
            args = cmdline(pid)
            who, what = name, ""
            if name == "kodi-gbm":
                who = "Kodi"
                k = self.kodi_cache[1] or {}
                what = (k.get("title") or "") if k.get("playing") else "menu"
            elif name == "ffmpeg":
                owner = self.owner(pid)
                who = "stream" if owner == "kodi-stream" else "ffmpeg (%s)" % owner
                src = next((args[i + 1] for i, x in enumerate(args) if x == "-i" and i + 1 < len(args)), "")
                what = "" if src.startswith("pipe:") else short_title(src)
            out.append({"pid": pid, "name": who, "what": what})
        return out

    @staticmethod
    def owner(pid):
        ppid = rd("/proc/%s/stat" % pid).rsplit(")", 1)[-1].split()[1:2]
        pargs = " ".join(cmdline(ppid[0])) if ppid else ""
        if "stream-api" in pargs:
            return "kodi-stream"
        if "patrol.py" in pargs:
            return "library-health"
        if "torrent" in pargs:
            return "torrent-api"
        return comm(ppid[0]) if ppid else "?"

    # ---- GPU ---------------------------------------------------------------------------------------------
    def gpu(self, gpu_ns, now):
        users, total = [], 0.0
        for pid, ns in gpu_ns.items():
            r = self.rate("gpu:%d" % pid, ns, now, 100.0 / 1e9)
            if r is not None:
                total += r
                if r >= 0.5:
                    users.append({"pid": pid, "name": "Kodi" if comm(pid) == "kodi-gbm" else comm(pid),
                                  "busy": round(r, 1)})
        live = {"gpu:%d" % p for p in gpu_ns}
        for k in [k for k in self.prev if k.startswith("gpu:") and k not in live]:
            del self.prev[k]
        freq = rd("/sys/class/devfreq/fb000000.gpu/cur_freq").strip()
        prof = rd("/sys/bus/platform/drivers/panthor/fb000000.gpu/profiling").strip()
        busy = min(total, 100.0) if prof in ("2", "3") else None
        self.push("gpu", busy)
        return {"busy": None if busy is None else round(busy, 1), "freq_mhz": int(freq) // 1000000 if freq else None,
                "users": sorted(users, key=lambda u: -u["busy"]),
                "note": None if busy is not None else "GPU profiling is off (gpu-performance.service sets it)"}

    # ---- video blocks ------------------------------------------------------------------------------------
    @staticmethod
    def interrupts():
        counts = {}
        for line in rd("/proc/interrupts").splitlines()[1:]:
            f = line.split()
            if not f or not f[0].rstrip(":").isdigit():
                continue
            n = sum(int(x) for x in f[1:9] if x.isdigit())
            for name in f[9:]:
                for part in name.split(","):
                    if part:
                        counts[part] = counts.get(part, 0) + n
        return counts

    def blocks(self, holders, now):
        m2m = {}
        for line in rd(M2M_STATS).splitlines():
            f = line.split()
            if len(f) >= 9:
                m2m[f[0]] = {"busy_ns": int(f[2]), "jobs": int(f[4]), "contexts": int(f[6]), "running": f[8] == "1"}
        rga_load = {}
        for m in re.finditer(r"scheduler\[(\d+)\]:\s*(\S+)\s*\n\s*load = (\d+)%", rd(RGA_LOAD)):
            rga_load[int(m.group(1))] = int(m.group(3))
        irqs = self.interrupts()
        rga_users = holders.get("/dev/rga", set())
        mpp_users = holders.get("/dev/mpp_service", set())
        out = []
        for b in BLOCKS:
            e = {k: b[k] for k in ("id", "kind", "label", "what")}
            core_pids = None
            busy = rate = None
            sessions = None
            src = None
            if b["src"] == "m2m" and b["dev"] in m2m:
                s = m2m[b["dev"]]
                busy = self.rate("busy:" + b["id"], s["busy_ns"], now, 100.0 / 1e9)
                rate = self.rate("jobs:" + b["id"], s["jobs"], now)
                sessions, src = s["contexts"], "busy counter"
            elif b["src"] == "rkvenc":
                txt = rd("/sys/bus/platform/devices/%s/load_stats" % b["dev"])
                kv = dict(l.split(None, 1) for l in txt.splitlines() if " " in l)
                if "busy_ns" in kv:
                    busy = self.rate("busy:" + b["id"], int(kv["busy_ns"]), now, 100.0 / 1e9)
                    rate = self.rate("jobs:" + b["id"], int(kv["frames"]), now)
                    sessions, src = int(kv.get("sessions", 0)), "busy counter"
                # "pids" (rkvenc since 2026-12-13): owners of the sessions pinned to this core
                if "pids" in txt.split():
                    core_pids = {int(x) for x in txt.split("pids", 1)[1].split() if x.isdigit()}
            elif b["src"] == "rga3":
                idx = 0 if b["id"].endswith("c0") else 1
                if idx in rga_load:
                    busy, src = float(rga_load[idx]), "driver load"
            if rate is None and src is None:
                key = b.get("irq", b["dev"])
                if key in irqs:
                    rate = self.rate("irq:" + b["id"], irqs[key], now)
                    src = "interrupts"
            elif rate is None and b.get("irq") in irqs:
                rate = self.rate("irq:" + b["id"], irqs[b["irq"]], now)
            if busy is not None:
                busy = max(0.0, min(busy, 100.0))
            pids = set()
            for node in self.dev_nodes.get(b["dev"], []):
                pids |= holders.get(node, set())
            # /dev/mpp_service and /dev/rga are shared by both cores: credit the users only to a core
            # that has a pinned session (encoder) or is doing work (RGA3)
            if b["src"] == "rkvenc" and core_pids is not None:
                pids |= core_pids               # exact: the driver lists who is pinned to this core
            elif b["src"] == "rkvenc" and (sessions or (busy or 0) >= 0.5):
                pids |= mpp_users               # older module: everyone holding /dev/mpp_service
            if b["src"] == "rga3" and ((busy or 0) >= 0.5 or (rate or 0) > 0):
                pids |= rga_users
            e.update(busy=None if busy is None else round(busy, 1), rate=None if rate is None else round(rate, 1),
                     sessions=sessions, source=src, users=self.users(pids))
            self.push(b["id"], busy)
            out.append(e)
        return out

    # ---- Kodi + pipelines ----------------------------------------------------------------------------------
    def kodi(self, now):
        t, cached = self.kodi_cache
        if now - t < 2:
            return cached
        info = None
        try:
            def rpc(method, params=None):
                req = urllib.request.Request(KODI_RPC, json.dumps(
                    {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode(),
                    {"Content-Type": "application/json", "Authorization": KODI_AUTH})
                with urllib.request.urlopen(req, timeout=1) as r:
                    return json.load(r).get("result")
            players = rpc("Player.GetActivePlayers") or []
            if any(p.get("type") == "video" for p in players):
                labels = ["Player.Title", "Player.Time", "Player.Duration", "Player.Process(videodecoder)",
                          "Player.Process(pixformat)", "Player.Process(videowidth)", "Player.Process(videoheight)",
                          "Player.Process(videofps)", "Player.Process(audiodecoder)", "Player.Paused"]
                L = rpc("XBMC.GetInfoLabels", {"labels": labels}) or {}
                dec = L.get("Player.Process(videodecoder)", "")
                info = {"playing": True, "title": L.get("Player.Title"), "time": L.get("Player.Time"),
                        "duration": L.get("Player.Duration"), "decoder": dec,
                        "hw": "drm_prime" in dec, "pixformat": L.get("Player.Process(pixformat)"),
                        "size": "%sx%s" % (L.get("Player.Process(videowidth)", "").replace(",", ""),
                                           L.get("Player.Process(videoheight)", "").replace(",", "")),
                        "fps": L.get("Player.Process(videofps)"), "audio": L.get("Player.Process(audiodecoder)"),
                        "paused": L.get("Player.Paused") == "true"}
            else:
                info = {"playing": False}
        except Exception:
            info = {"playing": False, "running": False}
        self.kodi_cache = (now, info)
        return info

    def pipelines(self, procs_cpu):
        cpu = {p["pid"]: p["cpu"] for p in procs_cpu}
        out = []
        for pid in os.listdir("/proc"):
            if not pid.isdigit() or comm(pid) not in ("ffmpeg", "ffprobe"):
                continue
            a = cmdline(pid)
            if not a:   # exited but not yet reaped by its parent (<defunct>): no cmdline, uses nothing
                continue
            j = " ".join(a)
            inp = None
            for i, x in enumerate(a):
                if x == "-i" and i + 1 < len(a):
                    inp = os.path.basename(a[i + 1].rstrip("/"))
                    break
            venc = None
            for i, x in enumerate(a):
                if x in ("-c:v", "-vcodec", "-codec:v") and i + 1 < len(a):
                    venc = a[i + 1]
            if "-hwaccel" in a:
                decode = "HW (%s)" % a[a.index("-hwaccel") + 1]
            elif comm(pid) == "ffprobe":
                decode = "probe"
            else:
                decode = "SW (CPU)"
            if venc in ("h264_rkmpp", "hevc_rkmpp"):
                encode = "HW VEPU580 " + venc.split("_")[0].upper()
            elif venc == "copy":
                encode = "copy (remux)"
            elif venc in ("libx264", "libx265"):
                encode = "SW " + venc[3:]
            elif "-f null" in j or j.endswith(" -"):
                encode = "none (check)"
            else:
                encode = venc or "-"
            scale = "RGA3" if "rkrga" in j else ("CPU" if re.search(r"(-vf|-filter_complex)\s+\S*scale", j) else "-")
            if inp == "pipe:0" and venc == "copy":   # kodi-stream muxer: video from the encoder pipe
                acodec = next((a[i + 1] for i, x in enumerate(a) if x in ("-c:a", "-acodec") and i + 1 < len(a)), None)
                hls = "-f hls" in j or "hls" in a
                inp = "mux of the stream above" + (" (HLS)" if hls else "")
                decode = "-"
                encode = "audio copy" if acodec == "copy" else ("audio AAC (CPU)" if acodec else "no audio")
            out.append({"pid": int(pid), "owner": self.owner(pid), "input": inp, "decode": decode, "scale": scale,
                        "encode": encode, "cpu": cpu.get(int(pid))})
        return out

    # ---- one sample ----------------------------------------------------------------------------------------
    def sample(self):
        now = time.monotonic()
        holders, gpu_ns, procs = self.scan_procs(now)
        s = {
            "time": time.time(),
            "interval": INTERVAL,
            "cpu": self.cpu(now),
            "temps": self.temps(),
            "mem": self.mem(),
            "gpu": self.gpu(gpu_ns, now),
            "blocks": self.blocks(holders, now),
            "kodi": self.kodi(now),
            "pipelines": self.pipelines(procs),
            "top": procs[:8],
        }
        s["history"] = self.history
        return s


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.chmod(OUT_DIR, 0o755)
    sm = Sampler()
    nxt = time.monotonic()
    while True:
        try:
            s = sm.sample()
            tmp = OUT + ".tmp"
            with open(tmp, "w") as fh:
                json.dump(s, fh, separators=(",", ":"))
            os.chmod(tmp, 0o644)
            os.replace(tmp, OUT)
        except Exception as e:  # keep sampling; one bad read must not kill the service
            print("sample failed: %r" % e, flush=True)
        nxt += INTERVAL
        time.sleep(max(0.05, nxt - time.monotonic()))
        if time.monotonic() - nxt > 5:
            nxt = time.monotonic()


if __name__ == "__main__":
    main()
