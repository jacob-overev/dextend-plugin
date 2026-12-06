# Updating through the browser

We started with USB installation. The browser updater uses the same signed IMG so both methods install the same release. We start a browser update from the Update tab in the adapter panel. The local page embeds the HTTPS updater and relays its requests to the receiver on the adapter. The phone needs access to both the adapter and the download site.

The adapter serves the loading screen and its logo locally. It stays visible for at least three seconds and closes once the embedded updater has sent its first valid request. After ten seconds the screen offers a retry that reloads the bridge. The link to open the website in a separate tab is available throughout.

The panel’s updater links include its selected language. The local bridge passes that language to the iframe and notifies it when the saved adapter preference finishes loading. Changing the updater language does not change the adapter setting.

The receiver checks the signed manifest, sequence number, length and checksum before installation. Once started, installation continues if the page closes. The browser confirms success after the adapter restarts and reports the expected version as active. USB remains the recovery path if the web service cannot start.

© 2026 Overev · [overev.com](https://overev.com/)

## Flash capacity and recovery on the 1.4-beta candidate

Before removing a confirmed release, OTA estimates the space after removal from
the current `df` reading and the installed compressed runtime sizes, with a
32 KiB discount. JFFS2 reclamation varies. The second `df` check still controls
whether installation can begin. The result and OTA event log record the
preflight, estimate, required space and measured post-removal space when available.

OTA stages a checksummed backup in its private directory in `/tmp`. After
verified OEM restoration, an installation error triggers recovery of the previous
release, its startup hook and captured settings. A successful recovery reports
`PREVIOUS_RELEASE_RESTORED_RESTART_REQUIRED`. Reboot to start the recovered
release. On recovery failure leave the adapter powered and preserve the RAM
backup. Losing power discards it. USB installation retains the existing backup
and reporting procedure.

On the test A15W running OEM 2026.07.31.1733, deleting the OEM restart log
increased reported free flash from 400 to 468 KiB. OTA 1.3-beta → 1.4-beta then
succeeded on that unit. The update and diagnostics tabs provide an explicit
confirmation to clear the file when present. OEM firmware can create it again.
The inspected OEM shutdown scripts identify this log as a factory write.
Dextend's runtime events and OTA work files live in RAM. The USB recorder
writes to the mounted drive. Persistent Dextend files include the installed
release, settings and service credentials. The read-only audit found no other
large test residue on the inspected dongle.
