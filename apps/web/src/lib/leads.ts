/** Statuses of a consulting or training request (#32), in working order. */
export const LEAD_STATUSES = ["new", "contacted", "closed"] as const;
export type LeadStatus = (typeof LEAD_STATUSES)[number];

/** Who wrote (#446): an organisation, or anybody from the help page. */
export const LEAD_SOURCES = ["organisations", "questions"] as const;
export type LeadSource = (typeof LEAD_SOURCES)[number];

/** Narrow a ?source= value; anything else means both. */
export function leadSource(value: string | string[] | undefined): LeadSource | undefined {
  return LEAD_SOURCES.find((s) => s === value);
}

/** Narrow a ?status= value to a known status (default: the unanswered ones). */
export function leadStatus(value: string | string[] | undefined): LeadStatus {
  return LEAD_STATUSES.find((s) => s === value) ?? "new";
}
