# Ewidencja

Aplikacja WWW do prowadzenia działalności nierejestrowanej w Polsce, z regułami dla usług ezoterycznych. Wygląd i klawisze jak w MT940 Viewer.
Python bez zewnętrznych bibliotek, baza SQLite, jeden użytkownik.

- **Sprzedaż**: ewidencja z sumą narastającą, limit kwartalny, próg kasy fiskalnej, wpłaty, zwroty i bonifikaty
- **Koszty** z dowodami zakupu i przypomnieniem o VAT-9M przy zagranicznych usługach
- **Dokumenty**: rachunki i faktury bez VAT do druku lub PDF, numery faktur z KSeF; wystawiasz je w tej zakładce, przy nowej sprzedaży albo z jej karty
- **Rok i PIT**: kwoty do PIT-36, szacunek podatku, CSV, wydruk ewidencji, kopia bazy
- **Obowiązki**: lista kontrolna ze źródłami

Weryfikacja wymagań i zasady obliczeń: [docs/wymagania.md](docs/wymagania.md).
Aplikacja nie wysyła faktur do KSeF ani deklaracji do urzędu.

## Uruchomienie

Lokalnie (Python 3.11+), bez logowania, tylko na tym komputerze:

```bash
python3 -m ewidencja      # http://127.0.0.1:8080
```

Docker:

```bash
docker build -t ewidencja .
docker run -d --name ewidencja -p 127.0.0.1:8080:8080 -v ewidencja:/data \
  -e EWIDENCJA_PASSWORD='tu-swoje-haslo' ewidencja      # użytkownik: admin
```

Docker Compose, czyli test lokalny przed klastrem (te same ograniczenia kontenera co w Helm):

```bash
cp .env.example .env              # wpisz hasło
docker compose up --build -d      # http://127.0.0.1:8080
docker compose ps                 # po chwili: healthy
docker compose logs -f
docker compose down               # dane zostają; "down -v" usuwa też bazę
```

Helm:

```bash
helm install ewidencja ./charts/ewidencja \
  --set ingress.enabled=true --set 'ingress.hosts[0].host=ewidencja.example.local' \
  --set 'ingress.hosts[0].paths[0].path=/' --set 'ingress.hosts[0].paths[0].pathType=Prefix'
kubectl get secret ewidencja -o jsonpath='{.data.password}' | base64 -d; echo
```

Obraz (`ghcr.io/luzikaj/ndg2027`, amd64 i arm64) i chart (`oci://ghcr.io/luzikaj/charts/ewidencja`) buduje
**Actions → Docker image + Helm chart → Run workflow**, wyłącznie ręcznie. Dopóki workflow nie zadziałał,
obrazu nie ma w rejestrze. Pakiet prywatny wymaga w klastrze `imagePullSecrets`.

HTTP Basic przesyła hasło przy każdym żądaniu, więc poza własnym komputerem używaj HTTPS (Ingress z TLS).

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `EWIDENCJA_DB` | `/data/ewidencja.db` w obrazie | plik bazy |
| `EWIDENCJA_HOST` / `EWIDENCJA_PORT` | `0.0.0.0` / `8080` w obrazie | adres nasłuchu |
| `EWIDENCJA_USERNAME` / `EWIDENCJA_PASSWORD` | `admin` / brak | logowanie; bez hasła serwer sieciowy nie wystartuje |
| `EWIDENCJA_ALLOW_NO_AUTH` | brak | `1` = świadome wyłączenie logowania |

## Kopia zapasowa

**Rok i PIT → Kopia całej bazy** pobiera plik `.db`. Przywracanie: zatrzymaj aplikację, podmień plik bazy, uruchom.

## Nowy rok

Limit wynika z płacy minimalnej. Nową kwotę wpisz w Ustawieniach. Progi i lista obowiązków są w `ewidencja/rules.py`.

## Testy

```bash
python3 -m unittest
```
