/** The two sides of the login page (#482). */
export type LoginSide = "student" | "instructor";

type Query = { [key: string]: string | string[] | undefined };

/**
 * Which side to open: the one in the link; without one, the instructor's for
 * somebody on their way to a teaching page, and the student's for everybody else.
 */
export function loginSide(query: Query, locale: string): LoginSide {
  if (query.as === "instructor" || query.as === "student") return query.as;
  const next = typeof query.next === "string" ? query.next : "";
  return new RegExp(`^/${locale}/teaching(/|$)`).test(next) ? "instructor" : "student";
}

/** Where a login ends when nobody asked for a certain page. */
export function homeAfterLogin(side: LoginSide, role: string | undefined, locale: string): string {
  if (role === "admin") return `/${locale}/admin`;
  return side === "instructor" ? `/${locale}/teaching` : `/${locale}/dashboard`;
}
