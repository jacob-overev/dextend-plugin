# Dynamiczna plansza Yamahy w 1.10-beta

Lokalny kandydat bazuje na 1.9-beta (`bf70bf5`). Motocykl otrzymuje przez usługę wideo SDL pełną klatkę H.264. Napisy, licznik i kółko powstają na donglu. QR, nagłówek oraz zdjęcie pochodzą z dotychczasowej planszy. Od buildu 010 już pierwszy obraz zawiera bieżący stan i metadane. Paczka przechowuje 18 968 B wspólnej górnej części obrazu w pliku `card-top.bin`.

## Od decyzji nadzorcy do obrazu

1. Nadzorca telefonu zapisuje w RAM jeden rekord `card-state` przez zmianę nazwy pliku. Nazwa, profil, pozycja w kolejce, przyczyna oraz termin pochodzą z tej samej decyzji. Limit liczony jest względem czasu od uruchomienia systemu. Odbiornik przewodowy i bezprzewodowy zgłaszają własne terminy. Po ustabilizowaniu projekcji nadzorca kończy aktualizowanie planszy.
2. Po otwarciu usługi planszy osobny proces o niższym priorytecie składa dolny pas 640 × 168 z pojedynczego tła I420 i glifów Barlow. Poziom jasności kolejnych punktów kółka zmienia się raz na sekundę. Renderer mieści najwyżej jedną pracę w toku. Mostek może przez ten czas obsługiwać USB, HMI i telefon.
3. Koder kopiuje z zasobu górnej części AUD, SPS, PPS, SEI i dwa pierwsze wycinki IDR. Oblicza dwa dolne wycinki przy użyciu predykcji wewnątrzklatkowej, transformacji 4 × 4 i CAVLC. Detale zdjęcia o wysokim nasyceniu zachowują próbki I_PCM. Każda klatka jest niezależna, 640 × 360, 4:2:0, Constrained Baseline, poziom 2.2. Cztery wycinki zaczynają się od makrobloków 0, 240, 480 i 680. Górne 192 wiersze są identyczne po zdekodowaniu.
4. Tylko mostek pisze do SDL. Odbiera kompletny wynik, sprawdza parametry, strukturę wycinków, limit 40 000 B oraz aktualność decyzji. Po zakolejkowaniu mostek zużywa wynik. Każda następna wysyłka wymaga kolejnego pełnego renderowania. W krótkim oknie startowym mostek może zlecać render co 200 ms, później co sekundę. Usługa wideo przyjmuje kompletny obraz, również gdy zmieniła się tylko jedna cyfra. Aktywna projekcja anuluje renderowanie.

Renderer uruchamiany jest w normalnym trybie automatycznego wyboru CarPlay i Android Auto. Archiwum usługi jest rozpakowywane do RAM również bez zewnętrznego adaptera Wi-Fi. Pakiet zawiera gotowy font i pas tła. Do ich odtworzenia służy `tools/build-card-art.py KATALOG_FONTÓW KATALOG_WYNIKU` oraz Barlow Medium i SemiBold. SHA-256 wejściowych TTF wynosi odpowiednio `f8906f762cb73dca441da034bc363b2d8e2e68bc10d5c05e58717646c20cc4b4` i `86577cb32f8abe3673db53ca0f4221e6856751a4f6730c867e00f720f8bb1fc5`. Wersja ARM nie potrzebuje FFmpeg ani x264.

## Informacje dla kierowcy

| Sytuacja | Zachowanie |
| --- | --- |
| Poprawnie odczytana pusta lista | „Brak sparowanych urządzeń”, instrukcja wyboru adaptera w telefonie i kółko. Błąd odczytu listy ma osobny kod DX-101. |
| Oczekiwanie na urządzenie, profil, Wi-Fi lub odbiornik | Nazwa, jeśli znana, poniżej platforma. Sekundy pojawiają się, gdy nadzorca ma konkretny termin. Po jego upływie kółko wskazuje oczekiwanie na decyzję. |
| Kolejka, okno parowania lub ponowienie | Pozycja „Urządzenie i z n” dotyczy celu kolejki. Okno parowania ma własny termin. Przy ponowieniu pokazujemy najwcześniejszy dopuszczalny czas. Przychodzący telefon może przerwać oczekiwanie wcześniej. |
| Pełny obieg bez odpowiedzi | Potwierdzony brak odpowiedzi i liczba sprawdzonych urządzeń. Zasięg fizyczny telefonów jest nieznany. |
| Potwierdzony błąd | Kod DX i opis. Kółko towarzyszy oczekiwaniu na kolejny stan lub działanie użytkownika. Odliczanie pojawia się po zgłoszeniu terminu przez nadzorcę. Kody DX-2xx opisują próby połączenia, DX-3xx odbiornik, DX-4xx obraz, DX-5xx komunikację z CCU. Szczegóły nierozpoznanej porażki trafiają do diagnostyki pod DX-900. |
| Brak raportu lub raport starszy niż 30 s | „Brak danych o ostatnim połączeniu”, bez animacji. Starszy poprawny raport pokazuje swój wiek. Przy braku wiarygodnego raportu plansza podaje czas pracy adaptera. Próg 30 s jest ustawieniem kandydata i wymaga pomiaru na donglu. |
| Projekcja, oddanie obrazu przez Android Auto, rozłączenie | Mapa zastępuje planszę. Przy oddaniu obrazu mostek może pokazać wskazówkę o powrocie do Android Auto. Po rozłączeniu nowa sesja zaczyna od aktualnie wyrenderowanej planszy. |
| Utrata komunikacji z motocyklem | Błąd jest dostępny w diagnostyce dongla. Dopiero odzyskany tor wideo może wyświetlić nowy komunikat. Podczas fizycznego restartu dongiel przestaje nadawać. |

Interfejs rozróżnia potwierdzoną pustą listę, brak odpowiedzi, odmowę lokalnej usługi Bluetooth i brak danych. Przejściowe czynności mogą zakończyć się między kolejnymi klatkami. Pytanie o zgodę po stronie telefonu i faktyczne narysowanie klatki na TFT wymagają oddzielnej obserwacji. Pod QR renderer rysuje etykiety, wartości i cienkie linie oddzielające wiersze. Rewizja sprzętu, firmware OEM i wersja Dextend pochodzą z adaptera. Wartość szersza od drugiej kolumny zajmuje osobny wiersz na pełną szerokość panelu. Przy braku miejsca końcówkę zastępuje wielokropek. Rewizja sprzętu jest opcjonalna. Nieczytelne dane OEM zastępuje kreska.

## Ograniczenia odbiornika i odzyskiwanie

W starszej fizycznej próbie po animacji i zmianie źródła w jednej usłudze ustały potwierdzenia, a CCU pozostało zawieszone po wyjęciu adaptera. W innym zestawie ekran zatrzymał się na ładowaniu mimo potwierdzeń. Zarejestrowane jednocześnie zmiany nie pozwalają przypisać awarii samemu rozmiarowi klatki lub samej animacji. W tym kandydacie nadal obowiązują reguły [sesji z 1.9-beta](yamaha-1.9-beta.pl.md).

| Odbiornik lub awaria | Działanie |
| --- | --- |
| SDL v2–v4 | Okno czterech klatek, postęp według potwierdzeń danych. Po zatrzymaniu potwierdzeń przez 8 s mostek odzyskuje usługę wideo. |
| SDL v5.0–v5.3 | Negocjacja możliwości, trasy USB i profilu RAW/H.264 zgodnie z daną wersją. Mostek obserwuje postęp zapisu USB. Brak liczbowych potwierdzeń danych jest prawidłowy. |
| Brak zezwolenia na obraz | Obowiązuje stan głównego okna FULL lub dopuszczone LIMITED. Mostek respektuje odmowę wideo i wznowienie. |
| Nieaktualny, niepełny lub spóźniony wynik renderera | Mostek odrzuca spóźniony lub uszkodzony wynik. Po błędzie procesu, błędzie formatu lub przekroczeniu 5 s ponawia render po sekundzie. Gdy brakuje programu, sprawdza jego dostępność co 5 s. |
| Zatrzymanie potwierdzeń lub USB po rozpoczęciu dynamicznej planszy | Mostek rejestruje `WAITING_DYNAMIC_RECOVERY` i odzyskuje usługę według zasad 1.9. Wznowiona sesja otrzymuje aktualną planszę. |
| Telefon ma gotowy obraz | Mostek kończy usługę planszy, czeka na EndServiceACK i otwiera usługę dla telefonu. Projekcja rozpoczyna się świeżą klatką kluczową z parametrami telefonu. Rejestracja SDL zachowuje tożsamość Motorize. |

## Weryfikacja

`sh tools/test.sh` obejmuje nadzorcę, koder, dekoder FFmpeg, transport SDL i instalator. `tests/test_card_transport.py` testuje obie platformy na v2, v3, v4 i v5.0–v5.3, w tym powrót po odłączeniu. Dwa dodatkowe scenariusze zatrzymują potwierdzenia v4 i odczyt USB v5 w czasie wyświetlania dynamicznej planszy. `tests/test_card_codec.py` porównuje luminancję po dekodowaniu z rastrem renderera i osobno sprawdza brak oraz uszkodzenie raportu.

W próbie sprzętowej należy osobno odnotować LYWW20 lub LYWW24 i wersję firmware, rzeczywiste wyświetlenie planszy, zmianę cyfr, ruch kółka, rozpoznanie QR, obraz po wejściu do CarPlay i Android Auto, działanie joysticka i audio oraz powrót po odłączeniu telefonu. Zegar i animację można ocenić dopiero po otrzymaniu dynamicznego obrazu. Przy całkowitym zawieszeniu cyfry oraz kółko zamarzną razem z ekranem. Potwierdzenia transportu mogą nadal przychodzić przy zatrzymanym obrazie. Dlatego w próbie na CCU trzeba obserwować sam TFT.
