import { storedRole, redirectToLoginDoor } from '../auth/loginDoor';
// src/services/api.js
// Production API service — all calls go to the real Django backend

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api';

// An uploaded branding image wins over a pasted link. The server sends only a
// version for it; the address is built here, with the version in the query so a
// replaced image is a new URL and never a stale cached one.
export const brandImageUrl = (slug, kind, version) =>
  `${API_BASE_URL}/client/branding/${encodeURIComponent(slug)}/${kind}/?v=${encodeURIComponent(version)}`;

export const withBrandImages = (b) => {
  if (!b || !b.slug) return b;
  return {
    ...b,
    logoUrl: b.logoVersion ? brandImageUrl(b.slug, 'logo', b.logoVersion) : b.logoUrl,
    loginImageUrl: b.loginImageVersion ? brandImageUrl(b.slug, 'login-image', b.loginImageVersion) : b.loginImageUrl,
  };
};

// How long a single request may hang before it is abandoned.
//
// There was no timeout at all. `fetch` has no default one, so a stalled request
// waited forever and the screen sat on its spinner with no way to ever fail —
// which is why a slow page read as "it never loaded" rather than "it failed".
// A visible error the user can retry beats an infinite spinner.
//
// 60s is deliberately generous: it is a backstop for a dead connection, not a
// performance budget. The backend answers every list in under 400ms; what took
// minutes was payload transfer on a slow link, and that must still be allowed
// to finish.
const REQUEST_TIMEOUT_MS = 60000;

function timeoutSignal(ms) {
  // AbortSignal.timeout() is not in every browser this app supports.
  const controller = new AbortController();
  const id = setTimeout(() => controller.abort(), ms);
  return { signal: controller.signal, clear: () => clearTimeout(id) };
}

// An upload of up to 15 MB on a slow link legitimately takes longer than the
// 60s ordinary-request backstop.
const UPLOAD_TIMEOUT_MS = 300000;

const SERVER_UNREACHABLE_MESSAGE = "Can't reach the server right now. Please try again.";

export function fileNameFromDisposition(header) {
  if (!header) return '';
  const star = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (star) {
    try {
      return decodeURIComponent(star[1].trim());
    } catch {
      // fall through to the plain filename
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain ? plain[1].trim() : '';
}

class APIService {
  /**
   * Core request helper with automatic token refresh on 401.
   */
  async request(endpoint, options = {}) {
    const token = localStorage.getItem('tta_token');

    const config = {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(token && { Authorization: `Bearer ${token}` }),
        ...options.headers,
      },
    };

    const t = timeoutSignal(REQUEST_TIMEOUT_MS);
    let response;
    try {
      response = await fetch(`${API_BASE_URL}${endpoint}`, { ...config, signal: t.signal });
    } catch (err) {
      // Turn the abort into a sentence a user can act on. Anything else (a real
      // network failure) is re-thrown untouched so callers see the true cause.
      if (err.name === 'AbortError') {
        throw new Error('The server took too long to respond. Please try again.');
      }
      throw err;
    } finally {
      t.clear();
    }

    // Attempt token refresh on 401
    if (response.status === 401 && token) {
      const refreshed = await this.refreshToken();
      if (refreshed) {
        // Retry with new token
        const newToken = localStorage.getItem('tta_token');
        config.headers.Authorization = `Bearer ${newToken}`;
        // The retry needs the same timeout as the first attempt. Guarding only
        // the first call would leave a request that hangs forever on the exact
        // path a user hits after being idle — which is the likeliest moment for
        // the connection to be dead.
        const rt = timeoutSignal(REQUEST_TIMEOUT_MS);
        let retry;
        try {
          retry = await fetch(`${API_BASE_URL}${endpoint}`, { ...config, signal: rt.signal });
        } catch (err) {
          if (err.name === 'AbortError') {
            throw new Error('The server took too long to respond. Please try again.');
          }
          throw err;
        } finally {
          rt.clear();
        }
        const retryData = await retry.json();
        if (!retry.ok) {
          const retryErr = new Error(retryData.message || retryData.detail || 'Request failed');
          retryErr.response = { status: retry.status, data: retryData };
          throw retryErr;
        }
        return retryData;
      } else {
        // Refresh failed — force logout. Redirect target depends on WHO expired:
        // an external funder (CSR_CLIENT) must go back to their branded portal
        // login, never the internal /login (which does not exist at all in the
        // split client bundle, and is the wrong door in the shared bundle). Read
        // the stored role before clearing it.
        const expiredRole = storedRole();
        localStorage.removeItem('tta_token');
        localStorage.removeItem('tta_refresh');
        localStorage.removeItem('tta_user');
        redirectToLoginDoor(expiredRole);
        throw new Error('Session expired');
      }
    }

    // Guard against HTML error pages (404/500 from server)
    const contentType = response.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
      if (!response.ok) {
        throw new Error(
          `Server error (${response.status}): the API returned a non-JSON response ` +
            `(often an unhandled exception — check Django logs). Confirm the URL matches ` +
            `REACT_APP_API_URL and the backend process is running.`
        );
      }
      return null;
    }

    const data = await response.json();

    if (!response.ok) {
      // DRF validation errors come as { fieldName: ["error msg"] }
      let message = data.message || data.detail;
      if (!message) {
        // Extract first validation error from DRF response
        const firstKey = Object.keys(data).find(k => Array.isArray(data[k]));
        if (firstKey) {
          message = `${firstKey}: ${data[firstKey][0]}`;
        } else if (typeof data === 'object') {
          const firstVal = Object.values(data)[0];
          message = Array.isArray(firstVal) ? firstVal[0] : String(firstVal);
        } else {
          message = 'Something went wrong';
        }
      }
      const err = new Error(message);
      err.response = { status: response.status, data };
      throw err;
    }

    return data;
  }

  /**
   * An authenticated fetch that returns the raw Response, for the two calls
   * request() cannot make: a multipart upload (request() forces a JSON
   * Content-Type, which would break the multipart boundary) and a file
   * download (the body is bytes, not JSON). Same bearer token, same timeout,
   * and the same one-shot refresh on 401.
   */
  async rawFetch(endpoint, init = {}, timeoutMs = REQUEST_TIMEOUT_MS) {
    const send = async () => {
      const token = localStorage.getItem('tta_token');
      const t = timeoutSignal(timeoutMs);
      try {
        return await fetch(`${API_BASE_URL}${endpoint}`, {
          ...init,
          headers: { ...(token && { Authorization: `Bearer ${token}` }), ...init.headers },
          signal: t.signal,
        });
      } catch (err) {
        if (err.name === 'AbortError') {
          throw new Error('The server took too long to respond. Please try again.');
        }
        throw err;
      } finally {
        t.clear();
      }
    };
    let response = await send();
    if (response.status === 401 && localStorage.getItem('tta_token')) {
      if (!(await this.refreshToken())) {
        const expiredRole = storedRole();
        localStorage.removeItem('tta_token');
        localStorage.removeItem('tta_refresh');
        localStorage.removeItem('tta_user');
        redirectToLoginDoor(expiredRole);
        throw new Error('Session expired');
      }
      response = await send();
    }
    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      let data;
      const contentType = response.headers.get('content-type') || '';
      if (contentType.includes('application/json')) {
        data = await response.json();
        const first = data.detail || data.message || Object.values(data)[0];
        if (first) message = Array.isArray(first) ? first[0] : String(first);
      }
      const err = new Error(message);
      err.response = { status: response.status, data };
      throw err;
    }
    return response;
  }

  async downloadFile(endpoint) {
    const res = await this.rawFetch(endpoint);
    return {
      blob: await res.blob(),
      contentType: res.headers.get('content-type') || '',
      fileName: fileNameFromDisposition(res.headers.get('content-disposition')),
    };
  }

  /**
   * Attempt to refresh the access token using the stored refresh token.
   */
  async refreshToken() {
    // Every screen fires several requests in parallel on load, so when the access
    // token expires they all get a 401 at the same instant and each one used to
    // start its own refresh with the SAME refresh token. SimpleJWT is configured
    // with ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION, so the first refresh
    // to land blacklists that token and every sibling refresh is then rejected —
    // which the caller reads as "session expired" and force-logs-out a user whose
    // session is perfectly valid. Collapsing concurrent callers onto one in-flight
    // request means the rotation happens exactly once and everyone reads the result.
    //
    // Only the refresh endpoint saying no (400/401), or no refresh token at all,
    // ends the session: that resolves false and the caller logs out. A dropped
    // connection, a timeout or a 5xx during a backend restart says nothing about
    // the session, so it rejects with an error instead and the tokens are kept —
    // the next request simply tries the refresh again.
    if (this._refreshInFlight) return this._refreshInFlight;

    // Checked before the shared promise exists: returning from inside it before
    // its first await left that settled `false` stored as "in flight" for good.
    const refresh = localStorage.getItem('tta_refresh');
    if (!refresh) return false;

    this._refreshInFlight = (async () => {
      const t = timeoutSignal(REQUEST_TIMEOUT_MS);
      try {
        const res = await fetch(`${API_BASE_URL}/auth/token/refresh/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh }),
          signal: t.signal,
        });

        if (res.status === 400 || res.status === 401) return false;
        if (!res.ok) throw new Error(SERVER_UNREACHABLE_MESSAGE);

        const data = await res.json();
        localStorage.setItem('tta_token', data.access);
        if (data.refresh) {
          localStorage.setItem('tta_refresh', data.refresh);
        }
        return true;
      } catch (err) {
        if (err.name === 'AbortError') {
          throw new Error('The server took too long to respond. Please try again.');
        }
        throw new Error(SERVER_UNREACHABLE_MESSAGE);
      } finally {
        t.clear();
        // Cleared only after the result is settled, so a later 401 can refresh again.
        this._refreshInFlight = null;
      }
    })();

    return this._refreshInFlight;
  }

  /**
   * Login — POST /auth/login
   */
  async login(email, password) {
    // Skip the request() helper — login must never send a stale token in the
    // Authorization header, as DRF will reject the request before it reaches
    // the credential-checking logic and return 401.
    const res = await fetch(`${API_BASE_URL}/auth/login/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    const contentType = res.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
      throw new Error(`Server error (${res.status}): non-JSON response from login endpoint`);
    }

    const data = await res.json();

    if (!res.ok) {
      let message = data.message || data.detail;
      if (!message) {
        const firstKey = Object.keys(data).find(k => Array.isArray(data[k]));
        message = firstKey ? `${firstKey}: ${data[firstKey][0]}` : 'Invalid credentials';
      }
      throw new Error(message);
    }

    return data;
  }

  async requestOTP(phone) {
    const res = await fetch(`${API_BASE_URL}/auth/otp/request/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'Failed to send OTP');
    return data;
  }

  async verifyOTP(phone, code) {
    const res = await fetch(`${API_BASE_URL}/auth/otp/verify/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone, code }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'OTP verification failed');
    return data;
  }

  /**
   * Get current user profile
   */
  async getProfile() {
    return this.request('/auth/profile/');
  }

  /**
   * Update current user profile
   */
  async updateProfile(profileData) {
    return this.request('/auth/profile/', {
      method: 'PUT',
      body: JSON.stringify(profileData),
    });
  }

  async changePassword({ oldPassword, newPassword, newPassword2 }) {
    const data = await this.request('/auth/change-password/', {
      method: 'POST',
      body: JSON.stringify({
        old_password: oldPassword,
        new_password: newPassword,
        new_password2: newPassword2,
      }),
    });
    // The server revokes every refresh token on a password change, including
    // this tab's. Adopt the fresh pair it returns so this tab can keep refreshing.
    if (data?.tokens?.access) {
      localStorage.setItem('tta_token', data.tokens.access);
      if (data.tokens.refresh) {
        localStorage.setItem('tta_refresh', data.tokens.refresh);
      }
    }
    return data;
  }
}

// Export singleton
const apiService = new APIService();
export default apiService;

// ============================================
// TRIALS API
// ============================================
export const trialsAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.status && filters.status !== 'all') params.append('status', filters.status);
    if (filters.trialType && filters.trialType !== 'all') params.append('trial_type', filters.trialType);
    if (filters.season && filters.season !== 'all') params.append('season', filters.season);
    if (filters.search) params.append('search', filters.search);
    if (filters.dateFilter) params.append('date_filter', filters.dateFilter);
    if (filters.sort) params.append('sort', filters.sort);
    if (filters.page) params.append('page', filters.page);
    if (filters.limit) params.append('limit', filters.limit);
    const qs = params.toString();
    return apiService.request(`/trials/${qs ? `?${qs}` : ''}`);
  },

  getById: async (id) => {
    return apiService.request(`/trials/${id}/`);
  },

  create: async (trialData) => {
    return apiService.request('/trials/', {
      method: 'POST',
      body: JSON.stringify(trialData),
    });
  },

  // Bulk PUT. It REPLACES the city list, so the server requires an optimistic
  // lock token whenever `assignedCities` is present: include the `updatedAt`
  // you loaded as `expectedUpdatedAt`, or the save is refused with 409
  // `missing_version_token`. Without it, a list loaded before someone else
  // added a city silently removed that city on save.
  //
  // Nothing calls this today — the project screen uses addCity / updateCity /
  // removeCity / patch instead. Documented here so the first caller that needs
  // it does not have to discover the 409 by hitting it.
  update: async (id, trialData) => {
    return apiService.request(`/trials/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(trialData),
    });
  },

  patch: async (id, trialData) => {
    return apiService.request(`/trials/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify(trialData),
    });
  },

  // A trial or city that CSR still uses answers 409 csr_in_use; resending with
  // confirmCsr removes it anyway (D-022: CSR never blocks TTA).
  delete: async (id, { confirmCsr = false } = {}) => {
    return apiService.request(`/trials/${id}/${confirmCsr ? '?confirmCsr=true' : ''}`, { method: 'DELETE' });
  },

  checkNameExists: async (name) => {
    const data = await apiService.request(`/trials/check-name/?name=${encodeURIComponent(name)}`);
    return data.exists;
  },

  // City sub-endpoints — operate on a specific trial's city
  addCity: async (trialId, cityData) => {
    return apiService.request(`/trials/${trialId}/cities/`, {
      method: 'POST',
      body: JSON.stringify(cityData),
    });
  },

  updateCity: async (trialId, cityCode, data) => {
    return apiService.request(`/trials/${trialId}/cities/${encodeURIComponent(cityCode)}/`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  },

  removeCity: async (trialId, cityCode, { confirmCsr = false } = {}) => {
    const confirm = confirmCsr ? '?confirmCsr=true' : '';
    return apiService.request(`/trials/${trialId}/cities/${encodeURIComponent(cityCode)}/${confirm}`, {
      method: 'DELETE',
    });
  },
};

// ============================================
// REP MANAGEMENT API
// ============================================
export const repAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.city && filters.city !== 'all') params.append('city', filters.city);
    if (filters.region && filters.region !== 'all') params.append('region', filters.region);
    if (filters.search) params.append('search', filters.search);
    if (filters.sort) params.append('sort', filters.sort);
    if (filters.page) params.append('page', filters.page);
    if (filters.limit) params.append('limit', filters.limit);
    // Rows without the logo/MoU contents, plus hasLogo/hasMou and
    // repLogoText/mouDocumentText (see components/rep/repFiles.js).
    if (filters.withoutFiles) params.append('files', '0');
    const qs = params.toString();
    return apiService.request(`/reps/${qs ? `?${qs}` : ''}`);
  },

  // Every REP as id + name + cityAssignments, with NO logo and NO MoU. Use this
  // for any picker. `getAll` carries the attachments as base64 inside each row:
  // measured on production 2026-09-07, 66 REPs came to 25.7 MB (18.4 MB on the
  // wire), of which 17.44 MB was logos and 8.13 MB MoU PDFs.
  getOptions: async () => {
    return apiService.request('/reps/options/');
  },

  // A REP's logo/MoU as a real file URL for <img src> or a link — the bytes are
  // fetched only when something displays them.
  //
  // `updatedAt` is REQUIRED, not decorative. The response carries a long
  // max-age, and this is what makes that safe: replacing an attachment changes
  // updatedAt, which changes the URL, so a superseded image is unreachable
  // rather than merely unlikely to be shown. Pass the REP's updatedAt straight
  // from whatever list or record you already hold.
  logoUrl: (id, updatedAt) =>
    `${API_BASE_URL}/reps/${id}/logo/?v=${encodeURIComponent(updatedAt || '')}`,
  mouUrl: (id, updatedAt) =>
    `${API_BASE_URL}/reps/${id}/mou/?v=${encodeURIComponent(updatedAt || '')}`,

  // The logo as a data URL, for the PDF builder — jsPDF needs bytes, not a URL.
  // These endpoints are behind auth, so a bare fetch() would 401; this sends the
  // bearer token. Returns null when there is no logo (404) rather than throwing,
  // because a missing logo must never stop a slip from printing.
  getLogoDataUrl: async (id, updatedAt) => {
    try {
      const token = localStorage.getItem('tta_token');
      const res = await fetch(repAPI.logoUrl(id, updatedAt), {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) return null;
      const blob = await res.blob();
      return await new Promise((resolve) => {
        const r = new FileReader();
        r.onload = () => resolve(r.result);
        r.onerror = () => resolve(null);
        r.readAsDataURL(blob);
      });
    } catch {
      return null;
    }
  },

  // One stored file ('logo' or 'mou') as a Blob, for display or download.
  // Unlike getLogoDataUrl this THROWS on any failure: callers decide from the
  // row's hasLogo/hasMou that the file exists, so a failure here is an error to
  // show with a Retry, not an absence.
  getFileBlob: async (id, kind, updatedAt) => {
    const url = kind === 'mou' ? repAPI.mouUrl(id, updatedAt) : repAPI.logoUrl(id, updatedAt);
    const send = () => {
      const token = localStorage.getItem('tta_token');
      return fetch(url, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    };
    let res = await send();
    if (res.status === 401 && await apiService.refreshToken()) res = await send();
    if (!res.ok) throw new Error(`File request failed (${res.status})`);
    return res.blob();
  },

  getById: async (id) => {
    return apiService.request(`/reps/${id}/`);
  },

  create: async (repData) => {
    return apiService.request('/reps/', {
      method: 'POST',
      body: JSON.stringify(repData),
    });
  },

  update: async (id, repData) => {
    return apiService.request(`/reps/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(repData),
    });
  },

  delete: async (id) => {
    return apiService.request(`/reps/${id}/`, { method: 'DELETE' });
  },

  search: async (query) => {
    return apiService.request(`/reps/?search=${encodeURIComponent(query)}`);
  },

  // Assignment management
  addAssignment: async (repId, assignmentData) => {
    return apiService.request(`/reps/${repId}/assignments/`, {
      method: 'POST',
      body: JSON.stringify(assignmentData),
    });
  },

  updateAssignment: async (repId, assignmentId, data) => {
    return apiService.request(`/reps/${repId}/assignments/${assignmentId}/`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  deleteAssignment: async (repId, assignmentId) => {
    return apiService.request(`/reps/${repId}/assignments/${assignmentId}/`, {
      method: 'DELETE',
    });
  },
};

// ============================================
// TRIAL CITIES API
// ============================================
export const trialCitiesAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.region && filters.region !== 'All') params.append('region', filters.region);
    if (filters.search) params.append('search', filters.search);
    const qs = params.toString();
    return apiService.request(`/trial-cities/${qs ? `?${qs}` : ''}`);
  },

  getByCode: async (code) => {
    return apiService.request(`/trial-cities/${encodeURIComponent(code)}/`);
  },

  create: async (cityData) => {
    return apiService.request('/trial-cities/', {
      method: 'POST',
      body: JSON.stringify(cityData),
    });
  },

  update: async (code, cityData) => {
    return apiService.request(`/trial-cities/${encodeURIComponent(code)}/`, {
      method: 'PUT',
      body: JSON.stringify(cityData),
    });
  },

  delete: async (code) => {
    return apiService.request(`/trial-cities/${encodeURIComponent(code)}/`, {
      method: 'DELETE',
    });
  },

  codeExists: async (code) => {
    try {
      await apiService.request(`/trial-cities/${encodeURIComponent(code)}/`);
      return true;
    } catch {
      return false;
    }
  },
};

// ============================================
// VENDORS API
// ============================================
export const vendorsAPI = {
  getBanks: async () => {
    return apiService.request('/banks/');
  },

  getCompanyTypes: async () => {
    return apiService.request('/company-types/');
  },

  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.status && filters.status !== 'all') params.append('status', filters.status);
    if (filters.vendorType && filters.vendorType !== 'all') params.append('vendor_type', filters.vendorType);
    if (filters.search) params.append('search', filters.search);
    if (filters.sort) params.append('sort', filters.sort);
    if (filters.state) params.append('state', filters.state);
    if (filters.city) params.append('city', filters.city);
    if (filters.limit) params.append('limit', filters.limit);
    const qs = params.toString();
    return apiService.request(`/vendors/${qs ? `?${qs}` : ''}`);
  },

  // Every vendor exactly as `getAll` returns it, minus `panCardImageUrl`, newest
  // first, unpaginated. Use this for any picker. `getAll({ limit: 1000 })` is
  // ~26 MB, 99% of it base64 PAN card images that only the Vendors page shows.
  getOptions: async () => {
    return apiService.request('/vendors/options/');
  },

  // The Vendors page list: `getOptions` rows plus `hasPanCard` and
  // `panCardImagePrefix`, so the page knows about a PAN card without carrying it.
  getSlim: async () => {
    return apiService.request('/vendors/slim/');
  },

  // One vendor's stored PAN card as { blob, contentType, fileName }. Pass the
  // vendor's updatedAt: a replaced file changes it, so it is a new address.
  getPanCard: async (id, updatedAt) => {
    return apiService.downloadFile(
      `/vendors/${id}/pan-card/?v=${encodeURIComponent(updatedAt || '')}`
    );
  },

  getById: async (id) => {
    return apiService.request(`/vendors/${id}/`);
  },

  create: async (vendorData) => {
    return apiService.request('/vendors/', {
      method: 'POST',
      body: JSON.stringify(vendorData),
    });
  },

  update: async (id, vendorData) => {
    return apiService.request(`/vendors/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(vendorData),
    });
  },

  // Partial update — only the provided fields change (e.g. bank-detail
  // corrections), unlike update()'s full PUT which requires every field.
  patch: async (id, vendorData) => {
    return apiService.request(`/vendors/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify(vendorData),
    });
  },

  // Correct only a vendor's bank fields — used by the Banking screen to fix a
  // bounced payment before re-submission. Gated by the 'payments' grant, so a
  // payments user can do it without full vendor edit.
  updateBankDetails: async (id, bankData) => {
    return apiService.request(`/vendors/${id}/bank-details/`, {
      method: 'PATCH',
      body: JSON.stringify(bankData),
    });
  },

  delete: async (id) => {
    return apiService.request(`/vendors/${id}/`, { method: 'DELETE' });
  },
};

// ============================================
// PERMISSIONS API (UI-managed RBAC)
// ============================================
export const permissionsAPI = {
  // Module registry + separation-of-duties pairs, for building the grant grid
  getModules: async () => {
    return apiService.request('/permissions/modules/');
  },

  // Current user's effective grants — used to hide UI
  getMine: async () => {
    return apiService.request('/permissions/me/');
  },

  // SUPER_ADMIN: all users with a grants summary
  listUsers: async () => {
    return apiService.request('/permissions/users/');
  },

  // SUPER_ADMIN: one user's grants
  getUserPermissions: async (userId) => {
    return apiService.request(`/permissions/users/${userId}/`);
  },

  // SUPER_ADMIN: replace a user's grants. grants = { module: { can_view, can_edit } }
  setUserPermissions: async (userId, grants) => {
    return apiService.request(`/permissions/users/${userId}/`, {
      method: 'PUT',
      body: JSON.stringify({ grants }),
    });
  },

  // A user requests access to one or more modules
  createRequest: async (modules, note = '') => {
    return apiService.request('/permissions/requests/', {
      method: 'POST',
      body: JSON.stringify({ modules, note }),
    });
  },

  // The requester's own request history
  myRequests: async () => {
    return apiService.request('/permissions/requests/mine/');
  },

  // SUPER_ADMIN: pending requests inbox
  listRequests: async () => {
    return apiService.request('/permissions/requests/');
  },

  // SUPER_ADMIN: decide a request. decision = 'approve' | 'reject'; grants required for approve
  decideRequest: async (requestId, decision, grants = {}) => {
    return apiService.request(`/permissions/requests/${requestId}/decide/`, {
      method: 'POST',
      body: JSON.stringify({ decision, grants }),
    });
  },

  // SUPER_ADMIN: grant-change audit trail, newest first. Optional target filter
  getAuditLog: async ({ userId, page = 1 } = {}) => {
    const params = new URLSearchParams({ page });
    if (userId) params.set('user_id', userId);
    return apiService.request(`/permissions/audit-log/?${params}`);
  },

  // SUPER_ADMIN: create a login for a new user. REP/ADMIN start with zero
  // grants (granted on this page); SUPER_ADMIN bypasses grants entirely.
  createUser: async ({ firstName, lastName, email, password, role = 'REP' }) => {
    return apiService.request('/auth/register/', {
      method: 'POST',
      body: JSON.stringify({
        first_name: firstName,
        last_name: lastName,
        email,
        password,
        password2: password,
        role,
      }),
    });
  },

  // SUPER_ADMIN: permanently delete a user. Self-delete is rejected.
  deleteUser: async (userId) => {
    return apiService.request(`/permissions/users/${userId}/`, { method: 'DELETE' });
  },
};

// ============================================
// PAYMENTS API
// ============================================
export const paymentsAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.status && filters.status !== 'all') params.append('status', filters.status);
    if (filters.vendor) params.append('vendor', filters.vendor);
    if (filters.search) params.append('search', filters.search);
    const qs = params.toString();
    return apiService.request(`/payments/${qs ? `?${qs}` : ''}`);
  },

  getById: async (id) => {
    return apiService.request(`/payments/${id}/`);
  },

  create: async (paymentData) => {
    return apiService.request('/payments/', {
      method: 'POST',
      body: JSON.stringify(paymentData),
    });
  },

  update: async (id, paymentData) => {
    return apiService.request(`/payments/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(paymentData),
    });
  },

  delete: async (id) => {
    return apiService.request(`/payments/${id}/`, { method: 'DELETE' });
  },
};

// ============================================
// CONFIG API (Admin dropdown options)
// ============================================
export const configAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.category) params.append('category', filters.category);
    if (filters.active) params.append('active', filters.active);
    if (filters.search) params.append('search', filters.search);
    const qs = params.toString();
    return apiService.request(`/config/${qs ? `?${qs}` : ''}`);
  },

  getByCategory: async (category) => {
    return apiService.request(`/config/?category=${category}&active=true`);
  },

  create: async (data) => {
    return apiService.request('/config/', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  update: async (id, data) => {
    return apiService.request(`/config/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  delete: async (id) => {
    return apiService.request(`/config/${id}/`, { method: 'DELETE' });
  },

  // Rename a config value in place; for project_name this cascades to every record
  // that copied the old string (trials, trial cities, work orders).
  rename: async (category, oldValue, newValue) => {
    return apiService.request('/config/rename/', {
      method: 'POST',
      body: JSON.stringify({ category, oldValue, newValue }),
    });
  },

  bulk: async (items) => {
    return apiService.request('/config/bulk/', {
      method: 'POST',
      body: JSON.stringify({ items }),
    });
  },

  getCategories: async () => {
    return apiService.request('/config-categories/');
  },
};

// ============================================
// WORK ORDERS API
// ============================================
export const workOrdersAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.vendor) params.append('vendor', filters.vendor);
    if (filters.type) params.append('type', filters.type);
    if (filters.status) params.append('status', filters.status);
    if (filters.search) params.append('search', filters.search);
    if (filters.sort) params.append('sort', filters.sort);
    if (filters.page) params.append('page', filters.page);
    if (filters.limit) params.append('limit', filters.limit);
    const qs = params.toString();
    return apiService.request(`/work-orders/${qs ? `?${qs}` : ''}`);
  },

  getById: async (id) => {
    return apiService.request(`/work-orders/${id}/`);
  },

  create: async (data) => {
    return apiService.request('/work-orders/', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  update: async (id, data) => {
    return apiService.request(`/work-orders/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  delete: async (id) => {
    return apiService.request(`/work-orders/${id}/`, { method: 'DELETE' });
  },

  resolveBounced: async (id) => {
    return apiService.request(`/work-orders/${id}/resolve-bounced/`, { method: 'POST' });
  },
};

// ============================================
// PAYMENT REQUESTS API
// ============================================
export const paymentRequestsAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.vendor) params.append('vendor', filters.vendor);
    if (filters.workOrder) params.append('workOrder', filters.workOrder);
    if (filters.search) params.append('search', filters.search);
    if (filters.sort) params.append('sort', filters.sort);
    if (filters.page) params.append('page', filters.page);
    if (filters.limit) params.append('limit', filters.limit);
    const qs = params.toString();
    return apiService.request(`/payment-requests/${qs ? `?${qs}` : ''}`);
  },

  getById: async (id) => {
    return apiService.request(`/payment-requests/${id}/`);
  },

  create: async (data) => {
    return apiService.request('/payment-requests/', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  update: async (id, data) => {
    return apiService.request(`/payment-requests/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  patch: async (id, data) => {
    return apiService.request(`/payment-requests/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  },

  delete: async (id) => {
    return apiService.request(`/payment-requests/${id}/`, { method: 'DELETE' });
  },

  // Non-destructive "Resolve" for a bounced payment: marks it resolved so it
  // leaves "Needs Resolution" and moves to Past Payments. Touches no money/TDS.
  resolve: async (id, body = {}) => {
    return apiService.request(`/payment-requests/${id}/resolve/`, {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },
};

// ============================================
// Payment Batches API
// ============================================
export const paymentBatchesAPI = {
  getAll: async () => {
    return apiService.request('/payment-batches/');
  },

  create: async (data) => {
    return apiService.request('/payment-batches/', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },
};

// ============================================
// TDS API
// ============================================
export const tdsAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.status) params.append('status', filters.status);
    if (filters.month) params.append('month', filters.month);
    if (filters.vendor) params.append('vendor', filters.vendor);
    const qs = params.toString();
    return apiService.request(`/tds/${qs ? `?${qs}` : ''}`);
  },

  getSummary: async (month) => {
    const qs = month ? `?month=${encodeURIComponent(month)}` : '';
    return apiService.request(`/tds/summary/${qs}`);
  },

  markDeposited: async (month) => {
    return apiService.request('/tds/mark_deposited/', {
      method: 'POST',
      body: JSON.stringify({ month }),
    });
  },
};

// ============================================
// COURIER API
// ============================================
export const courierAPI = {
  getAll: async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.status) params.append('status', filters.status);
    if (filters.trial) params.append('trial', filters.trial);
    if (filters.city) params.append('city', filters.city);
    if (filters.deleted) params.append('deleted', 'true');
    const qs = params.toString();
    return apiService.request(`/courier/shipments/${qs ? `?${qs}` : ''}`);
  },

  restore: async (id) => {
    return apiService.request(`/courier/shipments/${id}/restore/`, { method: 'POST' });
  },

  getById: async (id) => {
    return apiService.request(`/courier/shipments/${id}/`);
  },

  create: async (data) => {
    return apiService.request('/courier/shipments/', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  update: async (id, data) => {
    return apiService.request(`/courier/shipments/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  },

  delete: async (id) => {
    return apiService.request(`/courier/shipments/${id}/`, { method: 'DELETE' });
  },

  dispatch: async (id, data) => {
    return apiService.request(`/courier/shipments/${id}/dispatch/`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  transit: async (id, note = '') => {
    return apiService.request(`/courier/shipments/${id}/transit/`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    });
  },

  deliver: async (id, data) => {
    return apiService.request(`/courier/shipments/${id}/deliver/`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  return: async (id, note = '') => {
    return apiService.request(`/courier/shipments/${id}/return/`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    });
  },

  lost: async (id, note = '') => {
    return apiService.request(`/courier/shipments/${id}/lost/`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    });
  },

  updateItem: async (shipmentId, itemId, data) => {
    return apiService.request(`/courier/shipments/${shipmentId}/items/${itemId}/`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  },
};

// ============================================
// CHANGES API — one small request answering "has anything changed?" for every
// area an open screen shows. See src/hooks/useLiveUpdates.js.
// ============================================
export const changesAPI = {
  get: async (areas) => apiService.request(`/changes/?areas=${encodeURIComponent(areas.join(','))}`),
};

// ============================================
// REPORTS API
// Each report has its own endpoint gated by its own grant key, so a user can
// be given a single report without any operational-module access.
// ============================================
export const reportsAPI = {
  socialMedia: async () => apiService.request('/reports/social-media/'),
  paymentAudit: async () => apiService.request('/reports/payment-audit/'),
  vendorAudit: async () => apiService.request('/reports/vendor-audit/'),
  trialSpend: async () => apiService.request('/reports/trial-spend/'),
  trials: async () => apiService.request('/reports/trials/'),
};

// ============================================
// CSR API — org side only (/api/csr/...), gated by the `csr` grant.
// The external client/partner surface (/api/client/) is a later, gated phase.
// ============================================
function csrCrud(base) {
  return {
    getAll: async (params = {}) => {
      const qs = new URLSearchParams(params).toString();
      return apiService.request(`${base}/${qs ? `?${qs}` : ''}`);
    },
    getById: async (id) => apiService.request(`${base}/${id}/`),
    create: async (data) =>
      apiService.request(`${base}/`, { method: 'POST', body: JSON.stringify(data) }),
    update: async (id, data) =>
      apiService.request(`${base}/${id}/`, { method: 'PUT', body: JSON.stringify(data) }),
    // One field, without resending the record. A PUT would have to carry every
    // required field, and the GET body cannot simply be echoed back: the
    // project serializer refuses `workOrderId` on write.
    patch: async (id, data) =>
      apiService.request(`${base}/${id}/`, { method: 'PATCH', body: JSON.stringify(data) }),
    delete: async (id) => apiService.request(`${base}/${id}/`, { method: 'DELETE' }),
  };
}

// A save that carries files: the record's JSON goes in the `data` part beside
// them, and the server writes the record and the files in one transaction, so a
// refused file leaves no record behind and no half-applied edit. `parts` maps a
// part name to a value or a list of values; empty ones are left out.
function csrSaveWithFiles(base) {
  return async (id, data, parts = {}) => {
    const body = new FormData();
    body.append('data', JSON.stringify(data));
    Object.entries(parts).forEach(([name, value]) => {
      [].concat(value).forEach((v) => {
        if (v !== null && v !== undefined && v !== '') body.append(name, v);
      });
    });
    const res = await apiService.rawFetch(
      id ? `${base}/${id}/` : `${base}/`,
      { method: id ? 'PUT' : 'POST', body },
      UPLOAD_TIMEOUT_MS,
    );
    return res.json();
  };
}

// /*#__PURE__*/ is load-bearing, not decoration. These objects are built by
// calling a factory at module scope, and a bundler cannot prove such a call is
// side-effect-free on its own — so it keeps every one of them, in every bundle
// that touches this file. That is how the external funder's build came to
// contain all 40 internal CSR endpoints plus the module inventory: ClientApp
// imports AuthContext, which imports this module for login/refresh, and the
// whole domain surface rode along. The annotation lets the funder build drop
// what it never calls. Keep it on any new export here.
export const csrAPI = /*#__PURE__*/ {
  // delete is a soft delete on the server; getAll({ deleted: true }) is the
  // super admin's Deleted list, and restore brings a grant back from it.
  projects: {
    ...(/*#__PURE__*/ csrCrud('/csr/projects')),
    restore: async (id) => apiService.request(`/csr/projects/${id}/restore/`, { method: 'POST' }),
  },
  activities: /*#__PURE__*/ csrCrud('/csr/activities'),
  activityTypes: /*#__PURE__*/ csrCrud('/csr/activity-types'),
  reports: {
    ...(/*#__PURE__*/ csrCrud('/csr/reports')),
    // The report and its upload in one request: parts { file } or
    // { removeFile: 'true' }. id null creates.
    saveWithFile: /*#__PURE__*/ csrSaveWithFiles('/csr/reports'),
  },
  // A report's uploaded copy. Kept off the report payload on purpose: lists
  // carry only hasFile / uploadedFileName / uploadedFileSize, and the bytes
  // travel only through these calls.
  reportFile: {
    upload: async (reportId, file) => {
      const body = new FormData();
      body.append('file', file);
      const res = await apiService.rawFetch(
        `/csr/reports/${reportId}/file/`, { method: 'POST', body }, UPLOAD_TIMEOUT_MS,
      );
      return res.json();
    },
    download: async (reportId) => apiService.downloadFile(`/csr/reports/${reportId}/file/`),
    remove: async (reportId) => {
      await apiService.rawFetch(`/csr/reports/${reportId}/file/`, { method: 'DELETE' });
    },
  },
  // Photos from an activity, for the funder's Overview. Listing carries no
  // bytes; each photo is fetched on its own.
  activityPhotos: {
    list: async (activityId) => apiService.request(`/csr/activities/${activityId}/photos/`),
    upload: async (activityId, file) => {
      const body = new FormData();
      body.append('file', file);
      const res = await apiService.rawFetch(
        `/csr/activities/${activityId}/photos/`, { method: 'POST', body }, UPLOAD_TIMEOUT_MS,
      );
      return res.json();
    },
    remove: async (activityId, photoId) => {
      await apiService.rawFetch(`/csr/activities/${activityId}/photos/${photoId}/`, { method: 'DELETE' });
    },
    file: async (activityId, photoId) => apiService.downloadFile(`/csr/activities/${activityId}/photos/${photoId}/`),
  },
  // A funder's uploaded logo or login image (kind: 'logo' | 'login-image').
  // Returns the branding row with its logoFile / loginImageFile summaries.
  brandingImage: {
    upload: async (brandingId, kind, file) => {
      const body = new FormData();
      body.append('file', file);
      const res = await apiService.rawFetch(
        `/csr/branding/${brandingId}/image/${kind}/`, { method: 'POST', body }, UPLOAD_TIMEOUT_MS,
      );
      return res.json();
    },
    remove: async (brandingId, kind) => {
      const res = await apiService.rawFetch(`/csr/branding/${brandingId}/image/${kind}/`, { method: 'DELETE' });
      return res.json();
    },
  },
  // The funder's INBOUND grant contract and its promised outputs, staff side.
  // The contract has no /api/client/ counterpart. Its deliverables do: the
  // funder portal reads /api/client/deliverables/ (title, status, counts, due
  // date) for every deliverable whose visibleToClient is on. Never call these
  // two from anything the funder portal renders.
  workOrders: /*#__PURE__*/ csrCrud('/csr/work-orders'),
  deliverables: /*#__PURE__*/ csrCrud('/csr/deliverables'),
  expenseTags: /*#__PURE__*/ csrCrud('/csr/expense-tags'),
  contacts: /*#__PURE__*/ csrCrud('/csr/contacts'),
  // D-037: the people a grant names as contacts, stored once. D-044: CSR
  // staff who can edit grants write it on CSR > Contacts; only admins delete.
  people: /*#__PURE__*/ csrCrud('/csr/people'),
  // Funder onboarding — admin-only endpoint (SUPER_ADMIN/ADMIN). Creates the
  // CSR_CLIENT login + project link in one atomic call; role is fixed server-side.
  clients: {
    list: async () => apiService.request('/csr/clients/'),
    onboard: async (data) =>
      apiService.request('/csr/clients/', { method: 'POST', body: JSON.stringify(data) }),
    // Revoke / restore a funder's access. Reversible flag, not a delete — the
    // funder keeps their reports and certificate when access is restored.
    setAccess: async (id, isActive) =>
      apiService.request(`/csr/clients/${id}/access/`, {
        method: 'PATCH',
        body: JSON.stringify({ isActive }),
      }),
    // Admin sets a forgotten funder's password. Only refresh tokens are revoked:
    // an open tab keeps working until its access token expires.
    resetPassword: async (id, password) =>
      apiService.request(`/csr/clients/${id}/password/`, {
        method: 'POST',
        body: JSON.stringify({ password }),
      }),
    // Admin sets the other grants this login may also open (D-025). The list
    // replaces the whole set.
    setYears: async (id, extraProjectIds) =>
      apiService.request(`/csr/clients/${id}/years/`, {
        method: 'PATCH',
        body: JSON.stringify({ extraProjectIds }),
      }),
  },
  // Server-authoritative Utilisation Certificate (totals computed server-side).
  utilisationCertificate: async (projectId) =>
    apiService.request(`/csr/projects/${projectId}/utilisation-certificate/`),
  // The TTA trials conducted under a grant. Its own endpoint because a CSR
  // operator holds the csr grant, not trials, so /trials/ answers them 403.
  grantTrials: async (projectId) =>
    apiService.request(`/csr/projects/${projectId}/trials/`),
  // D-019: the cities a grant on this TTA project + season may fund.
  grantCityOptions: async (projectRefId, season) =>
    apiService.request(
      `/csr/projects/city-options/?projectRefId=${encodeURIComponent(projectRefId)}&season=${encodeURIComponent(season || '')}`,
    ),
  // Exactly what this grant's funder would get, in one call, for "Preview as
  // funder": { projects, project, activities, reports, deliverables, athletes,
  // certificate, branding }. yearId opens another grant on the funder's year
  // list, as the portal's ?project_id= does.
  funderView: async (projectId, yearId) =>
    apiService.request(yearId
      ? `/csr/projects/${projectId}/funder-view/?project_id=${yearId}`
      : `/csr/projects/${projectId}/funder-view/`),
  // White-label branding — admin-managed CRUD (SUPER_ADMIN/ADMIN).
  branding: {
    ...(/*#__PURE__*/ csrCrud('/csr/branding')),
    // The branding and its images in one request: parts { logo, 'login-image',
    // remove: [kind, ...] }. id null creates.
    saveWithImages: /*#__PURE__*/ csrSaveWithFiles('/csr/branding'),
  },
  athletes: /*#__PURE__*/ csrCrud('/csr/athletes'),
  // Many athletes for one grant from a spreadsheet. A dry run only checks; a
  // real run saves every row or none, and a refusal (400) carries the per-row
  // errors on err.response.data.
  athletesBulk: async (projectId, rows, dryRun) =>
    apiService.request(`/csr/projects/${projectId}/athletes/bulk/`, {
      method: 'POST',
      body: JSON.stringify({ dryRun, rows }),
    }),
  // The partners an activity or a partner contact may name: the TTA Admin
  // vendor-name master entries whose service type is Partner (owner, 10 Oct
  // 2026). Read-only on purpose, and deliberately NOT csrCrud — the list is
  // defined in TTA Admin, and CSR only picks from it.
  partners: {
    getAll: async (params = {}) => {
      const qs = new URLSearchParams(params).toString();
      return apiService.request(`/csr/partners/${qs ? `?${qs}` : ''}`);
    },
  },
  // D-021: CSR partners are vendor names picked from the TTA Admin master
  // list, plus a partner type and an address. The vendor itself cannot change
  // on an edit, so update is a PATCH.
  partnerRecords: {
    getAll: async (params = {}) => {
      const qs = new URLSearchParams(params).toString();
      return apiService.request(`/csr/partner-records/${qs ? `?${qs}` : ''}`);
    },
    getById: async (id) => apiService.request(`/csr/partner-records/${id}/`),
    create: async (data) =>
      apiService.request('/csr/partner-records/', { method: 'POST', body: JSON.stringify(data) }),
    update: async (id, data) =>
      apiService.request(`/csr/partner-records/${id}/`, { method: 'PATCH', body: JSON.stringify(data) }),
    delete: async (id) => apiService.request(`/csr/partner-records/${id}/`, { method: 'DELETE' }),
    vendorOptions: async () => apiService.request('/csr/partner-records/vendor-options/'),
    vendorRecords: async (vendorNameId) => {
      const qs = new URLSearchParams({ vendorNameId }).toString();
      return apiService.request(`/csr/partner-records/vendor-records/?${qs}`);
    },
    delivered: async (id) => apiService.request(`/csr/partner-records/${id}/delivered/`),
  },
};

// ============================================
// CLIENT API — external funder portal (/api/client/...). Read-only, scoped to
// the caller's one project by the backend (CSR_CLIENT role).
// ============================================
export const clientAPI = {
  project: async (projectId) =>
    apiService.request(projectId ? `/client/project/?project_id=${projectId}` : '/client/project/'),
  activities: async (projectId) =>
    apiService.request(projectId ? `/client/activities/?project_id=${projectId}` : '/client/activities/'),
  reports: async (projectId) =>
    apiService.request(projectId ? `/client/reports/?project_id=${projectId}` : '/client/reports/'),
  // The uploaded copy of one published report. 404 unless the report is the
  // funder's own and published.
  reportFile: async (reportId) => apiService.downloadFile(`/client/reports/${reportId}/file/`),
  // Deliverable progress only — the grant contract behind them stays internal.
  deliverables: async (projectId) =>
    apiService.request(projectId ? `/client/deliverables/?project_id=${projectId}` : '/client/deliverables/'),
  // White-label branding: public by slug (pre-auth login), and the funder's own
  // branding post-auth (skins the portal without a slug in the URL).
  // One photo of an activity the funder can see, fetched with their token. The
  // version is in the query so a replaced photo is never a stale cached one.
  activityPhoto: async (activityId, photoId, version) => apiService.downloadFile(
    `/client/activities/${activityId}/photos/${photoId}/?v=${encodeURIComponent(version || '')}`,
  ),
  brandingBySlug: async (slug) => withBrandImages(await apiService.request(`/client/branding/${slug}/`)),
  myBranding: async (projectId) =>
    withBrandImages(await apiService.request(projectId ? `/client/my-branding/?project_id=${projectId}` : '/client/my-branding/')),
  // The funder's own Utilisation Certificate — the document they file as
  // statutory evidence. Supports optional projectId for multi-year funders.
  certificate: async (projectId) =>
    apiService.request(projectId ? `/client/certificate/?project_id=${projectId}` : '/client/certificate/'),
  // The athletes scouted under this project / funder.
  athletes: async (projectId) =>
    apiService.request(projectId ? `/client/athletes/?project_id=${projectId}` : '/client/athletes/'),
};
