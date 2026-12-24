/** The sample curriculum for schools (#385). Both languages must have the same shape (tested). */

export type Unit = {
  title: string;
  /** School lessons in this unit. */
  sessions: number;
  body: string;
};

export type Grade = {
  /** Used in the address of the grade on the page. */
  id: string;
  grade: string;
  ages: string;
  title: string;
  /** Lessons in the year: the sum of its units. */
  sessions: number;
  units: Unit[];
  project: string;
  /** What a student can do at the end. */
  outcomes: string[];
};

export type Stage = {
  id: "primary" | "preparatory" | "secondary";
  title: string;
  body: string;
  grades: Grade[];
};

export type SampleLesson = {
  grade: string;
  unit: string;
  title: string;
  minutes: number;
  goal: string;
  before: string[];
  steps: { minutes: number; title: string; body: string }[];
  exercise: { question: string; code: string; answer: string };
  mistakes: string[];
  support: string;
  stretch: string;
  check: string;
};

export type Curriculum = {
  /** How we write one with a school, in order. */
  steps: { title: string; body: string }[];
  /** What the school has in hand at the end. */
  deliverables: string[];
  stages: Stage[];
  lesson: SampleLesson;
};
