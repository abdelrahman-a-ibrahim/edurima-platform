/**
 * "Who is the student?" above the checkout form of a course for ages 9 to 17
 * (#374). Choosing is a link (`?student=`), so it works from the guardian's email
 * too. Someone who can't take the place is shown with the reason.
 */
import Link from "next/link";

import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import {
  type CheckoutStudent,
  type CheckoutStudents,
  type PlaceItem,
  possibleStudents,
} from "@/lib/checkout-students";
import { cn } from "@/lib/cn";

import { AskGuardian } from "./ask-guardian";
import { MyBirthDate } from "./my-birth-date";

export function StudentStep({
  locale,
  path,
  item,
  options,
  chosen,
  today,
  t,
}: {
  locale: Locale;
  /** This checkout page, without the choice. */
  path: string;
  item: PlaceItem;
  options: CheckoutStudents;
  chosen: CheckoutStudent | null;
  /** Cairo's date, the latest birth date the field accepts. */
  today: string;
  t: Dictionary;
}) {
  const s = t.checkout.student;
  const people = possibleStudents(options);
  const parent = !options.has_guardian && options.me.problem !== null;
  const text = { checkout: t.checkout, errors: t.errors };
  const askable = options.has_guardian && ["guardian_buys", null].includes(options.me.problem);
  return (
    <section className="flex flex-col gap-4">
      <h2 className="font-display text-lg font-bold">{s.title}</h2>
      {people.length > 0 && (
        <ul className="flex flex-col gap-3">
          {people.map((person) => (
            <li key={person.id}>
              {person.problem === null ? (
                <Link
                  href={`${path}?student=${person.id}`}
                  aria-current={person.id === chosen?.id ? "true" : undefined}
                  scroll={false}
                  className={cn(
                    "flex items-center justify-between gap-3 rounded-2xl border-2 p-4 font-semibold",
                    person.id === chosen?.id
                      ? "border-ink bg-surface shadow-[var(--shadow-chunky-sm)]"
                      : "border-stroke hover:border-ink",
                  )}
                >
                  <bdi>{person.full_name}</bdi>
                  <span className={person.id === chosen?.id ? "text-success" : "text-accent"}>
                    {person.id === chosen?.id ? s.chosen : s.choose}
                  </span>
                </Link>
              ) : (
                <p className="border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-4">
                  <bdi className="font-semibold">{person.full_name}</bdi>
                  <span className="mt-1 block text-sm">
                    {person.problem === "enrolled" && "course_id" in item
                      ? s.hasCourse
                      : (s.problems[person.problem as keyof typeof s.problems] ?? s.problems.age)}
                  </span>
                </p>
              )}
            </li>
          ))}
        </ul>
      )}

      {askable && <AskGuardian item={item} optional={options.me.problem === null} t={text} />}

      {/* A parent: add a child. Or a student of 15 to 17 with their own account. */}
      {parent && options.me.problem !== "age" && (
        <>
          {people.length === 0 && <p className="text-ink-muted">{s.addFirst}</p>}
          <ButtonLink href={`/${locale}/family`} variant="secondary" className="self-start">
            {s.addChild}
          </ButtonLink>
        </>
      )}
      {options.me.problem === "birth_date_needed" && options.children.length === 0 && (
        <MyBirthDate today={today} t={text} />
      )}
    </section>
  );
}
