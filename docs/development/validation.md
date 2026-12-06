# Testing a change

## Bluetooth comparison across pairing attempts

A passive hci0 observer tracks connection setup, both devices’ capabilities and the current comparison request. A new attempt invalidates the previous digits, any pending render and unsent card frames. The bridge finishes any SDL message already in transmission, then sends the current status when transport credit allows. The factory Bluetooth process handles consent.

The transport regression checks the numeric field in the first received SDL picture after a retry on the same device, a switch to another device, cancellation and reconnection without comparison. Unit coverage includes identical digits across attempts, expiry and transitions during rendering or transmission. Physical display latency still requires motorcycle validation.

Before each release build, `sh tools/test-unit.sh` checks phone selection and retries, USB role switching, Motorize registration, controls, H.264 settings and the waiting screen. It also exercises the panel, update signatures, interrupted transactions and OEM restoration. The C bridge and USB role tests run under ASan and UBSan. Startup, update and restore scripts run against temporary filesystem fixtures.

Add a case under `tests/unit/` as `test_*.py`, a C program (`*.c`) or a panel test (`*.test.cjs`). The runner discovers these automatically. Selected older Python suites are registered in `tests/run_units.py`. The Python report counts methods and parameterized examples separately.

We run `sh tools/test.sh` from the repository root. The suite covers the protocol bridge, phone selection, recovery, installer transactions and driver ABI. Some installer tests need an external OEM fixture tree (`DEXTEND_OEM_TEST_ROOT`). When we report results, we list any skipped tests. For changes to packaging or rollback, we also [test the finished IMG](build.md).

### Wireless Android Auto service recovery

The 2026.07.31.1733 bench adapter started in OEM Android work mode 4 and did
not advertise AAP in SDP. Starting the same OEM Bluetooth executable with
mode 1 in RAM restored AAP, hands-free presentation, and Android Auto video.
The 2025.02.25.1521 control already advertised AAP and projected video.

The auto supervisor checks local SDP after a Bluetooth process change and
periodically while idle. Two complete responses without AAP allow a bounded
restart using the existing private mode-1 mount. An incomplete or unavailable
response is retried. Pairing, an active link or projection defers recovery.
The existing EIR and listener recovery runs on the replacement process.

Validate the packaged build by cold-starting both OEM versions with the same
Android phone. On 2026, check AAP registration and the first video frame after
initial start and Bluetooth process loss. On 2025, check that the existing
process is preserved. Also verify wireless CarPlay reconnects after a cold
start and that an active session defers Bluetooth recovery.

### SDL client and host tests for 1.9-beta

The build starts from local 1.8-beta commit `8b8e834`. The bridge tests exercise seven USB protocol versions (2, 3, 4 and 5.0–5.3), multipart registration, MTU-based H.264 fragmentation, HMI window changes and video refusal. Five passes included secondary-transport-only video, explicit HMI refusal, an incompatible video format and a conflicting size returned in the video start acknowledgement.

The ARM bridge ran under QEMU. SDL Core 8.2.0 with the Yamaha button fixture decoded H.264 from a simulated phone through the production `--live` entry point, delivered a button press and resumed projection in v4 and v5.3. For v5 the relay refused the first legacy start request. Core handled the next negotiation with an HMI fixture advertising RAW/H.264. Another session with video explicitly unavailable stayed connected without video. A reused bench also returned “Buttons component does not respond”. Both protocol versions delivered the button on fresh hosts.

Five v4 sessions exercised seven window transitions each and checked the waiting picture byte for byte. C fixtures called 78 of 82 bridge functions. Together with PTY sessions they called all 82 and executed 1753 of 2208 lines (79.4%, GCC `--coverage -O0`). Physical 1.9-beta tests on LYWW20 and LYWW24 remain open, particularly decoder wake and recovery without an ignition cycle.

In signed build `202611220007`, Core decoded 39 frames with v4 and 38 with v5.3 from the extracted ARM bridge. Both runs delivered a button press and decoded frames after navigation resumed. Frame counts depend on when the test exits. The pre-build gate passed 213 Python test methods with 803 parameterized examples. The emulator passed 42 tests. The general host suite skipped 12 cases that require facilities such as mount namespaces or built artifacts. The release build separately passed all 26 service tests and nine installation and OEM restoration tests with the finished image. A separate simulated update from 1.8-beta retained both Bluetooth bonds, reset manual phone priority and accepted a new priority. Reinstallation detected the existing build, and removal restored the OEM setup.

**Recovery in each SDL version.** The ARM bridge from the 1.9-beta image ran two scenarios per version against a simulated head unit. Each version and scenario combination ran five times. All 70 trials passed. For v2, v3 and v4, withholding one acknowledgement restarted the video service while the control session and phone connection survived. For v5.0–v5.3 the adapter sent 12 consecutive frames without legacy acknowledgements. When the bench stopped reading USB, the adapter detected a stalled write. Once the bench made the transport available again, the adapter established a new head unit session and accepted a fresh picture over the original phone connection. A separate wireless CarPlay source-loss test for every version compared the first waiting picture with the packaged asset and verified that the first picture sent after the phone returned was a keyframe. These tests cover transport and frame ordering. The behavior of the physical Yamaha decoder and menu after such an event still needs a motorcycle trial. [Recovery tests](../../tests/test_recovery.py)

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
