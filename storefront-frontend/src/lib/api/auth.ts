import { apiRequest } from '@/lib/api/client';
import type { Tenant, TokenPair, UserProfile } from '@/types/auth';

export interface SignInMethods {
  guest_checkout: boolean;
  email_password: boolean;
  google: boolean;
  google_client_id: string | null;
  /** Development/test only: a stand-in for Google's button. */
  google_mock: boolean;
  phone_otp: boolean;
}

export const authApi = {
  /** Exchange the MSG91 widget's verified token for an Ecommee session. */
  widgetLogin(accessToken: string): Promise<TokenPair> {
    return apiRequest<TokenPair>('/auth/widget/login', {
      method: 'POST',
      body: { access_token: accessToken },
      cache: 'no-store',
    });
  },

  emailSignup(body: { email: string; password: string; name?: string }): Promise<TokenPair> {
    return apiRequest<TokenPair>('/auth/email/signup', { method: 'POST', body, cache: 'no-store' });
  },

  emailLogin(body: { email: string; password: string }): Promise<TokenPair> {
    return apiRequest<TokenPair>('/auth/email/login', { method: 'POST', body, cache: 'no-store' });
  },

  verifyEmail(token: string): Promise<{ verified: boolean; linked_orders: number }> {
    return apiRequest('/auth/email/verify', { method: 'POST', body: { token }, cache: 'no-store' });
  },

  forgotPassword(email: string): Promise<null> {
    return apiRequest<null>('/auth/email/password/forgot', { method: 'POST', body: { email }, cache: 'no-store' });
  },

  resetPassword(token: string, password: string): Promise<null> {
    return apiRequest<null>('/auth/email/password/reset', { method: 'POST', body: { token, password }, cache: 'no-store' });
  },

  /** Which sign-in methods this store's plan offers (guest, email and Google everywhere; phone OTP on Growth+). */
  signInMethods(): Promise<SignInMethods> {
    return apiRequest<SignInMethods>('/storefront/auth-methods', { cache: 'no-store' });
  },

  /** Phone OTP (Growth+): the server reserves one message before texting the code. */
  sendOtp(phone: string): Promise<null> {
    return apiRequest<null>('/auth/otp/send', { method: 'POST', body: { phone }, cache: 'no-store' });
  },

  verifyOtp(phone: string, code: string): Promise<TokenPair> {
    return apiRequest<TokenPair>('/auth/otp/verify', { method: 'POST', body: { phone, code }, cache: 'no-store' });
  },

  googleLogin(credential: string): Promise<TokenPair> {
    return apiRequest<TokenPair>('/auth/google/login', {
      method: 'POST',
      body: { credential },
      cache: 'no-store',
    });
  },

  /** Rotate a refresh token. Reusing a revoked one revokes every session. */
  /**
   * `forward`: the storefront domain and the shopper's IP, for callers
   * (middleware) that cannot read request headers themselves.
   */
  refresh(refreshToken: string, forward: { host?: string | null; ip?: string | null } = {}): Promise<TokenPair> {
    const headers: Record<string, string> = {};
    if (forward.host) headers['X-Forwarded-Host'] = forward.host;
    if (forward.ip) headers['X-Forwarded-For'] = forward.ip;
    return apiRequest<TokenPair>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: refreshToken },
      cache: 'no-store',
      headers,
    });
  },

  logout(refreshToken: string): Promise<null> {
    return apiRequest<null>('/auth/logout', {
      method: 'POST',
      body: { refresh_token: refreshToken },
      cache: 'no-store',
    });
  },

  me(token: string): Promise<UserProfile> {
    return apiRequest<UserProfile>('/auth/me', { token, cache: 'no-store' });
  },

  updateMe(token: string, body: { marketing_opt_in?: boolean; email?: string | null }): Promise<UserProfile> {
    return apiRequest<UserProfile>('/auth/me', { method: 'PATCH', token, body, cache: 'no-store' });
  },

  /** Erase the account. Past orders survive, stripped of the person. */
  deleteAccount(token: string): Promise<null> {
    return apiRequest<null>('/auth/me', { method: 'DELETE', token, cache: 'no-store' });
  },

  /** The storefront this API host serves. Other tenants are never listed. */
  currentTenant(): Promise<Tenant> {
    return apiRequest<Tenant>('/auth/tenant', { cache: 'no-store' });
  },
};
