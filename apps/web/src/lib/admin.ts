/**
 * Admin data for Server Components (#114). Forwards the admin's cookies, so
 * call inside <Suspense>; the API enforces the admin role on every call.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";
import type { Loaded } from "./catalog";
import type { LeadSource, LeadStatus } from "./leads";

type Cancellation = components["schemas"]["CancellationOut"];
export type AdminOrder = components["schemas"]["AdminOrderOut"];
/** Why money went back (#421). */
export type RefundReason = components["schemas"]["RefundIn"]["reason"];
export const ORDER_STATUSES = ["pending", "paid", "expired", "failed", "refunded"] as const;
export type OrderStatus = (typeof ORDER_STATUSES)[number];
/** The tabs of the orders page: a status, or the refund requests that wait (#487). */
export type OrderTab = OrderStatus | "refund_requests";

/** Narrow a ?status= value to a known tab (default: the pending queue). */
export function orderTab(value: string | string[] | undefined): OrderTab {
  if (value === "refund_requests") return value;
  return (ORDER_STATUSES as readonly string[]).includes(String(value))
    ? (value as OrderStatus)
    : "pending";
}

/** Orders in one status (pending: oldest first; others: newest first), or one by number. */
export async function listOrders(
  tab: OrderTab,
  orderNumber?: string,
): Promise<Loaded<AdminOrder[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/orders", {
      params: {
        query: {
          ...(tab === "refund_requests" ? { refund_requested: true } : { status: tab }),
          limit: 100,
          ...(orderNumber ? { order_number: orderNumber } : {}),
        },
      },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminCourse = components["schemas"]["AdminCourseOut"];
export type AdminCohort = components["schemas"]["AdminCohortOut"];
export type AdminCohortDetail = components["schemas"]["AdminCohortDetailOut"];

/** Courses to attach cohorts to. */
export async function listCourses(): Promise<Loaded<AdminCourse[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/courses");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Every cohort, newest start first. */
export async function listCohorts(): Promise<Loaded<AdminCohort[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/cohorts");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** What a cancelled group leaves to do (#465); null when it can't be read. */
export async function getCancellation(id: string): Promise<Cancellation | null> {
  try {
    const client = await userApi();
    const { data } = await client.GET("/admin/cohorts/{cohort_id}/cancellation", {
      params: { path: { cohort_id: id } },
    });
    return data ?? null;
  } catch {
    return null;
  }
}

/** One cohort with its lectures. */
export async function getCohort(id: string): Promise<Loaded<AdminCohortDetail>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/cohorts/{cohort_id}", {
      params: { path: { cohort_id: id } },
    });
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminEnrollment = components["schemas"]["AdminEnrollmentOut"];
export type AdminCoupon = components["schemas"]["AdminCouponOut"];

/** Everyone enrolled in a cohort. */
export async function listEnrollments(cohortId: string): Promise<Loaded<AdminEnrollment[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/cohorts/{cohort_id}/enrollments", {
      params: { path: { cohort_id: cohortId } },
    });
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminAttendance = components["schemas"]["AdminAttendanceOut"];

/** One lecture's attendance (#176): enrolled members first, absent ones included. */
export async function getSessionAttendance(sessionId: string): Promise<Loaded<AdminAttendance[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/sessions/{session_id}/attendance", {
      params: { path: { session_id: sessionId } },
    });
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminFeedback = components["schemas"]["AdminFeedbackOut"];

/** What the students said about a lecture, with names (#437). */
export async function getSessionFeedback(sessionId: string): Promise<Loaded<AdminFeedback[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/sessions/{session_id}/feedback", {
      params: { path: { session_id: sessionId } },
    });
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** All coupons, newest first. */
export async function listCoupons(): Promise<Loaded<AdminCoupon[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/coupons");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminCourseDetail = components["schemas"]["AdminCourseDetailOut"];

/** One course with all its texts. */
export async function getCourse(id: string): Promise<Loaded<AdminCourseDetail>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/courses/{course_id}", {
      params: { path: { course_id: id } },
    });
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type Person = components["schemas"]["AdminPersonOut"];
export type PersonDetail = components["schemas"]["AdminPersonDetailOut"];
export const ROLES = ["student", "instructor", "admin"] as const;
export type Role = (typeof ROLES)[number];

/** Accounts by name, email or username (#422), newest first; `before` is the last id seen. */
export async function listPeople(query: {
  q?: string;
  role?: Role;
  before?: string;
  limit?: number;
}): Promise<Loaded<Person[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/people", { params: { query } });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Everything about one person (#422). */
export async function getPerson(id: string): Promise<Loaded<PersonDetail>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/people/{user_id}", {
      params: { path: { user_id: id } },
    });
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminYoung = components["schemas"]["AdminYoungOut"];

/** A course's age profile, if any, and its curriculum (#370). */
export async function getYoung(id: string): Promise<Loaded<AdminYoung>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/courses/{course_id}/young", {
      params: { path: { course_id: id } },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminSeries = components["schemas"]["AdminSeriesOut"];

/** Every series of courses (#324), newest first. */
export async function listSeries(): Promise<Loaded<AdminSeries[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/series");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminLead = components["schemas"]["LeadOut"];

/** Consulting and training requests (#32), newest first; `before` is the last id seen. */
export async function listLeads(query: {
  status: LeadStatus;
  source?: LeadSource;
  before?: string;
  limit?: number;
}): Promise<Loaded<AdminLead[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/leads", { params: { query } });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type TransferSettings = components["schemas"]["TransferSettingsOut"];

/** How students pay by InstaPay (#484); a null address: nobody set one yet. */
export async function getTransferSettings(): Promise<Loaded<TransferSettings>> {
  try {
    const { data, response } = await (await userApi()).GET("/admin/transfer-settings");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type FailedEmail = components["schemas"]["SentEmailOut"];

/** Emails that failed after every try, newest first (#488). */
export async function listFailedEmails(): Promise<Loaded<FailedEmail[]>> {
  try {
    const { data, response } = await (await userApi()).GET("/admin/emails/failed");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type TeamInbox = components["schemas"]["TeamInboxOut"];

/** Where the team's emails go (#474); a null email: not set yet. */
export async function getTeamInbox(): Promise<Loaded<TeamInbox>> {
  try {
    const { data, response } = await (await userApi()).GET("/admin/team-inbox");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type LaunchCount = components["schemas"]["LaunchCountOut"];

/** How many people wait for each product to open (#454). */
export async function listLaunchAlerts(): Promise<Loaded<LaunchCount[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/launch-alerts");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type CaptureReview = components["schemas"]["FlaggedAccountOut"];

/** Accounts with repeated attempts to record videos (#169), the latest first. */
export async function listCaptureReviews(): Promise<Loaded<CaptureReview[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/capture-reviews");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminVideo = components["schemas"]["VideoOut"];

/** The video library (#13), newest first; `before` is the last id seen. */
export async function listVideos(query: {
  before?: string;
  limit?: number;
}): Promise<Loaded<AdminVideo[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/videos", { params: { query } });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminLesson = components["schemas"]["AdminLessonOut"];

/** Lessons of a recorded course (#14), in order. */
export async function listLessons(courseId: string): Promise<Loaded<AdminLesson[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/courses/{course_id}/lessons", {
      params: { path: { course_id: courseId } },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AuditEntry = components["schemas"]["AuditEntryOut"];
export const AUDIT_TARGETS = [
  "order",
  "coupon",
  "course",
  "cohort",
  "session",
  "lead",
  "video",
  "lesson",
  "series",
  "user",
  "community_space",
  "community_post",
  "instructor_profile",
  "instructor_application",
  "instructor_invitation",
  "community_comment",
  "exercise",
  "game",
  "points",
  "organisation",
  "agreement",
  "project",
  "sales",
  "team_inbox",
  "transfer_settings",
  "email",
] as const;
export type AuditTarget = (typeof AUDIT_TARGETS)[number];

/** Narrow a ?target= value to a known target kind (undefined: everything). */
export function auditTarget(value: string | string[] | undefined): AuditTarget | undefined {
  return (AUDIT_TARGETS as readonly string[]).includes(String(value))
    ? (value as AuditTarget)
    : undefined;
}

/** One page of the audit log (#153), newest first; `before` is the last id seen. */
export async function listAuditLog(query: {
  before?: string;
  target?: AuditTarget;
  limit?: number;
}): Promise<Loaded<AuditEntry[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/audit-log", {
      params: {
        query: { before: query.before, target_type: query.target, limit: query.limit ?? 50 },
      },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type Sales = components["schemas"]["SalesOut"];

/** Paid, refunded and net between two Cairo days, both included (#436). */
export async function getSales(from: string, to: string): Promise<Loaded<Sales>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/sales", {
      params: { query: { from, to } },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type ReportedContent = components["schemas"]["ReportedOut"];
export type CommunitySuspension = components["schemas"]["SuspensionOut"];
export type AdminSpace = components["schemas"]["AdminSpaceOut"];

/** Reported posts and comments waiting for a decision, hidden ones first (#361). */
export async function listCommunityReports(): Promise<Loaded<ReportedContent[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/community/reports");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Members who can't write in the community now (#361). */
export async function listCommunitySuspensions(): Promise<Loaded<CommunitySuspension[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/community/suspensions");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Every community space, closed ones too, in the order members see them (#361). */
export async function listCommunitySpaces(): Promise<Loaded<AdminSpace[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/community/spaces");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminYoungStudent = components["schemas"]["AdminYoungStudentOut"];

/** Young students, newest first (#373). */
export async function listYoungStudents(query: {
  before?: string;
  limit: number;
}): Promise<Loaded<AdminYoungStudent[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/young-students", { params: { query } });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminExercise = components["schemas"]["AdminExerciseOut"];
export type ExerciseResults = components["schemas"]["ExerciseResultsOut"];

/** The exercises of a course with their answers, drafts included (#376). */
export async function listExercises(courseId: string): Promise<Loaded<AdminExercise[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/courses/{course_id}/exercises", {
      params: { path: { course_id: courseId } },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** How each student did in one exercise (#376). */
export async function getExerciseResults(id: string): Promise<Loaded<ExerciseResults>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/exercises/{exercise_id}/results", {
      params: { path: { exercise_id: id } },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminOrganisation = components["schemas"]["OrganisationOut"];
export type AdminOrganisationDetail = components["schemas"]["OrganisationDetailOut"];
export type AdminAgreement = components["schemas"]["AgreementOut"];

/** Schools, universities and companies we have agreements with, newest first (#381). */
export async function listOrganisations(query: {
  archived?: boolean;
  before?: string;
  limit: number;
}): Promise<Loaded<AdminOrganisation[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/organisations", { params: { query } });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** One organisation with its agreements (#381). */
export async function getOrganisation(id: string): Promise<Loaded<AdminOrganisationDetail>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/organisations/{organisation_id}", {
      params: { path: { organisation_id: id } },
    });
    if (response.ok && data) return { ok: true, data };
    return {
      ok: false,
      reason: [404, 422].includes(response.status) ? "missing" : "unavailable",
    };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type AdminProject = components["schemas"]["ProjectOut"];

/** Projects with organisations (#385), or with one of them. Open ones first. */
export async function listProjects(organisationId?: string): Promise<Loaded<AdminProject[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/projects", {
      params: { query: { organisation_id: organisationId } },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

type AdminGame = components["schemas"]["AdminGameOut"];

/** Every game, drafts included (#406). */
export async function listAdminGames(): Promise<Loaded<AdminGame[]>> {
  try {
    const { data, response } = await (await userApi()).GET("/admin/games");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** One game with its file. */
export async function getAdminGame(id: string): Promise<Loaded<AdminGame>> {
  try {
    const { data, response } = await (
      await userApi()
    ).GET("/admin/games/{game_id}", { params: { path: { game_id: id } } });
    // 422: the id in the address isn't one.
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
