/* Every explanation in the app: what a field shows and what to do with it.
   One source for the tooltips on labels and for the field list in the guide.
   Keys are the labels as shown. "Label@id" applies only inside the table or box with that id.
   Keep each entry on its own line: tests/test_dashboard_help.py reads the keys. */
const HELP = {
  dashboard: { name: "Pulpit", use: "Zacznij tutaj. Kafel „Strategia GPW” mówi, czy jest coś do zrobienia. Reszta ekranu to symulacja i ogólny obraz rynku.", fields: {
    "Strategia GPW": ["Czy w tym miesiącu są zlecenia do złożenia u brokera.", "Gdy widzisz liczbę zleceń, kliknij i przejdź do listy. W innym przypadku nic nie rób."],
    "Mój portfel": ["Wartość i ryzyko pozycji, które wpisano w „Mój portfel”.", "Jeśli ryzyko jest ponad profil, otwórz ekran i zobacz, ile przenieść do gotówki."],
    "Konto symulacji": ["Konto na niby, start z 10 000. Służy do sprawdzania sygnałów skanera. Nie przelicza walut, więc spółki z USA liczy tak, jakby dolar był złotym.", "Tylko do obserwacji. To nie są Twoje pieniądze."],
    "Gotówka": ["Ile symulacja ma wolnych środków.", "Niska wartość znaczy, że nowe sygnały mogą zostać odrzucone."],
    "W pozycjach": ["Bieżąca wartość akcji trzymanych w symulacji.", "Szczegóły są na ekranie „Pozycje”."],
    "Zamknięty wynik": ["Zysk lub strata z pozycji, które symulacja już sprzedała, po prowizjach.", "To wynik ostateczny. Otwarte pozycje mogą się jeszcze zmienić."],
    "Zwrot": ["Zmiana wartości całej symulacji od startu.", "Oceniaj dopiero po wielu transakcjach. Kilka udanych to może być przypadek."],
    "Sygnały": ["Ile razy skaner wskazał kupno lub sprzedaż w ostatnich 30 dniach.", "Zero jest normalne, gdy nic nie spełnia warunków."],
    "Kupno": ["Liczba sygnałów kupna.", "Dotyczą symulacji. Nie kupuj na ich podstawie."],
    "Sprzedaż": ["Liczba sygnałów sprzedaży dla akcji trzymanych w symulacji.", "Dotyczą symulacji, nie Twoich akcji."],
    "Wykonane": ["Ile sygnałów zamieniło się w transakcje symulacji.", "Bez zaznaczonej opcji na ekranie „Skaner” sygnały są tylko zapisywane."],
    "Rozkład ocen": ["Ile sygnałów miało jaką ocenę.", "Wyższa ocena to silniejsze wskazanie, a nie większa szansa zysku."],
    "Rynek": ["Podsumowanie instrumentów z listy na ekranie „Kursy”.", "Pokazuje ogólny nastrój. Nie służy do wyboru spółek."],
    "Instrumenty": ["Ile instrumentów udało się ocenić.", "Jeśli to dużo mniej niż na liście, brakuje notowań."],
    "Średnia ocena": ["Średnia ocena instrumentów, od -100 do 100.", "Powyżej zera przeważają wzrosty, poniżej spadki."],
    "Do kupna": ["Ile instrumentów ma ocenę od 35.", "To nie jest lista zakupów. Kupowanie według tej oceny przynosiło w teście straty i jest wyłączone."],
    "Do sprzedaży": ["Ile instrumentów ma ocenę do -25, czyli wyraźnie spada.", "Informacja o rynku, nie polecenie sprzedaży."],
    "Najwyżej ocenione": ["Instrumenty z najsilniejszym trendem i impetem.", "Kliknij wiersz, żeby zobaczyć wykres i składniki oceny."],
    "Najniżej ocenione": ["Instrumenty z najsłabszym trendem i impetem.", "Kliknij wiersz, żeby zobaczyć wykres i składniki oceny."],
    "Ruchy sesji": ["Największe wzrosty i spadki od poprzedniego zamknięcia.", "Duży ruch bywa reakcją na wiadomość. Sprawdź ją, zanim coś zrobisz."],
    "Zyskujące": ["Trzy instrumenty z największym wzrostem.", "Tylko informacja."],
    "Tracące": ["Trzy instrumenty z największym spadkiem.", "Tylko informacja."],
    "Ostatnie sygnały": ["Osiem najnowszych wskazań skanera.", "Pełna lista jest na ekranie „Sygnały”."],
    "Najczęściej sygnalizowane": ["Instrumenty, które najczęściej dawały sygnał.", "Częste sygnały to nie to samo co dobre wyniki."],
  } },

  strategy: { name: "Strategia GPW", use: "Jedyny ekran z podpowiedziami dla prawdziwych pieniędzy. Raz w miesiącu sprawdzasz decyzję, składasz zlecenia u brokera i zapisujesz, co się wykonało.", fields: {
    "Decyzja na ten miesiąc": ["Do 20 spółek wybranych według kursów i obrotów, liczonych na koniec poprzedniego miesiąca.", "Do pierwszej decyzji możesz zobaczyć tylko podgląd. Na podstawie podglądu nic nie kupuj."],
    "Trend WIG": ["Czy indeks całej giełdy zakończył miesiąc powyżej swojej średniej z 10 miesięcy.", "„W dół” oznacza przejście do gotówki, więc zobaczysz tylko sprzedaże."],
    "Udział akcji": ["Jaka część rachunku ma być w akcjach.", "Resztę zostaw w gotówce. Zlecenia już to uwzględniają."],
    "Prognoza wahań spółek": ["Jak mocno mogą wahać się wybrane spółki w ciągu roku.", "Powyżej 16% strategia sama zmniejsza udział akcji. Nic nie musisz liczyć."],
    "Spółek": ["Liczba i nazwy wybranych spółek.", "Każda dostaje taką samą kwotę."],
    "Zlecenia do złożenia": ["Różnica między tym, co masz, a decyzją. Małe różnice są pomijane, bo prowizja by je zjadła.", "Złóż je u brokera do 10. dnia miesiąca. Najpierw sprzedaże, bo dają gotówkę na zakupy."],
    "Ruch": ["Kup albo sprzedaj.", "Zacznij od sprzedaży."],
    "Spółka": ["Nazwa spółki i jej kod ISIN.", "U brokera szukaj po kodzie ISIN, wtedy nie pomylisz spółek o podobnej nazwie."],
    "Ostatni kurs": ["Cena zamknięcia z ostatniej sesji.", "Ustaw limit blisko tej ceny. Bez limitu mała spółka może kosztować dużo więcej."],
    "Kwota (PLN)": ["Liczba sztuk razy ostatni kurs, bez prowizji.", "Sprawdź, czy masz tyle gotówki u brokera."],
    "Rozłóż na": ["Na ile sesji podzielić zlecenie, żeby nie przekroczyć 10% zwykłego obrotu spółki.", "Przy więcej niż 5 sesjach kwota jest za duża na tę spółkę."],
    "Sztuk@strategyOrders": ["Ile akcji kupić lub sprzedać.", "Po wykonaniu wpisz liczbę, która naprawdę się zrealizowała."],
    "Cena": ["Na początku jest tu ostatni kurs.", "Przed kliknięciem „Wykonane” wpisz prawdziwą cenę z potwierdzenia od brokera."],
    "Prowizja@strategyOrders": ["Koszt transakcji u brokera, na początku 0.", "Przepisz kwotę z potwierdzenia. Bez niej wynik będzie zawyżony."],
    "Mój rachunek strategii": ["Pieniądze przeznaczone na strategię, według Twoich wpisów. Aplikacja nie łączy się z brokerem.", "Co jakiś czas porównaj z rachunkiem u brokera."],
    "Wartość": ["Akcje po ostatnim kursie razem z gotówką.", "Porównaj z kwotą „Wpłacone”."],
    "Wpłacone": ["Suma wpłat po odjęciu wypłat.", "Od tej kwoty liczy się wynik."],
    "Wynik strategii": ["Wartość minus wpłaty, po wpisanych prowizjach i przed podatkiem.", "Najważniejsze jest porównanie z polem obok."],
    "Te same wpłaty w WIG": ["Ile dałyby te same wpłaty włożone tego samego dnia w indeks WIG.", "Jeśli przez dłuższy czas jest wyżej niż wynik strategii, strategia nie jest warta zachodu."],
    "Wpłata w PLN": ["Kwota przeznaczona na strategię. To tylko zapis, pieniądze nigdzie nie idą.", "Wypłatę wpisz z minusem. Od tej kwoty zależy wielkość zleceń."],
    "Data@strategyDeposit": ["Dzień wpłaty. Puste pole oznacza dzisiaj.", "Wpisz prawdziwą datę, bo wpływa na porównanie z WIG."],
    "Sztuk@strategyPositions": ["Ile akcji masz według dziennika.", "Musi zgadzać się z rachunkiem u brokera."],
    "Cena zakupu": ["Średni koszt jednej akcji, którą nadal masz, razem z prowizją. Przy sprzedaży schodzą najpierw akcje kupione najwcześniej.", "Kliknij wiersz, żeby zobaczyć tę cenę na wykresie."],
    "Kurs": ["Cena z ostatniej sesji.", "Służy do wyceny, nie jest ceną Twojego zakupu."],
    "Wartość (PLN)": ["Liczba sztuk razy kurs.", "Pokazuje, ile dziś warta jest pozycja."],
    "Wynik na spółce": ["Zysk lub strata na spółce, razem z prowizjami i wcześniejszą sprzedażą.", "Nie sprzedawaj przez samą stratę. O zmianach decyduje następna decyzja."],
    "Notowanie z": ["Dzień ostatniej ceny.", "Jeśli jest starsza niż tydzień, sprawdź komunikaty spółki u brokera."],
    "Kiedy przerwać": ["Granice ustalone przed startem. Pasek pokazuje, jak blisko granicy jesteś.", "Po przekroczeniu nie kupuj. Aplikacja zostawi wtedy tylko sprzedaże."],
    "Największy spadek mojego rachunku": ["Najgłębszy spadek od szczytu, bez wpływu wpłat i wypłat.", "Granica to -29%, czyli półtora raza więcej niż najgorszy spadek w teście."],
    "Największy spadek na papierze": ["To samo, ale dla rachunku testowego strategii.", "Przekroczenie granicy znaczy, że strategia zachowuje się gorzej niż w teście."],
    "Ranking wobec średniej segmentu w roku": ["O ile wybrane spółki były lepsze lub gorsze od średniej 150 spółek, z których wybiera strategia.", "Sprawdzane raz na 12 miesięcy. Poniżej -21% wybór spółek nie działa."],
    "Średni prawdziwy koszt transakcji": ["Prowizja i różnica między Twoją ceną a kursem zamknięcia z tego dnia.", "Test zakładał 0,5%. Powyżej 1% koszty zjadają zysk, więc zmień brokera lub zmniejsz kwoty."],
    "Co pokazał test": ["Wynik roczny strategii na danych historycznych, obok WIG i średniej spółek. „Spadek” to najgłębszy spadek od szczytu.", "Patrz na ostatni okres: strategia zarobiła mniej niż WIG. Dlatego zacznij od obserwacji."],
    "Dziennik transakcji": ["Wszystkie Twoje wpłaty i transakcje.", "Pomyłkę usuń i wpisz jeszcze raz. Przyda się też do rozliczenia podatku."],
    "Data@strategyLedger": ["Dzień transakcji lub wpłaty.", "Kliknięcie „Wykonane” zapisuje dzisiejszą datę, więc klikaj w dniu transakcji."],
    "Wpis": ["Co się wydarzyło: wpłata, wypłata, kupno lub sprzedaż.", "Porównaj z historią u brokera."],
    "Prowizja@strategyLedger": ["Zapisany koszt transakcji.", "Zero oznacza, że prowizja nie została wpisana."],
    "Gotówka": ["O ile wpis zmienił gotówkę na rachunku.", "Zakupy są z minusem, sprzedaże i wpłaty z plusem."],
  } },

  holdings: { name: "Mój portfel", use: "Wpisz tu akcje i fundusze ETF, które już masz, żeby zobaczyć ich łączne ryzyko. Ekran nie mówi, co kupić, i nie jest połączony ze strategią.", fields: {
    "Ryzyko": ["Jak mocno może wahać się cały portfel, razem z gotówką.", "Sprawdź po każdej większej zmianie i mniej więcej raz w miesiącu."],
    "Wartość": ["Wszystkie pozycje w złotych razem z gotówką.", "Jeśli kwota się nie zgadza, sprawdź liczbę sztuk i gotówkę."],
    "Prognoza wahań": ["O ile portfel może się wahać w ciągu roku, według ostatnich 12 miesięcy.", "Zielona liczba mieści się w profilu, czerwona nie."],
    "Słaby miesiąc": ["Strata, którą przekracza mniej więcej jeden miesiąc na 20.", "Zapytaj siebie, czy przy takiej stracie nie sprzedasz w panice. Jeśli tak, zmniejsz ryzyko."],
    "Najgorszy miesiąc": ["Najgorszy miesiąc w historii, gdyby skład był taki jak dziś.", "Podobny miesiąc może się powtórzyć, a gorszy jest możliwy."],
    "Najgłębszy spadek": ["Największy spadek od szczytu w historii, dla dzisiejszego składu.", "Pokazuje, co trzeba by było przetrwać bez sprzedaży."],
    "Żeby wrócić do profilu": ["Ile przenieść z akcji do gotówki, żeby ryzyko zmieściło się w profilu.", "Zmniejszaj wszystkie pozycje proporcjonalnie."],
    "Pozycje": ["Lista tego, co masz.", "Po zakupie lub sprzedaży wpisz nową liczbę sztuk. Zastąpi poprzednią."],
    "Instrument": ["Symbol i nazwa.", "Sprawdź, czy aplikacja znalazła właściwą spółkę."],
    "Sztuk": ["Liczba akcji lub jednostek ETF.", "Musi zgadzać się z rachunkiem u brokera."],
    "Wartość (PLN)": ["Wartość pozycji po ostatnim kursie, przeliczona na złote.", "Pokazuje, co waży w portfelu najwięcej."],
    "Udział w wartości": ["Jaką częścią portfela jest pozycja.", "Porównaj z kolumną obok."],
    "Udział w ryzyku": ["Za jaką część wahań portfela odpowiada pozycja.", "Gdy jest dużo większy niż udział w wartości, ta pozycja rządzi wynikiem. Rozważ jej zmniejszenie."],
    "Notowanie z": ["Dzień ostatniej ceny.", "Starsza niż tydzień oznacza brak świeżych danych."],
    "Spółka lub ETF": ["Symbol giełdowy albo nazwa.", "Wpisz na przykład KGH lub nazwę spółki i sprawdź, co zostało znalezione."],
    "Liczba sztuk": ["Ile masz teraz, a nie ile dokupujesz.", "Wpisz łączną liczbę."],
    "Od czego zależy portfel": ["Jak portfel zmieniał się dawniej, gdy zmieniały się surowce, waluty lub obligacje USA.", "Pomaga zauważyć, że kilka pozycji zależy od tego samego. To nie jest prognoza."],
    "Gdy": ["Zdarzenie, na przykład spadek ceny miedzi o 10%.", "Zapytaj siebie, czy na takie zdarzenie portfel jest gotowy."],
    "Portfel zmieniał się o": ["Przeciętna zmiana portfela przy takim zdarzeniu, poza ruchem całego rynku.", "Duża liczba oznacza dużą zależność."],
    "W złotych": ["Ta sama zmiana przeliczona na dzisiejszy portfel.", "Ułatwia ocenę, czy to dużo."],
    "Ustawienia": ["Gotówka i profil, według którego liczone jest ryzyko.", "Ustaw je na początku i zmieniaj rzadko."],
    "Gotówka w PLN": ["Pieniądze poza akcjami, które zaliczasz do inwestycji.", "Im więcej gotówki, tym mniejsze ryzyko całości."],
    "Profil ryzyka": ["Ile wahań rocznie akceptujesz: 6%, 10% lub 16%.", "Wybierz na spokojnie, nie po dużym wzroście ani spadku."],
  } },

  signals: { name: "Sygnały", use: "Wskazania skanera dla symulacji. Zajrzyj z ciekawości. Nie kupuj na ich podstawie, bo w testach takie sygnały traciły.", fields: {
    "Ostatnie 30 dni": ["Podsumowanie wskazań z miesiąca.", "Zera są normalne po starcie albo na spokojnym rynku."],
    "Sygnały": ["Wszystkie wskazania kupna i sprzedaży.", "Liczba mówi o ruchu na rynku, nie o jakości wskazań."],
    "Kupno": ["Sygnały kupna. Domyślnie powstają tylko dla spółek z USA, które mocno spadły poniżej średniej z 20 sesji.", "Dotyczą symulacji."],
    "Sprzedaż": ["Sygnały sprzedaży akcji trzymanych w symulacji, gdy ich ocena spadnie do -25.", "Dotyczą symulacji, nie Twoich akcji."],
    "Wykonane": ["Ile sygnałów symulacja zamieniła w transakcje.", "Włącza to opcja na ekranie „Skaner”."],
    "Ocena": ["Przy powrocie do średniej: od 50 do 100, im więcej, tym mocniej kurs spadł. Przy trendzie: zwykła ocena skanera.", "Wysoka ocena nie oznacza większej szansy zysku."],
    "Sygnały dzień po dniu": ["Liczba sygnałów w ostatnich dniach, w których jakieś były.", "Wiele jednego dnia zwykle oznacza gwałtowny ruch całego rynku."],
    "Najczęstsze powody": ["Co najczęściej uruchamiało sygnał.", "Pomaga zrozumieć, na co reaguje skaner."],
    "Powód": ["Warunek, który został spełniony.", "Pełny opis znajdziesz w dzienniku."],
    "Ile razy": ["Ile sygnałów miało ten powód.", "Jeden sygnał może mieć kilka powodów."],
    "Historia": ["Lista wskazań, od najnowszego.", "Kliknij wiersz, żeby otworzyć wykres."],
    "Wykonany": ["Czy symulacja kupiła lub sprzedała na podstawie sygnału.", "„Nie” oznacza, że sygnał został tylko zapisany."],
  } },

  positions: { name: "Pozycje", use: "Rachunki na niby. Pokazują, jak strategie radzą sobie na żywych danych, zanim zaryzykujesz pieniądze. Tu niczego nie musisz robić.", fields: {
    "Otwarte pozycje": ["Akcje trzymane teraz przez konto symulacji.", "Przycisk „Zamknij” sprzedaje tylko na niby."],
    "Ilość": ["Liczba akcji. Symulacja kupuje też części akcji.", "Bez znaczenia dla Twojego portfela."],
    "Średnia": ["Średnia cena zakupu.", "Porównaj z kolumną „Ostatnia”."],
    "Ostatnia": ["Ostatnia znana cena.", "Poniżej średniej pozycja jest na stracie."],
    "Wartość@positionsTable": ["Ilość razy ostatnia cena.", "Pokazuje, ile waży pozycja."],
    "Wynik": ["Zysk lub strata, kwotowo i w procentach.", "Dla otwartych pozycji jeszcze się zmieni."],
    "Stop": ["Cena, przy której symulacja sprzeda, żeby ograniczyć stratę.", "Przy gwałtownym spadku sprzedaż może wypaść niżej."],
    "Cel@positionsTable": ["Cena, przy której symulacja sprzeda z zyskiem.", "To poziom wyjścia, nie prognoza."],
    "Transze": ["Każdy zakup osobno, także zamknięty.", "Dzięki temu widać, które wejście zarobiło, a które straciło."],
    "Wejście": ["Cena zakupu.", "Punkt odniesienia dla wyniku."],
    "Wyjście": ["Cena sprzedaży. Kreska oznacza, że transza jest otwarta.", "Powód sprzedaży jest w kolumnie „Status”."],
    "Stop / Cel": ["Cena sprzedaży przy stracie i przy zysku.", "Transza zamyka się przy tej, która wypadnie pierwsza."],
    "Status": ["Dla transzy: liczba dni z limitu albo powód sprzedaży. Dla zlecenia: czy zostało wykonane.", "stop-loss to strata, take-profit to zysk, time-stop to koniec czasu."],
    "Ranking spółek GPW": ["Papierowy test strategii z ekranu „Strategia GPW”. Trzy rachunki po 100 000 PLN.", "To jest test, który rozstrzygnie, czy strategii można zaufać. Zajrzyj raz w miesiącu."],
    "Rachunek": ["Nazwa testowanego wariantu. „Strategia z hamulcem” odpowiada temu, co podpowiada aplikacja.", "Porównuj warianty między sobą, bo działają na tym samym rynku."],
    "Wartość@gpwPaperTable": ["Ile dziś wart jest rachunek testowy.", "Start to 100 000 PLN."],
    "Wartość@etfPaperTable": ["Ile dziś wart jest rachunek testowy.", "Start to 10 000 USD."],
    "Zwrot": ["Zmiana wartości od startu testu.", "Pierwsze miesiące niewiele mówią. Porównuj po roku."],
    "WIG w tym czasie": ["Zmiana indeksu WIG od tego samego dnia.", "Strategia ma sens tylko wtedy, gdy na dłuższą metę jest wyżej."],
    "Największy spadek": ["Najgłębszy spadek od szczytu.", "Dla strategii GPW granica to -29%."],
    "Skład": ["Spółki z ostatniej decyzji.", "Prawdziwe zlecenia bierz z ekranu „Strategia GPW”, nie stąd."],
    "Koszyk ETF": ["Osobny test: fundusze ETF notowane w USA, decyzja raz w miesiącu.", "Tylko do obserwacji. Porównuje dwa sposoby liczenia ryzyka."],
    "Prognoza zmienności": ["Spodziewane wahania koszyka w skali roku.", "Model celuje w najwyżej 10%."],
    "Cel@etfPaperTable": ["Docelowy skład, na przykład SPY 30%. SPY to fundusz na 500 największych spółek z USA. Reszta jest w gotówce.", "Nie kupuj na tej podstawie."],
    "Zlecenia": ["Historia kupna i sprzedaży na koncie symulacji.", "Odrzucone mają powód w ostatniej kolumnie."],
    "Powód": ["Dlaczego zlecenie powstało albo zostało odrzucone.", "manual oznacza ręczne kliknięcie."],
  } },

  decisions: { name: "Dziennik", use: "Pełny zapis tego, co zrobiła symulacja i dlaczego. Przydaje się, gdy coś w wynikach dziwi.", fields: {
    "Wpisy": ["Wszystkie decyzje, od najnowszej.", "Kliknij wiersz, żeby otworzyć wykres."],
    "Akcja": ["Sygnał, wykonane, odrzucone, wyjście albo pominięte.", "„Odrzucone” to zwykle brak gotówki lub limit pozycji."],
    "Ilość": ["Liczba akcji w decyzji.", "Przy samym sygnale może być pusta."],
    "Wynik": ["Zysk lub strata po sprzedaży.", "Kreska oznacza, że nic nie zostało sprzedane."],
    "Uzasadnienie": ["Warunki, które zadecydowały.", "Liczba z= mówi, jak daleko kurs był od średniej. -2 to rzadko spotykany spadek."],
  } },

  market: { name: "Kursy", use: "Lista instrumentów, które śledzi skaner. Dodaj spółkę, którą chcesz obserwować, albo kliknij wiersz i zobacz wykres.", fields: {
    "Lista obserwowanych": ["Wszystko, co ocenia skaner. Lista nie wpływa na „Strategię GPW”.", "Spółki z GPW dodawaj z końcówką .WA, na przykład CDR.WA."],
    "Rynek": ["Waluta notowań.", "PLN to zwykle GPW, USD to giełdy w USA."],
    "Giełda": ["Gdzie notowany jest instrument.", "Pomaga sprawdzić, czy dodano właściwy symbol."],
    "Źródło": ["Skąd pochodzi cena.", "Ceny mogą być opóźnione. Przed zleceniem sprawdź kurs u brokera."],
    "Aktualizacja": ["Kiedy pobrano cenę.", "Jeśli jest stara, kliknij „Odśwież kursy”."],
  } },

  scanner: { name: "Skaner", use: "Techniczna ocena instrumentów z listy. Pozwala szybko porównać trendy, ale w testach nie dawała zysku, więc nie używaj jej do zakupów.", fields: {
    "Wykonuj sygnały na koncie symulacji": ["Po zaznaczeniu „Pełny skan” od razu kupuje i sprzedaje na koncie symulacji.", "Nie dotyka prawdziwych pieniędzy."],
    "Ostatni skan": ["Kiedy skaner ostatnio policzył oceny. Robi to sam co kilka minut.", "Jeśli jest stary, kliknij „Pełny skan”."],
    "Przeanalizowane": ["Ile instrumentów udało się ocenić.", "Jeśli to dużo mniej niż na liście, brakuje notowań."],
    "Nowe sygnały": ["Wskazania z ostatniego skanu, których nie było w poprzednich 12 godzinach.", "Dotyczą symulacji."],
    "Odrzucone": ["Wskazania zatrzymane przez filtry, na przykład przez mały obrót lub brak gotówki.", "Powody rozwiniesz pod spodem."],
    "Wyniki": ["Instrumenty od najwyższej oceny.", "Kliknij wiersz, żeby zobaczyć wykres. Przycisk „Kup” kupuje tylko na niby."],
    "Trend": ["Od -1 do 1. Położenie kursu względem średnich z 50 i 200 sesji.", "Powyżej zera kurs rośnie w dłuższym okresie. Waży 40% oceny."],
    "Momentum": ["Od -1 do 1. Siła ruchu z ostatnich 20 i 60 sesji.", "Powyżej zera kurs ostatnio przyspieszał. Waży 35% oceny."],
    "Powrót do średniej": ["Od -1 do 1. Czy kurs odskoczył daleko od średniej z 20 sesji.", "Na plusie kurs jest nisko, na minusie wysoko. Waży 25% oceny."],
    "Obrót dzienny": ["Średnia wartość handlu z 20 sesji, w walucie notowań.", "Im mniejszy, tym trudniej kupić i sprzedać po dobrej cenie."],
    "Płynność": ["Dobra od 300 tys. PLN dziennie na GPW i od 1 mln USD w USA.", "Przy niskiej trudniej szybko sprzedać."],
    "Stop": ["Podpowiadana cena sprzedaży przy stracie. Zależy od zwykłych wahań kursu, najwyżej 10% pod ceną.", "Używa jej symulacja."],
    "Cel": ["Podpowiadana cena sprzedaży przy zysku.", "To poziom dla symulacji, nie prognoza."],
  } },

  backtest: { name: "Testy strategii", use: "Sprawdza sygnały skanera na danych historycznych. To nie jest test „Strategii GPW”. Ujemne wyniki znaczą, że sygnałów skanera nie warto używać.", fields: {
    "Test poza próbką": ["Pięć okien po pół roku. Ustawienia są wybierane na 2 latach przed oknem i sprawdzane na nowych danych.", "To najbardziej wiarygodny wynik na tym ekranie. Uruchom ponownie najwyżej raz na kilka miesięcy."],
    "Zwrot@wfStats": ["Średni wynik z okien testowych, po kosztach.", "Na minusie sygnały tracą i nie warto ich używać."],
    "Zyskowne okna": ["W ilu oknach był zysk.", "Wiarygodna strategia zarabia w większości okien."],
    "Sharpe": ["Zysk w stosunku do wahań. Zero to brak zysku, około 1 to dobry wynik.", "Na minusie strategia traci."],
    "Transakcje": ["Ile było zakupów zakończonych sprzedażą.", "Przy kilkunastu wynik może być przypadkiem."],
    "Domyślne ustawienia": ["Średni wynik bez wybierania ustawień.", "Porównaj z polem „Zwrot”, żeby zobaczyć, czy wybieranie coś dało."],
    "Domyślne zyskowne": ["W ilu oknach zarobiły domyślne ustawienia.", "Czytaj jak „Zyskowne okna”."],
    "Okno": ["Numer półrocza. Pierwsze jest najnowsze.", "Sprawdź, czy wynik nie zależy od jednego okna."],
    "Wybrana konfiguracja": ["Skrót ustawień: wej to ocena zakupu, wyj to ocena sprzedaży, SL i TP to odległość stopu i celu, H to limit dni.", "Jeśli w każdym oknie jest inna, wybór jest przypadkowy."],
    "Trening, transakcje": ["Liczba transakcji na starszych danych.", "Służy tylko do wyboru ustawień."],
    "Trening, zwrot": ["Wynik na danych, na których wybrano ustawienia.", "Nie sugeruj się nim, bo zawsze wygląda lepiej."],
    "Trening, Sharpe": ["Zysk w stosunku do wahań na starszych danych.", "Porównaj z testem. Duży spadek oznacza dopasowanie do przeszłości."],
    "Test, transakcje": ["Liczba transakcji na nowych danych.", "Poniżej kilkunastu wynik okna mało znaczy."],
    "Test, zwrot": ["Wynik na danych, których ustawienia nie widziały.", "To najważniejsza kolumna."],
    "Test, Sharpe": ["Zysk w stosunku do wahań na nowych danych.", "Na minusie okno było stratne."],
    "Domyślne, zwrot": ["Wynik domyślnych ustawień w tym samym oknie.", "Jeśli jest podobny do testu, dostrajanie nic nie daje."],
    "Symulacja domyślnych ustawień": ["Cała zapisana historia z domyślnymi ustawieniami.", "Pokazuje, jak zachowywały się sygnały. Decyduj według testu poza próbką."],
    "Zwrot": ["Wynik po prowizji i poślizgu.", "Porównaj go z największym spadkiem."],
    "Trafność": ["Jaki procent transakcji zarobił.", "Sama nie wystarcza. Rzadkie duże straty mogą zjeść wiele małych zysków."],
    "Zysk do straty": ["Suma zysków podzielona przez sumę strat.", "Powyżej 1 strategia zarabia, poniżej traci."],
    "Największy spadek": ["Najgłębszy spadek od szczytu.", "Tyle trzeba by było wytrzymać."],
    "Spadek": ["Najgłębszy spadek od szczytu.", "Tyle trzeba by było wytrzymać."],
    "Wyjścia": ["Dlaczego pozycje były zamykane i ile razy.", "stop to strata, target to zysk, reszta to koniec czasu, spadek oceny lub koniec danych."],
    "Porównanie ustawień": ["Kilkanaście wariantów na tych samych danych.", "Nie wybieraj najlepszego. Przy tylu próbach coś zawsze wygląda dobrze."],
    "Konfiguracja": ["Skrót ustawień wariantu.", "Znaczenie skrótów jest przy polu „Wybrana konfiguracja”."],
  } },

  modal: { name: "Okno instrumentu", use: "Otwiera się po kliknięciu wiersza. Wykres, ocena skanera i dane spółki w jednym miejscu.", fields: {
    "Otwarcie": ["Pierwsza cena dnia.", "Porównaj z zamknięciem, żeby zobaczyć kierunek sesji."],
    "Maks.": ["Najwyższa cena dnia.", "Razem z minimum pokazuje, jak nerwowa była sesja."],
    "Min.": ["Najniższa cena dnia.", "Razem z maksimum pokazuje, jak nerwowa była sesja."],
    "Zamknięcie": ["Ostatnia cena dnia.", "To na niej opierają się obliczenia."],
    "wobec poprzedniego dnia": ["Zmiana od poprzedniego zamknięcia.", "Tę liczbę podają zwykle serwisy giełdowe."],
    "Wolumen": ["Ile akcji zmieniło właściciela.", "Duży ruch przy dużym wolumenie jest bardziej wiarygodny."],
    "w ciągu sesji": ["Zmiana od otwarcia do zamknięcia tego samego dnia.", "Może mieć inny znak niż zmiana od poprzedniego dnia."],
    "Średnie kroczące": ["Średnia cena z ostatnich sesji, rysowana jako linia. SMA liczy każdą sesję tak samo, EMA mocniej waży ostatnie. Linia zaczyna się dopiero, gdy jest dość sesji.", "Zacznij od 50 i 200 sesji. Kurs nad rosnącą średnią z 200 sesji to długi trend wzrostowy. Samo przecięcie średnich nie jest sygnałem kupna."],
    "Poziomy": ["Ceny, przy których warto się zatrzymać i pomyśleć: wsparcia, opory, szczyt i dołek roku, cena Twojego zakupu z dziennika „Strategii GPW” oraz Twoje własne.", "Dodaj cenę, przy której planujesz zmienić decyzję. Zapisuje się na stałe przy tej spółce."],
    "Wsparcia i opory": ["Szare pasy tam, gdzie kurs w ostatnim roku co najmniej dwa razy zawrócił. Po trzy najbliższe pod i nad kursem.", "Pokazują, gdzie rynek już reagował, ale nie przewidują odbicia. W naszym teście kurs zatrzymywał się na nich w 50% przypadków, a na losowych cenach w 48%."],
    "Szczyt i dołek roku": ["Najwyższa i najniższa cena z ostatnich 12 miesięcy.", "Kurs blisko szczytu to silna spółka, blisko dołka słaba."],
    "Poziom": ["Skąd wzięła się ta cena: wsparcie pod kursem, opór nad kursem, skrajna cena z roku, Twój zakup albo Twój wpis.", "Lista jest ułożona od najwyższej ceny."],
    "Cena@levelTable": ["Środek pasa albo dokładna cena poziomu.", "Pas ma swoją szerokość, więc nie traktuj tej liczby jako dokładnej granicy."],
    "Od kursu": ["O ile procent kurs musi się zmienić, żeby dojść do poziomu.", "Porównaj, ile jest do góry, a ile w dół."],
    "W dziennych wahaniach": ["Ta sama odległość liczona w typowych dniach (ATR).", "Poniżej 1 kurs może tam dojść w jeden zwykły dzień, więc stop w tym miejscu łatwo zadziała przypadkiem."],
    "Zwroty kursu": ["Ile razy w ostatnim roku kurs zawrócił w tym pasie.", "Dwa to minimum. Większa liczba nie gwarantuje, że zawróci kolejny raz."],
    "RSI(14)": ["Tempo zmian z 14 sesji, od 0 do 100.", "Powyżej 70 kurs mocno urósł, poniżej 30 mocno spadł. Samo to nie wystarcza do decyzji."],
    "Zmiana, 20 sesji": ["Zmiana kursu przez około miesiąc.", "Pokazuje ostatni ruch."],
    "Zmiana, 60 sesji": ["Zmiana kursu przez około kwartał.", "Pokazuje średni trend."],
    "Dzienne wahanie (ATR)": ["O ile kurs zwykle zmienia się w ciągu dnia.", "Stop bliżej niż ta wartość może zadziałać przypadkiem."],
    "Zmienność": ["Wahania z ostatnich 20 sesji w skali roku.", "Im wyższa, tym mniejsza powinna być pozycja."],
    "Z czego składa się ocena": ["Trzy składniki od -1 do 1.", "Zobacz, co podnosi, a co obniża ocenę."],
    "Trend": ["Położenie kursu względem średnich z 50 i 200 sesji.", "Na plusie kurs rośnie w dłuższym okresie."],
    "Momentum": ["Siła ruchu z ostatnich 20 i 60 sesji.", "Na plusie kurs ostatnio rósł."],
    "Powrót": ["Odległość od średniej z 20 sesji.", "Na plusie kurs jest nisko względem średniej."],
    "Średnie i poziomy": ["Ceny, od których zależy ocena.", "Porównaj je z bieżącym kursem."],
    "SMA20": ["Średnia cena z 20 sesji.", "Kurs powyżej to krótkoterminowy wzrost."],
    "SMA50": ["Średnia cena z 50 sesji.", "Kurs powyżej to średnioterminowy wzrost."],
    "SMA200": ["Średnia cena z 200 sesji.", "Kurs powyżej to długoterminowy wzrost."],
    "Stop (2×ATR)": ["Podpowiadana cena sprzedaży przy stracie, najwyżej 10% pod kursem.", "Używa jej symulacja."],
    "Cel (3×ATR)": ["Podpowiadana cena sprzedaży przy zysku.", "To poziom dla symulacji, nie prognoza."],
    "Płynność (ADV)": ["Czy dzienny obrót jest wystarczający.", "Przy niskiej trudno sprzedać po dobrej cenie."],
    "Uzasadnienie": ["Co wpłynęło na ocenę.", "Przeczytaj, zanim uwierzysz samej liczbie."],
    "Kontekst fundamentalny": ["Najważniejsze dane finansowe spółki.", "Pełny zestaw jest w zakładce „Dane spółki”."],
    "Rekomendacja": ["Przeciętna opinia analityków, po angielsku: buy to kupuj, hold trzymaj, sell sprzedaj.", "Analitycy rzadko radzą sprzedaż, więc traktuj ją ostrożnie."],
    "Cel analityków": ["Średnia cena, której spodziewają się analitycy.", "Często się mylą. Nie traktuj jej jako obietnicy."],
    "Profil": ["Czym jest spółka i gdzie działa.", "Sprawdź, czy to właściwa firma."],
    "Sesja": ["Dane z ostatniego dnia i zakres z roku.", "Pokazuje, gdzie jest kurs na tle ostatnich 12 miesięcy."],
    "Dzienny min": ["Najniższa cena dnia.", "Razem z maksimum pokazuje zakres sesji."],
    "Dzienny max": ["Najwyższa cena dnia.", "Razem z minimum pokazuje zakres sesji."],
    "Śr. wolumen": ["Przeciętna liczba akcji w obrocie na sesję.", "Porównaj z dzisiejszym wolumenem."],
    "52W niski": ["Najniższa cena z 52 tygodni.", "Blisko tej ceny spółka ma zwykle kłopoty albo słaby rynek."],
    "52W wysoki": ["Najwyższa cena z 52 tygodni.", "Kurs blisko szczytu to silny trend."],
    "Od 52W wysokiego": ["Ile brakuje do rocznego szczytu.", "Duża liczba na minusie to głęboka przecena."],
    "Wycena": ["Ile rynek płaci za spółkę.", "Porównuj tylko ze spółkami z tej samej branży."],
    "Kapitalizacja": ["Wartość wszystkich akcji spółki.", "Małe spółki mocniej się wahają i trudniej je sprzedać."],
    "C/Z trailing": ["Cena do zysku z ostatnich 12 miesięcy.", "Niska może oznaczać okazję albo kłopoty. Przy stracie jest pusta."],
    "C/Z forward": ["Cena do zysku, którego spodziewają się analitycy.", "Niższa niż poprzednia oznacza spodziewany wzrost zysku."],
    "C/WK": ["Cena do majątku spółki po odjęciu długów.", "Poniżej 1 rynek wycenia spółkę niżej niż jej majątek."],
    "C/S": ["Cena do przychodów.", "Przydatna, gdy spółka nie ma jeszcze zysków."],
    "EV/EBITDA": ["Wartość spółki z długiem do zysku przed odsetkami, podatkiem i amortyzacją.", "Pozwala porównać spółki z różnym zadłużeniem."],
    "Beta": ["Jak mocno kurs reaguje na ruch rynku.", "Powyżej 1 waha się mocniej niż rynek, poniżej 1 słabiej."],
    "Akcje w obiegu": ["Liczba wszystkich akcji.", "Wzrost oznacza, że udział dotychczasowych właścicieli maleje."],
    "Rentowność": ["Ile spółka zarabia na sprzedaży i kapitale.", "Porównuj z firmami z branży i z poprzednimi latami."],
    "Marża brutto": ["Ile zostaje ze sprzedaży po kosztach wytworzenia.", "Spadek z roku na rok to sygnał ostrzegawczy."],
    "Marża operacyjna": ["Ile zostaje po kosztach prowadzenia firmy.", "Pokazuje, czy zarabia podstawowa działalność."],
    "Marża netto": ["Ile ze sprzedaży zostaje jako zysk po wszystkich kosztach.", "Na minusie spółka ma stratę."],
    "ROE": ["Zysk w stosunku do kapitału właścicieli.", "Wysoki przy dużym długu bywa złudny."],
    "Przychód TTM": ["Sprzedaż z ostatnich 12 miesięcy.", "Zobacz też „Wzrost przychodów”."],
    "Zysk netto TTM": ["Zysk z ostatnich 12 miesięcy.", "Jednorazowe zdarzenia mogą go mocno zmienić."],
    "EBITDA": ["Zysk przed odsetkami, podatkiem i amortyzacją.", "Porównaj z długiem."],
    "Wzrost przychodów": ["Zmiana sprzedaży rok do roku.", "Na minusie firma się kurczy."],
    "Bilans": ["Gotówka i długi spółki.", "Słaby bilans zwiększa ryzyko w trudnych czasach."],
    "Gotówka": ["Pieniądze na kontach spółki.", "Porównaj z długiem."],
    "Dług": ["Wszystkie pożyczki i obligacje spółki.", "Dużo większy niż gotówka i EBITDA oznacza większe ryzyko."],
    "Dług/kapitał": ["Dług w procentach kapitału właścicieli.", "Powyżej 100 dług jest większy niż kapitał. W bankach to normalne."],
    "Wskaźnik bieżący": ["Majątek obrotowy do długów na najbliższy rok.", "Poniżej 1 spółce może zabraknąć pieniędzy na bieżące płatności."],
    "FCF": ["Gotówka, która zostaje po inwestycjach.", "Z niej spółka płaci dywidendy i spłaca długi."],
    "Operacyjny CF": ["Gotówka z podstawowej działalności.", "Gdy jest dużo niższa od zysku, sprawdź dlaczego."],
    "Dywidenda": ["Część zysku wypłacana właścicielom.", "Spółka może ją obniżyć lub wstrzymać."],
    "Dywidenda roczna": ["Kwota na jedną akcję w roku.", "Od wypłaty odejmij podatek."],
    "Stopa dywidendy": ["Roczna dywidenda w stosunku do ceny.", "Bardzo wysoka często znaczy, że kurs mocno spadł."],
    "Część zysku na dywidendę": ["Jaką część zysku spółka wypłaca.", "Powyżej 100% wypłaca więcej, niż zarabia."],
    "Data odcięcia": ["Od tego dnia nowy właściciel nie dostanie najbliższej dywidendy.", "Tego dnia kurs zwykle spada mniej więcej o dywidendę."],
    "Analitycy": ["Prognozy domów maklerskich.", "Dodatek, nie podstawa decyzji."],
    "Cena średnia": ["Średnia cena docelowa.", "Zobacz też, jak daleko są od siebie najwyższa i najniższa."],
    "Cena wysoka": ["Najwyższa prognoza.", "To zdanie jednej osoby lub firmy."],
    "Cena niska": ["Najniższa prognoza.", "Warto poznać argumenty pesymistów."],
    "Do celu śr.": ["Różnica między kursem a średnią prognozą.", "To nie jest spodziewany zysk."],
    "Liczba ocen": ["Ile ocen policzono.", "Przy jednej lub dwóch średnia niewiele znaczy."],
    "Data wyników": ["Kiedy spółka poda wyniki finansowe.", "Tego dnia kurs może mocno się zmienić."],
  } },

  common: { name: "Pola wspólne", use: "Te kolumny powtarzają się na kilku ekranach.", fields: {
    "Symbol": ["Skrót giełdowy. Końcówka .WA oznacza GPW.", "Kliknij wiersz, żeby otworzyć wykres."],
    "Rynek": ["GPW albo USA.", "Spółki z USA są wyceniane w dolarach."],
    "Ocena": ["Od -100 do 100. Łączy trend, momentum i powrót do średniej.", "Pomaga porównać instrumenty. Nie używaj jej do zakupów, bo w testach nie dawała zysku."],
    "RSI": ["Tempo zmian z 14 sesji, od 0 do 100.", "Powyżej 70 kurs mocno urósł, poniżej 30 mocno spadł."],
    "20 sesji": ["Zmiana kursu z około miesiąca.", "Pokazuje ostatni ruch, nie przyszłość."],
    "Kurs": ["Ostatnia cena.", "Może być opóźniona względem giełdy."],
    "Cena": ["Cena w chwili zapisu albo ostatnia znana.", "Przed prawdziwym zleceniem sprawdź kurs u brokera."],
    "Zmiana": ["Zmiana od poprzedniego zamknięcia.", "Jeden dzień rzadko coś znaczy."],
    "Pomysł": ["Zasada, z której powstał sygnał: trend albo powrót do średniej po dużym spadku.", "Pozwala sprawdzić, która działa lepiej."],
    "Kierunek": ["Kupno albo sprzedaż.", "Dotyczy symulacji."],
    "Powody": ["Najważniejsze warunki, które wywołały sygnał.", "Pełny opis jest w dzienniku."],
    "Czas": ["Kiedy powstał wpis.", "Stary sygnał może być już nieaktualny."],
    "#": ["Numer kolejny.", "Pomaga znaleźć ten sam wpis w innym miejscu."],
  } },
};

/* --- labels with an explanation ------------------------------------------ */

const HELP_LABELS = ".stat .lab, th, .card h2, .card h3.mini-h, .fund-box h3, .fund-box .row > span, .comp .name, .guard-top > span, .form-row label, .chk, .readout > span, .tool-name, .summary .what";
const helpText = (n) => Array.from(n.childNodes).filter((x) => x.nodeType === 3 && x.data.trim());

/** Entry for a label: "Label@id" of the closest box with an id, then the screen, then shared columns. */
function findHelp(el, label) {
  const view = el.closest(".view, .modal"), name = view && (view.id === "chartModal" ? "modal" : view.id.replace("view-", ""));
  const sources = [HELP[name], HELP.common].filter(Boolean);
  for (let box = el.closest("[id]"); box && box !== view; box = box.parentElement.closest("[id]")) {
    const own = sources[0].fields[`${label}@${box.id}`];
    if (own) return own;
  }
  return sources.map((s) => s.fields[label]).find(Boolean);
}

function addHelp() {
  $$(HELP_LABELS).forEach((el) => {
    if (el.querySelector(":scope > .has-help")) return;
    const text = helpText(el)[0], label = text && text.data.trim();
    if (!label || el.closest("#view-guide") || !findHelp(el, label)) return;
    const tip = document.createElement("span");
    tip.className = "has-help";
    tip.textContent = label;
    if (!el.closest("button")) { tip.tabIndex = 0; tip.setAttribute("role", "button"); }
    text.replaceWith(tip, " ");
  });
  if (tipFor && !tipFor.isConnected) hideTip();     // the table was drawn again
}

let tipFor = null, tipPinned = false, tipTimer = 0;
const tipBox = Object.assign(document.createElement("div"), { id: "helpTip", hidden: true });
tipBox.setAttribute("role", "tooltip");
document.body.append(tipBox);

function showTip(el, pinned) {
  clearTimeout(tipTimer);
  const [what, use] = findHelp(el, el.textContent.trim());
  if (tipFor) tipFor.removeAttribute("aria-describedby");
  tipFor = el; tipPinned = pinned;
  tipBox.innerHTML = `<p>${what}</p><p class="use"><b>Jak z tego korzystać</b>${use}</p>`;
  tipBox.hidden = false;
  el.setAttribute("aria-describedby", "helpTip");
  const at = el.getBoundingClientRect(), w = tipBox.offsetWidth, h = tipBox.offsetHeight;
  const below = at.bottom + 8 + h <= innerHeight || at.top < h + 8;
  tipBox.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, at.left))}px`;
  tipBox.style.top = `${below ? at.bottom + 8 : at.top - h - 8}px`;
}

function hideTip() {
  clearTimeout(tipTimer);
  if (tipFor) tipFor.removeAttribute("aria-describedby");
  tipFor = null; tipPinned = false; tipBox.hidden = true;
}

const helpAt = (e) => e.target.closest && e.target.closest(".has-help");
document.addEventListener("pointerover", (e) => {
  const el = helpAt(e);
  if (e.pointerType === "touch" || tipPinned) return;
  clearTimeout(tipTimer);
  if (el) { if (el !== tipFor) tipTimer = setTimeout(() => showTip(el, false), 120); }
  else if (tipFor && !e.target.closest("#helpTip")) tipTimer = setTimeout(hideTip, 120);
});
document.addEventListener("click", (e) => {
  const el = helpAt(e);
  if (!el) { if (tipFor && !e.target.closest("#helpTip")) hideTip(); return; }
  if (el.closest("button")) return;                  // a tile opens its screen
  e.preventDefault();                                // inside a form label it would jump to the field
  if (tipFor === el && tipPinned) hideTip(); else showTip(el, true);
});
document.addEventListener("focusin", (e) => { const el = helpAt(e); if (el && el.matches(":focus-visible")) showTip(el, false); });
document.addEventListener("focusout", (e) => { if (helpAt(e) && !tipPinned) hideTip(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && tipFor) { hideTip(); e.stopImmediatePropagation(); }     // before the chart window closes
  else if ((e.key === "Enter" || e.key === " ") && helpAt(e)) { e.preventDefault(); helpAt(e).click(); }
}, true);
window.addEventListener("scroll", (e) => { if (tipFor && !tipBox.contains(e.target)) hideTip(); }, true);
window.addEventListener("resize", hideTip);

/* --- guide ------------------------------------------------------------------ */

const helpWhere = { strategyOrders: "zlecenia", strategyDeposit: "wpłata", strategyPositions: "akcje na rachunku", strategyLedger: "dziennik",
  positionsTable: "otwarte pozycje", gpwPaperTable: "ranking GPW", etfPaperTable: "koszyk ETF", wfStats: "test poza próbką", levelTable: "poziomy na wykresie" };
$("#guideFields").innerHTML = Object.entries(HELP).map(([key, s]) => `<details id="guide-${key}">
  <summary><b>${s.name}</b><span>${s.use}</span></summary>
  <dl>${Object.entries(s.fields).map(([k, [what, use]]) => {
    const [label, where] = k.split("@");
    return `<div><dt>${label}${where ? ` <span class="muted">${helpWhere[where]}</span>` : ""}</dt><dd>${what} <span>${use}</span></dd></div>`;
  }).join("")}</dl></details>`).join("");

function openGuide(key) {
  switchView("guide");
  const part = $(`#guide-${key}`);
  part.open = true;
  part.scrollIntoView({ block: "start" });
}
$$(".view:not(#view-guide) .page-head").forEach((head) => {
  const b = Object.assign(document.createElement("button"), { className: "btn ghost guide-link", type: "button", textContent: "Jak czytać ten ekran" });
  b.onclick = () => openGuide(head.closest(".view").id.replace("view-", ""));
  (head.querySelector(":scope > .row") || head).append(b);
});
$$("[data-guide-go]").forEach((b) => (b.onclick = () => switchView(b.dataset.guideGo)));

let helpQueued = false;
new MutationObserver(() => {
  if (helpQueued) return;
  helpQueued = true;
  setTimeout(() => { helpQueued = false; addHelp(); }, 0);
}).observe(document.body, { childList: true, subtree: true });
addHelp();
