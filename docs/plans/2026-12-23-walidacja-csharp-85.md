# Walidacja pozostałych zadań C# (SWE-Sharp-Bench, bez Avalonii)

**Status:** closed (2026-12-23) — 80/80 użytecznych zadań gold=1.0, empty=0.0;
3 wyłączone (polly-1472, efcore-28261/33106), 2 bez list testów (34832/34052).
Suite: 104 zadania; obraz 41,6 GB; wyniki w `results/raw/2026-12-23_swe_sharp_85/validation.md`.
**Cel:** rozszerzyć zestaw Karotte z 24 do 107 zadań C# (12 serilog + 95
`swe_sharp`) i zwalidować offline gold/empty dla pozostałych 83 zadań.
**Poza zakresem:** Avalonia (41 zadań), powtórzenia 5×, finetuning.

## Ustalenia

- Wszystkie 85 brakujących zadań (109 bez Avalonii − 24 już w Karotte):
  - `dotnet__efcore-34832` i `dotnet__efcore-34052` mają puste
    `FAIL_TO_PASS` i `PASS_TO_PASS` w datasecie → nie da się ich ocenić;
    wyłączone z manifestu (do odnotowania w wyniku walidacji).
  - pozostałe 83 zadania dodane do `agent-evals/swe_sharp_manifest.json`
    (`swe_sharp` razem 95 zadań, 90 snapshotów).
- Snapshoty: pobrane z codeload po `base_commit` (81 nowych, 92 w
  `~/work/swe_sharp_snapshots`). ImageSharp: do snapshotów włączono
  `shared-infrastructure` z przypiętego commita submodułu (sha256 w
  manifeście; źródło `~/work/swe_sharp_submodules`). Reszta repo bez
  submodułów.
- SDK: dodane `7.0.200` (Terminal.Gui) i `8.0.300` (starsze MessagePack) do
  `/usr/share/dotnet`; `9.0.100` w osobnym `/usr/share/dotnet9` + wrapper
  `/usr/local/bin/dotnet` wybierający go tylko, gdy najbliższy `global.json`
  wskazuje SDK 9.x (CleanArchitecture-918).
- Konfiguracja per repo (solution/test_args/sdk) w manifeście pochodzi z
  upstream `harness/swe_sharp_bench/constants.py` + `global.json` ze
  snapshotów; tam gdzie upstream używa całego solution, wybrano projekt
  testowy, gdy test patch/f2p wskazuje jeden projekt (ImageSharp, Jellyfin,
  BenchmarkDotNet, EF Core). `restore_swe_sharp_cache.py` restauruje teraz
  wszystkie kombinacje (snapshot, solution) — potrzebne dla Jellyfin
  (2 projekty z jednego snapshotu).
- `scoring_script.py`: `git apply --ignore-whitespace` (CsvHelper ma pliki
  CRLF, patch z datasetu LF).
- `warm_extra_packages.py`: obsługa wielu wersji tej samej paczki w
  `extra_packages` (batche; głównie Ocelot + kilka pojedynczych pakietów z
  gold/test patchy).
- Nie modyfikujemy snapshotów poza ImageSharp; CsvHelper buduje się bez
  upstreamowych poprawek csproj (sprawdzone na SDK 6.0.300, gold+test
  patch, test przechodzi).

## Kroki

1. Build obrazu `karotte` z nowymi snapshotami, SDK, paczkami; naprawić
   błędy restore/cache.
2. Walidacja gold offline (`docker run --network none`) dla listy 83 zadań
   (`results/raw/2026-12-23_swe_sharp_85/task_ids.txt`), potem empty.
3. Klasyfikacja: gold=1 / empty=0 przechodzi; reszta do diagnozy (pakiet,
   środowisko, test wymaga sieci/DB, albo zadanie niedyskryminujące).
4. Sfinalizować manifest (ew. wykluczyć niedziałające zadania), zaktualizować
   plan kroku 0 / `agent-state.md`, zapisać wyniki w
   `results/raw/2026-12-23_swe_sharp_85/`.

## Bramki

| Bramka | Kryterium |
|---|---|
| A | obraz buduje się, `karotte tasks list` pokazuje 107 zadań |
| B | gold: wszystkie użyteczne zadania = 1.0 (offline, `--network none`) |
| C | empty: 0.0 dla zadań użytecznych; lista wyjątków udokumentowana |

## Ryzyka

- Duże solution/repo (EF Core, Jellyfin, Ocelot): czas restore/build, testy
  wymagające zewnętrznych usług (Cosmos/SQL/Redis/Consul) lub sieci w
  `--network none`.
- Zmiana rozmiaru obrazu (więcej SDK, snapshotów, paczek) — do zmierzenia
  po buildzie.
- `polly-1472` ma pusty `test_patch` i P2P — prawdopodobnie empty=1.0
  (niedyskryminujące); do potwierdzenia w walidacji.
