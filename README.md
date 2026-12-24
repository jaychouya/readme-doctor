<p align="center">
  <img src="docs/banner.svg" alt="readme-doctor — Interactive README Health Report" width="100%" />
</p>

<p align="center">
  <strong>English</strong> · <a href="README_CN.md">简体中文</a>
</p>

<p align="center">
  <a href="https://jaychouya.github.io/readme-doctor/"><img src="https://img.shields.io/badge/try%20live-web%20app-10b981?style=flat-square" alt="Try Live Web App"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.12%2B-18181b?style=flat-square" alt="Python 3.12+"></a>
  <a href="#quickstart"><img src="https://img.shields.io/badge/dependencies-zero-18181b?style=flat-square" alt="Zero Dependencies"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181b?style=flat-square" alt="MIT License"></a>
</p>

**Will a first-time user get stuck on Step 1 of your README?**

`readme-doctor` turns any `README.md` into an interactive quickstart checklist, health score, and copyable fix patch — **in your browser (0 setup), CLI, or GitHub Actions**.

---

## Try It in 3 Seconds

- **In Browser (Recommended)**: Open **[jaychouya.github.io/readme-doctor](https://jaychouya.github.io/readme-doctor/)** — paste any `owner/repo` or raw Markdown for an instant bilingual interactive checklist, 0–100 score, and PNG share card (**zero Docker, zero API key**).
- **In Terminal (1 command, Python 3.12+)**:

```bash
pip install -e . && readme-doctor .
```

<details>
<summary>More ways to run (no-install PowerShell, live AI sandbox, batch leaderboard, GitHub Action)</summary>

```powershell
# Windows PowerShell without installing
$env:PYTHONPATH = "src"
python -m readme_doctor . --mode static
```

```bash
# Live AI execution in a clean Docker container (generates TTFV + readme-fix.patch)
export OPENAI_API_KEY="your-key"
readme-doctor owner/repo --mode ai --sandbox docker

# Batch-audit multiple repos into a publish-ready leaderboard.md
readme-doctor --batch repos.txt --out ./trending-audit
```

```yaml
# GitHub Actions (5-line CI check)
- uses: jaychouya/readme-doctor@main
  with:
    mode: static # switch to 'ai' + OPENAI_API_KEY for live execution
```

</details>

---

## Progressive 3-Tier Modes

| Mode | Docker? | API Key? | What it checks |
| :--- | :---: | :---: | :--- |
| **1. Browser / Static CLI** | No | No | Instant interactive checklist (grouped by section), 0–100 score, undocumented prerequisites, hardcoded local paths, mixed package managers (`LINT OK`, not executed) |
| **2. Local Temp Sandbox + AI** | No | Yes | Real execution in a stripped-env temp copy with explicit safety confirmation (`--yes` for scripts) |
| **3. Clean Docker / CI + AI** | Yes (or CI) | Yes | Highest-fidelity clean OS verification, deterministic exit-code guardrails, TTFV timing & `readme-fix.patch` |

---

## How `readme-doctor` Compares to Alternatives

| Tool | Requires README Annotations? | Catches Missing Prereqs & Stale Commands? | Zero-Install Browser Mode? | Auto Fix Patch? |
| :--- | :---: | :---: | :---: | :---: |
| **`readme-doctor`** | **No** | **Yes (Static + AI Sandbox)** | **Yes (GitHub Pages)** | **Yes (`readme-fix.patch`)** |
| `runme` / `mdsh` | Often (code block metadata) | Runs blocks, breaks on OS branches / placeholders | No | No |
| `doctest` / `cargo test --doc` | Language-specific only | Tests code snippets, not full setup instructions | No | No |
| Manual GitHub Actions CI | Must maintain separate YAML | Only checks what you remember to script | No | No |

---

## FAQ

**How do I test if my GitHub README works for new users?**
Paste your `owner/repo` into [jaychouya.github.io/readme-doctor](https://jaychouya.github.io/readme-doctor/) for an instant static health score, or run `readme-doctor owner/repo --mode ai --sandbox docker` to execute every quickstart step inside a clean Linux container and measure real Time-to-First-Value (TTFV).

**Can I use `readme-doctor` without Docker or an OpenAI API key?**
Yes. Both the browser web app and `readme-doctor . --mode static` run with zero Docker, zero API keys, and zero third-party Python dependencies.

**Which LLM providers are supported in AI execution mode?**
Any OpenAI-compatible API works out of the box via `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `README_DOCTOR_MODEL` — including OpenAI, DeepSeek, Gemini (OpenAI-compat), OpenRouter, and local Ollama.

## Run Tests

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
