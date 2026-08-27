"""岗位匹配工具：解析 JD，与候选人 Profile 进行匹配分析，生成匹配度评分和建议。"""

import json
import logging
from langchain.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage
from coze_coding_dev_sdk import LLMClient
from coze_coding_utils.runtime_ctx.context import new_context
from coze_coding_utils.log.write_log import request_context as log_request_context
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)

JOB_MATCH_PROMPT = """你是一个资深的招聘顾问和岗位匹配分析专家。你的任务是根据候选人资料和岗位 JD 进行匹配度分析。

请严格按照以下 JSON 格式输出分析结果，不要添加任何额外说明文字：
{
    "match_score": 75,
    "match_level": "中等匹配",
    "hard_requirements": {
        "met": ["已满足的硬性要求1", "已满足的硬性要求2"],
        "unmet": ["未满足的硬性要求1"]
    },
    "skill_match": {
        "matched": ["匹配的技能1", "匹配的技能2"],
        "missing": ["缺少的技能1", "缺少的技能2"],
        "related": ["相关但非精确匹配的技能1"]
    },
    "strengths": [
        "优势1：基于候选人真实经历的描述",
        "优势2：基于候选人真实经历的描述"
    ],
    "gaps": [
        "缺口1：基于JD要求与候选人实际差距的描述",
        "缺口2：基于JD要求与候选人实际差距的描述"
    ],
    "resume_suggestions": [
        {
            "category": "工作经历",
            "suggestion": "具体修改建议",
            "evidence": "基于候选人简历中的具体经历",
            "priority": "high"
        },
        {
            "category": "技能描述",
            "suggestion": "具体修改建议",
            "evidence": "基于候选人简历中的具体经历",
            "priority": "medium"
        }
    ],
    "overall_assessment": "综合评价，2-3句话总结候选人与该岗位的匹配情况"
}

重要规则：
1. match_score 范围 0-100，基于硬性要求满足度(40%)、技能匹配度(35%)、经历相关度(25%)综合计算
2. match_level 分为：高度匹配(>=80)、中等匹配(60-79)、低度匹配(40-59)、不匹配(<40)
3. 所有优势和缺口必须基于候选人简历中的真实经历，禁止编造
4. 简历修改建议必须有"evidence"字段，引用候选人简历中的具体内容作为支撑
5. priority 分为 high/medium/low
6. 如果候选人缺少某项技能但有相关经验，放在 related 中"""


def _get_candidate_profile(profile_id: int) -> dict:
    """从数据库获取候选人资料。"""
    session = get_session()
    try:
        result = session.execute(
            text("SELECT * FROM candidate_profiles WHERE id = :id"),
            {"id": profile_id}
        )
        row = result.fetchone()
        if not row:
            return {}

        columns = result.keys()
        profile = dict(zip(columns, row))

        # 解析 JSONB 字段
        for field in ["education", "skills", "work_experience", "projects", "certifications"]:
            if isinstance(profile.get(field), str):
                profile[field] = json.loads(profile[field])

        return profile
    except Exception as e:
        logger.error(f"获取候选人资料失败: {e}")
        return {}
    finally:
        session.close()


def _match_job_with_llm(profile: dict, jd_text: str) -> dict:
    """调用 LLM 进行岗位匹配分析。"""
    ctx = log_request_context.get() or new_context(method="match_job")
    client = LLMClient(ctx=ctx)

    profile_summary = f"""
候选人姓名：{profile.get('name', '未知')}
教育背景：{json.dumps(profile.get('education', []), ensure_ascii=False)}
技能列表：{json.dumps(profile.get('skills', []), ensure_ascii=False)}
工作经历：{json.dumps(profile.get('work_experience', []), ensure_ascii=False)}
项目经历：{json.dumps(profile.get('projects', []), ensure_ascii=False)}
证书：{json.dumps(profile.get('certifications', []), ensure_ascii=False)}
个人简介：{profile.get('summary', '')}
"""

    messages = [
        SystemMessage(content=JOB_MATCH_PROMPT),
        HumanMessage(content=f"请分析以下候选人与岗位的匹配度：\n\n【候选人资料】\n{profile_summary}\n\n【岗位 JD】\n{jd_text}")
    ]

    response = client.invoke(
        messages=messages,
        model="doubao-seed-2-0-pro-260215",
        temperature=0.1,
        max_completion_tokens=8000
    )

    content = response.content
    if isinstance(content, list):
        text_parts = [item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text"]
        content = " ".join(text_parts)

    content = content.strip()
    if content.startswith("```"):
        lines = content.split("\n")
        json_lines = []
        in_block = False
        for line in lines:
            if line.strip().startswith("```") and not in_block:
                in_block = True
                continue
            elif line.strip().startswith("```") and in_block:
                break
            elif in_block:
                json_lines.append(line)
        content = "\n".join(json_lines)

    return json.loads(content)


@tool
def match_job(profile_id: int, jd_text: str) -> str:
    """分析候选人与目标岗位的匹配度，生成匹配评分、优势/缺口分析及简历优化建议。
    
    参数:
        profile_id: 候选人资料在数据库中的 ID（由 parse_resume 工具返回）
        jd_text: 目标岗位的 JD（职位描述）文本
    
    返回:
        匹配度分析报告，包含评分、优势、缺口、简历修改建议等
    """
    if not jd_text or not jd_text.strip():
        return json.dumps({"error": "JD 文本不能为空"}, ensure_ascii=False)

    try:
        # 1. 获取候选人资料
        profile = _get_candidate_profile(profile_id)
        if not profile:
            return json.dumps({"error": f"未找到 ID 为 {profile_id} 的候选人资料，请先使用 parse_resume 工具解析简历"}, ensure_ascii=False)

        # 2. 调用 LLM 进行匹配分析
        analysis = _match_job_with_llm(profile, jd_text)

        # 3. 构建返回结果
        result = {
            "status": "success",
            "profile_id": profile_id,
            "candidate_name": profile.get("name", "未知"),
            "analysis": analysis
        }
        return json.dumps(result, ensure_ascii=False, indent=2)

    except json.JSONDecodeError as e:
        logger.error(f"LLM 返回内容无法解析为 JSON: {e}")
        return json.dumps({"error": f"匹配分析结果格式异常，请重试: {str(e)}"}, ensure_ascii=False)
    except Exception as e:
        logger.error(f"岗位匹配分析失败: {e}")
        return json.dumps({"error": f"岗位匹配分析失败: {str(e)}"}, ensure_ascii=False)
