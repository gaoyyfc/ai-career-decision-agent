"""岗位搜索工具：基于候选人画像全网搜索匹配的岗位信息。"""

import json
import logging
from langchain.tools import tool
from coze_coding_dev_sdk import SearchClient
from coze_coding_utils.runtime_ctx.context import new_context
from coze_coding_utils.log.write_log import request_context as log_request_context
from storage.database.db import get_session
from sqlalchemy import text

logger = logging.getLogger(__name__)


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

        for field in ["education", "skills", "work_experience", "projects", "certifications"]:
            if isinstance(profile.get(field), str):
                profile[field] = json.loads(profile[field])

        return profile
    except Exception as e:
        logger.error(f"获取候选人资料失败: {e}")
        return {}
    finally:
        session.close()


def _build_search_queries(profile: dict, keywords: str = "") -> list:
    """根据候选人画像构建搜索关键词列表。"""
    queries = []

    # 提取核心技能（取前5个）
    skills = profile.get("skills", [])
    top_skills = skills[:5] if skills else []

    # 提取最近的工作职位
    work_exp = profile.get("work_experience", [])
    latest_position = ""
    if work_exp:
        latest_position = work_exp[0].get("position", "")

    # 如果有用户指定的关键词，优先使用
    if keywords:
        queries.append(f"{keywords} 招聘")
        queries.append(f"{keywords} 岗位 JD")

    # 基于职位+技能构建搜索词
    if latest_position and top_skills:
        skill_str = " ".join(top_skills[:3])
        queries.append(f"{latest_position} {skill_str} 招聘")

    if latest_position:
        queries.append(f"{latest_position} 社招 岗位要求")

    if top_skills:
        queries.append(f"{' '.join(top_skills[:4])} 工程师 招聘")

    # 基于项目经历构建搜索词
    projects = profile.get("projects", [])
    if projects:
        project_techs = []
        for p in projects[:2]:
            techs = p.get("technologies", [])
            project_techs.extend(techs[:2])
        if project_techs:
            queries.append(f"{' '.join(project_techs[:3])} 开发 招聘")

    # 去重，最多5个搜索词
    seen = set()
    unique_queries = []
    for q in queries:
        q = q.strip()
        if q and q not in seen:
            seen.add(q)
            unique_queries.append(q)

    return unique_queries[:5]


def _search_jobs(query: str, count: int = 5) -> list:
    """执行单次联网搜索，返回岗位信息列表。"""
    ctx = log_request_context.get() or new_context(method="search_jobs")
    client = SearchClient(ctx=ctx)

    response = client.web_search(
        query=query,
        count=count
    )

    jobs = []
    if response.web_items:
        for item in response.web_items:
            jobs.append({
                "title": item.title or "",
                "url": item.url or "",
                "site_name": item.site_name or "",
                "snippet": item.snippet or "",
                "publish_time": item.publish_time or "",
            })
    return jobs


@tool
def search_jobs(profile_id: int, keywords: str = "", count_per_query: int = 5) -> str:
    """基于候选人画像全网搜索匹配的岗位信息。根据候选人的技能、工作经历、项目经历自动构建搜索关键词，搜索当前在招的岗位。
    
    参数:
        profile_id: 候选人资料 ID（由 parse_resume 工具返回）
        keywords: 用户指定的额外搜索关键词（可选），如"远程"、"北京"、"外企"等
        count_per_query: 每个搜索词返回的结果数量（默认5）
    
    返回:
        搜索到的岗位信息列表，包含职位名称、公司、来源网站、链接等
    """
    try:
        # 1. 获取候选人资料
        profile = _get_candidate_profile(profile_id)
        if not profile:
            return json.dumps({
                "error": f"未找到 ID 为 {profile_id} 的候选人资料，请先使用 parse_resume 工具解析简历"
            }, ensure_ascii=False)

        candidate_name = profile.get("name", "未知")
        skills = profile.get("skills", [])

        # 2. 构建搜索关键词
        queries = _build_search_queries(profile, keywords)
        if not queries:
            return json.dumps({
                "error": "无法基于候选人资料构建有效的搜索关键词，请确认简历信息是否完整"
            }, ensure_ascii=False)

        # 3. 执行搜索
        all_jobs = []
        seen_urls = set()
        search_details = []

        for query in queries:
            try:
                jobs = _search_jobs(query, count=count_per_query)
                for job in jobs:
                    url = job.get("url", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        all_jobs.append(job)
                search_details.append({
                    "query": query,
                    "results_count": len(jobs)
                })
            except Exception as e:
                logger.warning(f"搜索词 '{query}' 搜索失败: {e}")
                search_details.append({
                    "query": query,
                    "results_count": 0,
                    "error": str(e)
                })

        # 4. 构建返回结果
        result = {
            "status": "success",
            "candidate_name": candidate_name,
            "candidate_skills": skills[:10],
            "search_queries": search_details,
            "total_jobs": len(all_jobs),
            "jobs": all_jobs[:20]  # 最多返回20条
        }

        return json.dumps(result, ensure_ascii=False, indent=2)

    except Exception as e:
        logger.error(f"岗位搜索失败: {e}")
        return json.dumps({"error": f"岗位搜索失败: {str(e)}"}, ensure_ascii=False)
