/** Which side of the login page opens, and where it leads (#482). */
import { describe, expect, it } from "vitest";

import { homeAfterLogin, loginSide } from "./login-side";

describe("loginSide", () => {
  it("is the student's, unless the link says otherwise", () => {
    expect(loginSide({}, "ar")).toBe("student");
    expect(loginSide({ as: "instructor" }, "ar")).toBe("instructor");
    expect(loginSide({ as: "admin" }, "ar")).toBe("student");
    expect(loginSide({ next: "/ar/learn/x" }, "ar")).toBe("student");
  });

  it("is the instructor's on the way to a teaching page", () => {
    expect(loginSide({ next: "/ar/teaching" }, "ar")).toBe("instructor");
    expect(loginSide({ next: "/ar/teaching/profile" }, "ar")).toBe("instructor");
    expect(loginSide({ next: "/ar/teaching-tips" }, "ar")).toBe("student");
    // The person's own choice wins.
    expect(loginSide({ next: "/ar/teaching", as: "student" }, "ar")).toBe("student");
  });
});

it("leads everybody to their own pages", () => {
  expect(homeAfterLogin("student", "student", "en")).toBe("/en/dashboard");
  expect(homeAfterLogin("instructor", "instructor", "en")).toBe("/en/teaching");
  expect(homeAfterLogin("instructor", "admin", "en")).toBe("/en/admin");
  expect(homeAfterLogin("student", undefined, "en")).toBe("/en/dashboard");
});
