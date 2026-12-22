# Cz. 0 pilota serilog → Karotte: analiza 12 instancji (2026-12-22)

Źródło danych: `~/work/prose/misc/SWE-Sharp-Bench/harness/data/tasks/swe-sharp-bench.json`
(150 instancji; 12 z `repo == "serilog/serilog"`), spec:
`harness/swe_sharp_bench/constants.py` (`SPECS_SERILOG`), logi gold:
`harness/logs/run_evaluation/gold-serilog/gold/<id>/`.

## Instancje

| instance_id | base_commit | SDK/env | F2P | P2P | patch | test_patch | pliki test_patch | test runtime |
|---|---|---|---:|---:|---:|---:|---:|---:|
| serilog-1890 | 883e20895c83 | 7.0.102 | 6 | 0 | 2,3 KB | 4,2 KB | 2 | 20,2 s |
| serilog-1897 | 883e20895c83 | 7.0.102 | 1 | 14 | 1,2 KB | 1,2 KB | 1 | 20,2 s |
| serilog-1903 | 33de1c86d93e | 7.0.102 | 3 | 0 | 1,2 KB | 2,1 KB | 2 | 20,5 s |
| serilog-1906 | 2994fabb5554 | 7.0.102 | 1 | 0 | 6,3 KB | 6,9 KB | 7 | 20,7 s |
| serilog-1908 | 2994fabb5554 | 7.0.102 | 1 | 0 | 3,4 KB | 2,5 KB | 3 | 21,2 s |
| serilog-1926 | 2424cae597d1 | 7.0.102 | 1 | 12 | 0,6 KB | 1,1 KB | 1 | 20,2 s |
| serilog-1927 | 7c395b66be91 | 7.0.102 | 2 | 12 | 1,3 KB | 1,1 KB | 1 | 21,8 s |
| serilog-1955 | 63bff1e93f81 | 7.0.102 | 6 | 0 | 16,7 KB | 14,5 KB | 8 | 21,7 s |
| serilog-2055 | a7eb5a756403 | 8.0.100 | 15 | 0 | 52,8 KB | 37,3 KB | 25 | 37,5 s |
| serilog-2083 | fdf4a4872b4e | 8.0.100 | 1 | 10 | 0,6 KB | 1,5 KB | 2 | 23,2 s |
| serilog-2103 | 3f6d855a9a3b | 8.0.100 | 1 | 0 | 0,6 KB | 1,0 KB | 1 | 22,5 s |
| serilog-2116 | 68881e15fde7 | 8.0.100 | 1 | 3 | 0,8 KB | 6,1 KB | 5 | 26,4 s |

Sumy: F2P 39, P2P 51; 10 unikalnych `base_commit` (wspólne: `883e…` dla
1890/1897, `2994…` dla 1906/1908); 40 unikalnych plików w test_patch (głównie
`test/Serilog.Tests/…`, także `test/Serilog.ApprovalTests/Serilog.approved.txt`,
`test/TestDummies/…`, `test/Serilog.PerformanceTests/…`).

## Środowisko i uruchamianie (stan harnessu)

- Dwa env obrazy SWE-Sharp dla serilog (SDK wg `SPECS_SERILOG` per PR):
  `sweb.env.cs.x86_64.148af2b09cdfdc537701cb` (dotnet **7.0.102**, 3,07 GB) dla
  8 starszych zadań; `sweb.env.cs.x86_64.c536a3d41a47765d98fa1a` (dotnet
  **8.0.100**, 3,12 GB) dla 4 nowszych. Obrazy zawierają SDK w
  `/usr/share/dotnet`, `/testbed` jest pusty.
- Instancja (obraz eval) budowana przez harness per zadanie: `git clone
  https://github.com/serilog/serilog`, `git reset --hard <base_commit>`,
  workspace `/testbed`; obrazy `sweb.eval.*` po runie nie zostają na dysku.
  `pre_install`: `dotnet restore Serilog.sln`; build: `dotnet build Serilog.sln`.
- Test: `dotnet test Serilog.sln --verbosity detailed --results-directory
  ./test_results --logger trx --filter "FullyQualifiedName~A | FullyQualifiedName~B…"`
  (filtr z F2P+P2P); parser logów: `swe_sharp_bench/log_parsers.py`
  (`parse_log_dotnet_test` / TRX).
- Gold runy 2026-12-22: 12/12, test runtime 20–38 s/zadanie (całość
  z budowaniem obrazów ~7,5 min).

## Konsekwencje dla Karotte

- **Dwa SDK:** jeden obraz repo musi mieć oba SDK (7.0.102 i 8.0.100) albo
  dwa warianty obrazu; recepta `Language.CSHARP` w Karotte ma SDK 10.0.302,
  więc trzeba dodać konkretne wersje z tarballi `builds.dotnet.microsoft.com`.
- **Repo offline:** sklonowany mirror do `~/work/serilog.git` (104 MB, 7398
  obiektów, wszystkie 10 `base_commit` obecne). UWAGA: pełna historia zawiera
  późniejsze commity z poprawkami — do `/workdir` dla ucznia eksportować tylko
  snapshot na `base_commit`, bez historii/remote (np. `git archive` +
  `git init` z jednym commitem, żeby `git diff` działał).
- **NuGet offline:** `dotnet restore Serilog.sln` musi działać bez sieci —
  cache pakietów zbudować podczas budowy obrazu Karotte (dla 10 base_commitów),
  `NUGET_PACKAGES` w obrazie, wyłączyć audyt/telemetrię (`-p:NuGetAudit=false`).
  Rozmiar cache do zmierzenia w Cz. 1.
- **Sędzia:** odtworzyć logikę harness: świeży snapshot `base_commit` w
  katalogu root-only + patch ucznia (`git diff base_commit`) + `test_patch`
  + `dotnet test` z filtrem F2P/P2P; wynik parsować jak `parse_log_dotnet_test`
  (TRX/`--logger trx`). F2P/P2P i `test_patch` trzymać tylko w `root_data/`.
- **Ryzyka:** ApprovalTests (`Serilog.approved.txt`) wymagają dokładnego
  budowania; najcięższe zadanie 2055 (25 plików testów, 15 F2P, 37,5 s testów);
  testy muszą przechodzić w obrazie Amazon Linux 2023 Karotte (sprawdzić
  kompatybilność SDK 7.0.102 z AL2023).
