# Wymagania księgowe: weryfikacja i pokrycie w aplikacji

Stan na 29.12.2026. Punkt wyjścia: plik „Wymagania księgowe i prawne dla działalności nierejestrowanej w 2027 roku”.
To nie jest porada podatkowa. Punkty z sekcji „Do potwierdzenia” warto omówić z księgową lub KIS.

## Zgadza się z przepisami i jest w aplikacji

| Wymaganie | Gdzie |
|---|---|
| Limit 11 137,50 zł na kwartał w 2027 r. (225% z 4 950 zł), liczony osobno dla każdego kwartału | Sprzedaż, Rok i PIT |
| Limit liczony od przychodu należnego, po odjęciu zwrotów, bonifikat i skont | Sprzedaż, karta sprzedaży |
| 7 dni na CEIDG od przekroczenia | ostrzeżenie z datą |
| Ewidencja: Lp., data, kwota, suma narastająco | Sprzedaż, wydruk, CSV |
| PIT-36 z kwot otrzymanych, koszty zapłacone i udokumentowane, skala 12% i 32% | Rok i PIT, Koszty |
| Rachunek lub faktura na żądanie, numeracja, wymagane dane | karta sprzedaży, Dokumenty |
| KSeF dla firm od 1.01.2027 | blokada zwykłej faktury, pole na numer KSeF |
| Kasa fiskalna: próg 20 000 zł, w pierwszym roku proporcjonalnie | Sprzedaż |
| Status bezrobotnego: 2 475 zł miesięcznie w 2027 r. | Ustawienia, ostrzeżenie |
| Karencja 60 miesięcy, koncesje, konsumenci, RODO, ZUS | Obowiązki |

## Czego brakowało w pliku

1. **Import usług.** Reklamy Meta lub Google wymagają rejestracji do VAT-UE, deklaracji VAT-9M i zapłaty 23% VAT
   do 25. dnia następnego miesiąca, także przy zwolnieniu z VAT.
   [Źródło](https://www.ifirma.pl/blog/czy-rozliczac-import-uslug-z-faktur-od-facebooka-i-google-majac-dzialalnosc-nierejestrowana/)
2. **Termin wpisu do ewidencji**: przed pierwszą sprzedażą następnego dnia. Bez rzetelnej ewidencji urząd szacuje sprzedaż.
   [Źródło](https://www.biznes.gov.pl/pl/portal/00115)
3. **Termin PIT-36 i zapłaty podatku**: 30 kwietnia następnego roku.
4. **Kiedy dokładnie kasa**: zwolnienie wygasa po 2 miesiącach następujących po miesiącu przekroczenia.
   [Źródło](https://www.biznes.gov.pl/pl/portal/00243)
5. **Przechowywanie dokumentów** do przedawnienia podatku (5 lat od końca roku, w którym minął termin płatności).
6. **Cudzoziemcy**: od 1.06.2025 potrzebny jest tytuł pobytowy pozwalający zarejestrować firmę.

## Co w pliku trzeba poprawić

- **NIP** jest potrzebny nie tylko przy VAT i kasie, ale też do wystawienia faktury w KSeF.
- **ZUS**: plik łączy składki z „umową o dzieło lub zleceniem”. Według biznes.gov.pl każda usługa w tej formie jest
  umową zlecenia, a składki odprowadza zleceniodawca, bez względu na to, czy to firma, czy osoba fizyczna.
- **Reklamacje**: przy sprzedaży towarów konsumentom od 2023 r. chodzi o niezgodność towaru z umową, a nie o rękojmię.

## Do potwierdzenia

- ZUS przy usługach dla osób prywatnych: źródła komercyjne podają odmienne odczytania niż biznes.gov.pl.
- Czy konkretna usługa nie zostanie uznana za doradztwo (wtedy nie ma zwolnienia z VAT i zwykle potrzebna jest kasa).
- Zwolnienie z kasy dla usług opłaconych w całości przez bank i czy obejmuje BLIK.
- Adres sprzedawcy na fakturze: biznes.gov.pl w jednym miejscu go wymaga, w innym podaje, że wystarczy imię i nazwisko.

## Przyjęte zasady obliczeń

- Limit jest przekroczony, gdy suma jest **wyższa** niż limit. Późniejszy zwrot nie cofa przekroczenia.
- Korekta zmniejsza limit tylko w kwartale sprzedaży, której dotyczy. To podejście ostrożne.
- Zaliczkę wpisuj w dniu otrzymania jako sprzedaż. To także podejście ostrożne.
- W PIT zwrot pieniędzy zmniejsza przychód w dniu zwrotu.
- Podatek jest szacunkiem: bez ulg, wspólnego rozliczenia i ustawowych zaokrągleń.
