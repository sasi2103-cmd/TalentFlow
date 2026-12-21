import { Routes } from '@angular/router';
import { Dashboard } from './pages/dashboard/dashboard';
import { Customers } from './pages/customers/customers';
import { Requirements } from './pages/requirements/requirements';
import { Resumes } from './pages/resumes/resumes';
import { Matches } from './pages/matches/matches';
import { ResumeFit } from './pages/resume-fit/resume-fit';
import { Interview } from './pages/interview/interview';

export const routes: Routes = [
  { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
  { path: 'dashboard', component: Dashboard },
  { path: 'customers', component: Customers },
  { path: 'requirements', component: Requirements },
  { path: 'resumes', component: Resumes },
  { path: 'matches', component: Matches },
  { path: 'resume-fit', component: ResumeFit },
  { path: 'interview', component: Interview },
];
