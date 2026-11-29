'use client';

import { ChartPie, HandCoins, LoaderCircle, ShieldCheck } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { ApiError, auth } from '@/lib/api';
import { signedIn, useSession } from '@/lib/session';
import Orb from '@/components/ui/Orb';

/** Kept in step with the backend's DEMO_MAX_MESSAGES and DEMO_KEEP_DAYS. */
const DEMO_MESSAGES = 20;
const DEMO_KEEP_DAYS = 7;

const SAMPLE = [
  { icon: HandCoins, text: 'Salary, monthly spends and 4 loans' },
  { icon: ChartPie, text: '8 stocks, 6 mutual funds, PPF and EPF' },
  { icon: ShieldCheck, text: 'Health cover, and goals for retirement and a lifestyle upgrade' },
];

/**
 * The pop-up the demo link opens. It says sample data is ready, then one button makes a demo user
 * and opens the chat, so a visitor never fills a form.
 *
 * A visitor who is already in a demo goes straight back to it, so opening the link again does not
 * make a second demo user or use up the hourly limit.
 */
export default function DemoStart() {
  const router = useRouter();
  const session = useSession();

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    if (busy) return;

    if (session.status === 'signed-in' && session.user.is_demo) {
      router.replace('/');
      return;
    }

    setBusy(true);
    setError(null);

    try {
      signedIn(await auth.startDemo());
      router.replace('/');
    } catch (caught) {
      setError(describe(caught));
      setBusy(false);
    }
  }

  return (
    <div className="app-backdrop flex min-h-dvh items-center justify-center px-4 py-8">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="demo-title"
        className="glass-pane w-full max-w-[440px] p-6 sm:p-8"
      >
        <div className="flex flex-col items-center text-center">
          <Orb size={56} />

          <h1 id="demo-title" className="mt-5 text-[22px] font-semibold tracking-[-0.015em] text-primary">
            Try FinMate with sample data
          </h1>

          <p className="mt-1.5 text-[13.5px] leading-[1.5] text-secondary">
            A sample money profile is ready. Just start chatting and ask anything about it.
          </p>
        </div>

        <ul className="mt-6 flex flex-col gap-2.5">
          {SAMPLE.map(({ icon: Icon, text }) => (
            <li
              key={text}
              className="flex items-center gap-3 rounded-xl border border-line bg-panel-subtle/70 px-3.5 py-2.5 text-[13.5px] text-primary"
            >
              <Icon size={16} className="flex-none" style={{ color: 'var(--accent)' }} aria-hidden="true" />
              {text}
            </li>
          ))}
        </ul>

        <p className="mt-4 text-[12.5px] leading-[1.5] text-muted">
          You get {DEMO_MESSAGES} messages. You can upload a file too. The demo data is deleted after{' '}
          {DEMO_KEEP_DAYS} days.
        </p>

        {error && (
          <p
            role="alert"
            className="mt-4 rounded-lg px-3 py-2 text-[12.5px] leading-[1.45]"
            style={{ background: 'var(--negative-soft)', color: 'var(--negative)' }}
          >
            {error}
          </p>
        )}

        <button
          type="button"
          onClick={start}
          disabled={busy || session.status === 'loading'}
          autoFocus
          className="mt-5 flex h-11 w-full items-center justify-center gap-2 rounded-xl text-[14px] font-semibold transition disabled:cursor-not-allowed disabled:opacity-50"
          style={{ background: 'var(--gradient-send)', color: 'var(--on-accent)' }}
        >
          {busy && <LoaderCircle size={16} className="animate-spin" aria-hidden="true" />}
          Start chatting
        </button>

        <p className="mt-5 text-center text-[13px] text-secondary">
          Have an account?{' '}
          <Link href="/signin" className="font-semibold text-accent hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}

/** Turn a failed start into one line a person can act on. */
function describe(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Could not reach the server. Please try again.';

  if (error.status === 429) return error.message;

  return 'The demo could not start. Please try again.';
}
