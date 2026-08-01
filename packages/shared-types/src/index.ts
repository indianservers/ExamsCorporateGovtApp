export type Role = { code: string; name: string };
export type User = { public_id: string; email: string; phone_number: string | null; username: string; first_name: string; last_name: string; status: string; roles: Role[]; last_login_at: string | null; force_password_change: boolean };
export type TokenData = { access_token: string; refresh_token: string; token_type: string; expires_in: number; user: User };
export type ApiEnvelope<T> = { success: boolean; message: string; data: T; error: { code?: string; details?: unknown } | null; request_id: string };
export type Portal = "admin" | "student";
