import type { Metadata } from 'next';

import DemoStart from '@/components/auth/DemoStart';

export const metadata: Metadata = { title: 'Try the demo — FinMate' };

export default function DemoPage() {
  return <DemoStart />;
}
