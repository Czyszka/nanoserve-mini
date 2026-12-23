# Rozszerzenie C# na 6 repo w Karotte (2026-12-23)

Zakres: 12 zadań z 6 repozytoriów (Avalonia wykluczona):
autofac-1428/1451, moq-1079/1081, messagepack-2056/2057, polly-2068/2164,
restsharp-2021/2241, spectreconsole-1531/1552.

## Co dodano

- `agent-evals/swe_sharp_manifest.json` — piny 12 zadań/11 snapshotów
  (codeload tar.gz + sha256), SDK i solution/test_args per repo,
  `extra_packages` do offline cache.
- `scripts/prepare_swe_sharp_data.py` (allowlist pól, weryfikacja sha256,
  dane do `root_data/swe_sharp/`), `restore_swe_sharp_cache.py`,
  `warm_extra_packages.py`; `setup_data.py` uruchamia oba prepare'y.
- Suita `agent-evals/src/environment/tasks/swe_sharp/` (12 zadań,
  `pre_hook` z czystego snapshotu, generyczny sędzia `scoring_script.py`:
  solution/test_args z rekordu, TRX, reset test_patch).
- `Containerfile`: SDK 6.0.300, 7.0.100/102, 8.0.100/204/401/404; runtime
  6.0.36/7.0.20 + 3.1.32; libssl1.1 (dla .NET Core 3.1 / Moq); cache NuGet
  dla 12 serilog + 11 snapshotów 6 repo + extra packages; obraz **11,5 GB**,
  cache **4,7 GB**; `karotte tasks list` = 24 zadania (12 serilog + 12
  swe_sharp).

## Walidacja (offline, `docker run --network none`)

| Tryb | Wynik |
|---|---|
| gold | **12/12 = 1.0** (`validation_gold.json`) |
| pusty patch | **12/12 = 0.0** (`validation_empty.json`) |

Problemy napotkane i rozwiązane przy buildzie:
- Moq (netcoreapp3.1): brak runtime 3.1 → dodany runtime 3.1.32, potem brak
  libssl1.1 na AL2023 → dodane libssl1.1/libcrypto.so.1.1 z pinned Ubuntu deb.
- MessagePack: testy `Microsoft.CodeAnalysis.Testing` potrzebowały
  `Microsoft.NETCore.App.Ref 8.0.0` (pakiet DotnetPlatform — nie da się go
  zrestore'ować zwykłym csproj, seedowany bezpośrednio do cache).
- RestSharp-2241: gold patch podnosi 7 pakietów (m.in. Polly 8.4.1,
  WireMock.Net 1.5.60, xUnit 2.9.0); dodane do `extra_packages` i warm cache.
