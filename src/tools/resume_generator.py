"""简历版本生成工具：针对特定岗位生成定制简历版本（只优化表达，不虚构经历）。"""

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


def _extract_json(content) -> str:
    if isinstance(content, list):
        text_parts = [item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text"]
        content = " ".join(text_parts)
    content = content.strip()
    if content.startswith("```"):
        lines = content.split("\n")
        json_lines, in_block = [], False
        for line in lines:
            if line.strip().startswith("```") and not in_block:
                in_block = True; continue
            elif line.strip().startswith("```") and in_block:
                break
            elif in_block:
                json_lines.append(line)
        content = "\n".join(json_lines)
    return content


def _get_candidate(profile_id: int) -> dict:
    session = get_session()
    try:
        result = session.execute(text("SELECT * FROM candidate_profiles WHERE id = :id"), {"id": profile_id})
        row = result.fetchone()
        if not row:
            return {}
        profile = dict(zip(result.keys(), row))
        for f in ["education", "skills", "work_experience", "projects", "certifications"]:
            if isinstance(profile.get(f), str):
                profile[f] = json.loads(profile[f])
        return profile
    except Exception as e:
        logger.error(f"获取候选人资料失败: {e}")
        return {}
    finally:
        session.close()


def _get_job(jd_id: int) -> dict:
    session = get_session()
    try:
        result = session.execute(text("SELECT * FROM job_profiles WHERE id = :id"), {"id": jd_id})
        row = result.fetchone()
        if not row:
            return {}
        job = dict(zip(result.keys(), row))
        for f in ["responsibilities", "required_skills", "preferred_skills"]:
            if isinstance(job.get(f), str):
                job[f] = json.loads(job[f])
        return job
    except Exception as e:
        logger.error(f"获取 JD 资料失败: {e}")
        return {}
    finally:
        session.close()


RESUME_GENERATE_PROMPT = """你是一个简历定制专家。你的任务是基于候选人的原始简历和目标岗位 JD，生成一份针对该岗位优化的简历版本。

【最高约束 - 禁止虚构】
- 绝对不能虚构任何经历、技能或成果
- 只能调整已有内容的表达方式、排列顺序和侧重点
- 每一条修改都必须能在原始简历中找到依据

【优化策略】
1. 技能排序：将 JD 要求的技能排在前面
2. 措辞调整：使用 JD 中的关键词重新描述已有经历
3. 重点突出：将与目标岗位最相关的项目/经历放在显眼位置
4. 量化强化：如果原始简历中有数据，保留并突出

请严格按照以下 JSON 格式输出：
{
    "target_position": "目标岗位名称",
    "optimized_skills": ["按JD相关性排序的技能列表"],
    "optimized_work_experience": [
        {
            "company": "公司",
            "position": "职位",
            "start_date": "起始",
            "end_date": "结束",
            "description": "优化后的工作描述"
        }
    ],
    "optimized_projects": [
        {
            "name": "项目名",
            "role": "角色",
            "description": "优化后的项目描述",
            "technologies": ["技术栈"],
            "achievements": "成果"
        }
    ],
    "optimized_summary": "针对目标岗位优化的个人简介",
    "change_log": [
        {
            "section": "修改的模块",
            "original": "原始内容",
            "modified": "修改后内容",
            "reason": "修改原因（引用JD中的具体要求）"
        }
    ],
    "integrity_note": "声明所有修改均基于原始简历内容，未虚构任何经历"
}"""


@tool
def generate_resume_version(profile_id: int, jd_id: int) -> str:
    """针对特定岗位生成定制简历版本。只优化表达，不虚构经历。
    生成结果包含：优化后的简历内容 + 修改日志（before/after + 原因）。
    
    参数:
        profile_id: 候选人资料 ID
        jd_id: 目标岗位 JD ID
    
    返回:
        定制简历版本 JSON，包含优化后的简历内容和修改日志
    """
    try:
        candidate = _get_candidate(profile_id)
        if not candidate:
            return json.dumps({"error": f"未找到 ID 为 {profile_id} 的候选人资料"}, ensure_ascii=False)

        job = _get_job(jd_id)
        if not job:
            return json.dumps({"error": f"未找到 ID 为 {jd_id} 的 JD 资料"}, ensure_ascii=False)

        ctx = log_request_context.get() or new_context(method="generate_resume")
        client = LLMClient(ctx=ctx)

        original_resume = json.dumps({
            "skills": candidate.get("skills", []),
            "work_experience": candidate.get("work_experience", []),
            "projects": candidate.get("projects", []),
            "summary": candidate.get("summary", ""),
        }, ensure_ascii=False)

        jd_requirements = json.dumps({
            "position_title": job.get("position_title", ""),
            "required_skills": job.get("required_skills", []),
            "preferred_skills": job.get("preferred_skills", []),
            "responsibilities": job.get("responsibilities", []),
        }, ensure_ascii=False)

        messages = [
            SystemMessage(content=RESUME_GENERATE_PROMPT),
            HumanMessage(content=f"【原始简历】\n{original_resume}\n\n【目标岗位 JD】\n{jd_requirements}")
        ]

        response = client.invoke(
            messages=messages,
            model="doubao-seed-2-0-pro-260215",
            temperature=0.2,
            max_completion_tokens=8000
        )

        content = _extract_json(response.content)
        resume_version = json.loads(content)

        # 保存到数据库
        session = get_session()
        try:
            result = session.execute(
                text("""
                    INSERT INTO resume_versions (candidate_id, jd_id, target_position, resume_content, change_reasons)
                    VALUES (:cid, :jid, :tp, :rc, :cr)
                    RETURNING id
                """),
                {
                    "cid": profile_id,
                    "jid": jd_id,
                    "tp": resume_version.get("target_position", job.get("position_title", "")),
                    "rc": json.dumps(resume_version, ensure_ascii=False),
                    "cr": json.dumps(resume_version.get("change_log", []), ensure_ascii=False),
                }
            )
            version_id = result.fetchone()[0]
            session.commit()
        finally:
            session.close()

        return json.dumps({
            "status": "success",
            "version_id": version_id,
            "profile_id": profile_id,
            "jd_id": jd_id,
            "target_position": resume_version.get("target_position", ""),
            "resume_version": resume_version,
        }, ensure_ascii=False, indent=2)

    except json.JSONDecodeError as e:
        logger.error(f"LLM 返回内容无法解析为 JSON: {e}")
        return json.dumps({"error": f"简历生成结果格式异常: {str(e)}"}, ensure_ascii=False)
    except Exception as e:
        logger.error(f"简历版本生成失败: {e}")
        return json.dumps({"error": f"简历版本生成失败: {str(e)}"}, ensure_ascii=False)
