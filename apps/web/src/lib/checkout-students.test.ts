/** Choosing the student of a place (#374). */
import { describe, expect, it } from "vitest";

import {
  type CheckoutStudents,
  chosenStudent,
  possibleStudents,
  waitlistStudents,
} from "./checkout-students";

const person = (id: string, problem: string | null = null) => ({ id, full_name: id, problem });
const options = (me: string | null, children: CheckoutStudents["children"] = []) => ({
  young: true,
  has_guardian: false,
  me: person("me", me),
  children,
});

describe("chosenStudent", () => {
  it("never lists a parent as a student", () => {
    const o = options("birth_date_needed", [person("sara"), person("ali", "age")]);
    expect(possibleStudents(o).map((s) => s.id)).toEqual(["sara", "ali"]);
  });
  it("takes the only one who can", () => {
    expect(chosenStudent(options("choose_student", [person("sara")]), undefined)?.id).toBe("sara");
    expect(chosenStudent(options(null), undefined)?.id).toBe("me");
  });
  it("asks when there are several, and ignores one who can't", () => {
    const o = options("birth_date_needed", [person("a"), person("b"), person("c", "age")]);
    expect(chosenStudent(o, undefined)).toBeNull();
    expect(chosenStudent(o, "b")?.id).toBe("b");
    expect(chosenStudent(o, "c")).toBeNull();
  });
});

it("lets a child wait for a seat that the guardian will pay", () => {
  expect(waitlistStudents(options("guardian_buys")).map((s) => s.id)).toEqual(["me"]);
  expect(waitlistStudents(options("age"))).toEqual([]);
});
