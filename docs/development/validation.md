# Testing a change

Before each release build, `sh tools/test-unit.sh` checks phone selection and retries, USB role switching, Motorize registration, controls, H.264 settings and the waiting screen. It also exercises the panel, update signatures, interrupted transactions and OEM restoration. The C bridge and USB role tests run under ASan and UBSan. Startup, update and restore scripts run against temporary filesystem fixtures.

Add a case under `tests/unit/` as `test_*.py`, a C program (`*.c`) or a panel test (`*.test.cjs`). The runner discovers these automatically. Selected older Python suites are registered in `tests/run_units.py`. The Python report counts methods and parameterized examples separately.

We run `sh tools/test.sh` from the repository root. The suite covers the protocol bridge, phone selection, recovery, installer transactions and driver ABI. Some installer tests need an external OEM fixture tree (`DEXTEND_OEM_TEST_ROOT`). When we report results, we list any skipped tests. For changes to packaging or rollback, we also [test the finished IMG](build.md).

### 1.8-beta bridge coverage

The pre-build C tests called all 64 functions in `probe.c` and executed 1190 of 1823 lines (65.3%, GCC `--coverage -O0`). The Android Auto queue test uses a local socket with a small send buffer and checks the complete command stream, including a single refresh after the queued button events. Separate cases exercise the 27- and 28-byte boundaries, a drained queue, Home, a phone disconnect and loss of video focus.

### 1.7-beta bridge coverage

The pre-build C tests called all 64 functions in `probe.c` and executed 1163 of 1819 lines (63.9%, GCC `--coverage -O0`). They exercise the Android Auto startup refresh on USB and Wi-Fi, including a full control queue, and verify that video resumes after a stale CCU acknowledgement or a missing EndService reply.

### 1.4-beta coverage baseline

This GCC measurement with `--coverage -O0` covers three native programs. Function coverage counts each function called at least once. Line coverage shows how much code those calls executed.

| Program | Cases | Functions | Executable lines |
|---|---|---:|---:|
| CarPlay/Android Auto bridge (`probe.c`) | Pre-build C tests | 64/64 | 1070/1796 (59.6%) |
| Same bridge | C tests plus emulated CCU sessions | 64/64 | 1496/1796 (83.3%) |
| Waiting screen | H.264 overlay tests | 12/12 | 122/135 (90.4%) |
| iPhone USB role switch | Controller responses and write failures | 1/1 | 38/38 (100%) |

### Hardware checks

On the motorcycle, we check video, controls and audio separately. For a restart test, we compare the boot identifier before and after. For Android Auto geometry changes, we check the map edges, navigation bar and joystick on the target display. We record the build and equipment alongside each result in [hardware compatibility](compatibility.md).

© 2026 Overev · [overev.com](https://overev.com/)
