"""Analyze mkifs IFS buildfiles (*.build) for QNX 8.0 images.

Grammar (QNX mkifs reference): each line is `[attributes] file_spec`,
`#` starts a comment, `target=host` renames, `target={ ... }` inlines
contents. The [virtual=...] bootstrap block lists executables whose
first entry must be the startup-* program and whose last must be
procnto; PATH/LD_LIBRARY_PATH set before procnto become image defaults.
[+script] blocks run after procnto starts; every command they invoke
must exist in the image (or on a filesystem started earlier).
"""
from __future__ import annotations

import os
import re

from .findings import Finding

KNOWN_ATTRS = {
    "virtual", "physical", "script", "raw", "compress", "autolink",
    "optional", "keeplinked", "type", "uid", "gid", "perms", "search",
    "data", "code", "module", "session", "argv0", "pri", "policy",
    "uid_gid", "filter", "link", "dir", "fifo",
}
ATTR_RE = re.compile(r"^\[([^\]]*)\]\s*(.*)$")
# Commands procnto/the shell provide without an image entry (conservative set).
BUILTINS = {"reopen", "waitfor", "display_msg", "procmgr_symlink", "cd",
            "export", "echo", "sleep", "mount", "ln", "mkdir"}


def _parse(text: str):
    """Return list of dicts: {line, attrs:[(name,value)], spec, block:[(line,text)]}."""
    entries = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        lineno = i + 1
        i += 1
        line = raw.split("#", 1)[0].strip() if " #" in raw or raw.strip().startswith("#") else raw.strip()
        if not line:
            continue
        attrs = []
        m = ATTR_RE.match(line)
        if m:
            for tok in m.group(1).split():
                tok = tok.lstrip("+-")
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    attrs.append((k, v.strip('"')))
                else:
                    attrs.append((tok, ""))
            line = m.group(2).strip()
        block = []
        if line.endswith("{"):
            spec = line[:-1].strip()
            depth = 1
            while i < len(lines) and depth:
                inner = lines[i].strip()
                if inner == "}":
                    depth -= 1
                elif inner:
                    block.append((i + 1, inner))
                i += 1
            entries.append({"line": lineno, "attrs": attrs, "spec": spec, "block": block})
        elif line:
            entries.append({"line": lineno, "attrs": attrs, "spec": line, "block": block})
    return entries


def _target_of(spec: str) -> str:
    spec = spec.strip().rstrip("=").strip()
    if "=" in spec:
        return spec.split("=", 1)[0].strip()
    return spec


def analyze_ifs_buildfile(path: str, rel: str) -> list[Finding]:
    findings: list[Finding] = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        entries = _parse(fh.read())

    def add(rule, sev, line, msg, fix=""):
        findings.append(Finding(rule, sev, rel, line, msg, fix))

    image_files: dict[str, int] = {}   # basename -> line
    targets: dict[str, int] = {}
    bootstrap = None
    scripts = []

    for e in entries:
        attr_names = [a for a, _ in e["attrs"]]
        for name, _v in e["attrs"]:
            if name not in KNOWN_ATTRS:
                add("IFS001", "warning", e["line"],
                    f"unknown mkifs attribute '[{name}]' (typo? mkifs will reject or ignore it)",
                    "check the attribute name against the mkifs reference")
        target = _target_of(e["spec"])
        if target:
            if target in targets:
                add("IFS002", "warning", e["line"],
                    f"duplicate image target '{target}' (first defined on line {targets[target]}); "
                    "the later entry wins silently",
                    "remove one of the two entries")
            targets[target] = e["line"]
            image_files[os.path.basename(target)] = e["line"]
        if "virtual" in attr_names:
            bootstrap = e
        if "script" in attr_names:
            scripts.append(e)

    # IFS003/4/5: bootstrap block shape
    if bootstrap is None:
        add("IFS003", "error", 0,
            "no [virtual=...] bootstrap block; mkifs cannot build a bootable image without one",
            "add e.g. [virtual=aarch64le,raw] .bootstrap = { startup-<board> ... PATH=/proc/boot procnto }")
    else:
        cmds = [t for _ln, t in bootstrap["block"]]
        execs = [c.split()[-1] for c in cmds if c.split()]
        if not execs or not os.path.basename(execs[0]).startswith("startup-"):
            add("IFS004", "error", bootstrap["line"],
                "first bootstrap executable must be the startup-* program for the target",
                "list startup-<board> first in the [virtual=...] block")
        if not execs or os.path.basename(execs[-1]) != "procnto":
            add("IFS005", "error", bootstrap["line"],
                "last bootstrap executable must be procnto (the process manager)",
                "end the bootstrap block with: PATH=/proc/boot procnto")
        elif not any("PATH=/proc/boot" in c for c in cmds):
            add("IFS006", "warning", bootstrap["line"],
                "procnto is started without PATH=/proc/boot; image binaries in /proc/boot "
                "won't be found by name at boot",
                "use: PATH=/proc/boot procnto")

    # IFS007: libc + dynamic loader link
    if "libc.so" not in image_files and not any(b.startswith("libc.so") for b in image_files):
        add("IFS007", "error", 0,
            "libc.so is not in the image; dynamically linked QNX binaries cannot start",
            "add libc.so (and the [type=link] /usr/lib/ldqnx.so.2=/proc/boot/libc.so entry)")
    if not any("ldqnx" in t for t in targets):
        add("IFS008", "warning", 0,
            "no ldqnx.so.2 link entry; the ELF interpreter path /usr/lib/ldqnx.so.2 may not resolve",
            "add: [type=link] /usr/lib/ldqnx.so.2=/proc/boot/libc.so")

    # IFS009: script commands must exist in the image
    for script in scripts:
        for lineno, cmdline in script["block"]:
            cmdline = re.sub(r"^\[[^\]]*\]\s*", "", cmdline)
            tokens = [t for t in cmdline.replace("&", " ").split()
                      if "=" not in t.split("/")[0] or t.startswith("/")]
            if not tokens:
                continue
            cmd = os.path.basename(tokens[0])
            if cmd in BUILTINS or cmd.startswith("$"):
                continue
            if cmd not in image_files:
                add("IFS009", "error", lineno,
                    f"boot script runs '{cmd}' but it is not in the IFS image; "
                    "boot will fail with 'no such file' unless another filesystem provides it first",
                    f"add {cmd} to the buildfile (or start its filesystem before this line)")

    return findings
