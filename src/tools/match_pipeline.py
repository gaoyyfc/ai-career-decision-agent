"""匹配管线核心逻辑（v2）：集成策略权重、能力迁移分类、证据链格式、反馈闭环。

技术链路：
  Step 1: 输入解析 → 已有 parse_resume / parse_jd 完成
  Step 2: 规则层 → 地点/薪资/学历/年限硬判断
  Step 3: 语义匹配层 → LLM 判断技能/经历语义相关性，返回匹配结果+证据+置信度+迁移类型
  Step 4: 评分排序层 → 加权公式，从用户策略读取权重
  Step 5: 可解释层 → LLM 基于证据生成解释
  Step 6: 简历优化层 → 只优化表达，不虚构经历
  Step 7: 反馈闭环 → 记录用户反馈，调整后续推荐
"""

import json
import logging
from typing import Optional
from langchain.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage
from coze_coding_dev_sdk import LLMClient
from coze_coding_utils.runtime_ctx.context import new_context
from coze_coding_utils.log.write_log import request_context as log_request_context
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)

DEFAULT_WEIGHTS = {
    "skill": 0.40, "industry": 0.15, "salary": 0.15,
    "location": 0.10, "company_pref": 0.10, "years": 0.10,
}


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
        for f in ["education", "skills", "work_experience", "projects", "certifications", "capability_tags", "industry_experience"]:
            if isinstance(profile.get(f), str):
                try:
                    profile[f] = json.loads(profile[f])
                except json.JSONDecodeError:
                    profile[f] = []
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
                try:
                    job[f] = json.loads(job[f])
                except json.JSONDecodeError:
                    job[f] = []
        return job
    except Exception as e:
        logger.error(f"获取 JD 资料失败: {e}")
        return {}
    finally:
        session.close()


def _get_strategy(candidate_id: int) -> dict:
    session = get_session()
    try:
        result = session.execute(
            text("SELECT * FROM search_strategies WHERE candidate_id = :cid ORDER BY updated_at DESC LIMIT 1"),
            {"cid": candidate_id}
        )
        row = result.fetchone()
        if not row:
            return {"weights": DEFAULT_WEIGHTS, "must_have": [], "nice_to_have": [], "deal_breakers": []}
        strategy = dict(zip(result.keys(), row))
        for f in ["weights", "must_have", "nice_to_have", "deal_breakers"]:
            if isinstance(strategy.get(f), str):
                try:
                    strategy[f] = json.loads(strategy[f])
                except json.JSONDecodeError:
                    strategy[f] = DEFAULT_WEIGHTS if f == "weights" else []
        return strategy
    except Exception as e:
        logger.error(f"获取求职策略失败: {e}")
        return {"weights": DEFAULT_WEIGHTS, "must_have": [], "nice_to_have": [], "deal_breakers": []}
    finally:
        session.close()


# ========== Step 2: 规则层 ==========
def _rule_filter(candidate: dict, job: dict, strategy: dict) -> dict:
    checks = {}
    # 地点
    c_loc = candidate.get("location_pref", "") or ""
    j_loc = job.get("location", "") or ""
    if c_loc and j_loc:
        loc_pass = any(cl.strip() in j_loc or j_loc in cl.strip() for cl in c_loc.replace("、", ",").replace("/", ",").split(",") if cl.strip())
        checks["location"] = {"pass": loc_pass, "score": 100 if loc_pass else 0, "reason": f"候选人偏好: {c_loc}, 岗位地点: {j_loc}"}
    else:
        checks["location"] = {"pass": True, "score": 80, "reason": "信息不完整，默认通过"}

    # 薪资
    c_min = float(candidate.get("salary_pref_min") or 0)
    c_max = float(candidate.get("salary_pref_max") or 0)
    j_min = float(job.get("salary_min") or 0)
    j_max = float(job.get("salary_max") or 0)
    if c_min > 0 and j_max > 0:
        if j_max >= c_min and (c_max <= 0 or j_min <= c_max):
            overlap = min(c_max if c_max > 0 else j_max, j_max) - max(c_min, j_min)
            total = max(c_max if c_max > 0 else j_max, j_max) - min(c_min, j_min)
            sal_score = min(100, int(overlap / total * 100)) if total > 0 else 100
            checks["salary"] = {"pass": True, "score": sal_score, "reason": f"候选人期望: {c_min}-{c_max}K, 岗位提供: {j_min}-{j_max}K"}
        else:
            checks["salary"] = {"pass": False, "score": 0, "reason": f"薪资不匹配: 候选人期望 {c_min}-{c_max}K, 岗位提供 {j_min}-{j_max}K"}
    else:
        checks["salary"] = {"pass": True, "score": 80, "reason": "薪资信息不完整，默认通过"}

    # 学历
    levels = {"高中": 1, "大专": 2, "本科": 3, "硕士": 4, "博士": 5}
    j_edu = job.get("education_req", "") or ""
    c_edu_list = candidate.get("education", []) or []
    c_edu_max = ""
    for e in c_edu_list:
        d = e.get("degree", "") if isinstance(e, dict) else ""
        if levels.get(d, 0) > levels.get(c_edu_max, 0):
            c_edu_max = d
    if j_edu and c_edu_max:
        edu_pass = levels.get(c_edu_max, 0) >= levels.get(j_edu, 0)
        checks["education"] = {"pass": edu_pass, "score": 100 if edu_pass else 0, "reason": f"候选人学历: {c_edu_max}, 岗位要求: {j_edu}"}
    else:
        checks["education"] = {"pass": True, "score": 100, "reason": "无明确学历要求"}

    # 工作年限
    c_years = int(candidate.get("work_years") or 0)
    j_years = int(job.get("min_years") or 0)
    if j_years > 0:
        years_pass = c_years >= j_years
        years_score = min(100, int(c_years / j_years * 100)) if j_years > 0 else 100
        checks["work_years"] = {"pass": years_pass, "score": years_score, "reason": f"候选人工作年限: {c_years}年, 岗位要求: {j_years}年+"}
    else:
        checks["work_years"] = {"pass": True, "score": 100, "reason": "岗位无年限要求"}

    # 必须满足条件检查
    must_have = strategy.get("must_have", [])
    must_checks = []
    for condition in must_have:
        cond_str = str(condition).lower()
        found = any(cond_str in str(v).lower() for v in [j_loc, job.get("position_title", ""), job.get("raw_jd_text", "")])
        must_checks.append({"condition": condition, "met": found})

    return {"hard_checks": checks, "must_have_checks": must_checks}


# ========== Step 3: 语义匹配层（含能力迁移分类） ==========
SEMANTIC_MATCH_PROMPT = """你是一个技能与经历匹配分析专家。你需要判断候选人的技能和经历与目标岗位要求的匹配程度。

【关键要求】
对 JD 中的每一项要求，你必须判断候选人的匹配情况，并将匹配类型分为三类：
1. **direct_match**（直接匹配）：候选人简历中有明确对应的技能或经历
2. **transferable**（可迁移能力）：候选人简历中没有完全相同的关键词，但存在语义相关的能力可以迁移
3. **gap**（能力缺口）：候选人简历中找不到相关证据

【输出格式】严格按 JSON 输出：
{
    "skill_matches": [
        {
            "jd_requirement": "JD中的具体要求",
            "match_type": "direct_match|transferable|gap",
            "candidate_evidence": "候选人简历中的对应证据（gap时填'暂无明确证据'）",
            "confidence": 0.0-1.0,
            "reasoning": "判断理由"
        }
    ],
    "overall_skill_score": 0-100,
    "direct_count": 直接匹配数量,
    "transferable_count": 可迁移能力数量,
    "gap_count": 能力缺口数量
}"""


def _semantic_match(candidate: dict, job: dict) -> dict:
    try:
        ctx = log_request_context.get() or new_context(method="semantic_match")
        client = LLMClient(ctx=ctx)

        candidate_info = json.dumps({
            "skills": candidate.get("skills", []),
            "capability_tags": candidate.get("capability_tags", []),
            "work_experience": candidate.get("work_experience", []),
            "projects": candidate.get("projects", []),
            "industry_experience": candidate.get("industry_experience", []),
        }, ensure_ascii=False)

        jd_requirements = json.dumps({
            "position_title": job.get("position_title", ""),
            "required_skills": job.get("required_skills", []),
            "preferred_skills": job.get("preferred_skills", []),
            "responsibilities": job.get("responsibilities", []),
        }, ensure_ascii=False)

        messages = [
            SystemMessage(content=SEMANTIC_MATCH_PROMPT),
            HumanMessage(content=f"【候选人信息】\n{candidate_info}\n\n【岗位要求】\n{jd_requirements}")
        ]

        response = client.invoke(messages=messages, model="doubao-seed-2-0-pro-260215", temperature=0.2, max_completion_tokens=6000)
        content = _extract_json(response.content)
        return json.loads(content)
    except json.JSONDecodeError as e:
        logger.error(f"语义匹配结果解析失败: {e}")
        return {"skill_matches": [], "overall_skill_score": 0, "direct_count": 0, "transferable_count": 0, "gap_count": 0}
    except Exception as e:
        logger.error(f"语义匹配失败: {e}")
        return {"skill_matches": [], "overall_skill_score": 0, "direct_count": 0, "transferable_count": 0, "gap_count": 0}


# ========== Step 4: 评分排序层 ==========
def _calculate_score(rule_result: dict, semantic_result: dict, weights: dict) -> dict:
    hard_checks = rule_result.get("hard_checks", {})
    location_score = hard_checks.get("location", {}).get("score", 0)
    salary_score = hard_checks.get("salary", {}).get("score", 0)
    years_score = hard_checks.get("work_years", {}).get("score", 0)
    education_score = hard_checks.get("education", {}).get("score", 0)
    skill_score = semantic_result.get("overall_skill_score", 0)

    w = weights
    total = (
        skill_score * w.get("skill", 0.4) +
        location_score * w.get("location", 0.1) +
        salary_score * w.get("salary", 0.15) +
        years_score * w.get("years", 0.1) +
        education_score * w.get("company_pref", 0.1) +
        80 * w.get("industry", 0.15)  # industry defaults to 80 if not explicitly checked
    )
    total = round(min(100, max(0, total)), 1)

    if total >= 85: level = "高度匹配"
    elif total >= 70: level = "中等匹配"
    elif total >= 50: level = "低度匹配"
    else: level = "不匹配"

    return {
        "total_score": total,
        "level": level,
        "breakdown": {
            "skill": round(skill_score, 1),
            "location": location_score,
            "salary": salary_score,
            "years": years_score,
            "education": education_score,
        },
        "weights_used": w,
    }


# ========== Step 5: 可解释层 ==========
EXPLANATION_PROMPT = """你是一个求职匹配分析专家。基于已有的匹配分析结果，生成可解释的分析报告。

【严格约束】
- 只能基于已提供的证据生成解释，不能引入新信息
- 每条解释必须引用具体的证据来源
- 对于能力缺口，明确说明"当前简历中未找到相关证据"

【输出格式】严格按 JSON 输出：
{
    "summary": "一句话总结匹配情况",
    "evidence_chain": [
        {
            "jd_requirement": "JD要求",
            "evidence": "候选人简历中的证据",
            "match_type": "direct_match|transferable|gap",
            "confidence": "高|中|低",
            "conclusion": "匹配/可迁移/缺口"
        }
    ],
    "top_strengths": ["核心优势1", "核心优势2"],
    "key_gaps": ["关键缺口1", "关键缺口2"],
    "recommendation": "优先投递|建议投递|补充能力后投递|不建议投递"
}"""


def _generate_explanation(candidate: dict, job: dict, score_result: dict, semantic_result: dict) -> dict:
    try:
        ctx = log_request_context.get() or new_context(method="explanation")
        client = LLMClient(ctx=ctx)

        analysis_data = json.dumps({
            "candidate_name": candidate.get("name", ""),
            "candidate_skills": candidate.get("skills", []),
            "candidate_experience": candidate.get("work_experience", []),
            "candidate_projects": candidate.get("projects", []),
            "job_title": job.get("position_title", ""),
            "job_company": job.get("company_name", ""),
            "score": score_result.get("total_score"),
            "level": score_result.get("level"),
            "semantic_matches": semantic_result.get("skill_matches", []),
        }, ensure_ascii=False)

        messages = [
            SystemMessage(content=EXPLANATION_PROMPT),
            HumanMessage(content=f"【匹配分析数据】\n{analysis_data}")
        ]

        response = client.invoke(messages=messages, model="doubao-seed-2-0-pro-260215", temperature=0.2, max_completion_tokens=4000)
        content = _extract_json(response.content)
        return json.loads(content)
    except Exception as e:
        logger.error(f"生成解释失败: {e}")
        return {"summary": "", "evidence_chain": [], "top_strengths": [], "key_gaps": [], "recommendation": ""}


# ========== Step 6: 简历优化层 ==========
RESUME_SUGGEST_PROMPT = """你是一个简历优化专家。基于候选人当前简历和目标岗位的匹配分析结果，生成针对性的简历优化建议。

【严格约束】
- 只能优化表达，不能虚构经历
- 每条建议必须引用简历原文作为 evidence
- 建议必须与 JD 的具体要求相关

【输出格式】严格按 JSON 输出：
{
    "suggestions": [
        {
            "section": "优化模块",
            "original": "原始内容",
            "suggested": "优化后内容",
            "reason": "优化原因（引用JD具体要求）",
            "priority": "high|medium|low"
        }
    ],
    "integrity_note": "所有建议均基于原始简历内容优化表达，未虚构任何经历"
}"""


def _optimize_resume(candidate: dict, job: dict, semantic_result: dict) -> dict:
    try:
        ctx = log_request_context.get() or new_context(method="resume_opt")
        client = LLMClient(ctx=ctx)

        input_data = json.dumps({
            "candidate_skills": candidate.get("skills", []),
            "work_experience": candidate.get("work_experience", []),
            "projects": candidate.get("projects", []),
            "job_requirements": job.get("required_skills", []) + job.get("preferred_skills", []),
            "job_title": job.get("position_title", ""),
            "gap_items": [m for m in semantic_result.get("skill_matches", []) if m.get("match_type") == "gap"],
        }, ensure_ascii=False)

        messages = [
            SystemMessage(content=RESUME_SUGGEST_PROMPT),
            HumanMessage(content=f"【输入数据】\n{input_data}")
        ]

        response = client.invoke(messages=messages, model="doubao-seed-2-0-pro-260215", temperature=0.2, max_completion_tokens=4000)
        content = _extract_json(response.content)
        return json.loads(content)
    except Exception as e:
        logger.error(f"生成简历建议失败: {e}")
        return {"suggestions": [], "integrity_note": ""}


# ========== 主工具 ==========
@tool
def run_match_pipeline(
    profile_id: int,
    jd_ids: str,
    weights_override: str = ""
) -> str:
    """运行完整的7层匹配管线，支持多JD批量分析。
    管线：规则层→语义匹配层(含能力迁移分类)→评分排序层→可解释层→简历优化层。
    自动从用户策略配置读取权重，也可通过 weights_override 临时覆盖。
    
    参数:
        profile_id: 候选人资料 ID
        jd_ids: JD ID 列表（逗号分隔，如 "1,2,3"）
        weights_override: 临时覆盖权重 JSON（可选，如 '{"skill":0.5,"location":0.2,"salary":0.15,"years":0.1,"company_pref":0.05,"industry":0.0}'）
    
    返回:
        多岗位匹配结果 JSON，含规则检查、语义匹配(含迁移分类)、评分、证据链、简历建议
    """
    try:
        candidate = _get_candidate(profile_id)
        if not candidate:
            return json.dumps({"error": f"未找到 ID 为 {profile_id} 的候选人资料"}, ensure_ascii=False)

        id_list = [int(x.strip()) for x in jd_ids.split(",") if x.strip().isdigit()]
        if not id_list:
            return json.dumps({"error": "请提供有效的 JD ID 列表"}, ensure_ascii=False)

        # 获取用户策略
        strategy = _get_strategy(profile_id)
        weights = strategy.get("weights", DEFAULT_WEIGHTS)
        if weights_override:
            try:
                weights = json.loads(weights_override)
            except json.JSONDecodeError:
                pass

        results = []
        for jd_id in id_list:
            job = _get_job(jd_id)
            if not job:
                results.append({"jd_id": jd_id, "error": f"未找到 ID 为 {jd_id} 的 JD"})
                continue

            # Step 2: 规则层
            rule_result = _rule_filter(candidate, job, strategy)

            # Step 3: 语义匹配层
            semantic_result = _semantic_match(candidate, job)

            # Step 4: 评分排序层
            score_result = _calculate_score(rule_result, semantic_result, weights)

            # Step 5: 可解释层
            explanation = _generate_explanation(candidate, job, score_result, semantic_result)

            # Step 6: 简历优化层
            resume_suggestions = _optimize_resume(candidate, job, semantic_result)

            results.append({
                "jd_id": jd_id,
                "company_name": job.get("company_name", ""),
                "position_title": job.get("position_title", ""),
                "rule_checks": rule_result,
                "semantic_match": semantic_result,
                "score": score_result,
                "explanation": explanation,
                "resume_suggestions": resume_suggestions,
            })

        # 按总分降序排列
        results.sort(key=lambda x: x.get("score", {}).get("total_score", 0), reverse=True)

        return json.dumps({
            "status": "success",
            "candidate_name": candidate.get("name", ""),
            "profile_id": profile_id,
            "strategy_applied": {
                "current_goal": strategy.get("current_goal", ""),
                "weights": weights,
                "must_have": strategy.get("must_have", []),
            },
            "total_jds": len(results),
            "results": results,
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"匹配管线执行失败: {e}")
        return json.dumps({"error": f"匹配管线执行失败: {str(e)}"}, ensure_ascii=False)
