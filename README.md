# AI Career Decision Agent

[![CI](https://github.com/gaoyyfc/ai-career-decision-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/gaoyyfc/ai-career-decision-agent/actions/workflows/ci.yml)

面向求职者的 AI 岗位决策工具：解析简历与多个 JD，综合硬条件、技能语义、薪资和地点偏好进行匹配排序，并给出可追溯的优势、差距和简历优化建议。

![AI 求职匹配工作台](docs/images/workspace.png)

## 核心问题

求职者面对大量岗位时，很难快速判断“是否值得投”“差距在哪里”“简历该怎么改”。本项目把零散判断整理为可配置、可解释、可反馈优化的决策流程。

## 产品能力

- 简历与 JD 结构化解析
- 硬条件过滤 + LLM 语义匹配
- 能力、薪资、地点等维度的可配置权重
- 多岗位优先级排序与匹配证据链
- 能力差距分析和针对性简历建议
- 投递状态、用户反馈和评测指标闭环

## 决策流程

```text
简历 / JD 输入
      ↓
候选人画像与岗位画像
      ↓
硬条件过滤 + 多维匹配评分
      ↓
证据链、差距分析与岗位排序
      ↓
定制简历建议 + 投递反馈
```

## 技术栈

- 前端：React 19、TypeScript、Vite、Tailwind CSS、Recharts
- 后端：Python 3.12、FastAPI、Pydantic、SQLAlchemy
- Agent：LangChain、LangGraph、OpenAI-compatible LLM API
- 数据：SQLite（本地开发），支持扩展 PostgreSQL

## 仓库结构

```text
frontend/            求职匹配工作台
src/agents/          Agent 编排与工具注册
src/tools/           JD、简历、匹配、投递和评测工具
src/api/             FastAPI 接口
src/storage/         数据模型与持久化
config/              模型配置模板
scripts/             安装与启动脚本
```

## 本地运行

环境要求：Python 3.12+、Node.js 20+。

```bash
# 后端
cp .env.example .env
python -m venv .venv
pip install -e .
bash scripts/http_run.sh -m http -p 5000

# 前端（新终端）
cd frontend
npm install
npm run dev
```

## 我的工作

独立完成需求拆解、候选人/岗位画像设计、匹配权重与硬条件规则、Agent 工具链、前后端工作台和反馈评测闭环，并通过多轮样例测试减少错误匹配与技能遗漏。

## 项目材料

- [产品案例](docs/product-case-study.md) · [系统架构](docs/architecture.md) · [评测指标](docs/metrics.md) · [面试讲解](docs/interview-guide.md)

## 安全说明

真实 API 密钥、本地数据库、用户简历和运行日志均未纳入仓库。
