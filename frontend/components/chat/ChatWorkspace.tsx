'use client';

import { AnimatePresence, MotionConfig, motion } from 'framer-motion';
import { ArrowDown } from 'lucide-react';
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

import { ApiError, conversations, runs } from '@/lib/api';
import { firstNameOf } from '@/lib/format';
import { useSession } from '@/lib/session';
import { cancelRun, followRun, streamMessage, type Outgoing, type StreamHandlers } from '@/lib/stream';
import type {
  ApprovalDecision,
  ApprovalEdits,
  ApprovalState,
  ConversationDetail,
  DocumentView,
  FormBlock,
  FormSubmission,
  FormValue,
  ToolStep,
  UiBlockEntry,
} from '@/lib/types';
import { useUploads } from '@/lib/useUploads';
import ChatComposer from '@/components/chat/ChatComposer';
import ChatHeader from '@/components/chat/ChatHeader';
import { OPEN_FORM_EVENT, type OpenFormDetail } from '@/components/blocks/EmptyCard';
import FormPanel from '@/components/forms/FormPanel';
import ImportPanel from '@/components/imports/ImportPanel';
import MessageTimeline, { type Turn } from '@/components/chat/MessageTimeline';
import SuggestedPrompts from '@/components/chat/SuggestedPrompts';
import Orb from '@/components/ui/Orb';
import ThinkingOrb from '@/components/ui/ThinkingOrb';
import { orbStateForTool } from '@/lib/orb/tools';

const newId = () => Math.random().toString(36).slice(2, 10);

/** The one ease every chat entrance uses: fast out, soft landing. */
const EASE = [0.22, 1, 0.36, 1] as const;

/** How close to the bottom, in px, still counts as reading the newest words. */
const NEAR_BOTTOM = 80;

/** The gap, in px, kept above a just-sent message when it is scrolled to the top of the pane. */
const ANCHOR_GAP = 24;

/** "Good morning" before noon, "Good afternoon" until five, "Good evening" after. */
function greeting(now: Date): string {
  const hour = now.getHours();

  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';

  return 'Good evening';
}

/** Replace the step with the same id, or add it at the end if it is new. */
function upsertStep(steps: ToolStep[], step: ToolStep): ToolStep[] {
  return steps.some((item) => item.id === step.id)
    ? steps.map((item) => (item.id === step.id ? step : item))
    : [...steps, step];
}

/** Replace the block with the same id, or add it at the end if it is new. */
function upsertBlock(blocks: UiBlockEntry[], entry: UiBlockEntry): UiBlockEntry[] {
  return blocks.some((item) => item.id === entry.id)
    ? blocks.map((item) => (item.id === entry.id ? entry : item))
    : [...blocks, entry];
}

/** The form open beside the chat: which reply and block opened it, and what it starts with. */
interface OpenForm {
  answerId: string;
  blockId: string;
  block: FormBlock;
}

/** Mark every step still running as ended, for a reply that was stopped or failed. */
function closeSteps(steps: ToolStep[] | undefined, status: 'stopped' | 'error'): ToolStep[] | undefined {
  return steps?.map((step) => (step.status === 'running' ? { ...step, status } : step));
}

/** The line the backend adds to a message for its attached uploads, such as "Attached: plan.xlsx (document 12)." */
const ATTACHED_LINE = /(?:^|\n+)Attached: (.+?)\.(?: Please read (?:it|them)\.)?\s*$/;

const ATTACHED_FILE = /^(.*) \(document (\d+)\)$/;

/**
 * Split a saved user message into the words the person wrote and the files that came with it, so
 * the ids the planner reads are never drawn, and the file cards come back under the reply.
 */
function splitAttached(text: string): { text: string; names: string[]; documentIds: number[] } {
  const found = ATTACHED_LINE.exec(text);

  if (!found) return { text, names: [], documentIds: [] };

  const files = found[1].split(', ').map((part) => ATTACHED_FILE.exec(part)).filter((match): match is RegExpExecArray => match !== null);

  return {
    text: text.slice(0, found.index).trim(),
    names: files.map((match) => match[1]),
    documentIds: files.map((match) => Number(match[2])),
  };
}

/** Turn a saved chat into the turns the timeline draws. */
function turnsFrom(detail: ConversationDetail): Turn[] {
  const turns: Turn[] = [];
  let carried: number[] = [];

  for (const message of detail.messages) {
    const user = message.role === 'user';
    const split = user ? splitAttached(message.text) : null;

    turns.push({
      id: `m${message.id}`,
      role: user ? 'user' : 'planner',
      text:
        message.role === 'assistant' && message.status === 'failed' && !message.text
          ? 'This reply could not be completed.'
          : (split?.text ?? message.text),
      at: new Date(message.created_at),
      failed: message.status === 'failed',
      stopped: message.status === 'cancelled',
      tools: message.tools,
      blocks: message.blocks ?? [],
      form: message.form ?? null,
      ...(split?.names.length ? { attached: split.names } : {}),
      ...(!user && carried.length ? { documentIds: carried } : {}),
    });

    carried = split ? split.documentIds : [];
  }

  return turns;
}

/**
 * The chat pane.
 *
 * Mounted fresh for every chat: the shell changes its key on New Chat and on picking
 * a past chat, so no state from one conversation can leak into the next.
 *
 * With `openConversationId` set, the saved messages are loaded first. If a reply in
 * that chat is still being written, the pane rejoins its run and the words carry on
 * arriving, exactly as if the person had never left.
 *
 * Leaving a chat stops listening but does not stop the run. The reply keeps being
 * written on the server, and opening the chat again picks it up.
 *
 * `onActivity` tells the shell which chat this is and that the history list should
 * refresh: once when a message starts a run, and again when the reply ends.
 *
 * A reply can pause on an approval card, such as before a delete. The stream ends there and the
 * composer frees up. Pressing Remove or Keep it tells the backend and listens to the same run again.
 * Sending a new message instead counts as a reject on the backend, so the card shows as skipped.
 *
 * A tool can open a form. It opens on the right half of the screen with the chat on the left, and
 * `onFormChange` tells the shell to hide the history list so each side gets half. On a phone the form
 * covers the screen. Sending it starts a turn like a typed message, with the form instead of text.
 * Closing it tells no one; the reply that opened it keeps a button to open it again.
 *
 * The pane follows new words only while the person is at the bottom. Scrolling up to read stops
 * the follow and shows a "Jump to latest" button; sending a message always follows again.
 *
 * Every animation in the pane drops its movement and keeps only its fade when the system asks
 * for reduced motion; `MotionConfig` does that for all of them at once.
 */
export default function ChatWorkspace({
  userId,
  openConversationId = null,
  onActivity,
  onShowHistory,
  onFormChange,
}: {
  userId: number | null;
  openConversationId?: number | null;
  onActivity?: (conversationId: number) => void;
  onShowHistory?: () => void;
  onFormChange?: (open: boolean) => void;
}) {
  const [form, setForm] = useState<OpenForm | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  // Where the reply is: waiting for the run to start, or the planner at work. Null when idle.
  const [step, setStep] = useState<'connecting' | 'thinking' | null>(null);
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<number | null>(openConversationId);
  const [loading, setLoading] = useState(openConversationId !== null);
  const [loadFailed, setLoadFailed] = useState(false);

  const uploads = useUploads();

  // The upload whose review is open beside the chat. Only one side panel shows at a time.
  const [review, setReview] = useState<number | null>(null);

  const openReview = useCallback((documentId: number) => {
    setForm(null);
    setReview(documentId);
  }, []);

  const closeReview = useCallback(() => setReview(null), []);

  // The run writing the current reply, and whether Stop was pressed before its id arrived.
  const runId = useRef<number | null>(null);
  const stopWanted = useRef(false);

  // Aborted when the pane unmounts, so a chat that was left stops listening to its stream.
  const listening = useRef<AbortController | null>(null);

  // The latest conversation id, readable from inside a stream that started before it was known.
  const conversationIdRef = useRef(conversationId);

  const session = useSession();
  const firstName = session.status === 'signed-in' ? firstNameOf(session.user.name) : '';
  const demo = session.status === 'signed-in' && session.user.is_demo;

  const scroller = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);

  // Whether new words should keep the pane scrolled to the bottom, and whether a smooth jump there
  // is still on its way (its scroll events pass through the middle and must not unpin it).
  const pinned = useRef(true);
  const jumping = useRef(false);

  // The message just sent sits at the top of the pane while its reply grows below it. The spacer
  // after the timeline gives it room to reach the top, and shrinks to nothing as the reply fills in.
  const spacer = useRef<HTMLDivElement>(null);
  const anchorId = useRef<string | null>(null);
  const scrollToAnchor = useRef(false);
  const [away, setAway] = useState(false);

  useEffect(() => {
    conversationIdRef.current = conversationId;
  }, [conversationId]);

  useEffect(() => {
    onFormChange?.(form !== null || review !== null);
  }, [form, review, onFormChange]);

  // The shell shows the history list again when this pane goes away with a form still open.
  useEffect(() => () => onFormChange?.(false), [onFormChange]);

  useEffect(() => {
    const controller = new AbortController();

    listening.current = controller;

    return () => controller.abort();
  }, []);

  // Size the spacer so the just-sent message can sit at the top, scroll it there once, and after
  // that stay on the newest words as they arrive, unless the person scrolled up to read.
  useLayoutEffect(() => {
    const element = scroller.current;
    const gap = spacer.current;
    if (!element || !gap) return;

    const anchor = anchorId.current
      ? element.querySelector<HTMLElement>(`[data-turn-id="${anchorId.current}"]`)
      : null;

    if (!anchor) {
      gap.style.height = '0px';
      if (pinned.current) element.scrollTop = element.scrollHeight;
      return;
    }

    const top =
      anchor.getBoundingClientRect().top - element.getBoundingClientRect().top + element.scrollTop - ANCHOR_GAP;
    const content = element.scrollHeight - gap.offsetHeight;

    gap.style.height = `${Math.max(0, top + element.clientHeight - content)}px`;

    if (scrollToAnchor.current) {
      const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

      scrollToAnchor.current = false;
      jumping.current = !still;
      element.scrollTo({ top, behavior: still ? 'auto' : 'smooth' });
      return;
    }

    if (pinned.current) element.scrollTop = element.scrollHeight;
  }, [turns, step]);

  function onScroll() {
    const element = scroller.current;
    if (!element) return;

    const near = element.scrollHeight - element.scrollTop - element.clientHeight < NEAR_BOTTOM;

    if (jumping.current) {
      if (near) jumping.current = false;
      return;
    }

    pinned.current = near;
    setAway(!near);
  }

  /** Scroll to the newest words and follow them again. */
  function jumpToLatest() {
    const element = scroller.current;
    if (!element) return;

    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

    pinned.current = true;
    jumping.current = !still;
    setAway(false);
    element.scrollTo({ top: element.scrollHeight, behavior: still ? 'auto' : 'smooth' });
  }

  /** Put the caret back in the composer when a turn finishes, so typing needs no click. */
  useEffect(() => {
    if (!busy && !loading) composer.current?.focus();
  }, [busy, loading]);

  /** The stream callbacks for one answer turn, each writing into that turn only. */
  function handlersFor(answerId: string): StreamHandlers {
    function amend(change: (turn: Turn) => Turn) {
      setTurns((current) => current.map((turn) => (turn.id === answerId ? change(turn) : turn)));
    }

    return {
      onRun: (run) => {
        setStep('thinking');
        setConversationId(run.conversation_id);
        onActivity?.(run.conversation_id);
        runId.current = run.run_id;
        if (stopWanted.current) void cancelRun(run.run_id);
      },
      onSnapshot: (text) => {
        setStep('thinking');
        amend((turn) => ({ ...turn, text }));
      },
      onToken: (piece) => {
        setStep('thinking');
        amend((turn) => ({ ...turn, text: turn.text + piece }));
      },
      onTool: (tool) => {
        setStep('thinking');
        amend((turn) => ({ ...turn, tools: upsertStep(turn.tools ?? [], tool) }));
      },
      onBlock: (entry) => {
        amend((turn) => ({ ...turn, blocks: upsertBlock(turn.blocks ?? [], entry) }));
        if (entry.block.type === 'form') setForm({ answerId, blockId: entry.id, block: entry.block });
      },
      onApproval: (request) =>
        amend((turn) => ({ ...turn, approval: { request, state: 'pending', at: turn.text.length } })),
      onDone: (text) => amend((turn) => ({ ...turn, text })),
      onCancelled: (text) =>
        amend((turn) => ({ ...turn, text: text || turn.text, stopped: true, tools: closeSteps(turn.tools, 'stopped') })),
      onError: (message) =>
        amend((turn) => ({ ...turn, text: turn.text || message, failed: true, tools: closeSteps(turn.tools, 'error') })),
    };
  }

  /** Run one stream to its end, then reset the working state. A pane that was left says nothing. */
  async function listen(answerId: string, start: (handlers: StreamHandlers, signal?: AbortSignal) => Promise<void>) {
    const signal = listening.current?.signal;
    const handlers = handlersFor(answerId);
    const began = Date.now();

    setBusy(true);
    setStep('connecting');

    await start(handlers, signal).catch(() => {
      if (signal?.aborted) return;

      handlers.onError('The planner could not be reached. Check that the backend is running.');
    });

    if (signal?.aborted) return;

    // Time at work only: a wait on an approval card falls between two listens and is not counted.
    const worked = Date.now() - began;
    setTurns((current) =>
      current.map((turn) => (turn.id === answerId ? { ...turn, workedMs: (turn.workedMs ?? 0) + worked } : turn)),
    );

    const finishedIn = runId.current === null ? null : conversationIdRef.current;

    runId.current = null;
    stopWanted.current = false;
    setStep(null);
    setBusy(false);

    if (finishedIn !== null) onActivity?.(finishedIn);
  }

  // Open a past chat: load its messages, then rejoin its run if a reply is still being written.
  useEffect(() => {
    if (openConversationId === null) return;

    let live = true;

    conversations
      .get(openConversationId)
      .then((detail) => {
        if (!live) return;

        const loaded = turnsFrom(detail);
        const active = detail.active_run;

        anchorId.current = null;
        setTurns(loaded);
        setLoading(false);

        const answer = loaded.at(-1);

        if (active && answer?.role === 'planner') {
          runId.current = active.run_id;
          void listen(answer.id, (handlers, signal) => followRun(active.run_id, handlers, signal));
        }
      })
      .catch(() => {
        if (!live) return;

        setLoading(false);
        setLoadFailed(true);
      });

    return () => {
      live = false;
    };
    // Runs once per mount: the shell remounts this pane to open a different chat.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openConversationId]);

  /** Set where one turn's approval card is, and its error line, if any. */
  function setApproval(answerId: string, state: ApprovalState, failure?: string) {
    setTurns((current) =>
      current.map((turn) =>
        turn.id === answerId && turn.approval ? { ...turn, approval: { ...turn.approval, state, failure } } : turn,
      ),
    );
  }

  /** Answer an approval card, with any values fixed on a confirm card, then follow the run again as it carries on. */
  async function decide(answerId: string, decision: ApprovalDecision, edits?: ApprovalEdits) {
    const request = turns.find((turn) => turn.id === answerId)?.approval?.request;
    if (!request || busy) return;

    setApproval(answerId, 'sending');

    try {
      await runs.decide(request.run_id, request.approval_id, decision, edits);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setApproval(answerId, error.message.includes('expired') ? 'expired' : 'closed', error.message);
      } else {
        setApproval(answerId, 'pending', 'That did not go through. Please try again.');
      }
      return;
    }

    setApproval(answerId, decision === 'approve' ? 'approved' : 'rejected');

    runId.current = request.run_id;
    await listen(answerId, (handlers, signal) => followRun(request.run_id, handlers, signal));
  }

  /** Start one turn from typed words or a filled form, with the user turn drawn first. */
  async function start(
    outgoing: Outgoing,
    shown: { text: string; form?: FormSubmission },
    files?: { documentIds: number[]; names: string[] },
  ) {
    if (busy || loading || (!files && uploads.reading) || typeof userId !== 'number') return;

    const answerId = newId();
    const questionId = newId();

    // Read before clearing: the chips are emptied as the message is sent, and these ids are what
    // ties the reply to the files it is about. A turn with its own files, such as an import
    // note, leaves the composer and its chips alone.
    const documentIds = files ? files.documentIds : uploads.documentIds;
    const attached = files ? files.names : uploads.attachments.map((item) => item.name);

    if (!files) {
      if (!shown.form) setDraft('');
      uploads.clear();
    }

    // A new question moves to the top of the pane, even if the person had scrolled up before sending it.
    anchorId.current = questionId;
    scrollToAnchor.current = true;
    pinned.current = true;
    jumping.current = false;
    setAway(false);
    setTurns((current) => [
      ...current.map((turn) =>
        turn.approval?.state === 'pending' ? { ...turn, approval: { ...turn.approval, state: 'skipped' as const } } : turn,
      ),
      { id: questionId, role: 'user', text: shown.text, at: new Date(), attached, form: shown.form ?? null },
      { id: answerId, role: 'planner', text: '', at: new Date(), documentIds },
    ]);

    await listen(answerId, (handlers, signal) => streamMessage(conversationId, outgoing, handlers, signal));
  }

  /**
   * After an import is saved from the review, tell the planner in one short turn. Only the file's
   * id goes with it, never its rows: the planner reads the saved counts with its own tool, so the
   * chat stays small however large the file was. Skipped while a reply is still being written.
   */
  async function announceImport(document: DocumentView) {
    if (busy) return;

    const shown = `Imported ${document.original_filename}`;

    await start(
      { message: `${shown}. Tell me what was saved and what still needs my attention.`, document_ids: [document.id] },
      { text: shown },
      { documentIds: [document.id], names: [] },
    );
  }

  async function send(message: string) {
    const trimmed = message.trim();
    const documentIds = uploads.documentIds;

    if (!trimmed && documentIds.length === 0) return;

    await start(documentIds.length ? { message: trimmed, document_ids: documentIds } : { message: trimmed }, { text: trimmed });
  }

  /** Send the open form's values as the next turn and close the form. */
  async function sendForm(values: Record<string, FormValue>) {
    if (!form || busy) return;

    const submission: FormSubmission = {
      kind: form.block.form,
      values,
      record_id: form.block.record_id,
      block_id: form.blockId,
    };

    setForm(null);
    await start({ form: submission }, { text: '', form: submission });
  }

  /** Open again the form a reply gave, from its button. */
  function openForm(answerId: string, blockId: string) {
    const entry = turns.find((turn) => turn.id === answerId)?.blocks?.find((item) => item.id === blockId);

    if (entry?.block.type === 'form') setForm({ answerId, blockId, block: entry.block });
  }

  const closeForm = useCallback(() => setForm(null), []);

  // An empty-state card's "Add a …" button opens a blank form of that kind beside the chat. The
  // form did not come from a reply's block, so it gets a made-up block id that nothing else uses.
  useEffect(() => {
    function onOpenForm(event: Event) {
      const { form: kind } = (event as CustomEvent<OpenFormDetail>).detail;

      setForm({ answerId: 'empty', blockId: `empty:${kind}:${newId()}`, block: { type: 'form', form: kind, values: {}, record_id: null } });
    }

    window.addEventListener(OPEN_FORM_EVENT, onOpenForm);

    return () => window.removeEventListener(OPEN_FORM_EVENT, onOpenForm);
  }, []);

  /** Stop the reply being written. If the run id has not arrived yet, stop it as soon as it does. */
  function stop() {
    stopWanted.current = true;
    if (runId.current !== null) void cancelRun(runId.current);
  }

  /**
   * Ask the same question again. The answer is a new run in the same conversation, so
   * the old reply stays on screen and the fresh one is added below it.
   */
  function regenerate(answerId: string) {
    const at = turns.findIndex((turn) => turn.id === answerId);
    const question = turns
      .slice(0, at)
      .findLast((turn) => turn.role === 'user');

    if (question?.form) void start({ form: question.form }, { text: '', form: question.form });
    else if (question) void send(question.text);
  }

  const streamingId = busy ? turns.at(-1)?.id : undefined;

  // The pill follows the newest tool still running; between tools it says the planner is thinking.
  const runningTool = turns.at(-1)?.tools?.findLast((tool) => tool.status === 'running');
  const pill = runningTool
    ? { state: orbStateForTool(runningTool.name), label: `${runningTool.label}…` }
    : step === 'connecting'
      ? { state: 'connecting' as const, label: 'Connecting…' }
      : { state: 'breathing' as const, label: 'Thinking…' };
  const empty = turns.length === 0 && openConversationId === null;

  const composerProps = {
    value: draft,
    onChange: setDraft,
    onSend: () => send(draft),
    onStop: stop,
    busy,
    inputRef: composer,
    attachments: uploads.attachments,
    onAttach: (files: File[]) => void uploads.add(files),
    onRemoveAttachment: uploads.remove,
    onOpenAttachment: openReview,
    onUnlockAttachment: uploads.unlock,
  };

  return (
    <MotionConfig reducedMotion="user">
    <div className="flex h-full min-h-0">
      <main aria-label="Conversation" className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <ChatHeader started={!empty} onShowHistory={onShowHistory} />

        {/* min-h-0 is load-bearing: without it this flex child will not shrink below
            its content, so it never scrolls and the column grows past the viewport. */}
        <div ref={scroller} onScroll={onScroll} className="quiet-scroll min-h-0 flex-1 overflow-y-auto pb-16">
          {empty ? (
            <div className="flex min-h-full flex-col items-center justify-center px-4 py-8 sm:px-8">
              <motion.div
                initial={{ opacity: 0, scale: 0.92 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.5, ease: EASE }}
              >
                <Orb size={64} />
              </motion.div>

              <motion.h2
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.4, delay: 0.08, ease: EASE }}
                className="mt-6 max-w-[24ch] text-center text-[30px] leading-[1.2] font-semibold tracking-[-0.025em] text-primary sm:text-[34px]">
                {greeting(new Date())}{firstName ? `, ${firstName}` : ''}! How can I assist you?
              </motion.h2>

              <motion.div
                layoutId="composer"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.4, delay: 0.14, ease: EASE }}
                className="mt-8 w-full max-w-[768px]"
              >
                <ChatComposer {...composerProps} variant="hero" />
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.4, delay: 0.22, ease: EASE }}
                className="mt-6 w-full max-w-[768px]"
              >
                <SuggestedPrompts onPick={send} demo={demo} />
              </motion.div>
            </div>
          ) : loading ? (
            <p className="mx-auto max-w-[816px] px-6 pt-4 text-[14px] text-muted">Loading conversation…</p>
          ) : loadFailed ? (
            <p className="mx-auto max-w-[816px] px-6 pt-4 text-[14px] text-negative">
              This conversation could not be opened. Start a new chat or try again.
            </p>
          ) : (
            <MessageTimeline
              turns={turns}
              streamingId={streamingId}
              busy={busy}
              openFormId={form?.blockId ?? null}
              onRegenerate={regenerate}
              onDecide={(answerId, decision, edits) => void decide(answerId, decision, edits)}
              onOpenForm={openForm}
              onOpenReview={openReview}
            />
          )}

          <AnimatePresence>
            {step && (
              <motion.div
                key="pill"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, transition: { duration: 0.12 } }}
                transition={{ duration: 0.24, ease: EASE }}
                className="mx-auto mt-4 w-full max-w-[816px] px-4 sm:px-6"
              >
                <motion.p
                  layout
                  aria-live="polite"
                  transition={{ layout: { duration: 0.22, ease: EASE } }}
                  className="relative inline-flex items-center gap-2 overflow-hidden rounded-lg border border-line bg-panel-elevated py-1 pr-3 pl-1.5"
                >
                  <ThinkingOrb state={pill.state} size={22} label="" />
                  {/* The label slides up and out as the next tool's label slides in. */}
                  <AnimatePresence mode="popLayout" initial={false}>
                    <motion.span
                      key={pill.label}
                      initial={{ opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -8 }}
                      transition={{ duration: 0.2, ease: EASE }}
                      className="thinking-shimmer text-[13.5px] font-medium whitespace-nowrap"
                    >
                      {pill.label}
                    </motion.span>
                  </AnimatePresence>
                </motion.p>
              </motion.div>
            )}
          </AnimatePresence>

          <div ref={spacer} aria-hidden />
        </div>

        {!empty && (
          <motion.div
            layoutId="composer"
            transition={{ duration: 0.42, ease: EASE }}
            className="relative mx-auto -mt-6 w-full max-w-[816px] px-1 sm:px-2"
          >
            <AnimatePresence>
              {away && (
                <motion.div
                  key="jump"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 6 }}
                  transition={{ duration: 0.18, ease: EASE }}
                  className="pointer-events-none absolute inset-x-0 -top-7 z-10 flex justify-center"
                >
                  <button
                    type="button"
                    onClick={jumpToLatest}
                    className="chip-button pointer-events-auto h-8 gap-1.5 px-3 text-[13px] font-medium shadow-[var(--shadow-card)]"
                  >
                    <ArrowDown size={13} aria-hidden="true" />
                    Jump to latest
                  </button>
                </motion.div>
              )}
            </AnimatePresence>

            <ChatComposer {...composerProps} />
          </motion.div>
        )}
      </main>

      <AnimatePresence>
        {form && (
          <motion.aside
            key={form.blockId}
            aria-label="Form"
            initial={{ opacity: 0, x: 24 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 24 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            className="fixed inset-0 z-50 min-h-0 overflow-hidden bg-panel-subtle lg:static lg:inset-auto lg:z-auto lg:flex-1 lg:border-l lg:border-line"
          >
            <FormPanel
              kind={form.block.form}
              initial={form.block.values}
              editing={form.block.record_id !== null}
              busy={busy}
              onSend={(values) => void sendForm(values)}
              onClose={closeForm}
            />
          </motion.aside>
        )}

        {review !== null && !form && (
          <motion.aside
            key={`review:${review}`}
            aria-label="Import review"
            initial={{ opacity: 0, x: 24 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 24 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            className="fixed inset-0 z-50 min-h-0 overflow-hidden bg-panel-subtle lg:static lg:inset-auto lg:z-auto lg:flex-1 lg:border-l lg:border-line"
          >
            <ImportPanel documentId={review} onClose={closeReview} onChanged={uploads.refresh} onImported={(document) => void announceImport(document)} />
          </motion.aside>
        )}
      </AnimatePresence>
    </div>
    </MotionConfig>
  );
}
