"""用户画像管理工具：长期维护 Candidate Profile，支持查询和修改。"""

import json
import logging
from langchain.tools import tool
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)


@tool
def get_profile(profile_id: int) -> str:
    """获取候选人完整画像信息，包括基础信息、技能树、项目经历、行业经历、求职方向、偏好设置等。
    
    参数:
        profile_id: 候选人资料 ID
    
    返回:
        候选人完整画像 JSON
    """
    session = get_session()
    try:
        result = session.execute(
            text("SELECT * FROM candidate_profiles WHERE id = :id"),
            {"id": profile_id}
        )
        row = result.fetchone()
        if not row:
            return json.dumps({"error": f"未找到 ID 为 {profile_id} 的候选人资料"}, ensure_ascii=False)

        profile = dict(zip(result.keys(), row))
        for f in ["education", "skills", "work_experience", "projects", "certifications", "capability_tags", "industry_experience"]:
            if isinstance(profile.get(f), str):
                try:
                    profile[f] = json.loads(profile[f])
                except json.JSONDecodeError:
                    pass
        for f in ["applied_at", "updated_at", "created_at"]:
            if profile.get(f):
                profile[f] = str(profile[f])

        return json.dumps({
            "status": "success",
            "profile": profile
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"获取候选人画像失败: {e}")
        return json.dumps({"error": f"获取候选人画像失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()


@tool
def update_profile(
    profile_id: int,
    skills: str = "",
    capability_tags: str = "",
    industry_experience: str = "",
    job_direction: str = "",
    location_pref: str = "",
    salary_pref_min: float = -1,
    salary_pref_max: float = -1,
    summary: str = ""
) -> str:
    """修改候选人画像信息。只更新传入的非空字段，未传入的字段保持不变。
    
    参数:
        profile_id: 候选人资料 ID
        skills: 新的技能列表（JSON 数组字符串，如 '["Python","Django"]'）
        capability_tags: 能力标签（JSON 数组字符串，如 '["后端架构","高并发","微服务"]'）
        industry_experience: 行业经历（JSON 数组字符串，如 '["电商","互联网","AI"]'）
        job_direction: 求职方向（如 "AI产品经理" / "高级后端工程师"）
        location_pref: 期望工作城市（如 "北京/上海"）
        salary_pref_min: 期望最低月薪(K)，传 -1 表示不修改
        salary_pref_max: 期望最高月薪(K)，传 -1 表示不修改
        summary: 个人简介
    
    返回:
        更新结果
    """
    session = get_session()
    try:
        updates = []
        params = {"id": profile_id}

        if skills:
            updates.append("skills = :skills")
            params["skills"] = json.dumps(json.loads(skills), ensure_ascii=False)
        if capability_tags:
            updates.append("capability_tags = :capability_tags")
            params["capability_tags"] = json.dumps(json.loads(capability_tags), ensure_ascii=False)
        if industry_experience:
            updates.append("industry_experience = :industry_experience")
            params["industry_experience"] = json.dumps(json.loads(industry_experience), ensure_ascii=False)
        if job_direction:
            updates.append("job_direction = :job_direction")
            params["job_direction"] = job_direction
        if location_pref:
            updates.append("location_pref = :location_pref")
            params["location_pref"] = location_pref
        if salary_pref_min >= 0:
            updates.append("salary_pref_min = :salary_pref_min")
            params["salary_pref_min"] = salary_pref_min
        if salary_pref_max >= 0:
            updates.append("salary_pref_max = :salary_pref_max")
            params["salary_pref_max"] = salary_pref_max
        if summary:
            updates.append("summary = :summary")
            params["summary"] = summary

        if not updates:
            return json.dumps({"error": "未提供任何需要修改的字段"}, ensure_ascii=False)

        updates.append("updated_at = CURRENT_TIMESTAMP")
        set_clause = ", ".join(updates)
        session.execute(text(f"UPDATE candidate_profiles SET {set_clause} WHERE id = :id"), params)
        session.commit()

        return json.dumps({
            "status": "success",
            "profile_id": profile_id,
            "updated_fields": [u.split("=")[0].strip() for u in updates if "CURRENT_TIMESTAMP" not in u],
            "message": "候选人画像已更新"
        }, ensure_ascii=False, indent=2)
    except json.JSONDecodeError as e:
        return json.dumps({"error": f"JSON 格式错误: {str(e)}"}, ensure_ascii=False)
    except Exception as e:
        session.rollback()
        logger.error(f"更新候选人画像失败: {e}")
        return json.dumps({"error": f"更新候选人画像失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()
