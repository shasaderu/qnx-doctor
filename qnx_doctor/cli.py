"""qnx-doctor CLI: scan a QNX 8.0 project tree and report findings."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .capi import analyze_c_source
from .findings import Finding
from .ifs import analyze_ifs_buildfile
from .makefiles import analyze_common_mk, analyze_variant_dirs

C_EXTS = {".c", ".cc", ".cpp", ".cxx", ".C", ".h", ".hpp"}
SKIP_DIRS = {".git", "__pycache__", "node_modules"}


def scan(root: str) -> list[Finding]:
    root = os.path.abspath(root)
    findings: list[Finding] = []
    findings.extend(analyze_variant_dirs(root))
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if name == "common.mk":
                findings.extend(analyze_common_mk(path, rel, root))
            elif name.endswith(".build"):
                findings.extend(analyze_ifs_buildfile(path, rel))
            elif os.path.splitext(name)[1] in C_EXTS:
                findings.extend(analyze_c_source(path, rel))
    findings.sort(key=lambda f: (f.path, f.line, f.rule))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="qnx-doctor",
        description="Host-side static analysis for QNX 8.0 projects: "
                    "recursive makefiles, mkifs IFS buildfiles, and QNX C API usage. "
                    "Runs anywhere Python 3.10+ runs — no QNX SDP or target hardware needed.")
    parser.add_argument("path", nargs="?", default=".",
                        help="project directory to scan (default: current directory)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (json for CI)")
    parser.add_argument("--fail-on", choices=("error", "warning", "never"), default="error",
                        help="lowest severity that makes the exit code non-zero")
    parser.add_argument("--version", action="version", version=f"qnx-doctor {__version__}")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.path):
        print(f"qnx-doctor: '{args.path}' is not a directory", file=sys.stderr)
        return 2

    findings = scan(args.path)
    counts = {sev: sum(1 for f in findings if f.severity == sev)
              for sev in ("error", "warning", "info")}

    if args.format == "json":
        print(json.dumps({
            "tool": "qnx-doctor", "version": __version__, "target": "QNX 8.0",
            "summary": counts,
            "findings": [f.to_dict() for f in findings],
        }, indent=2))
    else:
        for f in findings:
            print(f.format())
        print(f"\nqnx-doctor: {counts['error']} error(s), {counts['warning']} warning(s), "
              f"{counts['info']} info — target QNX 8.0")

    if args.fail_on == "never":
        return 0
    if counts["error"]:
        return 1
    if args.fail_on == "warning" and counts["warning"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
