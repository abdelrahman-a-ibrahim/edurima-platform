/** Tells a suspended member what they can't do, and until when (#358, #360). */
import type { Dictionary } from "@/i18n/get-dictionary";
import type { Me } from "@/lib/community";
import { formatDateTime, interpolate } from "@/lib/format";

type Props = { me: Me; locale: string; t: Dictionary["community"] };

export function SuspendedNote({ me, locale, t }: Props) {
  if (!me.suspended) return null;
  return (
    <p className="border-danger mt-6 rounded-xl border-2 px-4 py-3 font-semibold">
      {me.suspended_until
        ? interpolate(t.suspended, {
            date: formatDateTime(me.suspended_until, locale, "Africa/Cairo"),
          })
        : t.suspendedOpen}
    </p>
  );
}
