import os
import json
from typing import Annotated
from langchain.agents import create_agent
from langchain.agents.middleware import wrap_tool_call
from langchain_openai import ChatOpenAI
from langgraph.graph import MessagesState
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage, ToolMessage
from coze_coding_utils.runtime_ctx.context import default_headers
from storage.memory.memory_saver import get_memory_saver

from tools.resume_parser import parse_resume
from tools.jd_parser import parse_jd
from tools.match_pipeline import run_match_pipeline
from tools.profile_manager import get_profile, update_profile
from tools.strategy_manager import set_strategy, get_strategy
from tools.resume_generator import generate_resume_version
from tools.application_manager import save_application, query_applications, update_application_status
from tools.feedback_dashboard import submit_feedback, get_application_dashboard
from tools.job_search import search_jobs
from tools.eval_dashboard import record_evaluation, get_eval_dashboard

LLM_CONFIG = "config/agent_llm_config.json"
MAX_MESSAGES = 40


def _windowed_messages(old, new):
    """滑动窗口: 只保留最近 MAX_MESSAGES 条消息"""
    return add_messages(old, new)[-MAX_MESSAGES:]  # type: ignore


class AgentState(MessagesState):
    messages: Annotated[list[AnyMessage], _windowed_messages]


@wrap_tool_call
def handle_tool_errors(request, handler):
    try:
        return handler(request)
    except Exception as e:
        return ToolMessage(
            content=f"工具执行出错，请检查输入参数后重试: ({str(e)})",
            tool_call_id=request.tool_call["id"]
        )


def build_agent(ctx=None):
    workspace_path = os.getenv("COZE_WORKSPACE_PATH", "/workspace/projects")
    config_path = os.path.join(workspace_path, LLM_CONFIG)

    with open(config_path, 'r', encoding='utf-8') as f:
        cfg = json.load(f)

    api_key = os.getenv("COZE_WORKLOAD_IDENTITY_API_KEY")
    base_url = os.getenv("COZE_INTEGRATION_MODEL_BASE_URL")

    llm = ChatOpenAI(
        model=cfg['config'].get("model"),
        api_key=api_key,
        base_url=base_url,
        temperature=cfg['config'].get('temperature', 0.7),
        streaming=True,
        timeout=cfg['config'].get('timeout', 600),
        extra_body={
            "thinking": {
                "type": cfg['config'].get('thinking', 'disabled')
            }
        },
        default_headers=default_headers(ctx) if ctx else {}
    )

    all_tools = [
        # 输入解析层
        parse_resume, parse_jd,
        # 用户画像管理
        get_profile, update_profile,
        # 求职策略
        set_strategy, get_strategy,
        # 核心匹配管线
        run_match_pipeline,
        # 简历版本生成
        generate_resume_version,
        # 投递管理
        save_application, query_applications, update_application_status,
        # 反馈与看板
        submit_feedback, get_application_dashboard,
        # 全网搜索
        search_jobs,
        # 评测后台
        record_evaluation, get_eval_dashboard,
    ]

    return create_agent(
        model=llm,
        system_prompt=cfg.get("sp"),
        tools=all_tools,
        middleware=[handle_tool_errors],
        checkpointer=get_memory_saver(),
        state_schema=AgentState,
    )
