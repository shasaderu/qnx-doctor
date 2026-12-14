"""Build the <3min demo video from real qnx-doctor terminal output."""
import os
import subprocess
import textwrap

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1280, 720
BG, INK, MUTED, ACCENT = (255, 255, 255), (17, 24, 39), (107, 114, 128), (220, 38, 38)
TERM_BG, TERM_INK = (17, 24, 39), (229, 231, 235)

def font(size, bold=False, mono=False):
    names = (["DejaVuSansMono-Bold.ttf"] if mono and bold else
             ["DejaVuSansMono.ttf"] if mono else
             ["DejaVuSans-Bold.ttf"] if bold else ["DejaVuSans.ttf"])
    for base in ("/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/"):
        for n in names:
            p = base + n
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def slide(title, body_lines, caption, fname, mono_body=False, title_size=44):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=ACCENT)
    d.text((64, 48), title, font=font(title_size, bold=True), fill=INK)
    y = 140
    if mono_body:
        d.rounded_rectangle([48, y - 16, W - 48, H - 110], radius=14, fill=TERM_BG)
        f = font(18, mono=True)
        for line in body_lines:
            d.text((72, y), line, font=f, fill=TERM_INK)
            y += 27
    else:
        f = font(30)
        for line in body_lines:
            d.text((64, y), line, font=f, fill=INK)
            y += 46
    d.text((64, H - 64), caption, font=font(24), fill=MUTED)
    img.save(os.path.join(HERE, fname))
    return fname

def wrap_term(text, width=96, max_lines=17):
    out = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        out.extend(textwrap.wrap(raw, width, subsequent_indent="    ") or [""])
    return out[:max_lines]

bad = open(os.path.join(HERE, "bad.txt")).read()
good = open(os.path.join(HERE, "good.txt")).read().strip()
tests = open(os.path.join(HERE, "tests.txt")).read()

slides = [
    (slide("qnx-doctor",
           ["Host-side static analysis for QNX 8.0 projects",
            "",
            "Catch build-file and API mistakes before qcc / mkifs do —",
            "or before the target silently fails to boot.",
            "",
            "No QNX SDP. No target hardware. Just Python 3.10+."],
           "QNX Global Hackathon — Developer Tooling & Host Tools", "s1.png"), 14),
    (slide("The problem",
           ["QNX 8.0 is free via QNX Everywhere. New developers meet:",
            "",
            "•  recursive makefiles (common.mk, variant dirs)",
            "•  mkifs IFS buildfiles (bootstrap, boot scripts)",
            "•  Neutrino IPC APIs (MsgSend, pulses, interrupts)",
            "",
            "Each has failure modes that cost an evening to debug."],
           "qnx-doctor turns them into a two-second host-side check", "s2.png"), 16),
    (slide("$ qnx-doctor examples/bad-project",
           wrap_term(bad), "Real output — every finding carries a concrete fix",
           "s3.png", mono_body=True, title_size=36), 30),
    (slide("What it checks",
           ["common.mk   MK001–MK010  includes, SRCS, LIBS stems,",
           "            CCFLAGS/CXXFLAGS trap, dead CPU variants",
           "IFS .build  IFS001–IFS009 bootstrap order, libc/ldqnx,",
           "            boot-script commands missing from image",
           "C/C++ API   C001–C005    unchecked MsgSend/ChannelCreate,",
           "            InterruptAttach without _NTO_TCTL_IO"],
           "Rules grounded in the QNX SDP 8.0 documentation", "s4.png"), 22),
    (slide("$ qnx-doctor examples/good-project",
           ["$ python3 -m qnx_doctor examples/good-project", "", good, "",
            "$ python3 -m unittest discover -s tests -v", ""]
           + wrap_term(tests, max_lines=10),
           "Clean project passes; test suite green", "s5.png", mono_body=True, title_size=36), 24),
    (slide("CI-ready",
           ["$ qnx-doctor --format json --fail-on warning myproject",
            "",
            "JSON findings, severity-based exit codes, zero dependencies.",
            "",
            "Targets QNX 8.0 (aarch64le / x86_64, QEMU, Raspberry Pi 5).",
            "MIT licensed. github.com/shasaderu/qnx-doctor"],
           "qnx-doctor — build for QNX 8.0 with confidence", "s6.png"), 16),
]

with open(os.path.join(HERE, "concat.txt"), "w") as fh:
    for fname, dur in slides:
        fh.write(f"file '{fname}'\nduration {dur}\n")
    fh.write(f"file '{slides[-1][0]}'\n")

out = os.path.join(HERE, "qnx-doctor-demo.mp4")
subprocess.run([
    "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(HERE, "concat.txt"),
    "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
    "-c:a", "aac", out,
], check=True, capture_output=True)
probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", out], capture_output=True, text=True)
print(f"video: {out} duration={float(probe.stdout):.1f}s size={os.path.getsize(out)}B")
