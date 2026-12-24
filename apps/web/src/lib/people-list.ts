/**
 * Reads lists of people that a school pastes or loads from a CSV file (#382).
 * Excel separates cells with a comma, a semicolon or a tab, depending on the
 * computer's language, so all three work. The API checks everything again.
 */

/** Cells of each line; quotes may hold a separator, and "" is a quote inside them. */
export function readRows(text: string): string[][] {
  return text
    .replace(/^\uFEFF/, "")
    .split(/\r?\n/)
    .map((line) => {
      const cells = [""];
      let quoted = false;
      for (let i = 0; i < line.length; i++) {
        const c = line[i]!;
        if (c === '"' && quoted && line[i + 1] === '"') cells[cells.length - 1] += line[++i];
        else if (c === '"') quoted = !quoted;
        else if (!quoted && /[,;\t،]/.test(c)) cells.push("");
        else cells[cells.length - 1] += c;
      }
      return cells.map((cell) => cell.trim());
    })
    .filter((cells) => cells.some(Boolean));
}

/** Arabic digits as Latin ones. */
function latin(text: string): string {
  return text.replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660));
}

/** "2014-03-09", or "9/3/2014" with the day first as in Egypt, as YYYY-MM-DD; null if unreadable. */
export function readDate(text: string): string | null {
  const value = latin(text);
  const iso = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$/.exec(value);
  const local = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/.exec(value);
  const [year, month, day] = iso
    ? [iso[1], iso[2], iso[3]]
    : local
      ? [local[3], local[2], local[1]]
      : [];
  if (!year || !month || !day) return null;
  const result = `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
  // A date like 31 February moves to March: refuse it.
  const real = new Date(`${result}T00:00:00Z`);
  return !Number.isNaN(real.getTime()) && real.toISOString().startsWith(result) ? result : null;
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export type Invitee = { email: string; full_name: string };
export type Pupil = { full_name: string; birth_date: string; username: string | null };
/** What could be read, and the numbers of the lines that couldn't (from 1). */
export type Read<T> = { rows: T[]; wrong: number[] };

/** A first line of titles ("Name, Email") has nothing usable in it: skip it. */
function read<T>(text: string, one: (cells: string[]) => T | null): Read<T> {
  const result: Read<T> = { rows: [], wrong: [] };
  readRows(text).forEach((cells, i) => {
    const row = one(cells);
    if (row) result.rows.push(row);
    else if (i > 0 || cells.some((c) => /[\d@٠-٩]/.test(c))) result.wrong.push(i + 1);
  });
  return result;
}

/** Lines of "name, email" in any order. */
export function readInvitees(text: string): Read<Invitee> {
  return read(text, (cells) => {
    const email = cells.find((c) => EMAIL.test(c));
    const full_name = cells.find((c) => c && c !== email);
    return email && full_name ? { email, full_name } : null;
  });
}

/** Lines of "name, birth date, username"; the username can be left out. */
export function readPupils(text: string): Read<Pupil> {
  return read(text, ([full_name, born, username]) => {
    const birth_date = readDate(born ?? "");
    return full_name && birth_date
      ? { full_name, birth_date, username: username?.toLowerCase() || null }
      : null;
  });
}

/** A CSV file that Excel opens in Arabic, whose cells never run as formulas. */
export function toCsv(rows: string[][]): string {
  const cell = (value: string) => {
    const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
    return `"${safe.replaceAll('"', '""')}"`;
  };
  return "\uFEFF" + rows.map((row) => row.map(cell).join(",")).join("\r\n");
}
