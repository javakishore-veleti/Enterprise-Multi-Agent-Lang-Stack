import { InjectionToken } from '@angular/core';

/** Base URL of the FastAPI service (uvicorn api:app). */
export const API_BASE_URL = new InjectionToken<string>('API_BASE_URL', {
  providedIn: 'root',
  factory: () => 'http://127.0.0.1:8000',
});

/** Optional X-API-Key, required only when the API runs with API_KEY set. */
export const API_KEY = new InjectionToken<string>('API_KEY', {
  providedIn: 'root',
  factory: () => '',
});
