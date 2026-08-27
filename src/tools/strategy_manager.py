"""求职策略配置工具：管理用户的求职策略（权重、必须满足、可妥协项等）。"""

import json
import logging
from langchain.tools import tool
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)


@tool
def set_strategy(
    candidate_id: int,
    current_goal: str = "",
    weights: str = '{"skill": 0.40, "industry": 0.15, "salary": 0.15, "location": 0.10, "company_pref": 0.10, "years": 0.10}',
    must_have: str = "[]",
    nice_to_have: str = "[]",
    deal_breakers: str = "[]"
) -> str:
    """设置或更新求职策略配置。每个候选人可有一套独立策略，决定匹配排序逻辑。
    
    参数:
        candidate_id: 候选人资料 ID
        current_goal: 当前求职目标（如 "AI产品经理实习" / "高级后端工程师"）
        weights: 各维度权重 JSON，默认 {"skill": 0.40, "industry": 0.15, "salary": 0.15, "location": 0.10, "company_pref": 0.10, "years": 0.10}
        must_have: 必须满足的条件 JSON 数组（如 '["实习", "可接受应届生"]'）
        nice_to_have: 可以妥协的条件 JSON 数组（如 '["城市", "行业经验", "部分技能"]'）
        deal_breakers: 绝对不能接受的条件 JSON 数组（如 '["加班到凌晨", "无社保"]'）
    
    返回:
        策略配置结果
    """
    session = get_session()
    try:
        w = json.loads(weights) if isinstance(weights, str) else weights
        mh = json.loads(must_have) if isinstance(must_have, str) else must_have
        nth = json.loads(nice_to_have) if isinstance(nice_to_have, str) else nice_to_have
        db = json.loads(deal_breakers) if isinstance(deal_breakers, str) else deal_breakers

        # 检查是否已有策略
        existing = session.execute(
            text("SELECT id FROM search_strategies WHERE candidate_id = :cid"),
            {"cid": candidate_id}
        ).fetchone()

        if existing:
            session.execute(
                text("""
                    UPDATE search_strategies 
                    SET current_goal = :goal, weights = :weights, must_have = :must_have, 
                        nice_to_have = :nice_to_have, deal_breakers = :deal_breakers, updated_at = CURRENT_TIMESTAMP
                    WHERE candidate_id = :cid
                """),
                {
                    "cid": candidate_id, "goal": current_goal,
                    "weights": json.dumps(w, ensure_ascii=False),
                    "must_have": json.dumps(mh, ensure_ascii=False),
                    "nice_to_have": json.dumps(nth, ensure_ascii=False),
                    "deal_breakers": json.dumps(db, ensure_ascii=False),
                }
            )
        else:
            session.execute(
                text("""
                    INSERT INTO search_strategies (candidate_id, current_goal, weights, must_have, nice_to_have, deal_breakers)
                    VALUES (:cid, :goal, :weights, :must_have, :nice_to_have, :deal_breakers)
                """),
                {
                    "cid": candidate_id, "goal": current_goal,
                    "weights": json.dumps(w, ensure_ascii=False),
                    "must_have": json.dumps(mh, ensure_ascii=False),
                    "nice_to_have": json.dumps(nth, ensure_ascii=False),
                    "deal_breakers": json.dumps(db, ensure_ascii=False),
                }
            )
        session.commit()

        return json.dumps({
            "status": "success",
            "candidate_id": candidate_id,
            "strategy": {
                "current_goal": current_goal,
                "weights": w,
                "must_have": mh,
                "nice_to_have": nth,
                "deal_breakers": db,
            },
            "message": "求职策略已保存"
        }, ensure_ascii=False, indent=2)
    except json.JSONDecodeError as e:
        return json.dumps({"error": f"JSON 格式错误: {str(e)}"}, ensure_ascii=False)
    except Exception as e:
        session.rollback()
        logger.error(f"保存求职策略失败: {e}")
        return json.dumps({"error": f"保存求职策略失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()


@tool
def get_strategy(candidate_id: int) -> str:
    """获取候选人的求职策略配置。
    
    参数:
        candidate_id: 候选人资料 ID
    
    返回:
        求职策略 JSON，包含当前目标、权重、必须满足/可妥协/不可接受条件
    """
    session = get_session()
    try:
        result = session.execute(
            text("SELECT * FROM search_strategies WHERE candidate_id = :cid ORDER BY updated_at DESC LIMIT 1"),
            {"cid": candidate_id}
        )
        row = result.fetchone()
        if not row:
            return json.dumps({
                "status": "success",
                "message": "该候选人尚未配置求职策略，使用默认权重",
                "strategy": {
                    "current_goal": "",
                    "weights": {"skill": 0.40, "industry": 0.15, "salary": 0.15, "location": 0.10, "company_pref": 0.10, "years": 0.10},
                    "must_have": [],
                    "nice_to_have": [],
                    "deal_breakers": [],
                }
            }, ensure_ascii=False)

        strategy = dict(zip(result.keys(), row))
        for f in ["weights", "must_have", "nice_to_have", "deal_breakers"]:
            if isinstance(strategy.get(f), str):
                try:
                    strategy[f] = json.loads(strategy[f])
                except json.JSONDecodeError:
                    pass

        return json.dumps({
            "status": "success",
            "strategy_id": strategy.get("id"),
            "strategy": {
                "current_goal": strategy.get("current_goal", ""),
                "weights": strategy.get("weights", {}),
                "must_have": strategy.get("must_have", []),
                "nice_to_have": strategy.get("nice_to_have", []),
                "deal_breakers": strategy.get("deal_breakers", []),
            }
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"获取求职策略失败: {e}")
        return json.dumps({"error": f"获取求职策略失败: {str(e)}"}, ensure_ascii=False)
    finally:
        session.close()
