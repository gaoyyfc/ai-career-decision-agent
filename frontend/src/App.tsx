import { useState, useCallback } from 'react';
import LeftPanel from './components/LeftPanel';
import CenterPanel from './components/CenterPanel';
import RightPanel from './components/RightPanel';
import type { CandidateProfile, MatchPipelineResult, ResumeVersion } from './types';

function App() {
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [profileId, setProfileId] = useState<number>(0);
  const [matchResult, setMatchResult] = useState<MatchPipelineResult | null>(null);
  const [resumeVersion, setResumeVersion] = useState<ResumeVersion | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleProfileParsed = useCallback((p: CandidateProfile, id: number) => {
    setProfile(p);
    setProfileId(id);
  }, []);

  const handleMatchComplete = useCallback((result: MatchPipelineResult) => {
    setMatchResult(result);
    setResumeVersion(null);
  }, []);

  const handleResumeGenerated = useCallback((version: ResumeVersion) => {
    setResumeVersion(version);
  }, []);

  const handleLoading = useCallback((loading: boolean) => {
    setIsLoading(loading);
  }, []);

  return (
    <div className="h-screen flex flex-col bg-surface-secondary">
      {/* Header */}
      <header className="h-14 bg-white border-b border-border flex items-center px-6 shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-primary flex items-center justify-center">
            <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 13.255A23.931 23.931 0 0112 15c-3.183 0-6.22-.62-9-1.745M16 6V4a2 2 0 00-2-2h-4a2 2 0 00-2 2v2m4 6h.01M5 20h14a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
            </svg>
          </div>
          <h1 className="text-lg font-semibold text-text-primary">AI 求职匹配助手</h1>
        </div>
        <div className="ml-auto flex items-center gap-4">
          {profile && (
            <span className="text-sm text-text-secondary">
              当前用户：<span className="font-medium text-text-primary">{profile.name}</span>
            </span>
          )}
          <div className="w-8 h-8 rounded-full bg-primary-light flex items-center justify-center text-white text-sm font-medium">
            {profile?.name?.charAt(0) || 'U'}
          </div>
        </div>
      </header>

      {/* Main Content - Three Column Layout */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left Panel */}
        <div className="w-80 xl:w-96 border-r border-border bg-white overflow-y-auto shrink-0">
          <LeftPanel
            onProfileParsed={handleProfileParsed}
            onMatchComplete={handleMatchComplete}
            onLoading={handleLoading}
            profile={profile}
            profileId={profileId}
          />
        </div>

        {/* Center Panel */}
        <div className="flex-1 overflow-y-auto">
          <CenterPanel
            matchResult={matchResult}
            isLoading={isLoading}
            onGenerateResume={handleResumeGenerated}
            resumeVersion={resumeVersion}
            profileId={profileId}
          />
        </div>

        {/* Right Panel - AI Copilot */}
        <div className="w-80 xl:w-96 border-l border-border bg-white flex flex-col shrink-0">
          <RightPanel profileId={profileId} matchResult={matchResult} />
        </div>
      </div>
    </div>
  );
}

export default App;
