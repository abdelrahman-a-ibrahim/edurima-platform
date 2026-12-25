/** Money typed by a person ("1250.50") to minor units; null when it isn't an amount. */
export function toMinor(value: string): number | null {
  const text = value.trim();
  return /^\d{1,6}(\.\d{1,2})?$/.test(text) ? Math.round(Number(text) * 100) : null;
}
