/**
 * A reply's markdown as the plain text a person sees on screen, for the Copy button.
 *
 * It covers the same small subset `Reply` renders: headings, lists, tables, rules, maths blocks,
 * bold, italic and inline code. Marks are dropped, list points keep a bullet or their number,
 * and a table row becomes its cells separated by tabs, so it pastes cleanly into a sheet too.
 */

const HEADING = /^\s*#{1,6}\s+/;
const BULLET = /^(\s*)[-*•]\s+/;
const TABLE_ROW = /^\s*\|/;
const TABLE_DIVIDER = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const RULE = /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;
const MATH_FENCE = /\$\$|\\\[|\\\]/g;

/** Drop bold, italic and inline code marks, keeping the words inside them. */
function unmark(line: string): string {
  return line
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*\n]+)\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1');
}

/** One table row as its cells, without the outer pipes. */
function cells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => unmark(cell.trim()));
}

export function toPlainText(markdown: string): string {
  const lines: string[] = [];

  for (const line of markdown.split('\n')) {
    if (TABLE_DIVIDER.test(line) || RULE.test(line)) continue;

    if (TABLE_ROW.test(line)) {
      lines.push(cells(line).join('\t'));
      continue;
    }

    lines.push(
      unmark(line)
        .replace(HEADING, '')
        .replace(BULLET, '$1• ')
        .replace(MATH_FENCE, ''),
    );
  }

  return lines
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}
