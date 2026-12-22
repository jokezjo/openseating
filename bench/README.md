# Extraction benchmark

For developers: this is how the language model was chosen. The program uses Qwen3.5-4B, which was added after
the four models below; [its GGUF file](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) runs with the same command.

Tests the text → rules extraction (local LLM + checks in code) with 4 models on
12 test cases in 6 languages (en, de, fr, es, pt, zh). The cases are in `cases.json`.
Each case tests one thing (negation, strength, pronouns, misspelled names, ...).

## 1. Install

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).

- **Linux / macOS:** `uv sync` in the project folder. `llama-cpp-python` is compiled
  during install and needs a C/C++ compiler + CMake (Linux: `build-essential cmake`;
  macOS: Xcode command line tools). This takes a few minutes.
- **Windows:** compiling is painful; use the prebuilt CPU build instead:
  ```
  uv venv --python 3.12
  uv pip install numpy rapidfuzz llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
  ```

## 2. Download the models (~8 GB in total, no login needed)

Put them into `bench/models/`. Either click the links in a browser, or run in the project folder:

```
uvx --from huggingface_hub hf download unsloth/Qwen3-4B-Instruct-2507-GGUF Qwen3-4B-Instruct-2507-Q4_K_M.gguf --local-dir bench/models
uvx --from huggingface_hub hf download unsloth/Qwen3-1.7B-GGUF Qwen3-1.7B-Q4_K_M.gguf --local-dir bench/models
uvx --from huggingface_hub hf download unsloth/gemma-3-4b-it-GGUF gemma-3-4b-it-Q4_K_M.gguf --local-dir bench/models
uvx --from huggingface_hub hf download bartowski/Llama-3.2-3B-Instruct-GGUF Llama-3.2-3B-Instruct-Q4_K_M.gguf --local-dir bench/models
```

| Model | Direct download | Licence |
|---|---|---|
| Qwen3-4B-Instruct-2507 | https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf | Apache 2.0 |
| Qwen3-1.7B | https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf | Apache 2.0 |
| Gemma 3 4B it | https://huggingface.co/unsloth/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q4_K_M.gguf | Gemma terms |
| Llama 3.2 3B Instruct | https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf | Llama 3.2 licence |

## 3. Run

Close other heavy programs (RAM and time are measured). Runs on the CPU only, like on a
typical user's laptop. Expect roughly 10–40 minutes per model.

```
uv run python bench/benchmark.py bench/models/*.gguf
```

(Windows: `.venv\Scripts\python bench\benchmark.py bench\models\Qwen3-4B-Instruct-2507-Q4_K_M.gguf bench\models\...` —
list the files, `*` is not expanded there.)

Quick test first with one model and two languages: add `--langs en de`.

## Results

`bench/results/` gets one JSON per model with every answer, plus `summary.md`. These files are not in git.

## What the columns mean

- **Rules found:** share of the expected rules that were extracted (recall).
- **Rules correct:** share of the extracted rules that were expected (precision).
- **Strength correct:** among the found rules, share with the right weak/normal/strong level.
- **Marks correct:** share of texts where exactly the right sentences were marked as not understood.
- **s / text:** average seconds per text (texts have 1–2 sentences).
