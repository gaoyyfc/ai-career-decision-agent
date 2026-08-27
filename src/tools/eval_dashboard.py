"""评测后台工具：记录和分析匹配管线的评测指标。"""

import json
import logging
from langchain.tools import tool
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)


@tool
def record_evaluation(
    prompt_version: str,
    test_case_name: str = "",
    jd_parse_accuracy: float = 0,
    skill_miss_rate: float = 0,
    error_match_rate: float = 0,
    no_evidence_rate: float = 0,
    top_k_accuracy: float = 0,
    notes: str = ""
) -> str:
    """记录一次评测结果，用于追踪不同 Prompt/规则版本的匹配质量。
    
    参数:
        prompt_version: Prompt 版本号（如 "V1", "V2", "Rule+LLM-V3"）
        test_case_name: 测试案例名称
        jd_parse_accuracy: JD 字段解析准确率 (0-100)
        skill_miss_rate: 技能遗漏率 (0-100)
        error_match_rate: 错误匹配率 (0-100)
        no_evidence_rate: 无证据推断率 (0-100)
        top_k_accuracy: Top-K 推荐准确度 (0-100)
        notes: 备注
    
    返回:
        记录结果
    """
    session = get_session()
    try:
        result = session.execute(
            text("""
                INSERT INTO evaluation_metrics 
                (prompt_version, test_case_name, jd_parse_accuracy, skill_miss_rate, error_match_rate, no_evidence_rate, top_k_accuracy, notes)
                VALUES (:pv, :tcn, :jpa, :smr, :emr, :ner, :tka, :notes)
                RETURNING id
            """),
            {
                "pv": prompt_version, "tcn": test_case_name,
                "jpa": jd_parse_accuracy, "smr": skill_miss_rate,
                "emr": error_match_rate, "ner": no_evidence_rate,
                "tka": top_k_accuracy, "notes": notes,
            }
        )
        record_id = result.fetchone()[0]
        session.commit()

        return json.dumps({
            "status": "success",
            "eval_id": record_id,
            "prompt_version": prompt_version,
            "metrics": {
                "jd_parse_accuracy": jd_parse_accuracy,
                "skill_miss_rate": skill_miss_rate,
                "error_match_rate": error_match_rate,
                "no_evidence_rate": no_evidence_rate,
                "top_k_accuracy": top_k_accuracy,
            },
            "message": f"评测记录已保存 (ID: {record_id})"
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        session.rollback()
        logger.error(f"记录评测失败: {e}")
        return json.dumps({"error": f"记录评测失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()


@tool
def get_eval_dashboard() -> str:
    """获取评测后台看板，展示各版本的评测指标对比。
    
    返回:
        评测看板数据，包含各版本指标对比、趋势分析
    """
    session = get_session()
    try:
        result = session.execute(
            text("""
                SELECT id, prompt_version, test_case_name, jd_parse_accuracy, skill_miss_rate, 
                       error_match_rate, no_evidence_rate, top_k_accuracy, notes, created_at
                FROM evaluation_metrics
                ORDER BY created_at DESC LIMIT 50
            """)
        )
        rows = result.fetchall()
        columns = list(result.keys())

        records = []
        for row in rows:
            r = dict(zip(columns, row))
            if r.get("created_at"):
                r["created_at"] = str(r["created_at"])
            records.append(r)

        # 按版本聚合
        version_summary = {}
        for r in records:
            v = r.get("prompt_version", "unknown")
            if v not in version_summary:
                version_summary[v] = {"count": 0, "error_match_rate_sum": 0, "top_k_accuracy_sum": 0}
            version_summary[v]["count"] += 1
            version_summary[v]["error_match_rate_sum"] += float(r.get("error_match_rate") or 0)
            version_summary[v]["top_k_accuracy_sum"] += float(r.get("top_k_accuracy") or 0)

        for v, data in version_summary.items():
            data["avg_error_match_rate"] = round(data["error_match_rate_sum"] / data["count"], 2)
            data["avg_top_k_accuracy"] = round(data["top_k_accuracy_sum"] / data["count"], 2)

        return json.dumps({
            "status": "success",
            "total_records": len(records),
            "version_summary": version_summary,
            "recent_records": records[:20]
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"获取评测看板失败: {e}")
        return json.dumps({"error": f"获取评测看板失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()
