/** The two languages say the same thing, and the numbers add up (#385). */
import { describe, expect, it } from "vitest";

import { getCurriculum } from ".";

/** Everything that must not depend on the language: ids, numbers, code and list lengths. */
function shape(locale: "ar" | "en") {
  const c = getCurriculum(locale);
  return {
    steps: c.steps.length,
    deliverables: c.deliverables.length,
    stages: c.stages.map((s) => ({
      id: s.id,
      grades: s.grades.map((g) => ({
        id: g.id,
        ages: g.ages,
        sessions: g.sessions,
        units: g.units.map((u) => u.sessions),
        outcomes: g.outcomes.length,
      })),
    })),
    lesson: {
      minutes: c.lesson.minutes,
      steps: c.lesson.steps.map((s) => s.minutes),
      code: c.lesson.exercise.code,
      mistakes: c.lesson.mistakes.length,
      before: c.lesson.before.length,
    },
  };
}

describe("sample curriculum", () => {
  it("has the same shape in both languages", () => {
    expect(shape("ar")).toEqual(shape("en"));
  });

  it("counts the lessons of every grade right", () => {
    for (const stage of shape("en").stages) {
      for (const grade of stage.grades) {
        expect(
          grade.units.reduce((a, b) => a + b, 0),
          grade.id,
        ).toBe(grade.sessions);
      }
    }
  });

  it("fills the sample lesson exactly", () => {
    const { lesson } = shape("en");
    expect(lesson.steps.reduce((a, b) => a + b, 0)).toBe(lesson.minutes);
  });
});
