export interface Education {
  school: string;
  degree: string;
  major: string;
  start_year: string;
  end_year: string;
}

export interface WorkExperience {
  company: string;
  position: string;
  start_date: string;
  end_date: string;
  description: string;
}

export interface Project {
  name: string;
  role: string;
  description: string;
  technologies: string[];
  achievements: string;
}

export interface CandidateProfile {
  id?: number;
  name: string;
  email: string;
  phone: string;
  education: Education[];
  skills: string[];
  work_experience: WorkExperience[];
  projects: Project[];
  certifications: string[];
  summary: string;
  work_years: number;
  location_pref: string;
  salary_pref_min: number;
  salary_pref_max: number;
  industry_pref: string;
  capability_tags: string[];
  industry_experience: string[];
  job_direction: string;
}

export interface JobProfile {
  jd_id: number;
  company_name: string;
  position_title: string;
  responsibilities: string[];
  required_skills: string[];
  preferred_skills: string[];
  min_years: number;
  location: string;
  salary_min: number;
  salary_max: number;
  education_req: string;
  industry: string;
}

export interface SkillMatch {
  jd_requirement: string;
  match_type: 'direct_match' | 'transferable' | 'gap';
  candidate_evidence: string;
  confidence: number;
  reasoning: string;
}

export interface SemanticMatch {
  skill_matches: SkillMatch[];
  skill_match_score: number;
  experience_relevance_score: number;
  overall_semantic_score: number;
}

export interface RuleChecks {
  hard_checks: Record<string, { pass: boolean; score: number; reason: string }>;
  must_have_checks: { condition: string; met: boolean }[];
}

export interface MatchResult {
  jd_id: number;
  company_name: string;
  position_title: string;
  rule_checks: RuleChecks;
  semantic_match: SemanticMatch;
  scores: {
    rule_score: number;
    semantic_score: number;
    total_score: number;
    match_level: string;
  };
  dimension_scores: Record<string, number>;
  explanation: {
    matched_points: string[];
    gap_points: string[];
    overall_assessment: string;
  };
  resume_suggestions: {
    section: string;
    before: string;
    after: string;
    reason: string;
    priority: string;
  }[];
}

export interface MatchPipelineResult {
  status: string;
  candidate_name: string;
  profile_id: number;
  strategy_applied: Record<string, unknown>;
  total_jds: number;
  results: MatchResult[];
}

export interface Strategy {
  id?: number;
  candidate_id: number;
  current_goal: string;
  weights: Record<string, number>;
  must_have: string[];
  nice_to_have: string[];
  deal_breakers: string[];
}

export interface Application {
  id: number;
  candidate_id: number;
  company_name: string;
  position_title: string;
  match_score: number;
  status: string;
  applied_at: string;
  jd_id: number;
}

export interface ChatMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
}

export interface ResumeVersion {
  version_id: number;
  target_position: string;
  resume_version: {
    optimized_skills: string[];
    optimized_work_experience: WorkExperience[];
    optimized_projects: Project[];
    optimized_summary: string;
    change_log: { section: string; before: string; after: string; reason: string }[];
  };
}
