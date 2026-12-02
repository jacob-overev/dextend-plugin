# From phone selection to a picture on the Yamaha

[Polski](connections.pl.md) · [Developer documentation](README.md)

Version 1.8-beta retains the Android Auto (AA) startup refresh introduced in 1.7-beta. When the bridge queues the phone’s first keyframe for transmission, it schedules one request for another. CarPlay already requested this refresh. Subsequent behavior depends on whether video is arriving, whether navigation is visible and whether the phone has granted video focus.

## Who owns each part of the connection

| Component | Responsibility | What you can observe |
| --- | --- | --- |
| Boot controller | Starts the add-on release selected on the adapter. | The persistent fields `active`, `pending` and `confirmed` identify the selected release and boot attempt. The service panel has its own startup path. |
| Phone supervisor | Selects one OEM receiver and supervises its process. | `phone-selected` identifies the chosen path, e.g. `aa-wireless`. After a disconnect or process exit the supervisor can resume phone selection. |
| `yamaha-sdl-live` bridge | Receives phone video over local IPC. Registers the SDL app as `Motorize` with the Yamaha CCU over USB and maintains its RPC control session. | `phone-state=ready` means the source met its platform’s readiness criteria. The bridge can show the waiting screen before a phone connects. |
| CCU and instrument display | The CCU reports navigation visibility, opens the video service and acknowledges delivery. | `HMI_STATUS full=1` means navigation is in the foreground. `VIDEO_SERVICE_ACK` confirms the service opened. Observe the TFT to determine when the map becomes visible. |

A phone receiver restart lets the bridge return to the waiting screen and reconnect a phone within the existing Yamaha session. Losing the USB link to the CCU has its own recovery procedure. A change in the system boot ID confirms that the adapter itself rebooted.

## Selecting and negotiating with a phone

For wireless connections the supervisor tries saved phones in priority order. A selected device gets about 10 s to begin connecting. After successive failures for that device, the delays before retrying are 5, 10, 15, 20, 20 and then 30 s. Another phone may take its own turn. A fresh incoming connection can take an idle receiver or interrupt a dial that has yet to begin negotiation. A wired connection takes precedence during selection. A second phone arriving while the current session is ready does not displace it. Opening the manual pairing window pauses outgoing calls while allowing an incoming phone to connect. In 1.16-beta an observed Bluetooth pairing handshake pauses further dials while a saved smartphone has yet to answer. The supervisor accepts the incoming profile and resumes the queue after cancellation or expiry.

| Stage | Wireless CarPlay | Wireless Android Auto |
| --- | --- | --- |
| Discovery | Bluetooth iAP2 profile, handled by `ARMiPhoneIAP2`, followed by a separate Wi-Fi handover and the `AppleCarPlay` receiver. | The bridge waits for the selected phone’s Bluetooth AAP RFCOMM channel. The `receiver-native --android-auto` path starts `ARMAndroidAuto`. |
| Deadlines | Once negotiation starts, the deadline is 45 s. After iAP2 ends, the supervisor allows up to 15 s for the Wi-Fi handover within the current attempt. | Also 45 s after negotiation starts. Earlier, a fresh Bluetooth link (ACL) from the same phone may extend the wait for its profile by 5 s, once. |
| Source readiness | Receiver phase 3 or a valid video packet can signal readiness. | Readiness follows video with accepted H.264 parameters. Opening the Bluetooth channel alone does not initiate the handoff from the waiting screen. |
| Picture | The default wireless iPhone request is 640 × 360 at 20 fps. | The adapter negotiates a content area at 30 fps, validates the 800 × 480 stream and adjusts the visible window using H.264 cropping metadata. |

Each interval starts at a different event. For example, the negotiation deadline begins when negotiation is detected, while the refresh delay starts only when a picture has been queued. Display-specific settings and the tested LYWW20 preset are described in the geometry guide. [Android Auto display geometry](android-auto.md)

For a wired connection, the supervisor identifies the USB phone and selects CarPlay or AA over USB. The Bluetooth profile and Wi-Fi handover stages apply to wireless connections. Wired CarPlay uses the same SDL bridge, while the 10 s silence threshold applies only to a wireless iPhone.

## How the waiting screen gives way to the phone

1. With navigation in the foreground and the CCU video service open, the bridge can send the shared H.264 waiting picture. During the handoff it allows at least 2 s after source readiness for the phone to settle.
2. The bridge waits for an independently decodable picture (IDR) and the decoder parameters (SPS/PPS). It ends the waiting screen’s video service, waits for acknowledgment, then opens the video service for the phone. The RPC session stays up. Once the service opens, the bridge requests a fresh IDR from which the instrument display can start decoding the map.
3. Queuing the first live IDR produces `IDR_QUEUED`. Both integrations request another independent picture about 500 ms later. A phone can encode a completely black picture correctly. The bridge does not examine its pixel colors.
4. Both paths cap transmitted frames awaiting acknowledgment at four. AA can also buffer locally, up to twelve frames including those already sent. While data is outstanding it also applies a 480 KiB queue threshold. After congestion the bridge may need a fresh IDR to synchronize again.

## What happens after the first picture

| Event | CarPlay | Android Auto |
| --- | --- | --- |
| First live picture | Requests a supplemental refresh after synchronization. | Makes one supplemental attempt per connection. It requires a registered session, visible navigation, an open video service, a synchronized source and active AA video focus. |
| Other frames continue, but the phone ignores the supplemental IDR request | The bridge keeps forwarding frames. It retries approximately every 2 s and after about 10 s can request a receiver restart with reason `keyframe_timeout`. A further restart for this reason is rate-limited to 30 s. | The bridge forwards incoming frames. A missing response to this particular request triggers neither a retry nor a restart. Required synchronization at startup or resume has its own recovery logic. |
| **All** video frames stop arriving | For a ready wireless iPhone, the bridge probes after about 2 s of silence. Any valid video frame cancels the probe. After 10 s of silence measured from the last frame, the bridge issues a receiver restart request (`wireless_video_unresponsive`). | There is no such countdown. Android can suspend video intentionally. If the stream actually stalls with IPC still open, the state can remain `ready`. Receiver process exit is a separate signal for the supervisor. |
| Leaving navigation for the instrument screen and returning | The silence probe also operates in the background. On re-entry the bridge requests a fresh IDR and performs another refresh after synchronization. | Leaving navigation cancels a pending startup refresh. Returning with active focus allows the bridge to request a fresh IDR. Re-entry does not rearm the supplemental startup request. |
| The phone yields video or the rider switches platforms | On a switch to AA the bridge discards the previous phone’s probe state. | An explicit focus yield (command 3) suppresses automatic refreshes. Command 12 can also restore projection, which is why a user action such as HOME matters after an intentional exit. A new AA session has its own first-picture state. |

CarPlay’s silence threshold helped on the motorcycle after an actual loss of iPhone connectivity. Revisit it if an ordinary trip to the instrument screen causes a needless reconnection while the iPhone remains connected. Applying that threshold to AA on the bench triggered a restart request even after an intentional focus yield. A separate reason to investigate AA would be a reproducible freeze of an already working map while navigation stays in the foreground.

## Reading a session trace

- **The waiting screen never appears.** Check the release and uptime in `session.txt`. In `services.log` check the running processes. In `bridge.log` look for USB open, registration, navigation visibility and video service acknowledgment. If the persistent `active` field reads `none`, start with boot status and the last boot failure.
- **The waiting screen stays visible.** Locate phone selection, the opening of the profile and source readiness. Next, trace the video service closing and reopening and the first `IDR_QUEUED`. This is where the 500 ms interval starts.
- **The screen stays black after connection.** For AA, look for `AA_STARTUP_REFRESH queued=1` in the bridge log or `AA STARTUP_REFRESH` in projection events. `AA STARTUP_REFRESH_IDR` records a subsequently accepted keyframe. If the phone command queue is full at 500 ms, the bridge waits until 28 bytes are available and appends the request once, behind any unsent controls. A disconnect, loss of video focus or a manual Home refresh cancels the pending request. Historical labels `CARPLAY_REQUEST_KEYFRAME` and `LIVE_CARPLAY_IDR` also occur in AA. Match the event times to the rider’s observation of the TFT.
- **The receiver restarts.** Distinguish `keyframe_timeout` from a `WIRELESS_VIDEO_PROBE` followed by `wireless_video_unresponsive`. Record whether the phone stayed connected, whether other frames arrived, whether navigation was in the foreground and whether the rider had yielded focus.
- **Recording to USB.** Use a writable FAT32 drive with at least 8 MiB free and a real `dongle-logs` directory at its root, without an installer image. Keep `session.txt`, `services.log` and `bridge.log` together. Diagnostic-drive protection uses an optional OEM mechanism where available. A completely empty drive is a separate unresolved case. As in 1.6-beta, a confirmed release can retry at the next power-on after temporary factory-service unavailability (exit code 75). The first boot of a new release still requires confirmation. [Installation and OEM restoration](installation.md)

The same IMG serves both platforms on compatible adapters. Version 1.7-beta inherits the device-profile and free-space checks from 1.6-beta without adding any condition on the OEM firmware version number. Simulated USB upgrades from both the base 1.6-beta and its trial build retained Bluetooth pairings. Manual phone priority reset and could be saved again from the panel. Local upgrades from the base and trial 1.7-beta images to 1.8-beta gave the same results. Motorcycle validation of 1.8-beta is pending.

## What was tested and how to repeat it

In two base 1.6-beta sessions the CCU acknowledged the frames while the rider still saw a black screen. After HOME the bridge received a fresh IDR. With the fix in 1.6-beta trial build `202611220003`, the rider saw the AA picture on the Yamaha after approximately 4–5 s without leaving navigation. This was an observed time on one motorcycle. Local 1.7-beta candidate `202611220004` contains the same ARM bridge executable. The physical observation applies to the preceding trial build.

In a replay using the candidate ARM bridge and simulated phone and CCU, a delayed AA keyframe was accepted without HOME. Backgrounding navigation or yielding AA focus canceled the scheduled request. Replays on both platforms also reproduced the differences in missed refreshes, complete silence and re-entry shown above. Switching to AA during a pending CarPlay probe cleared the old restart condition and allowed AA negotiation to begin.

On the bench, exercise delayed IDR responses, predictive frames arriving without a new IDR, complete silence, loss of visibility, focus yield and a CarPlay-to-AA switch with a pending countdown separately. On a motorcycle, start cold with each phone on its own. Leave navigation open, record the first readable map, then check return from the instrument screen, disconnection and connection of the other platform. Record picture, controls and sound as separate observations.

**Source and tests.** The [phone supervisor](../../src/runtime/supervise-auto.sh) owns ordering and deadlines. The [Wi-Fi handover script](../../src/runtime/iap2-wifi-test-step.sh) handles the iAP2 transition. The [bridge](../../src/native/probe.c) owns SDL, focus, queues and refreshes. Regression coverage includes [phone selection](../../tests/test_priority_cycle.py), [platform switching](../../tests/test_auto_phone.py), [AA frames and focus](../../tests/test_android_auto.py) and [session recovery](../../tests/test_recovery.py).

## Connection activity audit for 1.25-beta build 202611300004

The Dextend supervisor uses the projection source's ready state to suspend phone discovery for both platforms. While waiting it schedules one saved phone at a time, accepts incoming profiles, maintains Bluetooth discovery and checks the factory service UUIDs at most once per 120 seconds during idle listening. An established session defers radio startup, radio name queries, pairing and EIR recovery. A delayed EIR worker rechecks the session before reading or writing. The bridge closes its passive pairing socket and clears the displayed code while projection is ready.

CarPlay keeps the Wi-Fi iAP2 control channel, and wireless projection keeps its transport when a cable is inserted. Android Auto continues handling video focus, input and resume. Both platforms retain receiver health checks, intentional forget and reconfiguration requests, and independent Yamaha display recovery. USB display retries on a power-only bench are possible with a connected phone. Disconnect resumes phone selection and deferred radio work.

The audit covers Dextend source and host regression tests. Internal OEM firmware activity and hardware load were not measured for this build.
