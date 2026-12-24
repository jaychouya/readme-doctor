<p align="center">
  <img src="docs/banner.svg" alt="readme-doctor — 每次 PR 自动实跑验证你的 README.md" width="100%" />
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="action.yml"><img src="https://img.shields.io/badge/GitHub%20Action-开箱即用-10b981?style=flat-square" alt="GitHub Action"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.12%2B-18181b?style=flat-square" alt="Python 3.12+"></a>
  <a href="#cli-本地用法"><img src="https://img.shields.io/badge/第三方依赖-0-18181b?style=flat-square" alt="零依赖"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181b?style=flat-square" alt="MIT License"></a>
</p>

**CI 测的是代码，但没人测“新用户照着你的 `README.md` 能不能跑通”。**

开源项目最常见的流失原因，是新人按文档敲第一行命令就报错（漏写前置工具、参数过期、隐含环境变量）。维护者自己电脑里有各种全局环境和缓存，根本意识不到文档已经失效。

`readme-doctor` 是一个 **5 行接入的 GitHub Action + 零依赖 Python CLI**：每次 PR 时直接在 **GitHub 免费提供的干净 Ubuntu 虚拟机**里，用 AI 模拟真实新人从零执行你的 README 命令（带确定性退出码护栏防幻觉），跑不通直接在 PR 下评论报错步骤并附上可直接合并的 `readme-fix.patch`。

---

## 30 秒接入你的仓库（GitHub Action）

无需自己装 Docker——GitHub Actions 每次运行天然提供一台全新的空白 Ubuntu 虚拟机。

新建 `.github/workflows/readme-doctor.yml`：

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
          # 支持 DeepSeek / Gemini 兼容层 / OpenRouter 等任意 OpenAI 兼容接口：
          # OPENAI_BASE_URL: https://api.deepseek.com/v1
        with:
          model: gpt-4o-mini
```

### PR 评论区自动输出效果

> ### ❌ README Doctor: `FAIL` (18.4s)
>
> 快速上手第 2 步失败：命令需要 `pnpm`，但 README 正文从未说明安装方式。
>
> **根因：** `pnpm install` 退出码 127（command not found）。
> **缺失前置环境：** `pnpm`、`Node.js >= 20`
>
> | # | 动作 | 退出码 | 耗时 | 命令 |
> | :---: | :--- | :---: | :---: | :--- |
> | 1 | `run_command` | `0` | 1.2s | `node -v` |
> | 2 | `run_command` | `127` | 0.1s | `pnpm install` |
>
> *（自动附带折叠的 `readme-fix.patch` 修复 diff，并同步写入 GitHub Actions Job Summary。）*

---

## 为什么不像传统正则工具那样动不动误报？

| 工具 | 需要改造 README 吗？ | 能处理多系统分支、阻塞服务、密钥占位符？ | 确定性退出码防幻觉？ | 自动生成 `readme-fix.patch`？ |
| :--- | :---: | :---: | :---: | :---: |
| **`readme-doctor`** | **不需要** | **支持（AI 理解 + 后台端口探测 + `NEEDS_SECRET`）** | **支持（禁止错误命令报 `PASS`）** | **支持** |
| `runme` / `mdsh` | 通常需要加标记 | 遇到 `npm run dev` 或 `API_KEY=xxx` 极易卡死或误报 | 无 | 不支持 |
| `doctest` / `cargo test --doc` | 仅限单语言 | 只测代码片段，不测完整安装流程 | 支持 | 不支持 |
| 手写 CI 脚本 | 需重复维护 YAML | 只能测你提前写死的步骤 | 支持 | 不支持 |

---

## CLI 本地用法（零第三方依赖）

仅需 **Python 3.12+**：

```bash
pip install -e .

# 在本机干净 Docker 容器内真实执行体检并生成修复补丁
export OPENAI_API_KEY="你的Key"
readme-doctor owner/repo --mode ai --sandbox docker

# 批量体检多个仓库并生成 leaderboard.md 榜单
readme-doctor --batch repos.txt --out ./audit-results
```

<details>
<summary>更多用法（DeepSeek/Ollama、无 Key 快速静态检查、Windows PowerShell）</summary>

```bash
# 切换 DeepSeek / OpenRouter / 本地 Ollama
export OPENAI_BASE_URL="https://api.deepseek.com/v1"
export README_DOCTOR_MODEL="deepseek-chat"
readme-doctor owner/repo --mode ai --sandbox docker

# 无 API Key 快速静态检查
readme-doctor . --mode static
```

```powershell
# Windows PowerShell 免安装运行
$env:PYTHONPATH = "src"
python -m readme_doctor . --mode static
```

</details>

---

## 常见问题（FAQ）

**如何防开源项目 README 过期，确保新人第一步就能跑通？**
在仓库里加上 `uses: jaychouya/readme-doctor@main` 的 GitHub Actions 工作流即可。每次提 PR 修改文档或依赖时，它会自动在空白 `ubuntu-latest` 虚拟机里真跑一遍，跑不通就直接在 PR 里贴出报错步骤和修复补丁。

**AI 会不会胡说八道（明明报错却说通过）？**
不会。核心引擎 `doctor.py` 内置确定性护栏：只要没有执行过命令，或最后一条命令返回非零退出码，代码会强制拦截 AI 的 `PASS` 结论。

**支持哪些大模型？**
所有 OpenAI 兼容接口均开箱即用（通过 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`README_DOCTOR_MODEL` 配置），包括 OpenAI、DeepSeek、Gemini 兼容接口、OpenRouter 和本地 Ollama。

## 运行测试

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
