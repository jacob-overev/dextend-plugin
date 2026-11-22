# Sprawdzone konfiguracje sprzętowe

[Tabele zgodności](../../README.pl.md#wybierz-motocykl) podają modele motocykli, stan ich obsługi i przetestowane wersje firmware adaptera. Przy kolejnej próbie zapisujemy model motocykla, rewizję adaptera, początkową wersję firmware i sposób połączenia.

Apple CarPlay i Android Auto sprawdziliśmy na naszej Yamasze TRACER 9 GT+ z 2024 roku. Oba działały na tym motocyklu. W becie mogą jeszcze występować błędy.

| Konfiguracja | Co potwierdzono |
| --- | --- |
| Yamaha TRACER 9 GT+ (2024), iPhone po kablu | Właściciel potwierdził obraz CarPlay, sterowanie joystickiem i dźwięk telefonu. |
| Licznik Yamaha LYWW20, bezprzewodowe Android Auto | Użytkownik potwierdził widoczność całej mapy i sterowanie joystickiem z [profilem LYWW20](android-auto.pl.md). |
| Carlinkit CPC200-CCPA / A15W, wersja sprzętowa YMA0-WN16-0003 w Box Info | Przetestowane wersje firmware producenta to 2025.10.15.1127 i 2026.07.31.1733. Instalator USB sprawdza zestaw plików OEM przed zapisem. |

Box Info identyfikuje testowany wariant adaptera. Oznaczenie płytki PCB i rewizja krzemu to osobne identyfikatory. Wynik próby projekcji dotyczy funkcji sprawdzonych w danej konfiguracji.

## Projekcja po USB w 1.9-beta

Dongiel zachowuje pierwszą próbę połączenia znaną z LYWW20. Po odrzuceniu lub braku odpowiedzi może zaoferować SDL 5.3.0. W v5 sprawdza możliwość przesyłania wideo po głównym połączeniu USB, profil H.264/RAW i rozmiar pakietów przyjęty przez licznik. Gdy licznik wyraźnie odmawia projekcji, dongiel utrzymuje sesję sterującą. Obsługa dotyczy protokołów SDL 2, 3, 4 i 5.0–5.3 dla tej ścieżki projekcji.

O wysłaniu planszy lub obrazu telefonu decyduje zgoda okna głównego w stanie FULL lub LIMITED. Sterowanie telefonem wymaga FULL. Przy utracie postępu potwierdzeń w v2–v4 most może wznowić samą usługę wideo. W v5 mierzy postęp zapisu do USB. Po utracie źródła wysyła planszę oczekiwania, gdy licznik przyjmuje obraz. Wznowienie wymaga klatki kluczowej z parametrami dekodera.

W Android Auto licznik 640 × 360 zachowuje kalibrację LYWW20. Dla innego zgłoszonego rozmiaru dongiel dobiera obszar obrazu w ramach źródła 800 × 480. Ręczna geometria ma pierwszeństwo. CarPlay i plansza oferują 640 × 360. Próba fizyczna wersji 1.9-beta na LYWW20 i LYWW24 pozostaje do wykonania.

© 2026 Overev · [overev.com](https://overev.com/)
