# Sesja serwerowa — przygotowanie środowiska Karotte + Claude Code na modelach perliczki (#52)

**Status:** zamknięty — sesja wykonana 2026-12-16 (commit `dd01a29`,
`results/raw/2026-12-16_agent_evals_env/`). Bramki A, B, D i wynik C: OK.
E: poprawka wzorcowa serilog-2116 **nie przeszła** (do diagnozy). G pominięte
(katalog modeli należy do roota). Odstępstwa od planu: sesję prowadził agent
(Claude Code + DeepSeek) w worktree; kontener z domyślnego bridge nie osiąga
hosta na :8100, więc proxy poszło przez pomocniczy kontener
`agent-evals-proxy` (bridge + `perliczka_net`). Wnioski: plan nadrzędny §2d.
**Maszyna:** ubuntusrv2 (8×H200 NVL). Wszystko lokalnie na serwerze — żadnych
usług chmurowych; internet tylko do jednorazowych pobrań (obrazy, binarka
Claude Code, wagi).
**Slot (założenie):** ~75 min. **Zero restartów silników** — stack perliczki
(vLLM DeepSeek + Inkling, LiteLLM) jest w tej sesji NIETYKALNY; tylko go
odpytujemy.
**Kontekst:** #52, plan nadrzędny
`docs/plans/2026-12-11-qwen4-claude-code-potok.md` (krok 0 i warunek wejścia
w krok 1). To pierwsza sesja toru: po niej wiemy, czy Karotte buduje obraz,
czy Claude Code w piaskownicy rozmawia z oboma modelami i czy na serwerze da
się zbudować zadanie .NET z SWE-Sharp-Bench.

> **Plan jest samowystarczalny** — wszystkie komendy inline.
> **BEZ `set -euo pipefail`, BEZ `exit`** — sesja interaktywna po SSH.
> **Świeży shell SSH.** Sekretów nie wklejamy do plików ani do NOTES.

---

## 0. Co ma zostać po sesji

| # | Wynik | Bramka? |
|---|---|---|
| A | Karotte zainstalowana, obraz `agent-evals` zbudowany dockerem | TAK |
| B | Przebieg na fałszywym modelu kończy się wynikiem | TAK |
| C | `builtin` + DeepSeek i + Inkling: zadanie próbne ocenione | nie |
| D | `claude-code` + DeepSeek i + Inkling: zadanie próbne ocenione, są zdarzenia `token_usage` | TAK |
| E | Jedno zadanie serilog z SWE-Sharp-Bench przechodzi walidację poprawką wzorcową | nie |
| F | Wartości `INKLING_*` z `.env` zapisane (do korekty compose w repo) | nie |
| G | (opcja, w tle) wagi Qwen4 FP8 pobrane | nie |

Bramka niespełniona = stop, zapis błędu do NOTES, bez debugowania w slocie.

## 1. Budżet czasu i kolejność cięcia

| Część | Czas | Tnij jako |
|---|---|---|
| Cz. 0 start | 5 | — |
| Cz. 1 preflight + stan stacku | 8 | — |
| Cz. 2 instalacja Karotte | 5 | — |
| Cz. 3 budowa obrazu | 15 | — |
| Cz. 4 fałszywy model | 5 | — |
| Cz. 5 agent `builtin` | 8 | 3. |
| Cz. 6 agent `claude-code` | 15 | — |
| Cz. 7 SWE-Sharp-Bench, 1 zadanie | 15 | 2. |
| Cz. 8 Qwen4 w tle | 0 (tło) | 1. |
| Cz. 9 NOTES, commit | 5 | — |

---

## Cz. 0 — start (5 min)

Ustaw trzy ścieżki pod swój serwer (pierwsze dwie to jedyne miejsca do edycji):

```bash
REPO=$HOME/nanoserve-mini                      # checkout tego repo
PERL=$REPO/serving/perliczka                   # katalog z docker-compose.yml i .env perliczki
BRANCH=main
```

```bash
cd "$REPO" && git fetch origin && git checkout "$BRANCH" && git pull --ff-only
```

```bash
OUT=$REPO/results/raw/$(date +%F)_agent_evals_env; mkdir -p "$OUT"
NOTES=$OUT/NOTES.md; echo "# agent-evals: przygotowanie środowiska $(date +%F)" > "$NOTES"
note() { echo "- $(date +%H:%M) $*" | tee -a "$NOTES"; }
```

Klucz LiteLLM tylko do środowiska shella (nie wypisuj go):

```bash
export LITELLM_MASTER_KEY=$(grep -E '^LITELLM_MASTER_KEY=' "$PERL/.env" | cut -d= -f2-)
[ -n "$LITELLM_MASTER_KEY" ] && echo "klucz OK" || echo "BRAK klucza - popraw PERL"
```

## Cz. 1 — preflight i stan stacku (8 min)

```bash
{ docker --version; docker buildx version; uv --version; python3 --version; \
  ls -l /dev/kvm 2>&1; df -h "$HOME" /var/lib/docker 2>/dev/null; } | tee "$OUT/preflight.txt"
```

Oczekiwane: docker z buildx, `uv`, ≥ 30 GB wolnego na obrazy.

Modele widoczne przez proxy (oczekiwane: `deepseek-v4.1-flash`, `inkling-2-small`):

```bash
curl -s http://localhost:8100/v1/models -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  | python3 -c "import json,sys; print([m['id'] for m in json.load(sys.stdin)['data']])" | tee "$OUT/models.txt"
```

Realne okna kontekstu obu silników (**wynik F**, razem z następną komendą):

```bash
for p in 8104 8110; do curl -s http://localhost:$p/v1/models \
  | python3 -c "import json,sys; [print(m['id'], m.get('max_model_len')) for m in json.load(sys.stdin)['data']]"; done | tee "$OUT/max_model_len.txt"
```

```bash
grep -i '^INKLING_' "$PERL/.env" | tee "$OUT/inkling_env.txt"
```

Adres proxy widziany z kontenera (`localhost` w kontenerze to kontener, nie
serwer). Użyj adresu LAN serwera:

```bash
PROXY=http://$(hostname -I | awk '{print $1}'):8100; echo "$PROXY" | tee "$OUT/proxy.txt"
```

```bash
docker run --rm curlimages/curl -s -o /dev/null -w '%{http_code}\n' "$PROXY/v1/models" -H "Authorization: Bearer $LITELLM_MASTER_KEY"
```

Oczekiwane `200`. Inny kod → popraw `PROXY` (np. `10.50.13.1`) i powtórz.

## Cz. 2 — instalacja Karotte (5 min)

```bash
uv tool install karotte && karotte --version | tee "$OUT/karotte_version.txt"
```

```bash
cd "$REPO/agent-evals" && uv sync --extra dev && uv run pytest -q | tail -1
```

Oczekiwane: `78 passed` (tak było na laptopie przy Karotte 3.0.166).

```bash
uv run karotte tasks list; uv run karotte agents list | grep -E 'builtin|claude-code'
```

## Cz. 3 — BRAMKA A: budowa obrazu (15 min)

Budowa pobiera Amazon Linux 2023, pakiety i binarkę Claude Code 2.1.332
(`downloads.claude.ai`) — wymaga internetu z serwera.

```bash
cd "$REPO/agent-evals" && uv run setup_data.py && \
  time uv run karotte build --runtime docker 2>&1 | tee "$OUT/build.log" | tail -15
```

```bash
docker images karotte --format '{{.Repository}}:{{.Tag}} {{.Size}}' | tee -a "$OUT/build.log"; note "A: obraz zbudowany"
```

Błąd sieci → zapisz nazwę hosta z logu do NOTES i przerwij sesję na tym kroku.

## Cz. 4 — BRAMKA B: fałszywy model (5 min)

Sprawdza piaskownicę, narzędzia i sędziów bez udziału modelu.

```bash
cd "$REPO/agent-evals" && uv run karotte create-run-config --task example-task --model hosted_vllm/deepseek-v4.1-flash && \
  python3 - <<'EOF'
import json
c = json.load(open("run_config.json"))
c["use_fake_model"] = True
c["transcript_file"] = "out/fake.json"
json.dump(c, open("run_config_fake.json", "w"), indent=2)
EOF
```

```bash
uv run karotte run --config run_config_fake.json --runtime docker --no-ui 2>&1 | tail -15
```

Podsumowanie transkryptu (helper używany też dalej):

```bash
tsum() { python3 - "$1" <<'EOF'
import collections, json, sys
t = json.load(open(sys.argv[1])); ev = t.get("events", t)
print(dict(collections.Counter(e["type"] for e in ev)))
for e in ev:
    if e["type"] in ("scoring", "error", "task_completed", "token_usage"):
        print(json.dumps(e, ensure_ascii=False)[:300])
EOF
}
tsum out/fake.json | tee "$OUT/fake_summary.txt"; note "B: fake model OK/FAIL -> wpisz"
```

Oczekiwane: zdarzenia `scoring` i `task_completed`, brak `error`.

## Cz. 5 — agent `builtin` na obu modelach (8 min)

```bash
cd "$REPO/agent-evals"
for m in deepseek-v4.1-flash inkling-2-small; do
  uv run karotte run --task example-task --model hosted_vllm/$m --model-api-key '$LITELLM_MASTER_KEY' \
    --proxy "$PROXY" --runtime docker --no-ui --transcript-file out/builtin_$m.json 2>&1 | tail -5
  tsum out/builtin_$m.json | tee "$OUT/builtin_$m.txt"
done; note "C: builtin dsv41=?, inkling=? -> wpisz wyniki"
```

## Cz. 6 — BRAMKA D: agent `claude-code` na obu modelach (15 min)

Okno i kompakcja jak w `serving/perliczka/claude-code.env.example`. Zmiennych
`ANTHROPIC_BASE_URL`, `ENABLE_TOOL_SEARCH`, `MAX_THINKING_TOKENS` nie ustawiamy —
Karotte ustawia je sama i odrzuci run, który próbuje je nadpisać.

```bash
cd "$REPO/agent-evals"
for m in deepseek-v4.1-flash inkling-2-small; do
  uv run karotte run --task example-task --agent claude-code --model hosted_vllm/$m \
    --model-api-key '$LITELLM_MASTER_KEY' --proxy "$PROXY" --runtime docker --no-ui \
    --agent-env CLAUDE_CODE_MAX_CONTEXT_TOKENS=1000000 \
    --agent-env CLAUDE_CODE_AUTO_COMPACT_WINDOW=900000 \
    --agent-env CLAUDE_CODE_MAX_OUTPUT_TOKENS=16384 \
    --transcript-file out/cc_$m.json 2>&1 | tail -8
  tsum out/cc_$m.json | tee "$OUT/cc_$m.txt"
done; note "D: claude-code dsv41=?, inkling=? -> wpisz wyniki"
```

Oczekiwane: `scoring` dla obu kroków zadania, zdarzenia `token_usage`, brak
`error`. Do NOTES wpisz też: liczba tur, tokeny wejścia/wyjścia, czas.

Typowe błędy i co zapisać (bez naprawiania w slocie):

- HTTP 400 z vLLM → pełna treść błędu (zwykle nieobsługiwany blok żądania).
- `claude-code reaches ... only through a proxy` → nie doszedł `--proxy`.
- Brak wywołań narzędzi → zapisz, który model; to sygnał problemu z parserem.

Podgląd przebiegu w przeglądarce (opcjonalnie): `uv run karotte dashboard out/`.

## Cz. 7 — jedno zadanie .NET z SWE-Sharp-Bench (15 min, cięte jako 2.)

Cel: sprawdzić, że obraz zadania C# buduje się na serwerze i że poprawka
wzorcowa przechodzi testy. To punkt odniesienia dla przeniesienia do Karotte.

```bash
mkdir -p "$HOME/work" && cd "$HOME/work" && \
  git clone --depth 1 --filter=blob:none --sparse https://github.com/microsoft/prose.git && \
  cd prose && git sparse-checkout set misc/SWE-Sharp-Bench
```

```bash
cd "$HOME/work/prose/misc/SWE-Sharp-Bench/harness" && uv venv .venv && \
  uv pip install --python .venv/bin/python -e . && .venv/bin/python -m swe_sharp_bench.convert_csv_to_json
```

```bash
time .venv/bin/python -m swe_sharp_bench.cli --dataset_name data/tasks/swe-sharp-bench.json \
  --predictions_path gold --max_workers 1 --instance_ids serilog__serilog-2116 \
  --run_id validate-gold --namespace "" 2>&1 | tee "$OUT/sharp_gold.log" | tail -20
note "E: serilog-2116 gold resolved=? czas=? -> wpisz"
```

Oczekiwane: zadanie oznaczone jako rozwiązane. Błąd instalacji zależności
harnessu albo budowy obrazu → zapisz ostatnie 30 linii logu, nie debuguj.

## Cz. 8 — (opcja, w tle od Cz. 1) wagi Qwen4

Przed pobraniem sprawdź na karcie modelu nazwę repozytorium i rozmiar; nazwa
poniżej pochodzi z bloga vLLM, nie z karty. Katalog modeli weź z `.env`
perliczki (uwaga na wielkość liter w `/SASRAID`).

```bash
MODELS_DIR=$(grep -E '^MODELS_DIR=' "$PERL/.env" | cut -d= -f2-); echo "$MODELS_DIR"; df -h "$MODELS_DIR"
```

```bash
export HF_TOKEN=$(grep -E '^HF_TOKEN=' "$PERL/.env" | cut -d= -f2-)
nohup env HF_HOME="$MODELS_DIR" uvx --from huggingface_hub hf download Qwen/Qwen4-35B-A3B-FP8 \
  > "$OUT/qwen4_download.log" 2>&1 &
```

Katalog bywa własnością roota (tworzył go docker) — przy `Permission denied`
pomiń ten krok i zapisz to w NOTES. Modelu w tej sesji **nie uruchamiamy**.

## Cz. 9 — NOTES i commit (5 min)

Do repo trafiają tylko małe pliki tekstowe z `$OUT`; transkrypty (`out/*.json`)
zostają na serwerze.

```bash
cd "$REPO" && ls -la "$OUT" && grep -rIl "$LITELLM_MASTER_KEY" "$OUT" ; echo "(powyżej nie może być żadnego pliku)"
```

```bash
git add "$OUT" && git commit -m "bench: agent-evals - przygotowanie srodowiska Karotte na serwerze (#52)" && git push
```

---

## Po sesji (laptop / sesja Claude)

- Poprawić `serving/perliczka/docker-compose.yml` (Inkling: okno i komentarz)
  według `inkling_env.txt` i `max_model_len.txt`.
- Wpisać wyniki bramek A–E do planu nadrzędnego i `agent-state.md`.
- Jeśli D przeszła: następny plan = przeniesienie `serilog/serilog` do Karotte.
- Jeśli D nie przeszła: analiza błędu z NOTES przed jakąkolwiek dalszą pracą.

## Świadomie pominięte

- Uruchamianie Qwen4 i jakikolwiek restart silników.
- Firecracker (twarde limity pamięci agenta) — osobna decyzja po pilocie.
- Własne zasady harnessu (`CLAUDE.md`, hooki) w piaskownicy — po bramce D.
- Pomiar wydajności i metryki Grafany — ta sesja sprawdza tylko, czy działa.

## Walidacja planu (sesja Claude, 2026-12-14, bez serwera)

Sprawdzone lokalnie na Karotte 3.0.166: `uv sync --extra dev`, `pytest`
(78 passed), `karotte tasks list`, `karotte agents list`,
`karotte create-run-config` (pisze `run_config.json`; pliki `run_config*.json`
są w `.gitignore`), nazwy flag `karotte run` i `karotte build`.

**Niesprawdzone** (brak dockera i serwera w sesji): budowa obrazu, każdy
przebieg, format zdarzeń w transkrypcie poza nazwami typów, harness
SWE-Sharp-Bench, nazwa repozytorium wag Qwen4, polecenie `hf download`.

## Checklista artefaktów (commit do repo)

- [ ] `preflight.txt`, `models.txt`, `max_model_len.txt`, `inkling_env.txt`, `proxy.txt`
- [ ] `karotte_version.txt`, `build.log`
- [ ] `fake_summary.txt`, `builtin_*.txt`, `cc_*.txt`
- [ ] `sharp_gold.log` (jeśli Cz. 7 wykonana)
- [ ] `NOTES.md` z wynikami bramek A–G
