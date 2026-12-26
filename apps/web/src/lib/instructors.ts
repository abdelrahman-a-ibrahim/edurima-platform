/**
 * Who teaches (#466), for Server Components: public profiles, the instructor's
 * own and the admin's list. Request-time reads: links to photos live for a few
 * minutes only, so none of this is cached.
 */
import "server-only";

import type { components } from "./api/schema";
import { publicApi, userApi } from "./api/server";
import type { Loaded } from "./catalog";

type Schemas = components["schemas"];
export type InstructorCard = Schemas["InstructorCardOut"];
export type Instructor = Schemas["InstructorOut"];
export type MyProfile = Schemas["MyProfileOut"];
export type Joining = Schemas["JoiningOut"];
export type AdminApplication = Schemas["AdminApplicationOut"];
export type Invitation = Schemas["TeachingInvitationOut"];
export type AdminProfile = Schemas["AdminProfileOut"];

type Answer<T> = { data?: T; response: Response };

/** One read; "missing" for a 404. */
async function load<T>(call: () => Promise<Answer<T>>): Promise<Loaded<T>> {
  try {
    const { data, response } = await call();
    if (response.ok && data !== undefined) return { ok: true, data };
    return { ok: false, reason: response.status === 404 ? "missing" : "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Everybody with a published profile. */
export function listInstructors(): Promise<Loaded<InstructorCard[]>> {
  return load(() => publicApi.GET("/catalog/instructors"));
}

/** One instructor's page. */
export function getInstructor(slug: string): Promise<Loaded<Instructor>> {
  return load(() => publicApi.GET("/catalog/instructors/{slug}", { params: { path: { slug } } }));
}

/** Who teaches a group; empty when it can't be loaded (the group matters more). */
export async function getGroupInstructors(slug: string): Promise<InstructorCard[]> {
  const result = await load(() =>
    publicApi.GET("/catalog/cohorts/{slug}/instructors", { params: { path: { slug } } }),
  );
  return result.ok ? result.data : [];
}

/** The visitor's own profile; "missing" until they write one. */
export function getMyProfile(): Promise<Loaded<MyProfile>> {
  return load(async () => (await userApi()).GET("/instructor/profile"));
}

/** Every profile, those that wait first. */
export function listAdminProfiles(): Promise<Loaded<AdminProfile[]>> {
  return load(async () => (await userApi()).GET("/admin/instructor-profiles"));
}

/** Where the visitor stands on the way to teaching (#476). */
export function getMyJoining(): Promise<Loaded<Joining>> {
  return load(async () => (await userApi()).GET("/me/instructor-application"));
}

/** Applications to teach, those that wait first. */
export function listApplications(): Promise<Loaded<AdminApplication[]>> {
  return load(async () => (await userApi()).GET("/admin/instructor-applications"));
}

/** Invitations to teach, the open ones first. */
export function listInvitations(): Promise<Loaded<Invitation[]>> {
  return load(async () => (await userApi()).GET("/admin/instructor-invitations"));
}
