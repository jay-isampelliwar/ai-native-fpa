import type { Metadata } from 'next';

import AuthForm from '@/components/auth/AuthForm';

export const metadata: Metadata = { title: 'Create account — FinMate' };

export default function SignUpPage() {
  return <AuthForm mode="signup" />;
}
