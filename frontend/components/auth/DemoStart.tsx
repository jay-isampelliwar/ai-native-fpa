'use client';

import { ChartPie, ChevronDown, HandCoins, House, Landmark, LoaderCircle, ShieldCheck, type LucideIcon } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { ApiError, auth } from '@/lib/api';
import { ageToday, DEMO_PERSON, DEMO_SECTIONS, type DemoSection } from '@/lib/demoSample';
import { signedIn, useSession } from '@/lib/session';
import Orb from '@/components/ui/Orb';

/** Kept in step with the backend's DEMO_MAX_MESSAGES and DEMO_KEEP_DAYS. */
const DEMO_MESSAGES = 20;
const DEMO_KEEP_DAYS = 7;

const ICONS: Record<DemoSection['key'], LucideIcon> = {
  'cash-flow': HandCoins,
  loans: Landmark,
  investments: ChartPie,
  assets: House,
  cover: ShieldCheck,
};

/**
 * The pop-up the demo link opens. It says who the sample person is and what money data they have,
 * each section with its key numbers and a click to see the full list. Then one button makes a demo
 * user and opens the chat, so a visitor never fills a form.
 *
 * A visitor who is already in a demo goes straight back to it, so opening the link again does not
 * make a second demo user or use up the hourly limit.
 */
export default function DemoStart() {
  const router = useRouter();
  const session = useSession();

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<Set<DemoSection['key']>>(new Set());

  function toggle(key: DemoSection['key']) {
    setOpen((current) => {
      const next = new Set(current);

      if (next.has(key)) next.delete(key);
      else next.add(key);

      return next;
    });
  }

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
        className="glass-pane w-full max-w-[480px] p-6 sm:p-8"
      >
        <div className="flex flex-col items-center text-center">
          <Orb size={56} />

          <h1 id="demo-title" className="mt-5 text-[22px] font-semibold tracking-[-0.015em] text-primary">
            Try FinMate with sample data
          </h1>

          <p className="mt-1.5 text-[13.5px] leading-[1.5] text-secondary">
            A sample money profile is ready. Just start chatting and ask anything about it.
          </p>

          <p className="mt-3 rounded-lg border border-line bg-panel-subtle/70 px-3.5 py-1.5 text-[13px] font-medium text-primary">
            {DEMO_PERSON.name}, {ageToday(DEMO_PERSON.born)}, {DEMO_PERSON.work} in {DEMO_PERSON.city}, plans to retire at{' '}
            {DEMO_PERSON.retireAt}
          </p>
        </div>

        <ul className="mt-6 flex flex-col gap-2">
          {DEMO_SECTIONS.map((section) => (
            <SectionRow
              key={section.key}
              section={section}
              icon={ICONS[section.key]}
              open={open.has(section.key)}
              onToggle={() => toggle(section.key)}
            />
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

/** One section of the sample: its title and key numbers, opening to the full list below. */
function SectionRow({
  section,
  icon: Icon,
  open,
  onToggle,
}: {
  section: DemoSection;
  icon: LucideIcon;
  open: boolean;
  onToggle: () => void;
}) {
  const panelId = `demo-section-${section.key}`;

  return (
    <li className="rounded-xl border border-line bg-panel-subtle/70">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={panelId}
        className="flex w-full items-center gap-3 px-3.5 py-2.5 text-left"
      >
        <Icon size={16} className="flex-none" style={{ color: 'var(--accent)' }} aria-hidden="true" />

        <span className="min-w-0 flex-1">
          <span className="block text-[13.5px] font-medium text-primary">{section.title}</span>
          <span className="tabular block text-[12.5px] leading-[1.45] text-secondary">{section.summary}</span>
        </span>

        <ChevronDown
          size={15}
          className={`flex-none text-muted transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      {open && (
        <div id={panelId} className="flex flex-col gap-3 border-t border-line px-3.5 py-3">
          {section.groups.map((group, index) => (
            <div key={group.heading ?? index}>
              {group.heading && (
                <p className="mb-1 text-[11.5px] font-medium tracking-[0.02em] text-muted uppercase">{group.heading}</p>
              )}

              <ul className="flex flex-col gap-1">
                {group.lines.map((line) => (
                  <li key={line.label} className="flex items-baseline justify-between gap-3 text-[12.5px]">
                    <span className="text-secondary">{line.label}</span>
                    {line.value && <span className="tabular text-right text-primary">{line.value}</span>}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </li>
  );
}

/** Turn a failed start into one line a person can act on. */
function describe(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Could not reach the server. Please try again.';

  if (error.status === 429) return error.message;

  return 'The demo could not start. Please try again.';
}
