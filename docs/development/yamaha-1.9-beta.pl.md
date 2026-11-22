# Yamaha w Dextend 1.9-beta

[English](yamaha-1.9-beta.md)

Lokalny kandydat 1.9-beta, build `202611220007`, powstał z 1.8-beta. Dongiel dobiera sposób przesyłania obrazu do odpowiedzi licznika podczas połączenia po USB. LYWW20 i LYWW24 oznaczają rodziny liczników. Wersję protokołu SDL używaną w danej sesji można odczytać z logu. [Manifest obrazu](../../releases/UPDATE.manifest)

## Co zmieniło się względem 1.8-beta

| Sytuacja | Zachowanie dongla |
| --- | --- |
| Licznik nawiązuje połączenie | Pierwsza próba zachowuje sekwencję znaną z LYWW20. Po odmowie lub braku odpowiedzi dongiel może zaoferować SDL 5.3. W v5 sprawdza dostępność wideo po USB, możliwości H.264/RAW i rozmiar pakietu przyjęty przez licznik (MTU). Składa wieloczęściowe odpowiedzi rejestracyjne i pomija spóźnione odpowiedzi rejestracyjne po zestawieniu sesji. |
| Telefon wysyła dużą klatkę | Dongiel dzieli ją według MTU. Przy przepełnieniu kolejki wideo usuwa obrazy, których wysyłka jeszcze się nie zaczęła, i czeka na świeżą klatkę kluczową. Rozpoczęty zapis może się zakończyć. |
| Licznik przestaje potwierdzać wideo | W SDL v2–v4 dongiel rozpoznaje powtórzone potwierdzenia. Po 8 s bez postępu przy zablokowanej wysyłce próbuje wznowić samą usługę wideo. Kolejny taki zastój ogranicza dalsze próby do ponownego wejścia w nawigację. W v5 dongiel śledzi postęp zapisu do USB i może wysyłać kolejne klatki bez starszych potwierdzeń. |
| Kierowca opuszcza nawigację lub telefon przestaje wysyłać obraz | O projekcji decyduje główne okno licznika. W stanie FULL lub LIMITED może wyświetlać obraz, jeśli zezwala na wideo. Sterowanie telefonem wymaga FULL. Po utracie źródła dongiel pokazuje planszę oczekiwania, gdy usługa wideo jest gotowa i licznik zezwala na projekcję. Powrót do mapy zaczyna od klatki kluczowej z parametrami dekodera. |
| Licznik zgłasza inny rozmiar obrazu | Android Auto zachowuje kalibrację LYWW20 dla 640 × 360. Dla innego rozmiaru dobiera obszar projekcji w źródle 800 × 480. Ręczne ustawienia mają pierwszeństwo. CarPlay i plansza oferują 640 × 360. |

Zachowano dotychczasowe czasy reakcji. Bezprzewodowy CarPlay po 2 s ciszy sprawdza źródło i daje mu kolejne 2 s na odpowiedź. Limit oczekiwania na klatkę kluczową wynosi 10 s, a odstęp między próbami odzyskania obrazu wynosi 30 s. Android Auto zachowuje jednorazowe odświeżenie po pierwszym obrazie. [Szczegóły zgodności](compatibility.pl.md)

## Gdy ekran zgaśnie

Na postoju zapisz model i wersję oprogramowania licznika oraz moment zaniku obrazu. Sprawdź, czy menu Yamahy reaguje na joystick, czy pojawia się plansza i czy mapa wraca po ponownym otwarciu nawigacji. Zapisz raport przed restartem dongla lub wyłączeniem zapłonu. [Jak zebrać logi](../diagnostics.pl.md)

| Zapis w logu | Jak go odczytać |
| --- | --- |
| `SDL_NEGOTIATED` | Pokazuje uzgodnioną wersję protokołu, MTU usługi sterującej i dostępność trasy USB dla wideo. |
| `VIDEO_UNAVAILABLE_HMI` lub `VIDEO_UNAVAILABLE_USB_ROUTE` | Licznik odmówił wideo albo wskazał inną trasę. W tej sesji brak planszy jest oczekiwany. |
| `VIDEO_ACK_TIMEOUT attempts=…` lub `VIDEO_ACK_TIMEOUT restart_count=…` | Pierwszy wpis oznacza brak odpowiedzi na start wideo. Drugi oznacza zatrzymanie potwierdzeń podczas wysyłki i próbę odzyskania usługi. |
| `source_ms`, `usb_video_ms`, `ccu_rx_ms`, `data_ack_ms` | Czasy ostatniej klatki telefonu, zakończonego zapisu wideo do USB, komunikatu od licznika i potwierdzenia danych. To milisekundy zegara monotonicznego. Zero oznacza brak obserwacji. W v5 brak potwierdzeń danych jest normalny. Widoczność obrazu trzeba sprawdzić na ekranie. |

## Co potwierdzono

- Program ARM z podpisanego IMG, uruchomiony pod QEMU, przesłał obraz przez produkcyjne wejście do SDL Core 8.2.0. Host zdekodował 39 klatek w v4 i 38 w v5.3. W obu sesjach przekazał przycisk i wznowił obraz po powrocie do nawigacji. W osobnej próbie na ponownie użytym stanowisku Core zgłosił `Buttons component does not respond`.
- Testy z symulowanym licznikiem pięciokrotnie objęły v2, v3, v4 i v5.0–v5.3. Osobne pięć sesji v4 objęło 35 zmian stanu okna. W symulacji aktualizacji z 1.8-beta przetrwały oba sparowania Bluetooth. Ręczny priorytet telefonu trzeba było ustawić ponownie.
- Próba 1.9-beta na fizycznych LYWW20 i LYWW24 pozostaje otwarta. Na każdym liczniku trzeba sprawdzić obraz, sterowanie, dźwięk i powrót projekcji po utracie telefonu bez wyłączania zapłonu. [Pełne wyniki testów](validation.pl.md)
