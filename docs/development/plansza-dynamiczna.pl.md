# Dynamiczna plansza Yamahy

Licznik motocykla otrzymuje pełną klatkę H.264 przez usługę wideo SDL. W górnym pasie znajduje się nagłówek „Połączenie ze smartfonem”, logo i kod QR. Dongiel rysuje tytuł stanu, instrukcje, czas i dane adaptera w dolnym pasie przed każdą wysyłką. Polski nagłówek używa `card-top.bin` (16 782 B). Archiwum serwisowe dostarcza górne wycinki pozostałych nagłówków. Zapis języka w panelu zmienia nagłówek i treść w tej samej, kolejnej kompletnej klatce. [Zasób obrazu i parametry kompilacji](build.pl.md)

## Od decyzji nadzorcy do obrazu

1. Nadzorca telefonu zapisuje w RAM jeden rekord `card-state` przez zmianę nazwy pliku. Nazwa, profil, pozycja w kolejce, przyczyna oraz termin pochodzą z tej samej decyzji. Limit liczony jest względem czasu od uruchomienia systemu. Odbiornik przewodowy i bezprzewodowy zgłaszają własne terminy. Po ustabilizowaniu projekcji nadzorca kończy aktualizowanie planszy.
2. Po otwarciu usługi planszy osobny proces o niższym priorytecie składa dolny pas 640 × 168 z pojedynczego tła I420 i glifów Barlow. Czerwony odcinek przesuwa się po szarym pasku (x = 16–431, y = 340–343) co pół sekundy o 10% drogi, po 10 krokach zmieniając kierunek. Renderer mieści najwyżej jedną pracę w toku. Mostek może przez ten czas obsługiwać USB, HMI i telefon.
3. Koder kopiuje z zasobu górnej części AUD, SPS, PPS, SEI i dwa pierwsze wycinki IDR. Oblicza dwa dolne wycinki przy użyciu predykcji wewnątrzklatkowej, transformacji 4 × 4 i CAVLC. Detale zdjęcia o wysokim nasyceniu zachowują próbki I_PCM. Każda klatka jest niezależna, 640 × 360, 4:2:0, Constrained Baseline, poziom 2.2. Cztery wycinki zaczynają się od makrobloków 0, 240, 480 i 680. Górne 192 wiersze są stałe dla wybranego języka.
4. Tylko mostek pisze do SDL. Odbiera kompletny wynik, sprawdza parametry, strukturę wycinków, limit 40 000 B oraz aktualność decyzji. Po zakolejkowaniu mostek zużywa wynik. Każda następna wysyłka wymaga kolejnego pełnego renderowania. Podczas animacji odstęp docelowy wynosi 500 ms. Usługa wideo przyjmuje kompletny obraz, również gdy zmieniła się tylko jedna cyfra. Aktywna projekcja anuluje renderowanie.

Renderer uruchamiany jest w normalnym trybie automatycznego wyboru CarPlay i Android Auto. Archiwum usługi jest rozpakowywane do RAM również bez zewnętrznego adaptera Wi-Fi. Pakiet zawiera gotowy font i pas tła. Do ich odtworzenia służy `tools/build-card-art.py KATALOG_FONTÓW KATALOG_WYNIKU` oraz Barlow Medium i SemiBold. SHA-256 wejściowych TTF wynosi odpowiednio `f8906f762cb73dca441da034bc363b2d8e2e68bc10d5c05e58717646c20cc4b4` i `86577cb32f8abe3673db53ca0f4221e6856751a4f6730c867e00f720f8bb1fc5`. Wersja ARM nie potrzebuje FFmpeg ani x264.

## Informacje dla kierowcy

| Sytuacja | Zachowanie |
| --- | --- |
| Pierwsze użycie lub dodawanie telefonu | „Dodaj pierwszy telefon” przy pustej liście, „Dodaj telefon” po otwarciu okna w panelu. Plansza wskazuje ustawienia Bluetooth telefonu. Gdy kontroler potwierdzi nazwę Dextend, użytkownik widzi „Wybierz Dextend z listy”. Przy otwartym oknie widzi również, kiedy wróci automatyczne łączenie. |
| Trwające łączenie | Kierowca widzi nazwę telefonu i potwierdzony etap, np. „Telefon odpowiedział przez Bluetooth” albo „Uruchamianie Android Auto”. Nierozpoznana platforma zajmuje zero wierszy. „Na tę próbę zostało 12 s.” oznacza limit bieżącej próby. |
| Oczekiwanie między próbami | „Następna próba najwcześniej za 5 s.” oznacza minimalną przerwę. Gdy czas minie, plansza czeka na nową decyzję nadzorcy. Przy aktywnym celu pozycja „Telefon 1 z 2” odnosi się do zapisanej listy telefonów. |
| Brak odpowiedzi zapisanych telefonów | „Telefony nie odpowiedziały”, liczba sprawdzonych telefonów oraz termin kolejnej próby lub wskazówka dotycząca Bluetooth. |
| Potwierdzony błąd | Najpierw opis objawu, poniżej podpowiedź lub termin, w osobnym wierszu kod DX do zgłoszenia. „Bluetooth w adapterze jest niedostępny” wskazuje, którego urządzenia dotyczy problem. Brak odczytu zapisanych telefonów ma własny kod DX-101. Dla nierozpoznanego błędu numer to DX-900. |
| Brak aktualnej informacji | Po ponad 30 s od ostatniego raportu plansza pokazuje wiek informacji. Przy braku wiarygodnego rekordu podaje czas pracy adaptera. Poprzedni telefon znika z opisu. |
| Oczekiwanie na obraz i Android Auto w tle | Po rozpoczęciu projekcji mapa zastępuje planszę. Po oddaniu ekranu przez Android Auto plansza może podpowiedzieć powrót do aplikacji. Po wznowieniu pojawia się informacja o oczekiwaniu na obraz. Widoczność zależy od dostępności toru wideo motocykla. |
| Utrata komunikacji z motocyklem | Błąd zapisuje się w diagnostyce. Wyświetlenie kolejnego komunikatu wymaga odzyskania obrazu. Podczas fizycznego restartu adapter przestaje nadawać. |

Pasek pozostaje widoczny we wszystkich stanach planszy, również podczas odliczania pełnych sekund. Nazwy użytkownika, kody DX i identyfikatory wersji mają własne pola.

Pod kodem QR, od jego lewej krawędzi (x = 474), zaczynają się pola: „Wersja sprzętu”, „Program adaptera”, „Dextend”, „SDL / ekran” i „Strona WWW”. Każda etykieta ma osobny wiersz, a wartość pojawia się bezpośrednio pod nią. Wartości szersze niż 150 px mają skróconą końcówkę z wielokropkiem. Brakujący identyfikator ma wartość „-”. W klatce 640 × 360 matryca QR zajmuje 150 × 150 px. Od góry i od prawej dzieli ją od krawędzi obrazu 16 px. Taki sam odstęp pozostaje pod ostatnim wierszem z adresem strony. QR prowadzi do tej strony.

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

W próbie sprzętowej należy osobno odnotować LYWW20 lub LYWW24 i wersję firmware, rzeczywiste wyświetlenie planszy, zmianę cyfr, ruch paska, rozpoznanie QR, obraz po wejściu do CarPlay i Android Auto, działanie joysticka i audio oraz powrót po odłączeniu telefonu. Zegar i animację można ocenić dopiero po otrzymaniu dynamicznego obrazu. Przy całkowitym zawieszeniu cyfry oraz pasek zamarzną razem z ekranem. Potwierdzenia transportu mogą nadal przychodzić przy zatrzymanym obrazie. Dlatego w próbie na CCU trzeba obserwować sam TFT.
