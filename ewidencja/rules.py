"""Przepisy zapisane jako dane: kwoty, progi i lista obowiązków. Stan na 29.12.2026.

Gdy zmienią się przepisy, zmienia się przede wszystkim ten plik (płacę minimalną można też
wpisać w Ustawieniach, bez zmiany kodu).
"""
from __future__ import annotations

from datetime import date, timedelta

# minimalne wynagrodzenie brutto w groszach, obowiązujące 1 stycznia; limit kwartalny istnieje od 2026 r.
MIN_WAGE = {2026: 480600, 2027: 495000}
QUARTER_FACTOR = 225                 # % płacy minimalnej
FIRST_QUARTERLY_YEAR = 2026
CEIDG_DAYS = 7
CASH_REGISTER_LIMIT = 2000000        # 20 000 zł sprzedaży osobom prywatnym w roku
VAT_LIMIT = 24000000                 # 240 000 zł
KSEF_ALL_FROM = "2027-01-01"         # koniec okresu przejściowego do 10 tys. zł miesięcznie
TAX_FREE, TAX_THRESHOLD = 3000000, 12000000
TAX_LOW, TAX_HIGH = 12, 32


def quarter_limit(min_wage_cents: int) -> int:
    return round(min_wage_cents * QUARTER_FACTOR / 100)


def quarter_of(iso: str) -> int:
    return (int(iso[5:7]) + 2) // 3


def tax(income_cents: int) -> int:
    """Podatek wg skali: 12% ponad 30 000 zł, 32% ponad 120 000 zł. Bez ulg i zaokrągleń ustawowych."""
    low = max(0, min(income_cents, TAX_THRESHOLD) - TAX_FREE) * TAX_LOW
    high = max(0, income_cents - TAX_THRESHOLD) * TAX_HIGH
    return round((low + high) / 100)


def cash_register_limit(year: int, start: str | None) -> int:
    """W roku rozpoczęcia sprzedaży próg liczy się proporcjonalnie do liczby dni."""
    if start and start[:4] == str(year):
        d = date.fromisoformat(start)
        total = (date(year, 12, 31) - date(year, 1, 1)).days + 1
        return round(CASH_REGISTER_LIMIT * ((date(year, 12, 31) - d).days + 1) / total)
    return CASH_REGISTER_LIMIT


def cash_register_from(crossed: str) -> str:
    """Zwolnienie wygasa po 2 miesiącach następujących po miesiącu przekroczenia."""
    y, m = int(crossed[:4]), int(crossed[5:7]) + 3
    return date(y + (m - 1) // 12, (m - 1) % 12 + 1, 1).isoformat()


def ceidg_deadline(crossed: str) -> str:
    return (date.fromisoformat(crossed) + timedelta(days=CEIDG_DAYS)).isoformat()


BIZ = "https://www.biznes.gov.pl/pl/portal/00115"
KASA = "https://www.biznes.gov.pl/pl/portal/00243"
IMPORT = ("https://www.ifirma.pl/blog/czy-rozliczac-import-uslug-z-faktur-od-facebooka-i-google"
          "-majac-dzialalnosc-nierejestrowana/")
KASA_DU = "https://api.sejm.gov.pl/eli/acts/DU/2024/1902/text/O/D20241902.pdf"
COACH = ("https://inforlex.pl/dok/tresc,FOB0000000000007616740,Interpretacja-indywidualna-z-dnia-30-czerwca-2026-r-"
         "Dyrektor-Krajowej-Informacji-Skarbowej-sygn-0111-KDIB3-2-4012-376-2026-2-AR.html")
WROZKA = "https://www.eporady24.pl/wrozenie-jako-dzialalnosc-gospodarcza,pytania,9,32,23585.html"
KSEF = "https://www.ifirma.pl/blog/dzialalnosc-nierejestrowana-w-ksef-najwazniejsze-informacje/"

# id, tytuł, opis, źródło, kto pilnuje: "app" = aplikacja liczy lub ostrzega, "you" = do odhaczenia
DUTIES = [
    ("Zanim zaczniesz", [
        ("karencja", "Brak działalności gospodarczej przez ostatnie 60 miesięcy",
         "Okres zawieszenia firmy liczy się jak jej niewykonywanie.", BIZ, "you"),
        ("koncesja", "Działalność nie wymaga zezwolenia, koncesji ani wpisu do rejestru",
         "Nie może też być prowadzona w ramach spółki cywilnej.", BIZ, "you"),
        ("vat-wyjatki", "Usługi ezoteryczne opisane tak, żeby nie były doradztwem",
         "Tarot, numerologia i horoskopy co do zasady mieszczą się w zwolnieniu z VAT do 240 000 zł. Doradztwo "
         "(np. biznesowe, finansowe) jest z niego wyłączone. Skarbówka uznała w 2026 r., że coaching w działalności "
         "nierejestrowanej nie jest doradztwem, ale wiążącą odpowiedź dla siebie daje tylko własna interpretacja.",
         COACH, "you"),
        ("opis-uslug", "Opis usług bez obietnic konkretnego efektu",
         "Opisuj je jako interpretacyjne, rozrywkowe lub ezoteryczne. Ryzykowne są obietnice dotyczące zdrowia, "
         "leczenia, pieniędzy, wygranej lub powrotu partnera.", WROZKA, "you"),
    ]),
    ("Na bieżąco", [
        ("ewidencja", "Ewidencja sprzedaży uzupełniana dzień po dniu",
         "Sprzedaż z danego dnia wpisujesz najpóźniej przed pierwszą sprzedażą następnego dnia. "
         "Bez rzetelnej ewidencji urząd sam oszacuje sprzedaż.", BIZ, "app"),
        ("limit", "Limit kwartalny przychodu należnego",
         "225% płacy minimalnej: 10 813,50 zł w 2026 r. i 11 137,50 zł w 2027 r. "
         "Po przekroczeniu masz 7 dni na wpis do CEIDG. Dla wróżb, tarota i astrologii zwykle właściwy jest kod "
         "PKD 96.99.Z.", BIZ, "app"),
        ("dokumenty", "Rachunek lub faktura na żądanie klienta",
         "Klient może o nie poprosić w ciągu 3 miesięcy od końca miesiąca sprzedaży lub zapłaty.", BIZ, "app"),
        ("ksef", "Faktury dla firm przez KSeF od 1 stycznia 2027 r.",
         "Do KSeF potrzebny jest NIP (zgłoszenie NIP-7, zwykle razem z VAT-R jako podatnik zwolniony). "
         "Urzędy różnie to traktowały, więc ustal to przed pierwszą sprzedażą dla firmy.", KSEF, "app"),
        ("kasa", "Kasa fiskalna: przyjmuj zapłatę przelewem lub BLIK-iem",
         "Usługa opłacona w całości przez bank jest zwolniona z kasy bez względu na kwotę, gdy z ewidencji i dowodu "
         "zapłaty wynika, czego dotyczy (poz. 42 załącznika). Proś o nazwę usługi w tytule. Gotówka i sprzedaż towarów "
         "tego zwolnienia nie mają, więc liczy się próg 20 000 zł rocznie. Zwolnienia obowiązują do 31.12.2027.",
         KASA_DU, "app"),
        ("towary", "Kamienie, talizmany i biżuteria to towary",
         "Zaznaczaj je w sprzedaży jako towar. Wyroby z metali szlachetnych mogą wymagać rejestracji do VAT i kasy od "
         "pierwszej sprzedaży.", KASA_DU, "app"),
        ("import", "Reklamy Meta i Google oraz inne zagraniczne usługi",
         "To import usług: rejestracja do VAT-UE, deklaracja VAT-9M i zapłata 23% VAT do 25. dnia następnego "
         "miesiąca. Dotyczy to także osób zwolnionych z VAT.", IMPORT, "app"),
        ("zus", "Usługi a ZUS",
         "Sama działalność nie rodzi składek, ale usługa jest w świetle prawa zleceniem. Według biznes.gov.pl "
         "składki odprowadza wtedy zleceniodawca. Ustal z ZUS, jak to wygląda przy Twoich klientach.", BIZ, "you"),
    ]),
    ("Klienci", [
        ("cena", "Cena i warunki podane przed zawarciem umowy",
         "Wobec konsumenta masz obowiązki jak przedsiębiorca, także przy sprzedaży przez wiadomości.", BIZ, "you"),
        ("odstapienie", "Prawo odstąpienia w 14 dni przy umowie na odległość",
         "Jeśli usługa ma się zacząć wcześniej, zbierz wyraźną zgodę klienta przed jej wykonaniem.", BIZ, "you"),
        ("reklamacje", "Sposób przyjmowania reklamacji", "Podaj klientom adres e-mail i termin odpowiedzi.",
         BIZ, "you"),
        ("rodo", "Informacja RODO dla klientów",
         "W ewidencji zapisuj tylko dane potrzebne do rozliczenia. Nie wpisuj treści konsultacji.", BIZ, "you"),
    ]),
    ("Raz w roku", [
        ("pit", "PIT-36 do 30 kwietnia i zapłata podatku",
         "Liczą się kwoty faktycznie otrzymane, pomniejszone o udokumentowane i zapłacone koszty. "
         "W ciągu roku nie płacisz zaliczek.", BIZ, "app"),
        ("archiwum", "Przechowywanie ewidencji i dowodów zakupu",
         "Do przedawnienia podatku: 5 lat od końca roku, w którym minął termin płatności.", "", "app"),
    ]),
    ("Jeśli Cię dotyczy", [
        ("bezrobotny", "Status osoby bezrobotnej",
         "Osobny limit miesięczny to połowa płacy minimalnej, w 2027 r. 2 475 zł. Świadczenie usług na umowę "
         "cywilnoprawną może odebrać ten status niezależnie od kwoty.", BIZ, "you"),
        ("cudzoziemiec", "Tytuł pobytowy cudzoziemca",
         "Od 1 czerwca 2025 r. potrzebny jest tytuł pobytowy pozwalający zarejestrować firmę.", BIZ, "you"),
    ]),
]
DUTY_IDS = {d[0] for _, items in DUTIES for d in items}
