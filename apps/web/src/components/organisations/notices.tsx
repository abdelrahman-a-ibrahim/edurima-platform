/**
 * On "My learning" (#382): invitations that wait, to an organisation or to teach
 * (#476), and the organisations the visitor runs.
 */
import Link from "next/link";
import { connection } from "next/server";

import { ArrowForwardIcon, BuildingIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatNumber, interpolate } from "@/lib/format";
import { getMyJoining } from "@/lib/instructors";
import { getMyInvitations, getMyOrganisations } from "@/lib/organisations";

export async function OrganisationNotices({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const [invitations, organisations, joining] = await Promise.all([
    getMyInvitations(),
    getMyOrganisations(),
    getMyJoining(),
  ]);
  const o = t.organisation;
  // Most visitors have neither, and an error here is no reason to disturb the page.
  const cards = [
    ...(joining.ok && joining.data.invitation
      ? [
          {
            href: `/${locale}/teach-with-us`,
            title: t.teach.invitedTitle,
            body: t.teach.noticeBody,
          },
        ]
      : []),
    ...(invitations.ok && invitations.data.length > 0
      ? [
          {
            href: `/${locale}/join`,
            title: interpolate(o.waiting, { n: formatNumber(invitations.data.length, locale) }),
            body: o.waitingBody,
          },
        ]
      : []),
    ...(organisations.ok ? organisations.data : []).map((x) => ({
      href: `/${locale}/organisations/${x.id}`,
      title: x.name,
      body: x.manager ? o.manageBody : o.teachBody,
    })),
  ];
  if (cards.length === 0) return null;
  return (
    <ul className="mb-8 flex flex-col gap-3">
      {cards.map((card) => (
        <li key={card.href}>
          <Link
            href={card.href}
            className="border-ink bg-surface flex items-center gap-4 rounded-2xl border-2 p-4 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-0.5"
          >
            <span className="border-ink bg-teal grid size-11 shrink-0 place-items-center rounded-lg border-2 text-white">
              <BuildingIcon />
            </span>
            <span className="flex min-w-0 flex-col">
              <span className="font-display text-lg font-bold">
                <bdi>{card.title}</bdi>
              </span>
              <span className="text-ink-muted text-sm">{card.body}</span>
            </span>
            <ArrowForwardIcon className="ms-auto shrink-0" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
