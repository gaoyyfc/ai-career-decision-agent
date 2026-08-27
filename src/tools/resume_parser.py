"""简历解析工具（输入解析层）：将用户简历文本转换为结构化的 Candidate Profile 并保存到数据库。
包含：基本信息、教育背景、技能、工作经历、项目经历、偏好（地点/薪资/行业）。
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

RESUME_PARSE_PROMPT = """你是一个专业的简历解析助手。你的任务是将用户提供的简历文本解析为结构化的 JSON 数据。

请严格按照以下 JSON 格式输出，不要添加任何额外说明文字：
{
    "name": "候选人姓名",
    "email": "邮箱地址（如无则为空字符串）",
    "phone": "电话号码（如无则为空字符串）",
    "education": [
        {
            "school": "学校名称",
            "degree": "学位（如本科/硕士/博士）",
            "major": "专业",
            "start_year": "起始年份",
            "end_year": "结束年份"
        }
    ],
    "skills": ["技能1", "技能2", "技能3"],
    "work_experience": [
        {
            "company": "公司名称",
            "position": "职位名称",
            "start_date": "起始日期（格式YYYY.MM）",
            "end_date": "结束日期（格式YYYY.MM或至今）",
            "description": "工作内容描述"
        }
    ],
    "projects": [
        {
            "name": "项目名称",
            "role": "担任角色",
            "description": "项目描述",
            "technologies": ["技术1", "技术2"],
            "achievements": "项目成果"
        }
    ],
    "certifications": ["证书1", "证书2"],
    "summary": "个人简介/自我评价",
    "work_years": 3,
    "location_pref": "期望工作城市（如 北京/上海/远程，如无则为空字符串）",
    "salary_pref_min": 0,
    "salary_pref_max": 0,
    "industry_pref": "期望行业（如 互联网/金融/AI，如无则为空字符串）"
}

注意：
1. 如果某个字段在简历中未提及，使用空字符串或空数组
2. 技能需要尽量完整提取，包括编程语言、框架、工具、软技能等
3. 工作经历和项目经历按时间倒序排列
4. work_years：根据工作经历计算总工作年限（整数），如无工作经历则为0
5. location_pref/salary_pref_min/salary_pref_max/industry_pref：从简历中提取候选人的求职偏好，如无明确信息则为空字符串或0
6. 薪资单位统一为月薪（K/月），如年薪则除以12
7. 确保输出是合法的 JSON 格式"""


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


def _parse_resume_with_llm(resume_text: str) -> dict:
    """调用 LLM 解析简历文本，返回结构化数据。"""
    ctx = log_request_context.get() or new_context(method="parse_resume")
    client = LLMClient(ctx=ctx)

    messages = [
        SystemMessage(content=RESUME_PARSE_PROMPT),
        HumanMessage(content=f"请解析以下简历内容：\n\n{resume_text}")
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


def _save_profile_to_db(profile: dict) -> int:
    """将解析后的候选人资料保存到数据库，返回记录 ID。"""
    session = get_session()
    try:
        from sqlalchemy import text
        result = session.execute(
            text("""
                INSERT INTO candidate_profiles 
                (name, email, phone, education, skills, work_experience, projects, certifications, summary, raw_resume_text,
                 location_pref, salary_pref_min, salary_pref_max, industry_pref, work_years)
                VALUES (:name, :email, :phone, :education, :skills, :work_experience, :projects, :certifications, :summary, :raw_resume_text,
                        :location_pref, :salary_pref_min, :salary_pref_max, :industry_pref, :work_years)
                RETURNING id
            """),
            {
                "name": profile.get("name", "未知"),
                "email": profile.get("email", ""),
                "phone": profile.get("phone", ""),
                "education": json.dumps(profile.get("education", []), ensure_ascii=False),
                "skills": json.dumps(profile.get("skills", []), ensure_ascii=False),
                "work_experience": json.dumps(profile.get("work_experience", []), ensure_ascii=False),
                "projects": json.dumps(profile.get("projects", []), ensure_ascii=False),
                "certifications": json.dumps(profile.get("certifications", []), ensure_ascii=False),
                "summary": profile.get("summary", ""),
                "raw_resume_text": profile.get("_raw_text", ""),
                "location_pref": profile.get("location_pref", ""),
                "salary_pref_min": profile.get("salary_pref_min", 0),
                "salary_pref_max": profile.get("salary_pref_max", 0),
                "industry_pref": profile.get("industry_pref", ""),
                "work_years": profile.get("work_years", 0),
            }
        )
        record_id = result.fetchone()[0]
        session.commit()
        return record_id
    except Exception as e:
        session.rollback()
        logger.error(f"保存候选人资料失败: {e}")
        raise
    finally:
        session.close()


@tool
def parse_resume(resume_text: str) -> str:
    """解析用户简历文本，提取结构化信息（教育背景、技能、工作经历、项目经历、求职偏好等），并保存到数据库。
    
    参数:
        resume_text: 用户提供的简历原始文本内容
    
    返回:
        解析后的结构化候选人资料 JSON 及数据库记录 ID
    """
    if not resume_text or not resume_text.strip():
        return json.dumps({"error": "简历文本不能为空"}, ensure_ascii=False)

    try:
        # 1. 调用 LLM 解析简历
        profile = _parse_resume_with_llm(resume_text)
        profile["_raw_text"] = resume_text[:5000]

        # 2. 保存到数据库
        record_id = _save_profile_to_db(profile)
        profile["profile_id"] = record_id

        # 3. 返回结果
        result = {
            "status": "success",
            "profile_id": record_id,
            "candidate_name": profile.get("name", "未知"),
            "work_years": profile.get("work_years", 0),
            "education_count": len(profile.get("education", [])),
            "skills_count": len(profile.get("skills", [])),
            "work_experience_count": len(profile.get("work_experience", [])),
            "projects_count": len(profile.get("projects", [])),
            "preferences": {
                "location": profile.get("location_pref", ""),
                "salary_min": profile.get("salary_pref_min", 0),
                "salary_max": profile.get("salary_pref_max", 0),
                "industry": profile.get("industry_pref", ""),
            },
            "profile": profile
        }
        return json.dumps(result, ensure_ascii=False, indent=2)

    except json.JSONDecodeError as e:
        logger.error(f"LLM 返回内容无法解析为 JSON: {e}")
        return json.dumps({"error": f"简历解析结果格式异常，请重试: {str(e)}"}, ensure_ascii=False)
    except Exception as e:
        logger.error(f"简历解析失败: {e}")
        return json.dumps({"error": f"简历解析失败: {str(e)}"}, ensure_ascii=False)
