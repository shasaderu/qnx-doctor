"""Analyze QNX recursive-makefiles (common.mk) for QNX SDP 8.0.

Facts encoded here come from the QNX SDP 8.0 documentation
("Conventions for Makefiles and Directories", qrules.mk reference):
- common.mk starts with the QCONFIG include and ends with
  `include $(MKFILES_ROOT)/qtargets.mk`.
- NAME defaults to the project directory basename; SRCS defaults to all
  *.s/*.S/*.c/*.cc in SRCVPATH; LIBS is a list of library *stems*.
- Since QNX Neutrino 7.1, CCFLAGS reaches only the C compiler (qcc);
  C++ flags must go in CXXFLAGS.
- Variant directories are <project>/nto/<cpu>/<variant>; QNX 8.0 CPUs
  are aarch64le and x86_64 (32-bit arm/x86 were dropped after 7.x).
- Project makefiles must not hardcode compiler names or absolute paths;
  qconfig.mk macros provide them.
"""
from __future__ import annotations

import os
import re

from .findings import Finding

QNX8_CPUS = {"aarch64le", "x86_64"}
LEGACY_CPUS = {"arm", "armle", "armv7", "armle-v7", "x86", "ppcbe", "shle", "mipsle"}
KNOWN_VARS = {
    "NAME", "SRCS", "LIBS", "CCFLAGS", "CXXFLAGS", "CPPFLAGS", "LDFLAGS",
    "EXTRA_SRCVPATH", "EXTRA_INCVPATH", "EXTRA_LIBVPATH", "EXCLUDE_OBJS",
    "INSTALLDIR", "USEFILE", "PINFO", "SO_VERSION", "OPTIMIZE_TYPE",
    "SRCVPATH", "LIBVPATH", "INCVPATH", "DEFFILE", "LIST", "EARLY_DIRS", "CC", "CXX",
    "LATE_DIRS", "QCONFIG", "VARIANT_LIST", "CHECKFORCE", "MAKEFILE",
}
ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(\+?=|:=|\?=)\s*(.*?)\s*$")
HARDCODED_TOOL_RE = re.compile(
    r"(?<![\w$])(/[\w./-]*/)?(qcc|q\+\+|gcc|g\+\+|ntoaarch64-gcc|ntox86_64-gcc)\b"
)


def _logical_lines(text: str):
    """Yield (lineno, line) joining backslash continuations, skipping comments."""
    buf, start = "", None
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].rstrip()
        if start is None:
            start = i
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        buf += line
        yield start, buf.strip()
        buf, start = "", None
    if buf.strip():
        yield start or 1, buf.strip()


def parse_common_mk(text: str) -> dict:
    """Return {var: (value, lineno)} for simple assignments (last wins, += appends)."""
    vars_: dict[str, tuple[str, int]] = {}
    for lineno, line in _logical_lines(text):
        m = ASSIGN_RE.match(line)
        if not m:
            continue
        name, op, value = m.groups()
        if op == "+=" and name in vars_:
            vars_[name] = (" ".join((vars_[name][0] + " " + value).split()), vars_[name][1])
        elif op == "?=" and name in vars_:
            continue
        else:
            vars_[name] = (value, lineno)
    return vars_


def analyze_common_mk(path: str, rel: str, project_root: str) -> list[Finding]:
    findings: list[Finding] = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    lines = list(_logical_lines(text))
    vars_ = parse_common_mk(text)
    proj_dir = os.path.dirname(path)

    def add(rule, sev, line, msg, fix=""):
        findings.append(Finding(rule, sev, rel, line, msg, fix))

    # MK001/MK002: required includes
    if not re.search(r"include\s+\$\(QCONFIG\)", text):
        add("MK001", "error", 0,
            "common.mk does not include $(QCONFIG); the QNX makefile system "
            "macros (compiler, install roots) will be undefined",
            "start the file with: ifndef QCONFIG / QCONFIG=qconfig.mk / endif / include $(QCONFIG)")
    if not re.search(r"include\s+\$\(MKFILES_ROOT\)/qtargets\.mk", text):
        add("MK002", "error", 0,
            "common.mk does not include $(MKFILES_ROOT)/qtargets.mk; no build targets are defined",
            "end the file with: include $(MKFILES_ROOT)/qtargets.mk")

    # MK003: SRCS entries must exist (relative to project dir / EXTRA_SRCVPATH)
    search_dirs = [proj_dir]
    for var in ("EXTRA_SRCVPATH", "SRCVPATH"):
        if var in vars_:
            for d in vars_[var][0].split():
                d = d.replace("$(PROJECT_ROOT)", proj_dir).replace("$(PRODUCT_ROOT)",
                                                                    os.path.dirname(proj_dir))
                if "$" not in d:
                    search_dirs.append(os.path.join(proj_dir, d))
    if "SRCS" in vars_:
        value, lineno = vars_["SRCS"]
        for src in value.split():
            if "$" in src:
                continue
            if not any(os.path.isfile(os.path.join(d, src)) for d in search_dirs):
                add("MK003", "error", lineno,
                    f"SRCS lists '{src}' but no such file exists in the project "
                    f"(searched: {', '.join(os.path.relpath(d, project_root) for d in search_dirs)})",
                    "fix the filename or add its directory to EXTRA_SRCVPATH")

    # MK004: LIBS are stems, not filenames/flags
    if "LIBS" in vars_:
        value, lineno = vars_["LIBS"]
        for lib in value.split():
            if lib.startswith("-l") or lib.endswith((".so", ".a")) or "/" in lib:
                add("MK004", "warning", lineno,
                    f"LIBS entry '{lib}' looks like a flag/filename; LIBS takes library stems",
                    f"use the stem only, e.g. LIBS+={re.sub(r'^lib', '', re.sub(r'^-l', '', lib).removesuffix('.so').removesuffix('.a').split('/')[-1])}")

    # MK005: CCFLAGS vs CXXFLAGS trap (7.1+), only when C++ sources exist
    has_cxx = any(
        f.endswith((".cc", ".cpp", ".cxx", ".C"))
        for f in os.listdir(proj_dir) if os.path.isfile(os.path.join(proj_dir, f))
    ) or ("SRCS" in vars_ and re.search(r"\.(cc|cpp|cxx)\b", vars_["SRCS"][0]))
    if has_cxx and "CCFLAGS" in vars_ and "CXXFLAGS" not in vars_:
        add("MK005", "warning", vars_["CCFLAGS"][1],
            "project has C++ sources but only CCFLAGS is set; since QNX 7.1 "
            "CCFLAGS reaches qcc only, so C++ files silently miss these flags",
            "mirror the flags into CXXFLAGS (or move shared flags there)")

    # MK006: hardcoded compiler / absolute tool paths
    for lineno, line in lines:
        if line.startswith(("include", "ifndef", "endif", "define", "endef")):
            continue
        m = HARDCODED_TOOL_RE.search(line)
        if m and "=" in line:
            add("MK006", "warning", lineno,
                f"hardcoded compiler '{m.group(0)}' in common.mk; QNX docs require "
                "using qconfig.mk macros instead of compiler names/absolute paths",
                "remove the assignment and let qconfig.mk/qtargets.mk pick the tool")

    # MK007: unknown variable (typo guard) — only ALL-CAPS names
    for name, (_value, lineno) in vars_.items():
        if name.isupper() and name not in KNOWN_VARS and not name.startswith(
                ("LIBPREF_", "LIBPOST_", "OBJPREF_", "OBJPOST_", "VFLAG_")):
            add("MK007", "info", lineno,
                f"variable '{name}' is not a documented qrules.mk macro (typo?)",
                "check spelling against the qrules.mk reference")

    # MK008: USEFILE must exist
    if "USEFILE" in vars_:
        value, lineno = vars_["USEFILE"]
        if "$" not in value and not os.path.isfile(os.path.join(proj_dir, value)):
            add("MK008", "warning", lineno,
                f"USEFILE='{value}' not found; the use-message will be missing from the binary",
                "create the usefile or fix the path")

    return findings


def analyze_variant_dirs(project_root: str) -> list[Finding]:
    """Check nto/<cpu>/<variant> directory layout anywhere under the project."""
    findings: list[Finding] = []
    for dirpath, dirnames, _ in os.walk(project_root):
        if os.path.basename(dirpath) != "nto":
            continue
        for cpu in sorted(dirnames):
            rel = os.path.relpath(os.path.join(dirpath, cpu), project_root)
            if cpu in LEGACY_CPUS:
                findings.append(Finding(
                    "MK009", "error", rel, 0,
                    f"variant CPU directory '{cpu}' is not a QNX 8.0 target "
                    f"(8.0 supports: {', '.join(sorted(QNX8_CPUS))}); this variant will not build with SDP 8.0",
                    "rename/recreate the variant with addvariant, e.g. addvariant nto aarch64le o"))
            elif cpu not in QNX8_CPUS:
                findings.append(Finding(
                    "MK010", "warning", rel, 0,
                    f"unrecognised CPU directory '{cpu}' under nto/ "
                    f"(QNX 8.0: {', '.join(sorted(QNX8_CPUS))})",
                    "check the directory name; common.mk derives CPU from the path"))
    return findings
