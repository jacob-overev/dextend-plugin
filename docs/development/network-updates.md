# Updating through the browser

We started with USB installation. The browser updater uses the same signed IMG so both methods install the same release. We start a browser update from the Update tab in the adapter panel. The local page embeds the HTTPS updater and relays its requests to the receiver on the adapter. The phone needs access to both the adapter and the download site.

The adapter serves the loading screen and its logo locally. It stays visible for at least three seconds and closes once the embedded updater has sent its first valid request. After ten seconds the screen offers a retry that reloads the bridge. The link to open the website in a separate tab is available throughout.

The panel’s updater links include its selected language. The local bridge passes that language to the iframe and notifies it when the saved adapter preference finishes loading. Changing the updater language does not change the adapter setting.

The receiver checks the signed manifest, sequence number, length and checksum before installation. Once started, installation continues if the page closes. The browser confirms success after the adapter restarts and reports the expected version as active. USB remains the recovery path if the web service cannot start.

© 2026 Overev · [overev.com](https://overev.com/)
