# qnx-doctor

**Host-side static analysis for QNX 8.0 projects** — catch the build-file and
API mistakes that normally surface as cryptic `qcc`/`mkifs` failures or, worse,
a target that doesn't boot, *before* you ever invoke the SDP.

qnx-doctor runs anywhere Python 3.10+ runs (Linux, macOS, Windows). It needs
**no QNX SDP install and no target hardware**, which makes it a natural fit
for CI and for newcomers arriving via
[QNX Everywhere](https://qnx.software) who are still setting up their first
QNX 8.0 workspace.

- **QNX version targeted:** QNX 8.0 (QNX Neutrino RTOS, SDP 8.0)
- **Targets analysed:** `aarch64le` and `x86_64` (the QNX 8.0 CPU variants),
  including QEMU and Raspberry Pi 5 class boards
- **Toolchain:** none required to run qnx-doctor itself; it analyses projects
  built with the SDP 8.0 `qcc`/`q++` toolchain and `mkifs`

## What it checks

### Recursive makefiles (`common.mk`) — rules MK001–MK010
- Missing `include $(QCONFIG)` / `include $(MKFILES_ROOT)/qtargets.mk`
- `SRCS` entries that don't exist on disk (honouring `EXTRA_SRCVPATH`)
- `LIBS` given flags/filenames (`-lm`, `libsocket.so`) instead of stems
- The QNX 7.1+ trap: C++ project with only `CCFLAGS` set (flags silently
  never reach `q++`; they belong in `CXXFLAGS`)
- Hardcoded compiler names/absolute paths (QNX docs: use `qconfig.mk` macros)
- Typo'd `qrules.mk` variable names, missing `USEFILE`
- Variant directories for CPUs QNX 8.0 no longer supports (`armv7`, `x86`, …)

### IFS buildfiles (`*.build`, for `mkifs`) — rules IFS001–IFS009
- Bootstrap block shape: first executable must be `startup-*`, last must be
  `procnto`, `PATH=/proc/boot` present
- `libc.so` present and the `/usr/lib/ldqnx.so.2` interpreter link in place
- Boot-script commands that aren't actually in the image (the classic
  "boots to nothing" bug)
- Duplicate image targets, unknown/typo'd mkifs attributes

### QNX C/C++ API usage — rules C001–C005
- Ignored return values of `MsgSend`, `ChannelCreate`, `ConnectAttach`,
  `name_attach`, `InterruptAttach`, `TimerCreate`, …
- `InterruptAttach` without `ThreadCtl(_NTO_TCTL_IO, 0)` (fails with `EPERM`)
- `MsgReceive` pulse handling (`rcvid == 0`), missing `<sys/dispatch.h>`,
  `MsgSend` with a NULL reply buffer but non-zero reply length

Every finding carries a file, line, severity, and a concrete `fix:` hint.

## Usage

```sh
# scan a project (text report, exit 1 if any error)
python3 -m qnx_doctor.cli path/to/project

# CI mode: JSON output, fail on warnings too
python3 -m qnx_doctor.cli --format json --fail-on warning path/to/project
```

No installation step: clone and run. Or `pip install .` to get the
`qnx-doctor` command (see `pyproject.toml`).

Try it on the bundled examples:

```sh
python3 -m qnx_doctor.cli examples/bad-project   # 9 errors, 11 warnings, with fixes
python3 -m qnx_doctor.cli examples/good-project  # clean
```

## Example output

The bundled `examples/bad-project` is deliberately broken — a `common.mk`
missing its QNX includes, an IFS buildfile that would boot to nothing, and
Neutrino API misuse. Every finding names the file, line, rule, and a
concrete `fix:`:

![qnx-doctor on examples/bad-project: 9 errors, 11 warnings, each with a fix](docs/screenshots/bad-project.png)

A clean project exits 0, so it drops straight into CI:

![qnx-doctor on examples/good-project: 0 errors, exit code 0](docs/screenshots/good-project.png)

`--format json` emits the same findings machine-readably for CI tooling:

![qnx-doctor JSON output with summary counts and per-finding rule, severity, path, message, and fix](docs/screenshots/json-output.png)

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## Why

QNX 8.0 is now free for non-commercial use through QNX Everywhere, so a wave
of developers is meeting recursive makefiles and `mkifs` buildfiles for the
first time. The failure modes above are exactly the ones that cost them an
evening: a variant directory for a CPU 8.0 dropped, C++ flags that never
reach the compiler, a boot script launching a driver that isn't in the image.
qnx-doctor turns those into a two-second host-side check with a fix attached.

## License

MIT — see [LICENSE](LICENSE).
