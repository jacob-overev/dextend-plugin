# Yamaha projection in Dextend 1.9-beta

[Polski](yamaha-1.9-beta.pl.md)

Local candidate 1.9-beta, build `202611220007`, is based on 1.8-beta. The adapter selects how to send video from the head unit’s responses over USB. LYWW20 and LYWW24 identify head unit families. The session log records the SDL protocol version each unit actually negotiated. [Image manifest](../../releases/UPDATE.manifest)

## Changes from 1.8-beta

| Situation | Adapter behavior |
| --- | --- |
| The head unit connects | The first attempt uses the sequence observed on LYWW20. After a rejection or timeout, the adapter can offer SDL 5.3. In v5 it checks USB video availability, H.264/RAW support and the packet size accepted by the head unit (MTU). It reassembles multipart registration responses and ignores late registration replies after the session is established. |
| The phone sends a large frame | The adapter splits the frame according to the MTU. If the video queue fills, it drops pictures whose transmission has yet to start and waits for a fresh keyframe. A write already in progress can finish. |
| The head unit stops acknowledging video | In SDL v2–v4 the adapter recognizes duplicate acknowledgements. After 8 s without progress on a blocked stream, it tries to restart the video service while retaining the phone and control session. A second consecutive stall suspends further retries until navigation is reopened. In v5 the adapter tracks USB write progress and can send subsequent frames without legacy acknowledgements. |
| The rider leaves navigation or the phone stops sending pictures | The head unit’s main window controls projection. FULL and LIMITED allow pictures when video permission is granted. Phone controls require FULL. After source loss, the adapter shows the waiting screen when the video service is ready and the head unit allows projection. The map resumes with a keyframe and decoder parameters. |
| The head unit reports a different display size | Android Auto keeps the LYWW20 calibration for 640 × 360. For other sizes it fits the projection area within the 800 × 480 source. Manual settings take precedence. CarPlay and the waiting screen offer 640 × 360. |

Existing response times carry over. After 2 s of silence, wireless CarPlay probes the source and allows another 2 s for a reply. The keyframe timeout is 10 s, with 30 s between recovery attempts. Android Auto retains its one-time refresh after the first picture. [Compatibility details](compatibility.md)

## If the display goes blank

With the motorcycle stationary, record the head unit model, firmware version and when the picture disappeared. Check whether the Yamaha menu responds to the joystick, whether the waiting screen appears and whether the map returns when navigation is reopened. Save the report before restarting the adapter or cycling the ignition. [How to collect logs](../diagnostics.md)

| Log entry | What it tells you |
| --- | --- |
| `SDL_NEGOTIATED` | Reports the negotiated protocol version, control-service MTU and whether the USB route permits video. |
| `VIDEO_UNAVAILABLE_HMI` or `VIDEO_UNAVAILABLE_USB_ROUTE` | The head unit declined video or selected a different route. The waiting screen is expected to stay off in this session. |
| `VIDEO_ACK_TIMEOUT attempts=…` or `VIDEO_ACK_TIMEOUT restart_count=…` | The first entry means the video start request timed out. The second means acknowledgements stalled during transmission and the adapter attempted video-service recovery. |
| `source_ms`, `usb_video_ms`, `ccu_rx_ms`, `data_ack_ms` | Timestamps for the last phone frame, completed USB video write, message from the head unit and data acknowledgement. Values are monotonic milliseconds. Zero means no observation. Absence of data acknowledgements is normal in v5. Confirm the visible picture on the display. |

## Verification

- The ARM program from the signed IMG ran under QEMU and sent video to SDL Core 8.2.0 through the production input. The host decoded 39 frames in v4 and 38 in v5.3. Both sessions delivered a button press and resumed video after returning to navigation. In a separate run on a reused bench, Core reported `Buttons component does not respond`.
- Simulated head unit tests covered v2, v3, v4 and v5.0–v5.3 five times. Five additional v4 sessions exercised 35 window-state transitions. A simulated upgrade from 1.8-beta retained both Bluetooth bonds. Manual phone priority had to be set again.
- Physical 1.9-beta trials on LYWW20 and LYWW24 are pending. Each unit still needs a check of picture, controls, audio and projection recovery after phone loss without cycling the ignition. [Full test results](validation.md)
