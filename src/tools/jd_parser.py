"""JD 解析工具（输入解析层）：将岗位 JD 文本转换为结构化的 Job Profile 并保存到数据库。
包含：岗位职责、必须技能、加分技能、年限要求、地点、薪资、学历要求等。
"""

import json
import logging
from langchain.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage
from coze_coding_dev_sdk import LLMClient
from coze_coding_utils.runtime_ctx.context import new_context
from coze_coding_utils.log.write_log import request_context as log_request_context
from storage.database.db import get_session

logger = logging.getLogger(__name__)

JD_PARSE_PROMPT = """你是一个专业的岗位描述解析助手。你的任务是将用户提供的 JD（职位描述）文本解析为结构化的 JSON 数据。

请严格按照以下 JSON 格式输出，不要添加任何额外说明文字：
{
    "company_name": "公司名称（如未提及则为空字符串）",
    "position_title": "岗位名称",
    "responsibilities": ["岗位职责1", "岗位职责2"],
    "required_skills": ["必须技能1（JD中明确要求具备的）", "必须技能2"],
    "preferred_skills": ["加分技能1（JD中标注为优先/加分/可选的）", "加分技能2"],
    "min_years": 3,
    "location": "工作地点（如 北京/上海/远程）",
    "salary_min": 0,
    "salary_max": 0,
    "salary_currency": "CNY",
    "education_req": "学历要求（如 本科/硕士/博士/不限，如未提及则为空字符串）",
    "industry": "所属行业（如 互联网/金融/AI，如未提及则为空字符串）"
}

注意：
1. required_skills 只包含 JD 中明确要求/必须具备的技能，关键词如"必须"、"精通"、"要求"、"具备"
2. preferred_skills 只包含 JD 中明确标注为优先/加分/可选的技能，关键词如"优先"、"加分"、"可选"、"nice to have"
3. min_years：最低工作年限要求（整数），如未提及则为0
4. salary_min/salary_max：薪资范围（月薪，单位K），如未提及则为0；如为年薪则除以12
5. 如果某个字段在 JD 中未提及，使用空字符串或空数组或0
6. 确保输出是合法的 JSON 格式"""


def _extract_json_from_llm_response(content) -> str:
    """从 LLM 响应中提取 JSON 字符串。"""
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
    return content


def _parse_jd_with_llm(jd_text: str) -> dict:
    """调用 LLM 解析 JD 文本，返回结构化数据。"""
    ctx = log_request_context.get() or new_context(method="parse_jd")
    client = LLMClient(ctx=ctx)

    messages = [
        SystemMessage(content=JD_PARSE_PROMPT),
        HumanMessage(content=f"请解析以下岗位 JD：\n\n{jd_text}")
    ]

    response = client.invoke(
        messages=messages,
        model="doubao-seed-2-0-pro-260215",
        temperature=0.1,
        max_completion_tokens=8000
    )

    content = _extract_json_from_llm_response(response.content)
    parsed = json.loads(content)
    return parsed


def _save_jd_to_db(jd_profile: dict) -> int:
    """将解析后的 JD 资料保存到数据库，返回记录 ID。"""
    session = get_session()
    try:
        from sqlalchemy import text
        result = session.execute(
            text("""
                INSERT INTO job_profiles 
                (company_name, position_title, responsibilities, required_skills, preferred_skills,
                 min_years, location, salary_min, salary_max, salary_currency, education_req, industry, raw_jd_text)
                VALUES (:company_name, :position_title, :responsibilities, :required_skills, :preferred_skills,
                        :min_years, :location, :salary_min, :salary_max, :salary_currency, :education_req, :industry, :raw_jd_text)
                RETURNING id
            """),
            {
                "company_name": jd_profile.get("company_name", ""),
                "position_title": jd_profile.get("position_title", "未知岗位"),
                "responsibilities": json.dumps(jd_profile.get("responsibilities", []), ensure_ascii=False),
                "required_skills": json.dumps(jd_profile.get("required_skills", []), ensure_ascii=False),
                "preferred_skills": json.dumps(jd_profile.get("preferred_skills", []), ensure_ascii=False),
                "min_years": jd_profile.get("min_years", 0),
                "location": jd_profile.get("location", ""),
                "salary_min": jd_profile.get("salary_min", 0),
                "salary_max": jd_profile.get("salary_max", 0),
                "salary_currency": jd_profile.get("salary_currency", "CNY"),
                "education_req": jd_profile.get("education_req", ""),
                "industry": jd_profile.get("industry", ""),
                "raw_jd_text": jd_profile.get("_raw_text", ""),
            }
        )
        record_id = result.fetchone()[0]
        session.commit()
        return record_id
    except Exception as e:
        session.rollback()
        logger.error(f"保存 JD 资料失败: {e}")
        raise
    finally:
        session.close()


@tool
def parse_jd(jd_text: str) -> str:
    """解析岗位 JD 文本，提取结构化信息（岗位职责、必须技能、加分技能、年限要求、地点、薪资等），并保存到数据库。
    
    参数:
        jd_text: 用户提供的岗位 JD 原始文本
    
    返回:
        解析后的结构化岗位资料 JSON 及数据库记录 ID
    """
    if not jd_text or not jd_text.strip():
        return json.dumps({"error": "JD 文本不能为空"}, ensure_ascii=False)

    try:
        # 1. 调用 LLM 解析 JD
        jd_profile = _parse_jd_with_llm(jd_text)
        jd_profile["_raw_text"] = jd_text[:5000]

        # 2. 保存到数据库
        record_id = _save_jd_to_db(jd_profile)
        jd_profile["jd_id"] = record_id

        # 3. 返回结果
        result = {
            "status": "success",
            "jd_id": record_id,
            "company_name": jd_profile.get("company_name", ""),
            "position_title": jd_profile.get("position_title", "未知岗位"),
            "required_skills_count": len(jd_profile.get("required_skills", [])),
            "preferred_skills_count": len(jd_profile.get("preferred_skills", [])),
            "min_years": jd_profile.get("min_years", 0),
            "location": jd_profile.get("location", ""),
            "salary_range": f"{jd_profile.get('salary_min', 0)}-{jd_profile.get('salary_max', 0)}K",
            "education_req": jd_profile.get("education_req", ""),
            "job_profile": jd_profile
        }
        return json.dumps(result, ensure_ascii=False, indent=2)

    except json.JSONDecodeError as e:
        logger.error(f"LLM 返回内容无法解析为 JSON: {e}")
        return json.dumps({"error": f"JD 解析结果格式异常，请重试: {str(e)}"}, ensure_ascii=False)
    except Exception as e:
        logger.error(f"JD 解析失败: {e}")
        return json.dumps({"error": f"JD 解析失败: {str(e)}"}, ensure_ascii=False)
