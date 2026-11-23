# Fitting Android Auto to the Yamaha display

We started with a centred 640×360 area inside an 800×480 H.264 stream. The phone chooses its interface layout from the content dimensions it receives. The Yamaha display shows the window described by the stream’s SPS crop. Changing only one of those settings could leave the map clipped or move the navigation bar to the side.

On the LYWW20, a 624×332 content area put the bar on the left. At 624×352 and 120 DPI, the phone kept the bottom bar. Cropping 44 pixels on the left, 76 on the right, 32 at the top and 40 at the bottom gave a 680×408 window. A rider confirmed the map edges and joystick controls on a physical LYWW20 with wireless Android Auto.

The bridge changes the H.264 crop metadata, so the adapter can forward encoded frames without decoding and re-encoding them. A comparison using synthetic streams and a phone recording matched the expected crop pixel for pixel across 306 frames. The Video tab keeps the LYWW20 settings as a preset and allows another display to use different margins. Wired Android Auto and other CCUs need their own hardware tests.

In 1.13-beta build `202611230006` and later, open **Video → Android Auto interface scale (DPI)**. Enter a whole number from 120 to 240 and choose **Save and apply**. The default is 140 DPI. A higher value lets the phone render larger labels and icons. You can adjust the crop and margins separately. The adapter saves your choice and passes it to the receiver at the start of an Android Auto session. Your setting survives an adapter reboot. Installing another build resets the video settings to their defaults.

To compare legibility, look at the same street name at the same map zoom. Check the navigation bar position and all four map edges. The A, B and D test pictures use fixed text sizes, so use a live map from the phone to compare DPI settings.

Starting in build `202611230008`, the Yamaha preset requests 624 × 400 pixels at 140 DPI. In a test with Android Auto 17.9, the phone showed four columns and a bottom bar. All ten apps could be selected in order. The grid scrolled when entering the last row. A 624 × 384 area at 130 DPI also produced four columns. The default crop sent to the dashboard covers 680 × 408 pixels of the video stream.

## Android Auto joystick controls

In 1.13-beta build `202611230008` and later, move the joystick briefly left or right to select the previous or next item. Moving it up or down sends that direction. Holding it left or right sends a directional press to the phone. With the bar on the left, hold left to move from the app grid to the bar. Use short movements to select Maps or the app launcher on the bar, then press the joystick to open it.

## Comparing pictures on the motorcycle display in 1.13-beta

With phone projection disconnected, open Motorize navigation on the motorcycle and the **Video** tab in the Dextend panel. Select each of the three pictures in turn. Each shows the same street names, edge markings, and one- and two-pixel lines.

| Variant | Picture sent to the display |
| --- | --- |
| A | Native visible 640 × 360, matching the dimensions of the CarPlay reference |
| B | Centre 640 × 360 from (80, 60) in an 800 × 480 frame |
| D | Top-left 640 × 360 from (0, 0) in an 800 × 480 frame |

All three pictures use H.264 Constrained Baseline, level 3.1. Each variant starts with its own decoder parameters and keyframe. Photograph the three pictures from the same position. Check which ones show all four edge markings, which make the small street names easiest to read, and whether the thin lines remain distinct.

Stop the test from the panel, or allow the current selection to expire after two minutes. Starting phone projection restores the normal picture. This compares how the display presents encoded map detail. Negotiating the position of the live Android Auto interface requires a separate test with a phone.

© 2026 Overev · [overev.com](https://overev.com/)
