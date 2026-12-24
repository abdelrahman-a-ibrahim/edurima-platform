/** Organisations for the people in them (#382): reads for Server Components. */
import "server-only";

import { userApi } from "./api/server";
import type { components } from "./api/schema";
import type { Loaded } from "./catalog";

type Schemas = components["schemas"];
export type MyOrganisation = Schemas["MyOrganisationOut"];
export type MyInvitation = Schemas["MyInvitationOut"];
export type OrganisationHome = Schemas["OrganisationHomeOut"];
export type MyClass = Schemas["MyClassOut"];
export type ClassSummary = Schemas["ClassSummaryOut"];
export type ClassProgress = Schemas["ClassProgressOut"];
export type ClassDetail = Schemas["ClassDetailOut"];

type Client = Awaited<ReturnType<typeof userApi>>;

/** One read; "missing" also when the visitor may not see it. */
async function load<T>(
  call: (client: Client) => Promise<{ data?: T; response: Response }>,
): Promise<Loaded<T>> {
  try {
    const { data, response } = await call(await userApi());
    if (response.ok && data !== undefined) return { ok: true, data };
    const missing = response.status === 404 || response.status === 422;
    return { ok: false, reason: missing ? "missing" : "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Where the visitor manages or teaches. */
export function getMyOrganisations(): Promise<Loaded<MyOrganisation[]>> {
  return load((c) => c.GET("/me/organisations"));
}

/** The classes the visitor studies or teaches in, open now or later (#383). */
export function getMyClasses(): Promise<Loaded<MyClass[]>> {
  return load((c) => c.GET("/me/classes"));
}

/** Invitations sent to the visitor's email. */
export function getMyInvitations(): Promise<Loaded<MyInvitation[]>> {
  return load((c) => c.GET("/me/invitations"));
}

/** The organisation's page. */
export function getOrganisationHome(id: string): Promise<Loaded<OrganisationHome>> {
  return load((c) =>
    c.GET("/organisations/{organisation_id}", { params: { path: { organisation_id: id } } }),
  );
}

/** One class with its people. */
export function getClass(id: string): Promise<Loaded<ClassDetail>> {
  return load((c) => c.GET("/classes/{class_id}", { params: { path: { class_id: id } } }));
}

/** Each class the visitor may see, in a few numbers (#384). */
export function getClassSummaries(id: string): Promise<Loaded<ClassSummary[]>> {
  return load((c) =>
    c.GET("/organisations/{organisation_id}/progress", {
      params: { path: { organisation_id: id } },
    }),
  );
}

/** Everything about how one class is doing (#384). */
export function getClassProgress(id: string): Promise<Loaded<ClassProgress>> {
  return load((c) => c.GET("/classes/{class_id}/progress", { params: { path: { class_id: id } } }));
}
