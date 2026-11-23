# Testing a change

## 1.15-beta, build 202611230012

The Polish card and panel now use “smartfon”. The connection heading uses the existing artwork and typeface. The signed image’s renderer displayed the full instruction and six-digit comparison value. In synthetic Bluetooth sessions on SDL 4 and 5, cancellation restored the add-smartphone instructions.

## 1.15-beta, build 202611230011

The current HCI comparison request on hci0 supplies the number after the phone reports display and confirmation capability. The factory daemon handles consent. The bridge passes six digits directly to the process rendering the lower part of the card. Pairing completion or a disconnection clears the number. A 60-second limit bounds its lifetime if the terminal event goes missing.

Synthetic HCI sessions on SDL 4 and 5 decoded frames before the request, with leading zeroes, and after cancellation using the ARM renderer from the signed image. Checks covered the signature, a 1376 KiB budget with the fixture radio, and USB and OTA upgrades from 1.14. Separate regression tests covered gestures and black-to-visible picture handoff on both platforms. Fresh pairing on the motorcycle remains open for Android and iPhone, including observing both displays while withholding consent, accepting and cancelling.

## 1.14-beta, build 202611230010

The baseline is the compact OpenH264 picture checker and shared-file installation from `candidate/verified-phone-image`, captured in `b63492f`. On the ARM bridge from the signed IMG, four recorded Yamaha inputs passed for CarPlay and 48 for wired and wireless Android Auto. Short horizontal gestures produced rotary steps and holds produced one directional action. Both projections held the animated card through a black frame and delivered a verified dark-detail picture on SDL 4 and 5. All nine installer and OEM restoration cases passed. The fixture including radio settings required 1375 KiB of flash. Motorcycle validation remains open.

Before each release build, `sh tools/test-unit.sh` checks phone selection and retries, USB role switching, Motorize registration, controls, H.264 settings and the waiting screen. It also exercises the panel, update signatures, interrupted transactions and OEM restoration. The C bridge and USB role tests run under ASan and UBSan. Startup, update and restore scripts run against temporary filesystem fixtures.

Add a case under `tests/unit/` as `test_*.py`, a C program (`*.c`) or a panel test (`*.test.cjs`). The runner discovers these automatically. Selected older Python suites are registered in `tests/run_units.py`. The Python report counts methods and parameterized examples separately.

We run `sh tools/test.sh` from the repository root. The suite covers the protocol bridge, phone selection, recovery, installer transactions and driver ABI. Some installer tests need an external OEM fixture tree (`DEXTEND_OEM_TEST_ROOT`). When we report results, we list any skipped tests. For changes to packaging or rollback, we also [test the finished IMG](build.md).

### Night-mode handoff and flash budget on the 1.13-beta sources

On base `6fddf71`, the ARM programs ran under QEMU for both phone platforms on SDL 4 and 5. A black keyframe kept the card animating. The first phone picture carried a two-level luma detail on black. Separate fixtures covered a chroma-only detail, one-level noise, an isolated pixel and color outside the AA crop.

The native and service archives occupied 134,783 and 910,985 bytes. Including the installer reserve and fixture radio backup, the flash requirement was 1375 KiB. The OEM tar and lzma programs reconstructed all 29 shared files in RAM. Installer and restore scenarios used the in-memory installer entries before IMG encoding. Physical LCD behavior during the SDL service change remains unmeasured.

### Verified first phone picture in local build 202611230009

The ARM bridge, card renderer and FFmpeg 7.1.5 picture checker ran under qemu-arm with an emulated CCU. On SDL 4 and 5, both CarPlay and Android Auto kept producing distinct waiting pictures through a black startup IDR. After a white IDR, the first picture in the new service decoded to white with the phone silent during the handshake. Disconnecting CarPlay between EndService and its acknowledgement returned to the waiting card. The ARM checker accepted a 6 × 6 white mark on black and rejected a black visible area surrounded by blue outside the AA crop. Physical LCD blanking during the service handshake remains to be measured on Yamaha.

Build 009 is a bench image. Seven of nine installer/restore scenarios passed. The OEM finish scenario with 1408 KiB free rejected the install. The interrupted upgrade scenario with 1416 KiB after OEM restoration stopped after removing the old release. Installation with the tested radio backup needs 1648 KiB. The signed distribution in `releases/` therefore remains build 008. The original installation space reserve and the two low-space fixtures remain in effect.

### Android Auto launcher and Yamaha joystick in 1.13-beta

We replayed short and long horizontal joystick gestures recorded from a Yamaha CCU against the ARM bridge extracted from builds `202611230006` and `202611230007`. The 48 cases covered both builds, the wired and wireless receiver packet formats, and 120, 130 and 140 DPI. Build 006 sent the same rotary step for a short movement and a hold. Build 007 sent one rotary step for a short movement and one directional event for a hold. The four CarPlay gestures produced the same commands on both builds. A separate run through SDL Core 8.2.0 exercised all four directions, both rotary steps, Select and Back while decoding video on SDL v4 and v5.

A recording from a phone at 160 DPI showed a separate launcher issue. Moving from Teams to the adjacent Phone icon shifted their row by 128 pixels in the video sent by the phone. The lower edge of the focus outline disappeared for 25 recorded frames. We reproduced the row shift with Google's Android Auto 17.9.664044 running on a virtual Android 14 phone connected to the Desktop Head Unit. With 624 × 352 pixels at 130 DPI, the phone allocated 65 pixels to the side bar and 559 to Maps. A single rotary step from Messages to the adjacent Phone icon moved their row down 100 pixels. One reverse step moved it back up 104 pixels. Both settled outlines were fully visible at 130 DPI. The phone's layout log identified both icons as children of the same 101-pixel row. Moving the controller left from Messages transferred focus to the side bar.

In build `202611230008`, the default area is 624 × 400 pixels at 140 DPI. Android Auto 17.9 displayed four columns and a 70-pixel bottom bar. We selected ten items in order and then moved back twice. The focus outline stayed on screen. The grid moved 86 pixels when entering or leaving the bottom row, and zero pixels between icons on the same row. At 624 × 384 and 130 DPI the row transition was 68 pixels. These measurements came from a virtual Android phone and Google's Desktop Head Unit. We also replayed 48 recorded gestures on the ARM program extracted from build 008 across two geometries, three densities and both receiver transports. SDL Core v4 and v5 delivered the expected commands while decoding video. We also encoded the fully rendered last launcher row as a 60-frame 800 × 480 H.264 test stream. The bridge forwarded both SDL versions with all 60 decoded frames matching the reference 680 × 408 crop pixel for pixel, including the outlined last item and the bottom bar. The 400-pixel content reaches the bottom edge of that crop. The LCD on the motorcycle was outside this run.

We expanded the Google launcher from ten to eighteen items at 624 × 400 and 140 DPI. The Messages-to-Phone step still produced no row displacement and the last item was fully outlined. On entry into the third row, the selected YouTube Music tile spanned y=274…411 inside a 330-pixel content area. Two captured states showed a partial tile. Google logged two scroll increments of 44 and 93 pixels, about 3.2 seconds apart. The virtual phone had reported application timeouts, so this run could not distinguish delayed rendering from a response to the next input. The transport disconnected before we could measure the full reverse pass. A separate ten-item run confirmed that pressing Select on Maps opened the full map and that Back moved focus to the menu button.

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
