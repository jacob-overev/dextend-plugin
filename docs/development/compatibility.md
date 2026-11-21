# Hardware tested

The [compatibility tables](../../README.md#wybierz-motocykl) list motorcycle models, their status and tested adapter firmware. With each new result, we record the motorcycle, adapter revision, starting firmware and connection type.

We tested Apple CarPlay and Android Auto on our 2024 Yamaha TRACER 9 GT+. Both worked on that motorcycle. The beta may still have bugs.

| Configuration | Observation |
| --- | --- |
| Yamaha TRACER 9 GT+ (2024), wired iPhone | The owner confirmed CarPlay video, joystick control and phone audio. |
| Yamaha LYWW20 display, wireless Android Auto | The rider confirmed the full map and joystick control with the [LYWW20 profile](android-auto.md). |
| Carlinkit CPC200-CCPA / A15W, Box Info hardware version YMA0-WN16-0003 | Tested manufacturer firmware: 2025.10.15.1127 and 2026.07.31.1733. The USB installer checks the OEM file set before writing. |

Box Info identifies the tested adapter variant. The marking on the PCB and the silicon revision are separate identifiers. A successful projection test establishes only the functions exercised in that configuration.

## USB projection candidate based on 1.4-beta

The bridge uses the main window's FULL or LIMITED state and its video streaming permission. An explicit stream denial pauses queued pictures. Phone controls still require FULL. SDL 2–4 use legacy video acknowledgements when the configured guard is active. A lost credit can restart the video service while RPC and the phone remain connected. A second consecutive stall suspends retries until the user reopens navigation. Persistent transport failure can still require a new connection.

The first RPC start retains the LYWW20 handshake. A rejection or silence can trigger a second request advertising SDL 5.0.0. This profile uses BSON control fields, H.264/RAW and the accepted service MTU. A conflicting accepted video profile closes the service before the bridge sends pictures. The bridge reassembles fragmented RPC responses and keeps all fragments of an outbound picture together. The phone and waiting card have different decoder configurations.

When the head unit reports a projection size, Android Auto fits its source within 800 × 480. The known 640 × 360 display keeps its existing LYWW20 calibration. Custom geometry takes priority. If the phone started first, a geometry change requests a phone-side renegotiation. CarPlay and the waiting picture use 640 × 360. Display-side scaling and usable bitrate depend on the head unit.

If an active wireless CarPlay source stops responding to the existing video probe, a newly acknowledged video service can show one black 640 × 360 IDR before the waiting card. The next phone picture must be independently decodable. Firmware tests drive these transitions over PTYs. Physical validation of this candidate, including USB accessory enumeration on LYWW24, decoder output, focus, audio and recovery without cycling the ignition, is pending. The bridge requires a USB accessory connection from the head unit. Motorcycle-side Wi-Fi projection is outside this build.

© 2026 Overev · [overev.com](https://overev.com/)
