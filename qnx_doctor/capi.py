"""Check C/C++ sources for common QNX Neutrino API misuse.

Rules target the mistakes that bite newcomers porting to QNX 8.0:
unchecked IPC return values (MsgSend/ChannelCreate/ConnectAttach/
name_attach all report failure via -1 + errno), interrupt handlers
attached without I/O privilege, and pulse-vs-message confusion.
These are heuristics over tokenised source, not a full parser; every
rule is conservative (only fires on clear patterns).
"""
from __future__ import annotations

import re

from .findings import Finding

# Functions returning -1 on failure that must not be called as bare statements.
CHECKED_FUNCS = {
    "MsgSend": "a failed MsgSend leaves the reply buffer untouched; check for -1 and errno",
    "MsgSendv": "check the return value; -1 means the message was never delivered",
    "MsgReceive": "MsgReceive returns -1 on error and >0 for a real message; 0 is a pulse",
    "ChannelCreate": "ChannelCreate returns -1 on failure; the chid is used by every later call",
    "ConnectAttach": "ConnectAttach returns -1 on failure; MsgSend on it would fail obscurely",
    "name_attach": "name_attach returns NULL on failure (name already taken is the classic case)",
    "InterruptAttach": "InterruptAttach returns -1 on failure; the handler would never run",
    "InterruptAttachEvent": "InterruptAttachEvent returns -1 on failure",
    "TimerCreate": "TimerCreate returns -1 on failure; pulses would never arrive",
}
CALL_RE = {name: re.compile(rf"\b{name}\s*\(") for name in CHECKED_FUNCS}


def _strip_comments_strings(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
    text = re.sub(r"'(?:\\.|[^'\\])'", "' '", text)
    return text


def analyze_c_source(path: str, rel: str) -> list[Finding]:
    findings: list[Finding] = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    code = _strip_comments_strings(raw)
    lines = code.splitlines()

    def add(rule, sev, line, msg, fix=""):
        findings.append(Finding(rule, sev, rel, line, msg, fix))

    # C001: bare-statement call to a must-check QNX function
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        for name, why in CHECKED_FUNCS.items():
            if CALL_RE[name].search(stripped) and re.match(rf"{name}\s*\(", stripped):
                add("C001", "warning", i,
                    f"return value of {name}() is ignored — {why}",
                    f"capture and check it, e.g. if ({name}(...) == -1) {{ perror(\"{name}\"); }}")

    # C002: interrupt attach without ThreadCtl(_NTO_TCTL_IO) anywhere in file
    if re.search(r"\bInterruptAttach(Event)?\s*\(", code) and "_NTO_TCTL_IO" not in code:
        line = next(i for i, l in enumerate(lines, 1)
                    if re.search(r"\bInterruptAttach(Event)?\s*\(", l))
        add("C002", "error", line,
            "InterruptAttach used but ThreadCtl(_NTO_TCTL_IO, 0) never appears; "
            "attaching an interrupt handler requires I/O privilege and will fail with EPERM",
            "call ThreadCtl(_NTO_TCTL_IO, 0) before InterruptAttach (process needs root/ability)")

    # C003: MsgReceive result compared only to -1 (pulses return 0)
    for i, line in enumerate(lines, 1):
        if re.search(r"MsgReceive\s*\([^)]*\)\s*==\s*-1", line) or \
           re.search(r"==\s*-1\s*\)[^{]*MsgReceive", line):
            add("C003", "info", i,
                "MsgReceive checked only against -1; remember 0 means a pulse arrived, "
                ">0 is a message rcvid that must be replied to",
                "handle rcvid == 0 (pulse) separately from rcvid > 0 (message)")

    # C004: name_attach without dispatch/name header include (likely missing decl)
    if re.search(r"\bname_attach\s*\(", code) and "sys/dispatch.h" not in raw \
            and "sys/name.h" not in raw:
        line = next(i for i, l in enumerate(lines, 1) if "name_attach" in l)
        add("C004", "warning", line,
            "name_attach used without #include <sys/dispatch.h>; implicit declarations "
            "are errors with modern qcc/GCC defaults",
            "add #include <sys/dispatch.h>")

    # C005: MsgSend with NULL reply but non-zero reply length (or vice versa)
    for i, line in enumerate(lines, 1):
        m = re.search(r"MsgSend\s*\(([^;]*)\)", line)
        if m:
            args = [a.strip() for a in m.group(1).split(",")]
            if len(args) == 5 and args[3] == "NULL" and args[4] not in ("0", "NULL"):
                add("C005", "error", i,
                    "MsgSend reply buffer is NULL but reply length is non-zero; "
                    "the kernel will fault/copy nowhere on reply",
                    "pass a real reply buffer, or set both reply pointer and length to 0/NULL")

    return findings
