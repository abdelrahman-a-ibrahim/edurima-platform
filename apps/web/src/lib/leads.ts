/** Statuses of a consulting or training request (#32), in working order. */
export const LEAD_STATUSES = ["new", "contacted", "closed"] as const;
export type LeadStatus = (typeof LEAD_STATUSES)[number];

/** Narrow a ?status= value to a known status (default: the unanswered ones). */
export function leadStatus(value: string | string[] | undefined): LeadStatus {
  return LEAD_STATUSES.find((s) => s === value) ?? "new";
}
