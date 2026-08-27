import { useState } from 'react';
import { CheckCircle, AlertTriangle, XCircle, Sparkles, FileEdit, Plus, ChevronRight } from 'lucide-react';
import { generateResume, saveApplication } from '../api/client';
import type { MatchPipelineResult, MatchResult, ResumeVersion } from '../types';

interface Props {
  matchResult: MatchPipelineResult | null;
  isLoading: boolean;
  onGenerateResume: (version: ResumeVersion) => void;
  resumeVersion: ResumeVersion | null;
  profileId: number;
}

function ScoreRing({ score, size = 120, label }: { score: number; size?: number; label: string }) {
  const radius = (size - 12) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;
  const color = score >= 80 ? '#10b981' : score >= 60 ? '#f59e0b' : '#ef4444';

  return (
    <div className="flex flex-col items-center">
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="#f1f5f9" strokeWidth="8" />
        <circle
          cx={size / 2} cy={size / 2} r={radius} fill="none"
          stroke={color} strokeWidth="8" strokeLinecap="round"
          strokeDasharray={circumference} strokeDashoffset={offset}
          className="transition-all duration-1000 ease-out"
        />
      </svg>
      <div className="absolute flex flex-col items-center justify-center" style={{ width: size, height: size }}>
        <span className="text-2xl font-bold" style={{ color }}>{score}</span>
        <span className="text-xs text-text-muted">/ 100</span>
      </div>
      <span className="mt-2 text-sm font-medium text-text-secondary">{label}</span>
    </div>
  );
}

function DimensionBar({ label, score }: { label: string; score: number }) {
  const color = score >= 80 ? 'bg-success' : score >= 60 ? 'bg-warning' : 'bg-danger';
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs">
        <span className="text-text-secondary">{label}</span>
        <span className="font-medium text-text-primary">{score}</span>
      </div>
      <div className="h-2 bg-surface-tertiary rounded-full overflow-hidden">
        <div className={`h-full ${color} rounded-full transition-all duration-700`} style={{ width: `${score}%` }} />
      </div>
    </div>
  );
}

function MatchTypeBadge({ type }: { type: string }) {
  const config: Record<string, { bg: string; text: string; label: string; icon: React.ReactNode }> = {
    direct_match: { bg: 'bg-success/10', text: 'text-success', label: '直接匹配', icon: <CheckCircle size={12} /> },
    transferable: { bg: 'bg-warning/10', text: 'text-warning', label: '可迁移', icon: <Sparkles size={12} /> },
    gap: { bg: 'bg-danger/10', text: 'text-danger', label: '缺口', icon: <XCircle size={12} /> },
  };
  const c = config[type] || config.gap;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${c.bg} ${c.text}`}>
      {c.icon} {c.label}
    </span>
  );
}

function JobCard({ result, isSelected, onClick }: { result: MatchResult; isSelected: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={`w-full text-left p-4 rounded-xl border transition-all ${
        isSelected
          ? 'border-primary bg-primary/5 shadow-sm'
          : 'border-border bg-white hover:border-primary/30 hover:shadow-sm'
      }`}
    >
      <div className="flex items-center justify-between">
        <div>
          <div className="font-semibold text-text-primary">{result.position_title}</div>
          <div className="text-sm text-text-muted">{result.company_name}</div>
        </div>
        <div className={`text-lg font-bold ${
          result.scores.total_score >= 80 ? 'text-success' :
          result.scores.total_score >= 60 ? 'text-warning' : 'text-danger'
        }`}>
          {result.scores.total_score}
        </div>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
          result.scores.match_level.includes('高') ? 'bg-success/10 text-success' :
          result.scores.match_level.includes('中') ? 'bg-warning/10 text-warning' : 'bg-danger/10 text-danger'
        }`}>
          {result.scores.match_level}
        </span>
        <ChevronRight size={14} className="text-text-muted ml-auto" />
      </div>
    </button>
  );
}

export default function CenterPanel({ matchResult, isLoading, onGenerateResume, resumeVersion, profileId }: Props) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [isGenerating, setIsGenerating] = useState(false);
  const [activeTab, setActiveTab] = useState<'match' | 'evidence' | 'resume'>('match');

  const currentResult = matchResult?.results?.[selectedIdx];

  const handleGenerateResume = async () => {
    if (!currentResult || !profileId) return;
    setIsGenerating(true);
    try {
      const result = await generateResume(profileId, currentResult.jd_id);
      if (result.status === 'success') {
        onGenerateResume(result);
        setActiveTab('resume');
      }
    } catch (e) {
      console.error('Generate resume error:', e);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleSaveApplication = async () => {
    if (!currentResult || !profileId) return;
    try {
      await saveApplication({
        candidate_id: profileId,
        company_name: currentResult.company_name,
        position_title: currentResult.position_title,
        jd_id: currentResult.jd_id,
        match_score: currentResult.scores.total_score,
        status: 'suggested',
      });
    } catch (e) {
      console.error('Save application error:', e);
    }
  };

  if (isLoading) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center space-y-4">
          <div className="w-16 h-16 border-4 border-primary/20 border-t-primary rounded-full animate-spin mx-auto" />
          <div className="text-text-secondary">
            <p className="font-medium">正在分析匹配度...</p>
            <p className="text-sm text-text-muted mt-1">AI 正在进行规则匹配、语义分析和证据链生成</p>
          </div>
        </div>
      </div>
    );
  }

  if (!matchResult) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center space-y-3 text-text-muted">
          <BriefcaseIcon />
          <p className="font-medium">等待匹配分析</p>
          <p className="text-sm">在左侧输入简历和岗位 JD，点击"开始匹配分析"</p>
        </div>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      {/* Job Selection Tabs */}
      {(matchResult.results?.length || 0) > 0 && (
        <div className="flex gap-3 overflow-x-auto pb-2">
          {matchResult.results.map((r, i) => (
            <JobCard key={r.jd_id} result={r} isSelected={i === selectedIdx} onClick={() => { setSelectedIdx(i); setActiveTab('match'); }} />
          ))}
        </div>
      )}

      {currentResult && (
        <>
          {/* Score Overview */}
          <div className="bg-white rounded-2xl p-6 shadow-sm border border-border-light">
            <div className="flex items-start gap-8">
              <div className="relative">
                <ScoreRing score={currentResult.scores.total_score} label="综合匹配度" />
              </div>
              <div className="flex-1 grid grid-cols-2 gap-4">
                <DimensionBar label="能力匹配" score={currentResult.dimension_scores?.skill || currentResult.semantic_match?.skill_match_score || 0} />
                <DimensionBar label="项目经验" score={currentResult.semantic_match?.experience_relevance_score || 0} />
                <DimensionBar label="地点匹配" score={currentResult.dimension_scores?.location || 0} />
                <DimensionBar label="薪资匹配" score={currentResult.dimension_scores?.salary || 0} />
              </div>
            </div>
          </div>

          {/* Tab Navigation */}
          <div className="flex gap-1 bg-surface-tertiary rounded-lg p-1">
            {(['match', 'evidence', 'resume'] as const).map(tab => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`flex-1 py-2 text-sm font-medium rounded-md transition-colors ${
                  activeTab === tab ? 'bg-white text-primary shadow-sm' : 'text-text-muted hover:text-text-secondary'
                }`}
              >
                {tab === 'match' ? '匹配详情' : tab === 'evidence' ? '证据链' : '定制简历'}
              </button>
            ))}
          </div>

          {/* Tab Content */}
          {activeTab === 'match' && (
            <div className="space-y-4">
              {/* Strengths */}
              <div className="bg-white rounded-xl p-5 border border-border-light">
                <h3 className="font-semibold text-text-primary mb-3 flex items-center gap-2">
                  <CheckCircle size={16} className="text-success" /> 匹配优势
                </h3>
                <div className="flex flex-wrap gap-2">
                  {currentResult.explanation?.matched_points?.map((point, i) => (
                    <span key={i} className="px-3 py-1.5 bg-success/10 text-success text-sm rounded-lg">
                      {point}
                    </span>
                  ))}
                </div>
              </div>

              {/* Gaps */}
              <div className="bg-white rounded-xl p-5 border border-border-light">
                <h3 className="font-semibold text-text-primary mb-3 flex items-center gap-2">
                  <AlertTriangle size={16} className="text-warning" /> 能力缺口
                </h3>
                <div className="flex flex-wrap gap-2">
                  {currentResult.explanation?.gap_points?.map((point, i) => (
                    <span key={i} className="px-3 py-1.5 bg-warning/10 text-warning text-sm rounded-lg">
                      {point}
                    </span>
                  ))}
                </div>
              </div>

              {/* Suggestions */}
              {currentResult.resume_suggestions?.length > 0 && (
                <div className="bg-white rounded-xl p-5 border border-border-light">
                  <h3 className="font-semibold text-text-primary mb-3 flex items-center gap-2">
                    <Sparkles size={16} className="text-primary" /> 改进建议
                  </h3>
                  <div className="space-y-3">
                    {currentResult.resume_suggestions.map((s, i) => (
                      <div key={i} className="p-3 bg-surface-secondary rounded-lg">
                        <div className="flex items-center gap-2 mb-1">
                          <span className="text-xs font-medium text-primary">{s.section}</span>
                          <span className={`text-xs px-1.5 py-0.5 rounded ${
                            s.priority === 'high' ? 'bg-danger/10 text-danger' : 'bg-warning/10 text-warning'
                          }`}>{s.priority === 'high' ? '高优先' : '中优先'}</span>
                        </div>
                        <div className="text-sm text-text-secondary">{s.before}</div>
                        <div className="text-sm text-text-primary font-medium mt-1">→ {s.after}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Action Buttons */}
              <div className="flex gap-3">
                <button
                  onClick={handleGenerateResume}
                  disabled={isGenerating}
                  className="flex-1 py-2.5 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary-dark disabled:opacity-50 transition-colors flex items-center justify-center gap-2"
                >
                  {isGenerating ? (
                    <><div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" /> 生成中...</>
                  ) : (
                    <><FileEdit size={14} /> 生成针对性简历</>
                  )}
                </button>
                <button
                  onClick={handleSaveApplication}
                  className="flex-1 py-2.5 border border-primary text-primary text-sm font-medium rounded-lg hover:bg-primary/5 transition-colors flex items-center justify-center gap-2"
                >
                  <Plus size={14} /> 加入投递
                </button>
              </div>
            </div>
          )}

          {activeTab === 'evidence' && (
            <div className="bg-white rounded-xl p-5 border border-border-light space-y-4">
              <h3 className="font-semibold text-text-primary">证据链分析</h3>
              {currentResult.semantic_match?.skill_matches?.map((match, i) => (
                <div key={i} className="p-4 bg-surface-secondary rounded-lg space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-sm text-text-primary">JD要求：{match.jd_requirement}</span>
                    <MatchTypeBadge type={match.match_type} />
                  </div>
                  <div className="text-sm text-text-secondary">
                    <span className="text-text-muted">简历证据：</span> {match.candidate_evidence}
                  </div>
                  <div className="flex items-center gap-4 text-xs text-text-muted">
                    <span>置信度：<span className={`font-medium ${match.confidence >= 0.8 ? 'text-success' : match.confidence >= 0.5 ? 'text-warning' : 'text-danger'}`}>
                      {(match.confidence * 100).toFixed(0)}%
                    </span></span>
                    <span>推理：{match.reasoning}</span>
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeTab === 'resume' && resumeVersion && (
            <div className="bg-white rounded-xl p-5 border border-border-light space-y-4">
              <h3 className="font-semibold text-text-primary">
                定制简历 - {resumeVersion.target_position}
              </h3>
              <div className="p-4 bg-surface-secondary rounded-lg">
                <div className="text-sm font-medium text-text-primary mb-2">个人简介</div>
                <div className="text-sm text-text-secondary">{resumeVersion.resume_version?.optimized_summary}</div>
              </div>
              {resumeVersion.resume_version?.change_log?.length > 0 && (
                <div>
                  <h4 className="font-medium text-sm text-text-primary mb-2">修改说明</h4>
                  <div className="space-y-2">
                    {resumeVersion.resume_version.change_log.map((c, i) => (
                      <div key={i} className="p-3 bg-surface-secondary rounded-lg text-sm">
                        <div className="font-medium text-primary text-xs mb-1">{c.section}</div>
                        <div className="text-text-muted line-through">{c.before}</div>
                        <div className="text-text-primary font-medium">{c.after}</div>
                        <div className="text-text-muted text-xs mt-1">原因：{c.reason}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              <div className="p-3 bg-warning/10 rounded-lg text-xs text-warning">
                ⚠️ 所有内容均基于原始经历优化表达，未虚构任何经历。
              </div>
            </div>
          )}

          {activeTab === 'resume' && !resumeVersion && (
            <div className="bg-white rounded-xl p-8 border border-border-light text-center">
              <FileEdit size={32} className="mx-auto text-text-muted mb-3" />
              <p className="text-text-secondary text-sm">点击"生成针对性简历"按钮</p>
              <p className="text-text-muted text-xs mt-1">AI 将基于匹配分析为该岗位定制简历</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function BriefcaseIcon() {
  return (
    <svg className="w-16 h-16 mx-auto text-surface-tertiary" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1} d="M21 13.255A23.931 23.931 0 0112 15c-3.183 0-6.22-.62-9-1.745M16 6V4a2 2 0 00-2-2h-4a2 2 0 00-2 2v2m4 6h.01M5 20h14a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
    </svg>
  );
}
