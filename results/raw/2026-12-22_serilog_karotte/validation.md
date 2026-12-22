# Cz. 4–5 pilota serilog → Karotte: obraz offline i walidacja sędziego (2026-12-22)

## Obraz `karotte:latest`

- Rozmiar: **3,81 GB**; zbudowany `karotte build --runtime docker`
  (log: `build.log`).
- Dodane w `agent-evals/Containerfile`: `git 2.50.1`, `libicu`,
  .NET SDK **7.0.102** i **8.0.100** (tarballe z `builds.dotnet.microsoft.com`,
  weryfikacja `sha512` w buildzie), `DOTNET_ROOT=/usr/share/dotnet`,
  `NUGET_PACKAGES=/opt/nuget/packages`.
- Cache NuGet: `/opt/nuget/packages` (**1,4 GB**) zrestore'owany dla
  wszystkich 10 snapshotów serilog; własność root, `chmod a+rX`.
- Po restore: `NuGet.Config` z `<packageSources><clear/></packageSources>` w
  `/workdir/NuGet.Config` (widoczny z `/workdir/serilog`) i
  `/root/.nuget/NuGet/NuGet.Config` — brak źródeł sieciowych.
- Poprawka builda: `chown -R root:root /usr/share/dotnet` — systemowy `tar`
  zachował UID/GID 1000 z archiwum SDK i `karotte check` odrzucił
  student-owned pliki poza `/workdir`.
- W obrazie: 12 task JSON + 10 snapshotów w `/root_data/serilog/`.

## Bramki

| Bramka | Wynik |
|---|---|
| A — rejestracja | `karotte tasks list` pokazuje 12 zadań `serilog-*` |
| B — sędzia bez modelu | **gold 12/12 → 1.0**, **pusty patch 12/12 → 0.0** (`validation_gold.json`, `validation_empty.json`) |
| C — offline | wszystkie walidacje w `docker run --network none`; `dotnet restore --configfile … <clear/>` i `dotnet test --no-restore` przechodzą bez sieci |

## Szczegóły walidacji

- Narzędzie: `validate_judge.py` (montowany do kontenera, uruchamiany
  `/root/.venv/bin/python`): buduje „repo ucznia” ze snapshotu (z gold patchem
  albo bez), stasha config w `ProtectedStore` i uruchamia prawdziwy
  `python -m environment.tasks.serilog.scoring_script`.
- Czasy: 13–30 s/zadanie (restore + build + testy w obrazie).
- Gold: `passed_tests == expected_tests` dla 12/12 (łącznie 90 sprawdzeń
  F2P+P2P). Pusty: 12/12 score 0 z powodu nieprzechodzących F2P.
- Uwaga: `dotnet_returncode=1` nawet przy gold — solution ma projekty
  multi-target (`net6.0`/`net5.0`), a w obrazie są runtime'y 7.0.2 i 8.0.0;
  testhost `net6.0` (np. `Serilog.PerformanceTests`) kończy się „You must
  install or update .NET…”, ale testy filtrów na `net7.0`/`net8.0` przechodzą
  i TRX ma komplet oczekiwanych wyników. Sędzia ocenia na podstawie TRX
  (expected passed), nie kodu wyjścia.
