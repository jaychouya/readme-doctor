<p align="center">
  <img src="docs/banner.svg" alt="readme-doctor — Interactive README Health Report" width="100%" />
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.12%2B-18181b?style=flat-square" alt="Python 3.12+"></a>
  <a href="#quickstart"><img src="https://img.shields.io/badge/dependencies-zero-10b981?style=flat-square" alt="Zero Dependencies"></a>
  <a href="docs/index.html"><img src="https://img.shields.io/badge/web%20app-zero%20backend-18181b?style=flat-square" alt="Zero Backend Web App"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181b?style=flat-square" alt="MIT License"></a>
</p>

**Turn any `README.md` into an interactive quickstart checklist, health score, and shareable report — in your browser, CLI, or GitHub Actions.**

Most open-source projects lose newcomers on Step 1 of their README (missing prerequisites, hardcoded paths, stale commands). `readme-doctor` catches those traps in **0.1s with zero setup**, and scales up to **live AI sandbox execution + auto `readme-fix.patch`** when you want real runtime verification.

---

## Try It in 3 Seconds (Zero Install)

1. **In Browser (GitHub Pages)**: Open the live web app at **[jaychouya.github.io/readme-doctor](https://jaychouya.github.io/readme-doctor/)** — paste any `owner/repo` (or share `?repo=owner/repo`) to get an instant interactive checklist, health score, PNG share card, and Shields.io badge with **zero Docker and zero API keys**.
2. **In Terminal (Zero Dependencies)**:

```bash
PYTHONPATH=src python -m readme_doctor .
```

3. **In GitHub Actions (5-Line CI Check)**:

```yaml
- uses: jaychouya/readme-doctor@main
  with:
    mode: static # switch to 'ai' + OPENAI_API_KEY for live execution on this clean runner
```

---

## 5-Second Demo

```text
$ readme-doctor acme/awesome-cli
============================================================
README Doctor Report  |  Status: FAIL  |  TTFV: 18.4s
============================================================
Target  : acme/awesome-cli
Mode    : docker (ubuntu:24.04)
Engine  : gpt-4o-mini
Summary : Fails on quickstart step 2 because `pnpm` is required but never mentioned.
Cause   : `pnpm install` exited with 127 (command not found).
Missing : pnpm >= 9, Node.js >= 20

Executed Steps (2):
  1. [run_command] exit=0   (1.2s) node -v
  2. [run_command] exit=127 (0.1s) pnpm install

Fix Patch   : ./readme-doctor-output/readme-fix.patch
HTML Report : ./readme-doctor-output/readme-doctor-report.html
```

---

## Progressive 3-Tier Modes (No Docker Required to Start)

| Mode | Command | Docker? | API Key? | Best For |
| :--- | :--- | :---: | :---: | :--- |
| **1. Browser / Static CLI** | `readme-doctor . --mode static` (or open `docs/index.html`) | No | No | Instant interactive checklist, 0–100 score, missing-prereq & hardcoded-path lint |
| **2. Local Temp Sandbox + AI** | `readme-doctor . --mode ai --sandbox local` | No | Yes | Fast live execution in a stripped-env temp copy + TTFV + `readme-fix.patch` |
| **3. Clean Docker / GitHub Actions + AI** | `readme-doctor owner/repo --mode ai --sandbox docker` | Yes (or CI) | Yes | Highest-fidelity clean OS verification with hard resource limits & deterministic guardrails |

---

## Quickstart

**Minimum Requirement**: Python 3.12+ (zero third-party runtime dependencies).

```bash
# Install locally (optional)
pip install -e .

# Zero-config interactive visual report (no Docker, no API key)
readme-doctor owner/repo --mode static

# Upgrade to live AI execution (works with OpenAI, DeepSeek, Gemini, OpenRouter, Ollama)
export OPENAI_API_KEY="your-key"
readme-doctor owner/repo --mode ai --sandbox docker

# Batch-audit multiple repos and generate a publish-ready leaderboard.md
readme-doctor --batch repos.txt --out ./trending-audit
```

Windows PowerShell (no install needed):

```powershell
$env:PYTHONPATH = "src"
python -m readme_doctor . --mode static
```

## Run Tests

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
