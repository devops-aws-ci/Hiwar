/** TypeScript mirrors of the backend Pydantic schemas (app/schemas/). */

export interface Token {
  access_token: string;
  token_type: string;
}

export interface User {
  id: number;
  email: string;
  display_name: string;
  full_name: string | null;
  title: string | null;
  status_text: string | null;
  avatar_color: string;
  is_imported: boolean;
  created_at: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  full_name?: string | null;
}

export interface ProfileUpdatePayload {
  display_name?: string;
  full_name?: string | null;
  title?: string | null;
  status_text?: string | null;
  avatar_color?: string;
}
