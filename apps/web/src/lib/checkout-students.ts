/** Who a place in a course for ages 9 to 17 is for (#374). */
import type { components } from "./api/schema";

export type CheckoutStudents = components["schemas"]["CheckoutStudentsOut"];
export type CheckoutStudent = components["schemas"]["CheckoutStudentOut"];

/**
 * The people to show as possible students: the children, and the caller when
 * they are a student themselves (a parent isn't listed among the students).
 */
export function possibleStudents(options: CheckoutStudents): CheckoutStudent[] {
  const parent = ["birth_date_needed", "choose_student"].includes(options.me.problem ?? "");
  return parent ? options.children : [options.me, ...options.children];
}

/** The student from the address, or the only one who can take the place. */
export function chosenStudent(
  options: CheckoutStudents,
  wanted: string | string[] | undefined,
): CheckoutStudent | null {
  const able = possibleStudents(options).filter((s) => s.problem === null);
  return able.find((s) => s.id === wanted) ?? (able.length === 1 ? able[0] : null);
}

/** Who can wait for a seat: the same people, and a child whose guardian will pay. */
export function waitlistStudents(options: CheckoutStudents): CheckoutStudent[] {
  return possibleStudents(options).filter(
    (s) => s.problem === null || s.problem === "guardian_buys",
  );
}
