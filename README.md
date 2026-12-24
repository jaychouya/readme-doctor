<p align="center">
  <img src="docs/banner.svg" alt="readme-doctor — Run your README.md on every PR" width="100%" />
</p>

<p align="center">
  <strong>English</strong> · <a href="README_CN.md">简体中文</a>
</p>

<p align="center">
  <a href="action.yml"><img src="https://img.shields.io/badge/GitHub%20Action-ready-10b981?style=flat-square" alt="GitHub Action"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.12%2B-18181b?style=flat-square" alt="Python 3.12+"></a>
  <a href="#cli-usage"><img src="https://img.shields.io/badge/dependencies-zero-18181b?style=flat-square" alt="Zero Dependencies"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181b?style=flat-square" alt="MIT License"></a>
</p>

**CI tests your code. `readme-doctor` tests whether a newcomer can actually follow your `README.md`.**

Most open-source projects lose first-time users on Step 1 of their README (missing prerequisites, outdated flags, undocumented env vars). Maintainers never notice because their own machines have cached packages and global tools.

`readme-doctor` runs an AI newcomer simulator inside **GitHub's free clean Ubuntu runner** (or local Docker) on every PR, executes your actual quickstart commands with deterministic exit-code guardrails, and posts the exact failing step + a ready-to-apply `readme-fix.patch` right on your Pull Request.

---

## Add to Your Repo in 30 Seconds (GitHub Action)

No Docker setup required — GitHub Actions already gives you a fresh, disposable Ubuntu VM on every run.

Create `.github/workflows/readme-doctor.yml`:

```yaml
name: README Doctor
on:
  pull_request:
    paths: ["README.md", "pyproject.toml", "package.json"]

permissions:
  contents: read
  pull-requests: write

jobs:
  verify-readme:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: jaychouya/readme-doctor@main
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          # Works with DeepSeek, Gemini (OpenAI-compat), OpenRouter, etc.:
          # OPENAI_BASE_URL: https://api.deepseek.com/v1
        with:
          model: gpt-4o-mini
```

### What It Posts on Your PR

> ### ❌ README Doctor: `FAIL` (18.4s)
>
> Fails on quickstart step 2 because `pnpm` is required but never mentioned.
>
> **Root cause:** `pnpm install` exited with 127 (command not found).
> **Missing prerequisites:** `pnpm`, `Node.js >= 20`
>
> | # | Action | Exit | Time | Command |
> | :---: | :--- | :---: | :---: | :--- |
> | 1 | `run_command` | `0` | 1.2s | `node -v` |
> | 2 | `run_command` | `127` | 0.1s | `pnpm install` |
>
> *(Includes collapsible `readme-fix.patch` diff and native GitHub Job Summary.)*

---

## Why It Doesn't Break Like Regex README Runners

| Tool | Requires README Annotations? | Handles OS Branches, Servers & Placeholders? | Deterministic Exit-Code Guardrail? | Auto `readme-fix.patch`? |
| :--- | :---: | :---: | :---: | :---: |
| **`readme-doctor`** | **No** | **Yes (AI Agent + Port Probe + `NEEDS_SECRET`)** | **Yes (blocks hallucinated `PASS`)** | **Yes** |
| `runme` / `mdsh` | Often | Breaks on multi-OS blocks, `npm run dev`, or `API_KEY=xxx` | N/A | No |
| `doctest` / `cargo test --doc` | Language-specific | Only tests code snippets, not full setup instructions | Yes | No |
| Manual CI script | Must maintain duplicate YAML | Only checks what you remember to script | Yes | No |

---

## CLI Usage (Zero Third-Party Dependencies)

Requires **Python 3.12+**:

```bash
pip install -e .

# Live AI verification in a clean Docker container (recommended locally)
export OPENAI_API_KEY="your-key"
readme-doctor owner/repo --mode ai --sandbox docker

# Batch-audit multiple repos and generate leaderboard.md
readme-doctor --batch repos.txt --out ./audit-results
```

<details>
<summary>More CLI options (DeepSeek/Ollama, static lint without API key, Windows PowerShell)</summary>

```bash
# Any OpenAI-compatible provider
export OPENAI_BASE_URL="https://api.deepseek.com/v1"
export README_DOCTOR_MODEL="deepseek-chat"
readme-doctor owner/repo --mode ai --sandbox docker

# Fast zero-key static lint only
readme-doctor . --mode static
```

```powershell
# Windows PowerShell without installing
$env:PYTHONPATH = "src"
python -m readme_doctor . --mode static
```

</details>

---

## FAQ

**How do I test if my GitHub README works for new users?**
Add `uses: jaychouya/readme-doctor@main` to a GitHub Actions workflow. On every PR, it executes your README's quickstart commands on a fresh `ubuntu-latest` VM and comments with any broken step and a `readme-fix.patch`.

**Does it prevent AI hallucinations?**
Yes. A deterministic guardrail in `doctor.py` blocks the LLM from reporting `PASS` if zero commands ran or if the last executed command returned a non-zero exit code.

**Which LLM providers are supported?**
Any OpenAI-compatible `/v1/chat/completions` endpoint via `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `README_DOCTOR_MODEL` (OpenAI, DeepSeek, Gemini OpenAI-compat, OpenRouter, Ollama).

## Run Tests

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
