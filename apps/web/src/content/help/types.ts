/**
 * Shape of the help page (#446). Plain data, one file per language, so the
 * answers can be corrected without touching components. An answer must match the
 * legal texts and what the platform does; long rules are linked, not copied.
 */

export type HelpItem = {
  /** Anchor, so support can send a link to one answer: /help#recordings. */
  id: string;
  question: string;
  /** Paragraphs. */
  answer: string[];
  /** A page of this site, without the language. */
  link?: {
    href: string;
    label: string;
    /** Load the page in full: the browser allows the camera per loaded page (#467). */
    fullLoad?: boolean;
  };
};

export type HelpTopic = { id: string; title: string; items: HelpItem[] };
