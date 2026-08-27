"""用户反馈与投递看板工具：反馈闭环 + 投递生命周期管理。"""

import json
import logging
from langchain.tools import tool
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)


@tool
def submit_feedback(candidate_id: int, jd_id: int, feedback_type: str, feedback_detail: str = "") -> str:
    """提交用户对推荐岗位的反馈，用于反馈闭环优化后续推荐。
    
    参数:
        candidate_id: 候选人资料 ID
        jd_id: 岗位 JD ID
        feedback_type: 反馈类型，支持 "very_interested"(非常想投) / "interested"(一般) / "not_interested"(不感兴趣)
        feedback_detail: 反馈详情（可选，如 "不想去上海" / "薪资太低"）
    
    返回:
        反馈提交结果及系统建议
    """
    session = get_session()
    try:
        session.execute(
            text("""
                INSERT INTO user_feedback (candidate_id, jd_id, feedback_type, feedback_detail)
                VALUES (:cid, :jid, :ftype, :fdetail)
            """),
            {"cid": candidate_id, "jid": jd_id, "ftype": feedback_type, "fdetail": feedback_detail}
        )
        session.commit()

        # 分析反馈趋势
        recent = session.execute(
            text("""
                SELECT feedback_type, feedback_detail, COUNT(*) as cnt 
                FROM user_feedback 
                WHERE candidate_id = :cid 
                GROUP BY feedback_type, feedback_detail 
                ORDER BY cnt DESC LIMIT 5
            """),
            {"cid": candidate_id}
        ).fetchall()

        suggestions = []
        for row in recent:
            ftype, detail, cnt = row[0], row[1], row[2]
            if ftype == "not_interested" and cnt >= 2 and detail:
                suggestions.append(f"检测到你近期 {cnt} 次反馈「{detail}」相关的不感兴趣，建议调整对应偏好设置。")

        return json.dumps({
            "status": "success",
            "feedback_type": feedback_type,
            "jd_id": jd_id,
            "system_suggestions": suggestions,
            "message": "反馈已记录，系统将据此优化后续推荐"
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        session.rollback()
        logger.error(f"提交反馈失败: {e}")
        return json.dumps({"error": f"提交反馈失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()


@tool
def get_application_dashboard(candidate_id: int = 0, status: str = "") -> str:
    """获取投递看板，展示所有岗位的投递生命周期状态。
    状态流转：待分析 → 建议投递 → 已投递 → 面试 → Offer → 放弃
    
    参数:
        candidate_id: 候选人资料 ID（传 0 查所有）
        status: 按状态筛选（可选）
    
    返回:
        投递看板数据，包含匹配得分、投递时间、当前状态等
    """
    session = get_session()
    try:
        conditions = []
        params = {}
        if candidate_id > 0:
            conditions.append("a.candidate_id = :cid")
            params["cid"] = candidate_id
        if status:
            conditions.append("a.status = :status")
            params["status"] = status

        where = " AND ".join(conditions) if conditions else "1=1"
        query = f"""
            SELECT a.id, a.company_name, a.position_title, a.match_score, a.status,
                   a.applied_at, a.updated_at, a.notes, a.resume_version_id, a.user_feedback,
                   c.name as candidate_name
            FROM applications a
            LEFT JOIN candidate_profiles c ON a.candidate_id = c.id
            WHERE {where}
            ORDER BY a.applied_at DESC LIMIT 50
        """
        result = session.execute(text(query), params)
        rows = result.fetchall()
        columns = list(result.keys())

        apps = []
        for row in rows:
            app = dict(zip(columns, row))
            for f in ["applied_at", "updated_at"]:
                if app.get(f):
                    app[f] = str(app[f])
            apps.append(app)

        # 统计各状态数量
        status_counts = {}
        for app in apps:
            s = app.get("status", "unknown")
            status_counts[s] = status_counts.get(s, 0) + 1

        return json.dumps({
            "status": "success",
            "total": len(apps),
            "status_summary": status_counts,
            "applications": apps
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"获取投递看板失败: {e}")
        return json.dumps({"error": f"获取投递看板失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()
