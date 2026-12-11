# HANDOFF — włączanie analizy obrazów w DeepSeek V4.1 Flash (perliczka)

> Stan na 2026-12-04. Autor: sesja Claude Code (DeepSeek). Wdrażający: Inkling / następna sesja.
> Dotyczy **tylko** `perliczka_proj/serving`. Nie ruszać `puchacz-chmura` (Qwen/Inkling).

## Cel

DeepSeek V4.1 Flash ma wieżę wizyjną, ale jedzie w trybie language-only. Trzeba włączyć obrazy.

## Diagnoza (dlaczego obrazy nie działają)

### 1. Model ma wizję

Checkpoint: `deepseek-ai/DeepSeek-V4.1-Flash-1017`, lokalnie w
`/SASRAID/models/vllm_models/hub/models--deepseek-ai--DeepSeek-V4.1-Flash-1017`.

`config.json`:
```json
"architectures": ["DeepseekV41ForCausalLM"],
"vision_config": { "model_type": "deepseek_v41_vision", "num_hidden_layers": 32, ... },
"image_token_id": 129264
```

### 2. vLLM jest celowo uruchamiany bez wizji

W `docker-compose.yml`, serwis `vllm-dsv41`, w `command:` jest:
```yaml
--language-model-only
```

### 3. Live test potwierdza

Bezpośrednio do vLLM `:8104` i przez LiteLLM `:8100`:
```text
HTTP 400
"At most 0 image(s) may be provided in one prompt. (parameter=image)"
```
Logi vLLM:
```text
VLLMValidationError: At most 0 image(s) may be provided in one prompt
```

### 4. LiteLLM nie deklaruje vision

`litellm-config.yaml` wpis `deepseek-v4.1-flash` nie ma `supports_vision: true`.

## Co zmienić (3 pliki + client)

### A. `serving/docker-compose.yml` — serwis `vllm-dsv41`

W `command:`:

1. **usunąć** linię:
```yaml
--language-model-only
```

2. **dodać** (przed `--kv-transfer-config` lub po `--reasoning-parser`):
```yaml
--limit-mm-per-prompt '{"image": 4}'
```

Nie zmieniać:
- `--max-model-len ${DSV41_MAX_MODEL_LEN:-1048576}`,
- `--speculative-config` (DSpark),
- `--kv-transfer-config` (KV offload do CPU/SSD),
- `--engram-config`,
- `--gpu-memory-utilization ${DSV41_GPU_MEM_UTIL:-0.85}`,
- `--max-num-seqs ${DSV41_MAX_NUM_SEQS:-32}`,
- parserów `deepseek_v41`.

### B. `serving/litellm-config.yaml`

W wpisie `deepseek-v4.1-flash` → `model_info`:

```yaml
      supports_vision: true
```

(Nie dodawać do `inkling-2-small` ani usuniętego GLM.)

### C. Klient OpenCode (config perliczki)

W modelu `deepseek-v4.1-flash` → `capabilities`:

```jsonc
"capabilities": {
  "tools": true,
  "reasoning": { "supported": true },
  "input": ["text", "image"]
}
```

Nie zmieniać `puchacz-chmura/opencode.jsonc.example` ani configów Qwen/Inkling.

Claude Code nie ma osobnego flagu — testuje się po prostu wklejeniem obrazu.

## Restart

```bash
cd /home/ubuntusrv2/perliczka_proj/serving
docker compose up -d --force-recreate vllm-dsv41
docker compose restart litellm
```

Pierwsze ładowanie DSV4.1 może potrwać kilkanaście minut (`start_period: 60m` w healthchecku).

## Weryfikacja (w kolejności)

1. **Logi vLLM:**
   ```bash
   docker logs --tail 200 vllm-dsv41 | grep -iE 'vision|multimodal|image|DeepseekV41'
   ```
   Oczekiwane: brak `At most 0`, obecne wzmianki o vision/multimodal lub poprawnym załadowaniu.

2. **Bezpośrednio na vLLM `:8104`** — obraz 1x1 PNG:
   ```bash
   python3 -I - <<'PY'
   import json, urllib.request
   png='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZQmcAAAAASUVORK5CYII='
   body={"model":"deepseek-v4.1-flash","max_tokens":32,"messages":[{"role":"user","content":[
     {"type":"text","text":"What color is this image? Answer one word."},
     {"type":"image_url","image_url":{"url":"data:image/png;base64,"+png}}]}]}
   req=urllib.request.Request('http://10.50.13.1:8104/v1/chat/completions',
        data=json.dumps(body).encode(), headers={'Content-Type':'application/json'})
   print(urllib.request.urlopen(req, timeout=180).read().decode()[:400])
   PY
   ```
   Oczekiwane: HTTP 200, zwykła odpowiedź tekstowa. **Nie** `At most 0`.

3. **Przez LiteLLM `:8100`** — ten sam request z `Authorization: Bearer $LITELLM_MASTER_KEY`.
   Oczekiwane: 200.

4. **OpenCode** — wybierz `deepseek-v4.1-flash`, wklej screenshot, sprawdź odpowiedź.

5. **Claude Code** — wklej screenshot (Ctrl+V / drag), sprawdź odpowiedź.

## Ryzyka i mitygacje

| Ryzyko | Objaw | Mitygacja |
|---|---|---|
| OOM / brak VRAM | restart w pętli, `CUDA out of memory` | obniż `DSV41_MAX_MODEL_LEN` (512k/256k), `DSV41_GPU_MEM_UTIL` albo `DSV41_MAX_NUM_SEQS` |
| Brak processora obrazów | start pada mimo braku `--language-model-only` | `.no_exist/preprocessor_config.json` i `processor_config.json` w cache HF — vLLM 0.33 może mieć wbudowany processor dla `deepseek_v41_vision`; jeśli nie, trzeba nowszego obrazu vLLM lub checkpointu z processorem |
| LiteLLM nadal 400 | po vLLM 200, po proxy 400 | sprawdzić `supports_vision`, `drop_params: true`, logi `litellm-perliczka` |
| Zduszona przepustowość | wolne odpowiedzi po obrazie | obrazy zjadają tokeny; przy 1M kontekstu uważać na duże obrazy |
| Speculative decoding + wizja | niestabilne / brak speedup | jeśli output się psuje, rozważyć wyłączenie `--speculative-config` na czas testu wizji |

## Rollback

1. Przywróć `--language-model-only`.
2. Usuń `--limit-mm-per-prompt`.
3. Usuń `supports_vision` z LiteLLM.
4. `docker compose up -d --force-recreate vllm-dsv41 && docker compose restart litellm`.

## Czego nie robić

- Nie ruszać `puchacz-chmura` ani `a6000-stack`.
- Nie zmieniać GLM/Inkling — GLM już usunięty z proxy, Inkling bez `--language-model-only`.
- Nie dodawać klucza ani IP do plików w repo.
- Nie zmieniać `--tokenizer-mode`, `--reasoning-parser`, `--tool-call-parser`.

## Status checklist

> Uwaga: OpenCode trzyma definicję modelu w sesji. Po zmianie `capabilities` trzeba otworzyć **nową sesję** i ponownie wybrać model — inaczej wklejony obraz nadal nie jest wysyłany.

- [x] docker-compose.yml: usunięty `--language-model-only`, dodany `--limit-mm-per-prompt`
- [x] litellm-config.yaml: `supports_vision: true` dla deepseek
- [x] OpenCode config: `input: ["text","image"]` dla deepseek — potwierdzone
- [x] vllm-dsv41 wystartował bez OOM
- [x] direct :8104 zwrócił 200 z obrazkiem ("Red")
- [x] LiteLLM :8100 zwrócił 200 z obrazkiem ("Red")
- [x] OpenCode i Claude Code odpowiadają na obraz/screenshot — potwierdzone (OpenCode: nowa sesja po zmianie configu)

## Skąd wiadomość

- Live test: `At most 0 image(s)` (:8104 i :8100), 2026-12-04.
- `config.json` checkpointa zawiera `vision_config` i `image_token_id`.
- LiteLLM `/v1/models` nie podaje modalności.
