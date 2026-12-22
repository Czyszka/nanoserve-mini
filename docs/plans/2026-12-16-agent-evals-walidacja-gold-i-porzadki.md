# Sesja serwerowa — walidacja poprawek wzorcowych SWE-Sharp-Bench + porządki środowiska (#52)

**Status:** zamknięty (2026-12-22)
**Maszyna:** ubuntusrv2 (8×H200 NVL). Wszystko lokalnie; internet tylko do
pobrań (pakiety NuGet przy budowie obrazów zadań, wagi Qwen4).
**Aktualizacja 2026-12-17:** ścieżki `REPO`/`PERL`/`HARNESS` poprawione na
realne na serwerze (repo w `~/working/nanoserve-mini`, perliczka w
`~/perliczka_proj/serving`, praca w worktree `worktree-agent-evals-env`).
Cz. 5 (E, Qwen4) wykonane przed sesją: wagi pobrane przez kontener do
`/SASRAID/models/vllm_models/hub/models--Qwen--Qwen4-35B-A3B-FP8`
(55 plików, 33 shardy safetensors, 0 `.incomplete`); artefakty
`qwen4_repo.txt` i `qwen4_download_tail.txt` już w `$OUT`.

**Kolejność realizacji 2026-12-17 (propozycja sesji):**
1. Cz. 1 — dysk i obrazy (`disk_before.txt`).
2. Cz. 2 — gold na 12 zadaniach `serilog`.
3. Cz. 3 — gold na 12 zadaniach z 6 innych repozytoriów.
4. Cz. 4 — dane o sieci piaskownicy (kontener pomocniczy już nie istnieje —
   opisać stan/odtworzyć jak w poprzedniej sesji).
5. Cz. 6 — `NOTES.md` z A–E, **stop i podsumowanie przed commitem**, potem
   commit i push gałęzi worktree.
**Slot (założenie):** ~90 min, z czego większość to czekanie na budowy.
**Zero restartów silników i zero restartu dockera** — stack perliczki jest
NIETYKALNY (restart dockera = restart vLLM = ~60 min ładowania modeli).
**Kontekst:** #52, plan nadrzędny
`docs/plans/2026-12-11-qwen4-claude-code-potok.md` §2d. Poprzednia sesja
(`results/raw/2026-12-16_agent_evals_env/`) pokazała, że Karotte i Claude Code
działają, a harness SWE-Sharp-Bench po poprawce
(`swe-sharp-bench-harness-fix.patch`) zalicza poprawkę wzorcową jednego
zadania. Ta sesja odpowiada na pytanie: **które zadania są odtwarzalne na tym
serwerze** — to wyznacza zestaw odłożony.

> **Plan jest samowystarczalny** — wszystkie komendy inline.
> **BEZ `set -euo pipefail`, BEZ `exit`.** Sekretów nie zapisujemy do plików.

## Jeśli plan wykonuje agent (Claude Code)

- Zmienne i funkcje **nie przetrwają** między komendami. Cz. 0 tworzy plik
  `~/agent_evals_env.sh`; **każdą** komendę z planu poprzedź
  `source ~/agent_evals_env.sh &&`.
- Nie restartuj i nie edytuj niczego w stacku perliczki (`docker compose`,
  `.env`, kontenery `vllm-*`, `litellm-*`). Nie restartuj usługi docker.
- Nie zmieniaj reguł firewalla. Cz. 4 tylko zbiera dane.
- Bramka niespełniona = zapis do NOTES i przejście dalej **bez naprawiania**,
  chyba że plan mówi inaczej. Naprawy harnessu wolno robić tylko jako osobny
  plik `.patch` w `$OUT`, z opisem w NOTES.
- Przed Cz. 6 (commit) zatrzymaj się i pokaż podsumowanie.

---

## 0. Co ma zostać po sesji

| # | Wynik |
|---|---|
| A | Tabela: 12 zadań serilog — poprawka wzorcowa zaliczona / nie |
| B | Tabela: po 2 zadania z 6 innych repozytoriów — zaliczona / nie |
| C | Stan dysku przed i po, lista obrazów tego toru |
| D | Opis kontenera `agent-evals-proxy` i dane do stałego rozwiązania sieci |
| E | (w tle) wagi Qwen4 FP8 pobrane albo udokumentowany powód braku |

## 1. Budżet czasu i kolejność cięcia

| Część | Czas | Tnij jako |
|---|---|---|
| Cz. 0 start | 5 | — |
| Cz. 1 dysk | 5 | — |
| Cz. 2 serilog ×12 | 30 | — |
| Cz. 3 inne repozytoria ×12 | 35 | 2. (zmniejsz do 1 zadania na repozytorium) |
| Cz. 4 sieć | 8 | 3. |
| Cz. 5 Qwen4 w tle | 0 (tło) | 1. |
| Cz. 6 NOTES, commit | 7 | — |

---

## Cz. 0 — start (5 min)

Popraw trzy pierwsze linie pliku pod swój serwer, potem go utwórz:

```bash
cat > ~/agent_evals_env.sh <<'EOF'
REPO=/home/ubuntusrv2/working/nanoserve-mini/.claude/worktrees/agent-evals-env
PERL=/home/ubuntusrv2/perliczka_proj/serving   # katalog z PRAWDZIWYM .env perliczki (nie worktree)
HARNESS=/home/ubuntusrv2/work/prose/misc/SWE-Sharp-Bench/harness
OUT=$REPO/results/raw/$(date +%F)_agent_evals_gold
NOTES=$OUT/NOTES.md
note() { echo "- $(date +%H:%M) $*" | tee -a "$NOTES"; }
gsum() { python3 - "$1" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ("resolved_ids", "unresolved_ids", "error_ids", "empty_patch_ids"):
    ids = sorted(r.get(key, []))
    print(f"{key} [{len(ids)}]: {' '.join(ids)}")
PY
}
EOF
```

```bash
source ~/agent_evals_env.sh && cd "$REPO" && git pull --ff-only; mkdir -p "$OUT" && \
  echo "# agent-evals: walidacja gold + porządki $(date +%F)" > "$NOTES" && ls -d "$HARNESS" "$PERL/.env"
```

Poprawka harnessu z poprzedniej sesji musi być nałożona:

```bash
source ~/agent_evals_env.sh && cd "$HARNESS" && git diff --stat; \
  grep -c 'instance.get("repo") in MAP_REPO_VERSION_TO_SPECS_CS' swe_sharp_bench/create_scripts.py
```

Oczekiwane: ostatnia liczba to `1`. Jeśli `0`:
`git apply "$REPO/results/raw/2026-12-16_agent_evals_env/swe-sharp-bench-harness-fix.patch"`
(z katalogu głównego klonu `prose`).

## Cz. 1 — dysk (5 min)

Poprzednio `/` był zajęty w 96 % (71 GB wolne). Obrazy zadań trafiają do
katalogu danych dockera.

```bash
source ~/agent_evals_env.sh && { docker info --format 'DockerRootDir={{.DockerRootDir}}'; df -h / /SASRAID; \
  docker system df; docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep -E 'sweb|karotte' ; } | tee "$OUT/disk_before.txt"
```

**Bramka dyskowa:** jeśli na systemie plików z `DockerRootDir` jest mniej niż
40 GB wolnego, najpierw zwolnij tylko pamięć podręczną budowania (nie rusza
obrazów ani kontenerów):

```bash
docker builder prune -f | tail -1
```

Nie używaj `docker system prune` ani `docker image prune -a` — usunęłyby
obrazy nieuruchomionych profili perliczki.

## Cz. 2 — poprawki wzorcowe: wszystkie zadania serilog (30 min)

```bash
source ~/agent_evals_env.sh && cd "$HARNESS" && time .venv/bin/python -m swe_sharp_bench.cli \
  --dataset_name data/tasks/swe-sharp-bench.json --predictions_path gold --max_workers 3 \
  --run_id gold-serilog --namespace "" --cache_level env --instance_ids \
  serilog__serilog-1890 serilog__serilog-1897 serilog__serilog-1903 serilog__serilog-1906 \
  serilog__serilog-1908 serilog__serilog-1926 serilog__serilog-1927 serilog__serilog-1955 \
  serilog__serilog-2055 serilog__serilog-2083 serilog__serilog-2103 serilog__serilog-2116 \
  2>&1 | tee "$OUT/gold_serilog.log" | tail -14
```

Tabela wyników per zadanie (helper używany też w Cz. 3):

```bash
cat >> ~/agent_evals_env.sh <<'EOF'
gsum() { python3 - "$1" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for key in ("resolved_ids", "unresolved_ids", "error_ids", "empty_patch_ids"):
    ids = sorted(r.get(key, []))
    print(f"{key} [{len(ids)}]: {' '.join(ids)}")
PY
}
EOF
source ~/agent_evals_env.sh && cd "$HARNESS" && gsum gold.gold-serilog.json | tee "$OUT/gold_serilog_summary.txt" && \
  cp gold.gold-serilog.json "$OUT/" && note "A: serilog resolved=?/12 -> wpisz z gold_serilog_summary.txt"
```

Dla każdego zadania **niezaliczonego** zachowaj dowód (bez naprawiania):

```bash
source ~/agent_evals_env.sh && cd "$HARNESS" && for d in logs/run_evaluation/gold-serilog/gold/*/; do
  i=$(basename "$d"); [ -f "$d/report.json" ] && grep -q '"resolved": true' "$d/report.json" && continue
  mkdir -p "$OUT/fail/$i"; cp "$d/report.json" "$OUT/fail/$i/" 2>/dev/null
  tail -60 "$d/test_output.txt" > "$OUT/fail/$i/test_output_tail.txt" 2>/dev/null
  tail -30 "$d/run_instance.log" > "$OUT/fail/$i/run_instance_tail.txt" 2>/dev/null
done; ls "$OUT/fail" 2>/dev/null
```

## Cz. 3 — poprawki wzorcowe: po 2 zadania z 6 innych repozytoriów (35 min)

Bez Avalonii (41 zadań, bardzo ciężkie budowy) — osobna decyzja po tej sesji.

```bash
source ~/agent_evals_env.sh && cd "$HARNESS" && time .venv/bin/python -m swe_sharp_bench.cli \
  --dataset_name data/tasks/swe-sharp-bench.json --predictions_path gold --max_workers 3 \
  --run_id gold-sample --namespace "" --cache_level env --instance_ids \
  polly-2068 polly-2164 \
  spectreconsole__spectre-console-1531 spectreconsole__spectre-console-1552 \
  restsharp__restsharp-2021 restsharp__restsharp-2241 \
  autofac__autofac-1428 autofac__autofac-1451 \
  messagepack-csharp__messagepack-csharp-2056 messagepack-csharp__messagepack-csharp-2057 \
  devlooped__moq-1079 devlooped__moq-1081 \
  2>&1 | tee "$OUT/gold_sample.log" | tail -14
```

```bash
source ~/agent_evals_env.sh && cd "$HARNESS" && gsum gold.gold-sample.json | tee "$OUT/gold_sample_summary.txt" && \
  cp gold.gold-sample.json "$OUT/" && note "B: sample resolved=?/12 -> wpisz z gold_sample_summary.txt"
```

Dowody dla niezaliczonych — ta sama pętla co w Cz. 2, z `gold-sample` zamiast
`gold-serilog`.

Stan dysku po budowach (**wynik C**):

```bash
source ~/agent_evals_env.sh && { df -h / /SASRAID; docker system df; \
  docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep -E 'sweb|karotte'; } | tee "$OUT/disk_after.txt"
```

## Cz. 4 — sieć: piaskownica → LiteLLM (8 min, tylko zbieranie danych)

Kontener pomocniczy z poprzedniej sesji nie jest opisany w repo. Zapisz, czym
jest i jak powstał:

```bash
source ~/agent_evals_env.sh && { docker ps -a --filter name=agent-evals-proxy --format '{{.Names}} {{.Image}} {{.Status}} {{.Command}}'; \
  docker inspect agent-evals-proxy --format 'restart={{.HostConfig.RestartPolicy.Name}} networks={{range $k,$v := .NetworkSettings.Networks}}{{$k}}={{$v.IPAddress}} {{end}} cmd={{.Config.Cmd}} entrypoint={{.Config.Entrypoint}}'; } 2>&1 | tee "$OUT/proxy_container.txt"
```

Dlaczego domyślny bridge nie widzi hosta na :8100 (tylko odczyt):

```bash
source ~/agent_evals_env.sh && { sudo -n ufw status verbose 2>&1 | head -20; \
  docker port litellm-perliczka 2>&1; ss -ltn 2>/dev/null | grep -E ':8100\b'; \
  ip -4 addr show docker0 | grep inet; } | tee "$OUT/network_probe.txt"
```

Jeśli `sudo -n` odmawia, zapisz to i pomiń — nie podawaj hasła agentowi.
Decyzję o stałym rozwiązaniu (reguła firewalla dla `docker0` → 8100 albo
utrwalony kontener pomocniczy w compose) podejmujemy po sesji.

## Cz. 5 — (w tle, uruchom po Cz. 1) wagi Qwen4

Najpierw sprawdź, że repozytorium istnieje i ile waży (nazwa pochodzi z bloga
vLLM, nie z karty modelu):

```bash
source ~/agent_evals_env.sh && curl -s 'https://huggingface.co/api/models/Qwen/Qwen4-35B-A3B-FP8?blobs=true' \
  | python3 -c "import json,sys; d=json.load(sys.stdin); s=d.get('siblings',[]); print(d.get('id'), d.get('error'), 'pliki:', len(s), 'GB: %.1f' % (sum(x.get('size') or 0 for x in s)/1e9))" | tee "$OUT/qwen4_repo.txt"
```

Katalog modeli należy do roota, więc pobieranie idzie przez kontener — tak
samo, jak zapisują tam silniki vLLM:

```bash
source ~/agent_evals_env.sh && MODELS_DIR=$(grep -E '^MODELS_DIR=' "$PERL/.env" | cut -d= -f2-) && df -h "$MODELS_DIR" && \
  docker run -d --name qwen4-download -v "$MODELS_DIR":/root/.cache/huggingface \
  -e HF_TOKEN="$(grep -E '^HF_TOKEN=' "$PERL/.env" | cut -d= -f2-)" python:3.12-slim \
  sh -c 'pip install -q huggingface_hub && hf download Qwen/Qwen4-35B-A3B-FP8'
```

Postęp: `docker logs --tail 3 qwen4-download`. Po zakończeniu:
`docker logs qwen4-download 2>&1 | tail -5 > "$OUT/qwen4_download_tail.txt"; docker rm qwen4-download`.
Uruchom tylko, jeśli `qwen4_repo.txt` pokazuje poprawne `id` i rozmiar, a na
dysku modeli jest co najmniej dwa razy tyle wolnego. Modelu **nie uruchamiamy**.

## Cz. 6 — NOTES i commit (7 min)

```bash
source ~/agent_evals_env.sh && cd "$REPO" && du -sh "$OUT" && ls -R "$OUT" | head -60 && \
  K=$(grep -E '^(LITELLM_MASTER_KEY|HF_TOKEN)=' "$PERL/.env" | cut -d= -f2-) && \
  for k in $K; do grep -rIl -- "$k" "$OUT"; done; echo "(powyżej nie może być żadnego pliku)"
```

```bash
source ~/agent_evals_env.sh && cd "$REPO" && git add "$OUT" && \
  git commit -m "bench: agent-evals - walidacja gold SWE-Sharp-Bench (serilog + proba), porzadki (#52)" && git push
```

Jeśli pracujesz w worktree, wypchnij jego gałąź i podaj jej nazwę; scalenie
z `main` robimy po przejrzeniu wyników.

---

## Po sesji (sesja Claude)

- Na podstawie A i B: lista zadań odtwarzalnych → definicja zestawu
  odłożonego; decyzja, czy walidować pozostałe ~125 zadań i co z Avalonią.
- Na podstawie D: stałe połączenie piaskownicy z LiteLLM (w repo).
- Poprawka harnessu: przenieść do repo jako utrzymywany patch i rozważyć
  zgłoszenie do `microsoft/prose`.
- Następny plan: przeniesienie `serilog/serilog` do Karotte (plan nadrzędny
  §2c), z listą zadań zaliczonych w tej sesji jako zakresem.

## Świadomie pominięte

- Avalonia i pełna walidacja 150 zadań.
- Uruchamianie Qwen4, zmiany firewalla, zmiana katalogu danych dockera
  (wymaga restartu dockera, czyli silników).
- Przebiegi agentów na zadaniach SWE-Sharp-Bench — dopiero po ustaleniu
  zestawu.

## Walidacja planu (sesja Claude, 2026-12-16, bez serwera)

Sprawdzone na kodzie harnessu (`microsoft/prose`, stan z 2026-12-11):
identyfikatory zadań istnieją w zbiorze; flagi `--cache_level`, `--namespace`,
`--max_workers`, `--instance_ids`, `--run_id`; raport zbiorczy ma pola
`resolved_ids`, `unresolved_ids`, `error_ids` (na podstawie
`sharp_gold_fix_report.json`).

**Niesprawdzone:** ścieżka logów per zadanie
(`logs/run_evaluation/<run_id>/gold/<id>/`) i nazwy plików w niej — przyjęte
jak w SWE-bench; czasy budów; zajętość dysku przez obrazy; polecenie
`hf download` i nazwa repozytorium wag; helper `gsum` uruchomiony tylko na
raporcie z poprzedniej sesji.

## Checklista artefaktów

- [ ] `disk_before.txt`, `disk_after.txt`
- [ ] `gold_serilog.log`, `gold_serilog_summary.txt`, `gold.gold-serilog.json`
- [ ] `gold_sample.log`, `gold_sample_summary.txt`, `gold.gold-sample.json`
- [ ] `fail/<id>/…` dla każdego niezaliczonego zadania
- [ ] `proxy_container.txt`, `network_probe.txt`
- [ ] `qwen4_repo.txt` (+ `qwen4_download_tail.txt`)
- [ ] `NOTES.md` z wynikami A–E
