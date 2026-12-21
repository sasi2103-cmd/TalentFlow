import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';

const BASE = 'http://127.0.0.1:8000/api';

export interface Stats {
  requirements: number;
  resumes: number;
  matches: number;
  interviews: number;
}

export interface Requirement {
  id?: number;
  customer?: string;
  title: string;
  skills: string;
  experience_years: number;
  location: string;
  openings: number;
}

export interface Customer {
  name: string;
  requirements: number;
  openings: number;
}

export interface CustomerRequirement {
  id: number;
  customer: string;
  title: string;
  skills: string;
  experience_years: number;
  location: string;
  openings: number;
  candidates: number;
  shortlisted: number;
  best_score: number | null;
}

export interface UploadResult {
  added: number;
  errors: string[];
}

export interface Resume {
  id: number;
  filename: string;
  name: string;
  email: string;
  phone: string;
  experience_years: number;
  uploaded_at: string;
}

export interface CandidateProfile {
  id: number;
  filename: string;
  name: string;
  email: string;
  phone: string;
  experience_years: number | null;
  uploaded_at: string | null;
  primary_skill: string;
  secondary_skills: string[];
  category: string;
  matching_skills: string[];
  all_skills: string[];
}

export interface CandidateProfileSearchResult {
  items: CandidateProfile[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  categories: string[];
}

export interface CandidateProfileSearchParams {
  q?: string;
  match_mode?: 'any' | 'all';
  category?: string;
  min_experience?: number | null;
  max_experience?: number | null;
  page?: number;
  page_size?: number;
  sort_by?: 'name' | 'experience_years' | 'uploaded_at';
  sort_order?: 'asc' | 'desc';
}

export type EligibilityStatus = 'eligible' | 'review' | 'not_eligible';

export interface SkillEvidence {
  skill: string;
  evidence: string | null;
}

export interface MatchDetails {
  desirable_matched: string[];
  desirable_missing: string[];
  must_have_pass: boolean;
  eligibility_status: EligibilityStatus;
  mandatory_match_ratio: number;
  base_weights: Record<string, number>;
  weights: Record<string, number>;
  applicable_factors: string[];
  factor_scores: Record<string, number>;
  skill_evidence: SkillEvidence[];
  domain_terms_found: string[];
  recommendations: string[];
  location_found: boolean;
  education_found: boolean;
}

export interface Match {
  id: number;
  requirement_id: number;
  resume_id: number;
  candidate: string;
  email: string;
  phone: string;
  resume_experience: number;
  score: number;
  skill_score: number;
  exp_score: number;
  loc_score: number;
  matched_skills: string[];
  missing_skills: string[];
  match_details?: MatchDetails;
  status: 'pending' | 'shortlisted' | 'rejected';
  notes: string;
}

export interface MatchSummary {
  total: number;
  shortlisted: number;
  rejected: number;
  pending: number;
  avg_score: number;
  strong_matches: number;
  top_missing: { skill: string; count: number }[];
}

export interface PipelineReport {
  open_requirements: number;
  candidate_profiles: number;
  pairs_evaluated: number;
  shortlisted: number;
  submitted: number;
  interviews: number;
  selected: number;
  average_score: number;
  average_days_in_stage: number;
  stages: { key: string; label: string; count: number }[];
  requirements: {
    requirement_id: number;
    req_id: string;
    title: string;
    customer: string;
    pairs: number;
    shortlisted: number;
    submitted: number;
    interviews: number;
    selected: number;
    rejected: number;
    average_score: number;
  }[];
}

@Injectable({ providedIn: 'root' })
export class Api {
  private http = inject(HttpClient);

  getStats() {
    return this.http.get<Stats>(`${BASE}/dashboard/stats`);
  }

  // requirements
  getRequirements() {
    return this.http.get<Requirement[]>(`${BASE}/requirements`);
  }
  createRequirement(r: Requirement) {
    return this.http.post<Requirement>(`${BASE}/requirements`, r);
  }
  setRequirementCustomer(id: number, customer: string) {
    return this.http.patch(`${BASE}/requirements/${id}`, { customer });
  }
  uploadRequirements(file: File) {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<UploadResult>(`${BASE}/requirements/upload`, form);
  }

  // customers
  getCustomers() {
    return this.http.get<Customer[]>(`${BASE}/customers`);
  }
  getCustomerRequirements(name: string) {
    return this.http.get<CustomerRequirement[]>(`${BASE}/customers/requirements`, {
      params: { name },
    });
  }

  // resumes and candidate profiles
  getResumes() {
    return this.http.get<Resume[]>(`${BASE}/resumes`);
  }
  searchProfiles(params: CandidateProfileSearchParams) {
    const httpParams: Record<string, string> = {};
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') {
        httpParams[key] = String(value);
      }
    });
    return this.http.get<CandidateProfileSearchResult>(`${BASE}/profiles/search`, {
      params: httpParams,
    });
  }
  uploadResumes(files: File[]) {
    const form = new FormData();
    files.forEach((file) => form.append('files', file));
    return this.http.post<UploadResult>(`${BASE}/resumes/upload`, form);
  }
  deleteResume(id: number) {
    return this.http.delete(`${BASE}/resumes/${id}`);
  }

  // matches
  runMatching(requirementId: number) {
    return this.http.post<{ matched: number }>(`${BASE}/matches/run/${requirementId}`, {});
  }
  getMatches(requirementId: number) {
    return this.http.get<Match[]>(`${BASE}/matches`, {
      params: { requirement_id: requirementId },
    });
  }
  getSummary(requirementId: number) {
    return this.http.get<MatchSummary>(`${BASE}/matches/summary`, {
      params: { requirement_id: requirementId },
    });
  }
  updateMatch(id: number, body: { status?: string; notes?: string }) {
    return this.http.patch(`${BASE}/matches/${id}`, body);
  }

  // pipeline
  getPipelineReport() {
    return this.http.get<PipelineReport>(`${BASE}/pipeline/report`);
  }
  exportPipelineReport() {
    return this.http.get(`${BASE}/pipeline/export`, { responseType: 'blob' });
  }
}
