# Dopasowanie Android Auto do ekranu Yamahy

Zaczęliśmy od wyśrodkowanego obszaru 640×360 w strumieniu H.264 o wymiarach 800×480. Telefon dobiera układ interfejsu do zadanych wymiarów treści. Licznik Yamahy wyświetla okno określone przez parametry kadrowania SPS w strumieniu. Zmiana tylko jednego z tych ustawień mogła zostawić uciętą mapę albo przenieść pasek nawigacji na bok.

Na liczniku LYWW20 przy obszarze 624×332 pasek znalazł się po lewej stronie. Przy 624×352 i 120 DPI telefon zostawił go na dole. Po przycięciu 44 pikseli z lewej, 76 z prawej, 32 z góry i 40 z dołu widoczne okno miało 680×408. Podczas próby z bezprzewodowym Android Auto użytkownik potwierdził na rzeczywistym LYWW20 widoczność krawędzi mapy i działanie joysticka.

Most zmienia parametry kadrowania H.264, dzięki czemu adapter przekazuje zakodowane klatki bez dekodowania i ponownego kodowania. W porównaniu strumieni syntetycznych i nagrania z telefonu wszystkie 306 klatek odpowiadało oczekiwanemu wycinkowi piksel w piksel. W zakładce Obraz wracamy do profilu LYWW20 lub dobieramy marginesy do innego ekranu. Przewodowe Android Auto i inne liczniki wymagają osobnych prób sprzętowych.

W 1.13-beta od buildu `202611230006` otwórz **Obraz → Skala interfejsu Android Auto (DPI)**. Wpisz liczbę całkowitą od 120 do 240 i wybierz **Zapisz i zastosuj**. Domyślna wartość to 140 DPI. Wyższa wartość pozwala telefonowi narysować większe napisy i ikony. Kadr i marginesy można regulować osobno. Dongiel zapisuje ustawienie i przy uruchomieniu sesji Android Auto przekazuje je do odbiornika. Ustawienie przetrwa ponowne uruchomienie dongla. Instalacja innego buildu przywraca ustawienia domyślne.

Aby porównać czytelność, sprawdź tę samą nazwę ulicy przy tym samym zbliżeniu mapy. Zwróć też uwagę na położenie paska nawigacji i widoczność krawędzi. Plansze A, B i D mają stałe rozmiary napisów, więc do porównania DPI użyj mapy z telefonu.

Od buildu `202611230008` profil Yamahy ustawia 624 × 400 px przy 140 DPI. W próbie z Android Auto 17.9 telefon narysował cztery kolumny aplikacji i dolny pasek. Wszystkie dziesięć ikon dało się zaznaczyć kolejno. Siatka przewinęła się przy wejściu w ostatni wiersz. Pole 624 × 384 przy 130 DPI również dawało cztery kolumny. Domyślny kadr wysyłany do licznika nadal obejmuje 680 × 408 pikseli strumienia.

## Joystick w Android Auto

W 1.13-beta od buildu `202611230008` krótko wychyl joystick w lewo lub prawo, aby wybrać poprzednią lub następną ikonę. Wychylenie w górę lub w dół wysyła odpowiedni kierunek. Przytrzymanie joysticka w lewo albo w prawo wysyła do telefonu ten kierunek. Przy pasku po lewej przytrzymaj joystick w lewo, aby przejść z siatki na pasek. Krótkimi ruchami wybierz na pasku Mapy lub listę aplikacji i wciśnij joystick, aby otworzyć ten widok.

## Porównanie obrazu na liczniku w 1.13-beta

Przy odłączonej projekcji telefonu otwórz widok Motorize na liczniku i zakładkę **Obraz** w panelu Dextend. Wybieraj kolejno trzy warianty. Każdy przedstawia tę samą planszę z nazwami ulic, podziałkami przy krawędziach i liniami o szerokości 1 i 2 pikseli.

| Wariant | Obraz wysyłany do licznika |
| --- | --- |
| A | Natywne widoczne 640 × 360, jak w używanym tu CarPlay |
| B | Środkowe 640 × 360 od punktu (80, 60) w klatce 800 × 480 |
| D | Górne lewe 640 × 360 od punktu (0, 0) w klatce 800 × 480 |

Obrazy mają ten sam profil Constrained Baseline i poziom 3.1. Każdy wariant zaczyna się od własnej klatki kluczowej z parametrami dekodera. Zrób z tego samego miejsca zdjęcie każdego wariantu. Sprawdź, czy widać podziałkę przy wszystkich czterech krawędziach, w którym wariancie najłatwiej przeczytać drobne nazwy i czy cienkie linie pozostają oddzielne.

Test można zakończyć w panelu. Każdy wybór wygasa po dwóch minutach. Rozpoczęcie projekcji telefonu przywraca normalny obraz. Próba dotyczy sposobu wyświetlania zakodowanej mapy przez licznik. Negocjację położenia rzeczywistego interfejsu w Android Auto sprawdza się osobno na telefonie.

© 2026 Overev · [overev.com](https://overev.com/)
