import { useState } from 'react';
import { Upload, User, Target, FileText, Briefcase, ChevronDown, ChevronUp } from 'lucide-react';
import { parseResume, parseJD, runMatch } from '../api/client';
import type { CandidateProfile, MatchPipelineResult } from '../types';

interface Props {
  onProfileParsed: (profile: CandidateProfile, id: number) => void;
  onMatchComplete: (result: MatchPipelineResult, jdId: number) => void;
  onLoading: (loading: boolean) => void;
  profile: CandidateProfile | null;
  profileId: number;
}

export default function LeftPanel({ onProfileParsed, onMatchComplete, onLoading, profile, profileId }: Props) {
  const [resumeText, setResumeText] = useState('');
  const [jdTexts, setJdTexts] = useState<string[]>(['', '']);
  const [isParsing, setIsParsing] = useState(false);
  const [isMatching, setIsMatching] = useState(false);
  const [expandedSection, setExpandedSection] = useState<string>('profile');

  const handleParseResume = async () => {
    if (!resumeText.trim()) return;
    setIsParsing(true);
    onLoading(true);
    try {
      const result = await parseResume(resumeText);
      if (result.status === 'success') {
        onProfileParsed(result.profile, result.profile_id);
      }
    } catch (e) {
      console.error('Parse resume error:', e);
    } finally {
      setIsParsing(false);
      onLoading(false);
    }
  };

  const handleMatch = async () => {
    if (!profileId || jdTexts.filter(t => t.trim()).length === 0) return;
    setIsMatching(true);
    onLoading(true);
    try {
      // Parse all JDs first
      const jdIds: number[] = [];
      for (const text of jdTexts) {
        if (text.trim()) {
          const jdResult = await parseJD(text);
          if (jdResult.status === 'success') {
            jdIds.push(jdResult.jd_id);
          }
        }
      }
      if (jdIds.length > 0) {
        const matchResult = await runMatch(profileId, jdIds.join(','));
        if (matchResult.status === 'success') {
          onMatchComplete(matchResult, jdIds[0]);
        }
      }
    } catch (e) {
      console.error('Match error:', e);
    } finally {
      setIsMatching(false);
      onLoading(false);
    }
  };

  const addJDField = () => setJdTexts([...jdTexts, '']);
  const removeJDField = (idx: number) => setJdTexts(jdTexts.filter((_, i) => i !== idx));
  const updateJDText = (idx: number, text: string) => {
    const copy = [...jdTexts];
    copy[idx] = text;
    setJdTexts(copy);
  };

  const toggleSection = (section: string) => {
    setExpandedSection(expandedSection === section ? '' : section);
  };

  return (
    <div className="p-4 space-y-4">
      {/* User Profile Section */}
      <div className="bg-surface-secondary rounded-xl p-4">
        <button
          onClick={() => toggleSection('profile')}
          className="w-full flex items-center justify-between mb-3"
        >
          <div className="flex items-center gap-2">
            <User size={16} className="text-primary" />
            <span className="font-semibold text-sm text-text-primary">候选人画像</span>
          </div>
          {expandedSection === 'profile' ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>

        {expandedSection === 'profile' && (
          <>
            {profile ? (
              <div className="space-y-3">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-full bg-primary-light flex items-center justify-center text-white text-lg font-bold">
                    {profile.name?.charAt(0)}
                  </div>
                  <div>
                    <div className="font-semibold text-text-primary">{profile.name}</div>
                    <div className="text-xs text-text-muted">{profile.email}</div>
                  </div>
                </div>
                {profile.job_direction && (
                  <div className="flex items-center gap-2 text-sm">
                    <Target size={14} className="text-accent" />
                    <span className="text-text-secondary">{profile.job_direction}</span>
                  </div>
                )}
                <div className="flex flex-wrap gap-1.5">
                  {profile.skills?.slice(0, 8).map((skill, i) => (
                    <span key={i} className="px-2 py-0.5 bg-primary/10 text-primary text-xs rounded-full">
                      {skill}
                    </span>
                  ))}
                  {(profile.skills?.length || 0) > 8 && (
                    <span className="px-2 py-0.5 bg-surface-tertiary text-text-muted text-xs rounded-full">
                      +{(profile.skills?.length || 0) - 8}
                    </span>
                  )}
                </div>
                <div className="text-xs text-text-muted space-y-1">
                  {profile.location_pref && <div>📍 {profile.location_pref}</div>}
                  {profile.work_years > 0 && <div>💼 {profile.work_years} 年经验</div>}
                  {(profile.salary_pref_min > 0 || profile.salary_pref_max > 0) && (
                    <div>💰 {profile.salary_pref_min}-{profile.salary_pref_max}K</div>
                  )}
                </div>
              </div>
            ) : (
              <div className="text-sm text-text-muted text-center py-4">
                请先上传或粘贴简历
              </div>
            )}
          </>
        )}
      </div>

      {/* Resume Upload Section */}
      <div className="bg-surface-secondary rounded-xl p-4">
        <div className="flex items-center gap-2 mb-3">
          <Upload size={16} className="text-primary" />
          <span className="font-semibold text-sm text-text-primary">简历输入</span>
        </div>
        <textarea
          value={resumeText}
          onChange={e => setResumeText(e.target.value)}
          placeholder="粘贴简历文本内容..."
          className="w-full h-32 px-3 py-2 text-sm border border-border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary bg-white"
        />
        <button
          onClick={handleParseResume}
          disabled={isParsing || !resumeText.trim()}
          className="mt-2 w-full py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary-dark disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2"
        >
          {isParsing ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              解析中...
            </>
          ) : (
            <>
              <FileText size={14} />
              解析简历
            </>
          )}
        </button>
      </div>

      {/* JD Input Section */}
      <div className="bg-surface-secondary rounded-xl p-4">
        <div className="flex items-center gap-2 mb-3">
          <Briefcase size={16} className="text-primary" />
          <span className="font-semibold text-sm text-text-primary">岗位 JD 输入</span>
        </div>
        <div className="space-y-3">
          {jdTexts.map((text, idx) => (
            <div key={idx} className="relative">
              <div className="text-xs text-text-muted mb-1">JD {idx + 1}</div>
              <textarea
                value={text}
                onChange={e => updateJDText(idx, e.target.value)}
                placeholder={`粘贴第 ${idx + 1} 个岗位的 JD 文本...`}
                className="w-full h-24 px-3 py-2 text-sm border border-border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary bg-white"
              />
              {jdTexts.length > 1 && (
                <button
                  onClick={() => removeJDField(idx)}
                  className="absolute top-6 right-2 text-text-muted hover:text-danger text-xs"
                >
                  删除
                </button>
              )}
            </div>
          ))}
        </div>
        <button
          onClick={addJDField}
          className="mt-2 w-full py-1.5 border border-dashed border-border text-text-muted text-xs rounded-lg hover:border-primary hover:text-primary transition-colors"
        >
          + 添加更多 JD
        </button>
        <button
          onClick={handleMatch}
          disabled={isMatching || !profileId || jdTexts.every(t => !t.trim())}
          className="mt-3 w-full py-2.5 bg-gradient-to-r from-primary to-primary-dark text-white text-sm font-semibold rounded-lg hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2 shadow-sm"
        >
          {isMatching ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              匹配分析中...
            </>
          ) : (
            <>
              <Target size={14} />
              开始匹配分析
            </>
          )}
        </button>
      </div>
    </div>
  );
}
