import axios from 'axios';

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 120000,
  headers: { 'Content-Type': 'application/json' },
});

// Resume & JD
export const parseResume = (resume_text: string) =>
  api.post('/parse-resume', { resume_text }).then(r => r.data);

export const parseJD = (jd_text: string) =>
  api.post('/parse-jd', { jd_text }).then(r => r.data);

// Match Pipeline
export const runMatch = (profile_id: number, jd_ids: string, weights_override?: string) =>
  api.post('/match', { profile_id, jd_ids, weights_override }).then(r => r.data);

// Profile
export const getProfile = (profile_id: number) =>
  api.get(`/profile/${profile_id}`).then(r => r.data);

export const updateProfile = (profile_id: number, updates: string) =>
  api.post('/profile/update', { profile_id, updates }).then(r => r.data);

// Strategy
export const getStrategy = (candidate_id: number) =>
  api.get(`/strategy/${candidate_id}`).then(r => r.data);

export const setStrategy = (data: {
  candidate_id: number;
  current_goal: string;
  weights: string;
  must_have: string;
  nice_to_have: string;
  deal_breakers: string;
}) => api.post('/strategy', data).then(r => r.data);

// Resume Generation
export const generateResume = (profile_id: number, jd_id: number) =>
  api.post('/generate-resume', { profile_id, jd_id }).then(r => r.data);

// Applications
export const saveApplication = (data: {
  candidate_id: number;
  company_name: string;
  position_title: string;
  jd_text?: string;
  jd_id?: number;
  match_score?: number;
  status?: string;
}) => api.post('/application', data).then(r => r.data);

export const getApplications = (candidate_id: number, status?: string) =>
  api.get(`/applications/${candidate_id}`, { params: { status } }).then(r => r.data);

export const updateApplicationStatus = (application_id: number, new_status: string) =>
  api.put('/application/status', { application_id, new_status }).then(r => r.data);

// Feedback
export const submitFeedback = (data: {
  candidate_id: number;
  jd_id: number;
  feedback_type: string;
  feedback_detail?: string;
}) => api.post('/feedback', data).then(r => r.data);

export const getDashboard = (candidate_id: number) =>
  api.get(`/dashboard/${candidate_id}`).then(r => r.data);

// Job Search
export const searchJobs = (profile_id: number, keywords?: string) =>
  api.post('/search-jobs', { profile_id, keywords }).then(r => r.data);

// Evaluation
export const getEvalDashboard = () =>
  api.get('/eval/dashboard').then(r => r.data);

// Chat (OpenAI compatible)
export const sendChatMessage = async (messages: Array<{ role: string; content: string }>) => {
  const response = await fetch('/v1/chat/completions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model: 'default',
      messages,
      stream: true,
    }),
  });
  return response;
};

export default api;
