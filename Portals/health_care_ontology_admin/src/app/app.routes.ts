import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  {
    path: 'dashboard',
    title: 'Dashboard · Healthcare Ontology Admin',
    loadComponent: () => import('./pages/dashboard/dashboard').then((m) => m.Dashboard),
  },
  {
    path: 'data-management',
    loadComponent: () =>
      import('./layout/data-management-layout').then((m) => m.DataManagementLayout),
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'embeddings-sync' },
      {
        path: 'embeddings-sync',
        title: 'Embeddings Sync · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/embeddings-sync/embeddings-sync').then(
            (m) => m.EmbeddingsSync,
          ),
      },
    ],
  },
  { path: '**', redirectTo: 'dashboard' },
];
