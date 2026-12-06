# Od wyboru telefonu do obrazu na Yamasze

[English](connections.md) · [Dokumentacja techniczna](README.pl.md)

Wersja 1.8-beta zachowuje odświeżenie pierwszego obrazu Android Auto (AA) wprowadzone w 1.7-beta. Gdy most przyjmie do wysłania pierwszą klatkę kluczową telefonu, planuje jedną prośbę o kolejną. CarPlay już wykonywał takie odświeżenie. Dalsze reguły zależą od tego, czy telefon przesyła wideo, czy nawigacja jest widoczna i czy dana platforma przekazała donglowi obraz.

## Kto odpowiada za połączenie

| Element | Rola | Co da się zaobserwować |
| --- | --- | --- |
| Kontroler rozruchu | Uruchamia wydanie dodatku wybrane na donglu. | Trwałe pola `active`, `pending` i `confirmed` identyfikują wydanie i próbę rozruchu. Panel serwisowy ma własną ścieżkę startu. |
| Nadzorca telefonu | Wybiera jeden odbiornik OEM i nadzoruje jego proces. | `phone-selected` wskazuje wybraną ścieżkę, np. `aa-wireless`. Przy rozłączeniu lub zakończeniu procesu nadzorca może ponownie wybierać telefon. |
| Most `yamaha-sdl-live` | Odbiera obraz telefonu przez lokalne IPC. Po USB rejestruje w CCU Yamahy aplikację SDL pod nazwą `Motorize` i utrzymuje sesję sterującą RPC. | `phone-state=ready` oznacza gotowość źródła według reguł danej platformy. Most może wyświetlać planszę oczekiwania już przed podłączeniem telefonu. |
| CCU i licznik | CCU informuje o widoczności nawigacji, otwiera usługę wideo i potwierdza odbiór danych. | `HMI_STATUS full=1` oznacza nawigację na pierwszym planie. `VIDEO_SERVICE_ACK` potwierdza otwarcie usługi. Chwilę pojawienia się czytelnej mapy obserwuje się na TFT. |

Żądanie restartu odbiornika telefonu pozwala wrócić do planszy i wznowić łączenie w ramach działającej sesji z Yamahą. Utrata połączenia USB z CCU ma osobną procedurę odzyskiwania. Restart całego dongla można potwierdzić zmianą identyfikatora rozruchu systemu.

## Wybór telefonu i negocjacja

Przy połączeniu bezprzewodowym nadzorca rozpatruje zapisane telefony według ustawionej kolejności. Daje wybranemu urządzeniu około 10 s na rozpoczęcie połączenia. Po kolejnych błędach tego telefonu przerwy przed ponowieniem wynoszą 5, 10, 15, 20, 20 i następnie 30 s. Inny telefon może wykorzystać swoją kolej. Nowe połączenie przychodzące może przejąć wolny odbiornik lub wyprzedzić próbę, która jeszcze nie negocjuje. Połączenie przewodowe ma pierwszeństwo przy wyborze, a pojawienie się drugiego telefonu nie wypiera trwającej, gotowej sesji. Ręczne otwarcie okna parowania wstrzymuje wychodzące próby i pozwala telefonowi zgłosić się samodzielnie. W 1.16-beta zgłoszenie parowania przez Bluetooth wstrzymuje dalsze próby, gdy zapisany smartfon jeszcze nie odpowiedział. Nadzorca przyjmuje przychodzący profil, a po anulowaniu lub wygaśnięciu próby wznawia kolejkę.

| Etap | Bezprzewodowy CarPlay | Bezprzewodowy Android Auto |
| --- | --- | --- |
| Rozpoznanie | Profil Bluetooth iAP2, obsługa przez `ARMiPhoneIAP2`, osobny etap przejścia do Wi-Fi i odbiornik `AppleCarPlay`. | Most czeka na kanał Bluetooth RFCOMM profilu AAP wybranego telefonu. Ścieżka `receiver-native --android-auto` uruchamia `ARMAndroidAuto`. |
| Terminy | Po wykryciu negocjacji obowiązuje termin 45 s. Po zakończeniu iAP2 przewidziano do 15 s na przekazanie połączenia do Wi-Fi w ramach trwającej próby. | Po wykryciu negocjacji również 45 s. Wcześniej świeże łącze Bluetooth (ACL) tego samego telefonu może jednorazowo wydłużyć oczekiwanie na profil o 5 s. |
| Gotowość źródła | Może ją sygnalizować już faza 3 odbiornika albo przyjęcie prawidłowego wideo. | Wynika z nadejścia wideo po zaakceptowaniu parametrów H.264. Sam otwarty kanał Bluetooth nie wystarcza do przejścia z planszy na telefon. |
| Obraz | Domyślne żądanie dla bezprzewodowego iPhone’a to 640 × 360 przy 20 kl./s. | Dongiel negocjuje z telefonem obszar treści przy 30 kl./s, sprawdza strumień 800 × 480 i dostosowuje widoczne okno przez metadane kadrowania H.264. |

Podane czasy liczą się od różnych zdarzeń. Przykładowo termin negocjacji zaczyna biec po otwarciu odpowiedniej ścieżki, a opóźnienie odświeżenia dopiero po przyjęciu obrazu do wysłania. Ustawienia konkretnego wyświetlacza i sprawdzony profil LYWW20 opisano osobno. [Geometria Android Auto](android-auto.pl.md)

Przy połączeniu przewodowym nadzorca rozpoznaje telefon po USB i wybiera CarPlay albo AA przez USB. Etapy otwierania profilu Bluetooth i przejścia na Wi-Fi dotyczą połączenia bezprzewodowego. Przewodowy CarPlay również korzysta ze wspólnego mostu SDL, ale próg ciszy 10 s dotyczy wyłącznie bezprzewodowego iPhone’a.

## Jak plansza ustępuje obrazowi telefonu

1. Gdy nawigacja jest na pierwszym planie i CCU otworzy usługę wideo, most może wysyłać wspólną planszę H.264. Po zgłoszeniu gotowości telefonu daje źródłu co najmniej 2 s na ustabilizowanie się podczas przejścia z planszy.
2. Most czeka na niezależnie dekodowalną klatkę IDR i parametry dekodera SPS/PPS. Zamyka usługę wideo planszy, czeka na potwierdzenie zamknięcia, po czym otwiera usługę dla telefonu. Sesja RPC pozostaje czynna. Po otwarciu usługi most prosi o świeży IDR, od którego licznik może rozpocząć dekodowanie mapy.
3. Przyjęcie pierwszego IDR do kolejki daje zdarzenie `IDR_QUEUED`. Od tego momentu po około 500 ms obie integracje proszą o kolejną niezależną klatkę. Telefon może poprawnie zakodować całkowicie czarny obraz. Most nie analizuje koloru pikseli.
4. Obie ścieżki ograniczają liczbę wysłanych klatek oczekujących na potwierdzenie do czterech. AA może dodatkowo buforować lokalnie, do dwunastu klatek łącznie z wysłanymi. Przy niepotwierdzonych danych stosuje też próg 480 KiB kolejki. Po przeciążeniu most może potrzebować nowego IDR do synchronizacji.

## Co się dzieje po pierwszej klatce

| Zdarzenie | CarPlay | Android Auto |
| --- | --- | --- |
| Pierwsza klatka telefonu | Dodatkowe odświeżenie po synchronizacji. | Jedna dodatkowa próba na połączenie. Wymaga zarejestrowanej sesji, widocznej nawigacji, otwartej usługi wideo, zsynchronizowanego źródła i aktywnego fokusu obrazu AA. |
| Dalsze klatki płyną, lecz telefon pomija dodatkową prośbę o IDR | Most nadal przekazuje klatki. Ponawia prośbę co około 2 s, a po około 10 s może zażądać restartu odbiornika z przyczyną `keyframe_timeout`. Kolejne takie żądanie podlega ograniczeniu 30 s. | Most przekazuje dalsze klatki. Brak odpowiedzi na tę jedną prośbę kończy próbę bez ponawiania i bez restartu z tego powodu. Obowiązkowa synchronizacja na początku lub przy wznowieniu ma własny mechanizm odzyskiwania. |
| Przestają przychodzić **wszystkie** klatki | Przy gotowym bezprzewodowym iPhonie po ok. 2 s ciszy most wysyła sondę. Dowolna prawidłowa klatka ją anuluje. Po 10 s ciszy od ostatniej klatki most żąda restartu odbiornika (`wireless_video_unresponsive`). | Brak takiego odliczania. Android może celowo wstrzymać obraz. Przy faktycznym zawieszeniu strumienia z nadal otwartym IPC stan może pozostać `ready`. Zakończenie procesu odbiornika jest osobnym sygnałem dla nadzorcy. |
| Wyjście do licznika i powrót do nawigacji | Sonda ciszy działa również w tle. Po powrocie most prosi o świeży IDR i po odzyskaniu synchronizacji jeszcze raz odświeża obraz. | Wyjście anuluje oczekującą prośbę startową. Powrót przy aktywnym fokusie pozwala pobrać świeży IDR. Dodatkowa prośba startowa nie odnawia się przy każdym powrocie. |
| Telefon oddaje obraz lub użytkownik zmienia platformę | Przy przejściu na AA most usuwa stan sondy poprzedniego telefonu. | Jawne oddanie fokusu (komenda 3) hamuje automatyczne odświeżanie. Komenda 12 może również przywrócić projekcję, dlatego po świadomym wyjściu istotne jest działanie użytkownika, np. HOME. Nowa sesja AA ma własny stan pierwszego obrazu. |

Próg ciszy CarPlay pomógł na motocyklu po rzeczywistej utracie iPhone’a. Do ponownej oceny jest przypadek, gdy samo przejście do licznika przy nadal połączonym iPhonie wywoła zbędne zestawianie połączenia. Na stanowisku skopiowanie progu do AA powodowało żądanie restartu nawet po świadomym oddaniu ekranu. Osobną przesłanką do pracy nad takim mechanizmem dla AA byłoby powtarzalne zamarzanie już działającej mapy na pierwszym planie.

## Jak sprawdzić konkretną sesję

- **Brakuje już planszy.** W `session.txt` sprawdź wydanie i czas od startu. W `services.log` sprawdź działanie procesów, w `bridge.log` otwarcie USB, rejestrację, widoczność nawigacji i potwierdzenie usługi wideo. Jeśli trwałe `active` wskazuje `none`, zacznij od statusu rozruchu i ostatniej przyczyny błędu.
- **Plansza działa, ale telefon jej nie zastępuje.** Znajdź wybrany telefon, otwarcie profilu i gotowość źródła. Następnie prześledź zamknięcie i ponowne otwarcie usługi wideo oraz pierwszy `IDR_QUEUED`. Dopiero wtedy zaczyna biec 500 ms.
- **Po połączeniu nadal widać czerń.** Dla AA szukaj `AA_STARTUP_REFRESH queued=1` w logu mostu lub `AA STARTUP_REFRESH` w zdarzeniach projekcji. `AA STARTUP_REFRESH_IDR` oznacza przyjęcie późniejszej klatki kluczowej. Jeśli po 500 ms kolejka poleceń jest pełna, most czeka na zwolnienie 28 bajtów i dopisuje prośbę jeden raz za oczekującymi poleceniami. Rozłączenie telefonu, oddanie ekranu przez Android Auto lub ręczne odświeżenie przyciskiem Home anuluje oczekującą prośbę. Historyczne nazwy `CARPLAY_REQUEST_KEYFRAME` i `LIVE_CARPLAY_IDR` występują też w AA. Zestaw czas zdarzeń z tym, co użytkownik widział na TFT.
- **Sesja rusza ponownie.** Odróżnij `keyframe_timeout` od `WIRELESS_VIDEO_PROBE` i następującego po nim `wireless_video_unresponsive`. Zanotuj, czy telefon nadal był połączony, czy przesyłał inne klatki, czy nawigacja była na pierwszym planie i czy użytkownik oddał fokus.
- **Zbieranie śladu USB.** Użyj zapisywalnego pendrive’a FAT32 z co najmniej 8 MiB wolnego miejsca i zwykłym katalogiem `dongle-logs` w katalogu głównym, bez obrazu instalatora. Zachowaj razem `session.txt`, `services.log` i `bridge.log`. Ochrona nośnika diagnostycznego jest opcjonalna i wykorzystuje mechanizm OEM tam, gdzie jest dostępny. Całkowicie pusty nośnik to odrębny, nierozstrzygnięty przypadek. Z 1.6-beta zachowano ponowienie startu potwierdzonego wydania po chwilowej niedostępności usług fabrycznych (kod 75) przy kolejnym włączeniu. Pierwszy rozruch nowego wydania nadal wymaga potwierdzenia. [Instalacja i przywracanie OEM](installation.pl.md)

Ten sam IMG obsługuje obie platformy na zgodnych donglach. 1.7-beta dziedziczy sprawdzanie profilu urządzenia i miejsca na zapis z 1.6-beta, bez nowego warunku opartego na numerze firmware OEM. W symulacjach aktualizacji USB zarówno z bazowej 1.6-beta, jak i z jej buildu testowego zachowały się parowania Bluetooth. Ręcznie ustawiona kolejność telefonów została zresetowana i można ją było ponownie zapisać w panelu. Tak samo przebiegły lokalne próby aktualizacji do 1.8-beta z bazowej i testowej 1.7-beta. Próba 1.8-beta na motocyklu pozostaje do wykonania.

## Co sprawdzono i jak powtórzyć próbę

W dwóch sesjach bazowej 1.6-beta CCU potwierdzało przesyłane klatki, gdy użytkownik nadal widział czarny ekran. Po HOME most otrzymywał nowy IDR. W testowym buildzie 1.6-beta `202611220003` z poprawką użytkownik zobaczył na Yamasze obraz AA po około 4–5 s bez wychodzenia do licznika. To zaobserwowany czas na jednym motocyklu. Lokalny kandydat 1.7-beta `202611220004` zawiera ten sam program mostu ARM. Fizyczna obserwacja dotyczy poprzedniego buildu testowego.

W próbie z mostem ARM kandydata oraz emulowanym telefonem i CCU opóźniona klatka kluczowa AA została przyjęta bez HOME. Przejście nawigacji w tło lub oddanie fokusu AA anulowało zaplanowaną prośbę. Dla obu platform odtworzono również opisane wyżej różnice przy pominięciu odświeżenia, całkowitej ciszy i powrocie do nawigacji. Przełączenie na AA podczas trwającej sondy CarPlay skasowało poprzedni warunek restartu i pozwoliło rozpocząć negocjację AA.

Na stanowisku sprawdzaj osobno opóźnioną odpowiedź IDR, klatki zależne płynące bez nowego IDR, całkowitą ciszę, utratę widoczności, oddanie fokusu i przejście z CarPlay do AA z aktywnym odliczaniem. Na motocyklu zacznij od zimnego startu z każdym telefonem osobno. Pozostaw nawigację otwartą, zanotuj pierwszą czytelną mapę, a następnie sprawdź powrót z licznika, rozłączenie telefonu i połączenie drugiej platformy. Obraz, sterowanie i dźwięk zapisz jako osobne obserwacje.

**Źródła i testy.** Kolejność prób i terminy ustala [nadzorca telefonu](../../src/runtime/supervise-auto.sh). Fazę iAP2 obsługuje [skrypt przekazania na Wi-Fi](../../src/runtime/iap2-wifi-test-step.sh). Protokół SDL, fokus, kolejki i odświeżanie realizuje [most](../../src/native/probe.c). Przypadki regresji obejmują [wybór telefonu](../../tests/test_priority_cycle.py), [przełączanie platform](../../tests/test_auto_phone.py), [klatki i fokus AA](../../tests/test_android_auto.py) oraz [odzyskiwanie sesji](../../tests/test_recovery.py).

## Audyt czynności w buildzie 1.25-beta 202611300004

Zakres obejmuje własny most Dextend, nadzór obu odbiorników i sterowanie kontrolerem z poziomu dodatku. Rozróżnienie opiera się na stanie źródła projekcji `phone-state=ready`. Podczas chwilowego braku tego pliku nadzorca zachowuje ostatni aktywny stan do uzyskania rozstrzygającego zdarzenia. Wewnętrzne działania zamkniętego firmware OEM i telefonu pozostają poza zakresem obserwacji kodu.

| Czynność | Oczekiwanie lub negocjacja | Działająca projekcja |
| --- | --- | --- |
| Wybór telefonu i profil | Kolejka obsługuje jeden telefon na próbę, respektuje przerwy po błędach, przyjmuje nowe kanały iAP2 lub AAP. | Automatyczne wybieranie i nasłuch nowych telefonów są wstrzymane. Nadzorca obsługuje jawne usunięcie telefonu prowadzącego sesję. |
| Radio Bluetooth | Dextend uruchamia brakującą usługę, przygotowuje wykrywalność i odczytuje nazwę dla planszy. Po starcie procesu lub resecie kontrolera sprawdza UUID. Przy bezczynności sprawdza je przy okazji nasłuchu najwyżej raz na 120 s. | Automatyczny nadzór odkłada uruchomienie brakującej usługi, odczyt nazwy i kontrolę rozgłaszania. Opóźniony pomocnik sprawdza stan sesji przed odczytem i przed zapisem. Po zakończeniu sesji nadzorca obsługuje odłożone sprawdzenie. |
| Kod parowania | Most pasywnie nasłuchuje zdarzeń kontrolera, aby wyświetlić żądanie potwierdzenia. | Most zamyka gniazdo obserwatora i usuwa zapamiętany kod. Ponownie otwiera obserwator po utracie gotowości źródła. |
| CarPlay | Sterowanie przeprowadza negocjację przez Bluetooth i przekazanie do Wi-Fi. | Działają odbiornik, Wi-Fi i kanał sterujący iAP2. Jeżeli ten kanał zaniknie mimo działającego obrazu, Dextend próbuje odzyskać go dla bieżącej sesji. Sprawna sesja bezprzewodowa utrzymuje swój transport także po włożeniu kabla. |
| Android Auto | Nadzorca dopasowuje profil AAP lub urządzenie USB i uruchamia odbiornik OEM. | Most obsługuje obraz, fokus, sterowanie i powrót z tła. Awaria odbiornika oraz wyraźne żądanie zmiany ustawień obrazu mają osobne ścieżki obsługi. |
| Połączenie z Yamahą | Niezależny nadzorca zestawia połączenie z CCU. | Trwają przesył danych, obsługa potwierdzeń, sygnały żywotności i kontrola obrazu. Gdy CCU zniknie, Dextend ponawia połączenie z wyświetlaczem, również gdy telefon pozostaje połączony. |

Regresje hosta obejmują gotową sesję obu platform, odroczenie żądania parowania i kontroli EIR, wznowienie nadzoru po rozłączeniu, usuwanie aktywnego telefonu, kontrolę spóźnionego pomocnika oraz zamknięcie pasywnego obserwatora. Audyt obejmuje logikę wykonywania. Pomiar obciążenia i ślad HCI podczas jazdy wymaga próby na sprzęcie.
