import { describe, expect, it } from "vitest";

import { readDate, readInvitees, readPupils, readRows, toCsv } from "./people-list";

describe("people lists", () => {
  it("splits on what Excel uses and keeps quoted separators", () => {
    expect(readRows('\uFEFFa,b\r\n"x, y";z\n\n"say ""hi""\"\tq')).toEqual([
      ["a", "b"],
      ["x, y", "z"],
      ['say "hi"', "q"],
    ]);
  });

  it("reads dates with the day first, also in Arabic digits", () => {
    expect(readDate("2014-3-9")).toBe("2014-03-09");
    expect(readDate("9/3/2014")).toBe("2014-03-09");
    expect(readDate("٩/٣/٢٠١٤")).toBe("2014-03-09");
    for (const bad of ["31/2/2014", "3/14/2014", "2014", "", "9/3/14"]) {
      expect(readDate(bad), bad).toBeNull();
    }
  });

  it("finds name and email in any order, skips titles and reports bad lines", () => {
    expect(
      readInvitees("Name,Email\nMona Adel,mona@example.com\nali@example.com;Ali\nNour"),
    ).toEqual({
      rows: [
        { full_name: "Mona Adel", email: "mona@example.com" },
        { full_name: "Ali", email: "ali@example.com" },
      ],
      wrong: [4],
    });
    // A bad first line isn't taken for titles.
    expect(readInvitees("Mona,mona@example").wrong).toEqual([1]);
  });

  it("reads students, with or without a username", () => {
    expect(
      readPupils("الاسم,تاريخ الميلاد\nعمر علي,9/3/2014\nLaila,2013-01-02,Laila.7A\nX,soon"),
    ).toEqual({
      rows: [
        { full_name: "عمر علي", birth_date: "2014-03-09", username: null },
        { full_name: "Laila", birth_date: "2013-01-02", username: "laila.7a" },
      ],
      wrong: [4],
    });
  });

  it("writes cells that never run as formulas", () => {
    expect(toCsv([["=1+1", 'a "b"']])).toContain(`"'=1+1","a ""b"""`);
  });
});
