"""投递管理工具：保存和查询用户的岗位投递记录，支持状态更新和历史查询。"""

import json
import logging
from langchain.tools import tool
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)


@tool
def save_application(
    candidate_id: int,
    company_name: str,
    position_title: str,
    jd_text: str = "",
    match_score: float = 0.0,
    match_analysis: str = "",
    resume_suggestions: str = "[]",
    notes: str = ""
) -> str:
    """保存一条岗位投递记录到数据库。
    
    参数:
        candidate_id: 候选人资料 ID
        company_name: 公司名称
        position_title: 职位名称
        jd_text: 岗位 JD 文本（可选）
        match_score: 匹配度评分 0-100（可选，默认为0）
        match_analysis: 匹配分析结果 JSON 字符串（可选）
        resume_suggestions: 简历修改建议 JSON 数组字符串（可选）
        notes: 备注信息（可选）
    
    返回:
        保存结果，包含投递记录 ID
    """
    if not company_name or not company_name.strip():
        return json.dumps({"error": "公司名称不能为空"}, ensure_ascii=False)
    if not position_title or not position_title.strip():
        return json.dumps({"error": "职位名称不能为空"}, ensure_ascii=False)

    session = get_session()
    try:
        match_analysis_json = json.loads(match_analysis) if match_analysis else {}
        resume_suggestions_json = json.loads(resume_suggestions) if resume_suggestions else []
    except json.JSONDecodeError:
        match_analysis_json = {}
        resume_suggestions_json = []

    try:
        result = session.execute(
            text("""
                INSERT INTO applications 
                (candidate_id, company_name, position_title, jd_text, match_score, status, match_analysis, resume_suggestions, notes)
                VALUES (:candidate_id, :company_name, :position_title, :jd_text, :match_score, 'applied', :match_analysis, :resume_suggestions, :notes)
                RETURNING id
            """),
            {
                "candidate_id": candidate_id,
                "company_name": company_name,
                "position_title": position_title,
                "jd_text": jd_text,
                "match_score": match_score,
                "match_analysis": json.dumps(match_analysis_json, ensure_ascii=False),
                "resume_suggestions": json.dumps(resume_suggestions_json, ensure_ascii=False),
                "notes": notes,
            }
        )
        record_id = result.fetchone()[0]
        session.commit()

        return json.dumps({
            "status": "success",
            "application_id": record_id,
            "company_name": company_name,
            "position_title": position_title,
            "match_score": match_score,
            "message": f"投递记录已保存，ID: {record_id}"
        }, ensure_ascii=False, indent=2)

    except Exception as e:
        session.rollback()
        logger.error(f"保存投递记录失败: {e}")
        return json.dumps({"error": f"保存投递记录失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()


@tool
def query_applications(
    candidate_id: int = 0,
    status: str = "",
    company_name: str = "",
    limit: int = 20
) -> str:
    """查询岗位投递记录，支持按候选人ID、状态、公司名称筛选。
    
    参数:
        candidate_id: 候选人资料 ID（可选，传 0 表示查询所有）
        status: 投递状态筛选（可选），支持：applied(已投递)、screening(筛选中)、interview(面试中)、offer(已发offer)、rejected(已拒绝)、withdrawn(已撤回)
        company_name: 公司名称模糊搜索（可选）
        limit: 返回记录数量上限（默认20）
    
    返回:
        符合条件的投递记录列表
    """
    session = get_session()
    try:
        conditions = []
        params = {"limit": min(limit, 100)}

        if candidate_id > 0:
            conditions.append("a.candidate_id = :candidate_id")
            params["candidate_id"] = candidate_id
        if status:
            conditions.append("a.status = :status")
            params["status"] = status
        if company_name:
            conditions.append("a.company_name ILIKE :company_name")
            params["company_name"] = f"%{company_name}%"

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        query = f"""
            SELECT a.id, a.company_name, a.position_title, a.match_score, a.status, 
                   a.applied_at, a.updated_at, a.notes, a.match_analysis, a.resume_suggestions,
                   c.name as candidate_name
            FROM applications a
            LEFT JOIN candidate_profiles c ON a.candidate_id = c.id
            WHERE {where_clause}
            ORDER BY a.applied_at DESC
            LIMIT :limit
        """

        result = session.execute(text(query), params)
        rows = result.fetchall()
        columns = list(result.keys())

        applications = []
        for row in rows:
            app = dict(zip(columns, row))
            # 解析 JSONB 字段
            for field in ["match_analysis", "resume_suggestions"]:
                if isinstance(app.get(field), str):
                    try:
                        app[field] = json.loads(app[field])
                    except json.JSONDecodeError:
                        pass
            # 转换时间格式
            for field in ["applied_at", "updated_at"]:
                if app.get(field):
                    app[field] = str(app[field])
            applications.append(app)

        return json.dumps({
            "status": "success",
            "total": len(applications),
            "applications": applications
        }, ensure_ascii=False, indent=2)

    except Exception as e:
        logger.error(f"查询投递记录失败: {e}")
        return json.dumps({"error": f"查询投递记录失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()


@tool
def update_application_status(application_id: int, new_status: str, notes: str = "") -> str:
    """更新投递记录的状态。
    
    参数:
        application_id: 投递记录 ID
        new_status: 新状态，支持：applied(已投递)、screening(筛选中)、interview(面试中)、offer(已发offer)、rejected(已拒绝)、withdrawn(已撤回)
        notes: 状态变更备注（可选）
    
    返回:
        更新结果
    """
    valid_statuses = ["applied", "screening", "interview", "offer", "rejected", "withdrawn"]
    if new_status not in valid_statuses:
        return json.dumps({
            "error": f"无效的状态值: {new_status}，支持的状态: {', '.join(valid_statuses)}"
        }, ensure_ascii=False)

    session = get_session()
    try:
        # 查询当前记录
        result = session.execute(
            text("SELECT id, status FROM applications WHERE id = :id"),
            {"id": application_id}
        )
        row = result.fetchone()
        if not row:
            return json.dumps({"error": f"未找到 ID 为 {application_id} 的投递记录"}, ensure_ascii=False)

        old_status = row[1]

        # 更新状态
        update_sql = "UPDATE applications SET status = :new_status, updated_at = CURRENT_TIMESTAMP"
        params = {"id": application_id, "new_status": new_status}

        if notes:
            update_sql += ", notes = :notes"
            params["notes"] = notes

        update_sql += " WHERE id = :id"
        session.execute(text(update_sql), params)
        session.commit()

        return json.dumps({
            "status": "success",
            "application_id": application_id,
            "old_status": old_status,
            "new_status": new_status,
            "message": f"投递记录 {application_id} 状态已从 {old_status} 更新为 {new_status}"
        }, ensure_ascii=False, indent=2)

    except Exception as e:
        session.rollback()
        logger.error(f"更新投递状态失败: {e}")
        return json.dumps({"error": f"更新投递状态失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()
