<p align="center">
  <img src="docs/banner.svg" alt="readme-doctor — 可交互 README 体检报告" width="100%" />
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="https://jaychouya.github.io/readme-doctor/"><img src="https://img.shields.io/badge/在线体验-免安装网页版-10b981?style=flat-square" alt="在线体验"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.12%2B-18181b?style=flat-square" alt="Python 3.12+"></a>
  <a href="#快速开始"><img src="https://img.shields.io/badge/第三方依赖-0-18181b?style=flat-square" alt="零依赖"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181b?style=flat-square" alt="MIT License"></a>
</p>

**新人照着你的 README 跑第一步，会直接卡死吗？**

开源项目最常见的流失原因，是文档里漏写了前置环境、写死了作者本机路径或命令已经过期。`readme-doctor` 把任意 `README.md` 变成**可交互安装清单、健康评分卡与可复制修复补丁**——支持纯浏览器秒开、本地 CLI 和 GitHub Actions。

---

## 3 秒体验

- **纯浏览器在线体检（推荐，零门槛）**：直接打开 **[jaychouya.github.io/readme-doctor](https://jaychouya.github.io/readme-doctor/)**，输入任意 `owner/repo` 或直接粘贴 README.md，无需 Docker 和 API Key，立即生成按章节分组的可勾选清单、健康分与 PNG 分享卡片（支持中/英切换）。
- **本地 CLI（仅需 Python 3.12+，零第三方依赖）**：

```bash
pip install -e . && readme-doctor .
```

<details>
<summary>更多用法（免安装 PowerShell / AI 沙盒实跑 / 批量榜单 / GitHub Action）</summary>

```powershell
# Windows PowerShell 免安装直接跑
$env:PYTHONPATH = "src"
python -m readme_doctor . --mode static
```

```bash
# 启用 AI + 干净 Docker 容器真实执行，测出首次跑通耗时并生成 readme-fix.patch
export OPENAI_API_KEY="你的Key"
# 支持任意 OpenAI 兼容接口（DeepSeek / Gemini / OpenRouter / Ollama）
# export OPENAI_BASE_URL="https://api.deepseek.com/v1"
# export README_DOCTOR_MODEL="deepseek-chat"
readme-doctor owner/repo --mode ai --sandbox docker

# 批量体检多个仓库，自动生成可直接发布的 leaderboard.md 榜单
readme-doctor --batch repos.txt --out ./trending-audit
```

```yaml
# GitHub Actions（5 行接入 CI）
- uses: jaychouya/readme-doctor@main
  with:
    mode: static # 如需在免费 Ubuntu Runner 上真实执行，改为 ai 并配置 OPENAI_API_KEY
```

</details>

---

## 三档渐进式模式（不必一上来就装 Docker）

| 模式 | 需要 Docker？ | 需要 API Key？ | 解决什么问题 |
| :--- | :---: | :---: | :--- |
| **1. 浏览器 / 静态 CLI** | 不需要 | 不需要 | 0.1 秒生成按章节分组的可交互清单、0–100 健康分，查出漏写前置环境、本机绝对路径、混用包管理器（诚实标注“未实跑”） |
| **2. 本地临时沙盒 + AI** | 不需要 | 需要 | 剥离敏感环境变量后真实执行命令，运行前强制二次安全确认（脚本可加 `--yes`） |
| **3. 干净 Docker / CI + AI** | 需要（或用 CI） | 需要 | 真正空白系统隔离复现 + 确定性退出码防幻觉护栏，产出真实跑通耗时与 `readme-fix.patch` |

---

## 与现有方案对比

| 工具 | 需要改造 README 吗？ | 能查漏写前置环境 / 过期命令？ | 免安装浏览器版？ | 自动生成修复补丁？ |
| :--- | :---: | :---: | :---: | :---: |
| **`readme-doctor`** | **不需要** | **支持（静态 + AI 沙盒）** | **支持（GitHub Pages）** | **支持（`readme-fix.patch`）** |
| `runme` / `mdsh` | 通常需要加标记 | 遇多系统分支/密钥占位符易误报 | 不支持 | 不支持 |
| `doctest` / `cargo test --doc` | 仅限单语言代码块 | 只测函数片段，不测完整安装流程 | 不支持 | 不支持 |
| 手写 GitHub Actions | 需单独维护重复脚本 | 只能测自己提前写死的步骤 | 不支持 | 不支持 |

---

## 常见问题（FAQ）

**如何检测我的开源项目 README 新人能不能跑通？**
打开 [jaychouya.github.io/readme-doctor](https://jaychouya.github.io/readme-doctor/) 输入 `owner/repo` 即可 3 秒静态体检；如需真实模拟新人从零执行，运行 `readme-doctor owner/repo --mode ai --sandbox docker` 即可在干净 Linux 容器内实测跑通耗时并生成修复补丁。

**没有 Docker 或 OpenAI Key 能用吗？**
完全可以。网页版和 `readme-doctor . --mode static` 均不需要 Docker、不需要 API Key、不需要安装任何第三方 Python 依赖包。

**AI 实跑模式支持哪些大模型？**
支持所有 OpenAI 兼容接口（通过 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`README_DOCTOR_MODEL` 配置），包括 OpenAI、DeepSeek、Gemini、OpenRouter 以及本地 Ollama。

## 运行测试

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
