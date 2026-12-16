# agent-evals: przygotowanie środowiska 2026-12-16
- 11:22 A: obraz zbudowany (karotte:latest 1.19GB)
- 11:22 B: fake model OK (passed 2/2 steps, score 1.0)
- 11:23 Cz.1: kontener z default bridge nie osiaga host:8100 (timeout); perliczka_net->litellm:4000 dziala. Uruchamiam pomocniczy kontener agent-evals-proxy (bridge+perliczka_net).
- 11:27 C: builtin dsv41=passed (2/2, score 1.0, 4 token_usage), inkling=passed (2/2, score 1.0, 5 token_usage)
- 11:29 D: claude-code dsv41=passed (2/2, score 1.0, 4 token_usage, 2 steps, out=316 tok, in_sum=77428, ~3.1s); inkling=passed (2/2, score 1.0, 5 token_usage, 2 steps, out=362 tok, in_sum=111012, ~5.7s)
- 11:32 F: max_model_len deepseek=1048576 inkling=1048576; INKLING_KV_DTYPE=auto, GPU_MEM_UTIL=0.95, MAX_MODEL_LEN=1048576 (inkling_env.txt)
- 11:32 G: pominięte - MODELS_DIR=/SASRAID/models/vllm_models jest root-owned (drwxr-xr-x), brak prawa zapisu dla ubuntusrv2
- 11:41 Cz.7: microsoft/prose sklonowane lokalnie do /home/ubuntusrv2/work/prose (sparse misc/SWE-Sharp-Bench, venv w harness/.venv) do reuzycia; 150 instancji przekonwertowane do JSON
- 11:52 E: serilog-2116 gold resolved=0/1 (unresolved, errors=0, empty_patches=0; obrazy zbudowane, czas 9m43s) - patrz sharp_gold.log
