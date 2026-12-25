/** Certificates of completion (#425): reads for Server Components. */
import "server-only";

import type { components } from "./api/schema";
import { publicApi, userApi } from "./api/server";
import type { Loaded } from "./catalog";

type Schemas = components["schemas"];
export type Certificate = Schemas["CertificateOut"];
export type CertificateCheck = Schemas["CertificateCheckOut"];
export type CertificateList = Schemas["CertificateListOut"];

/** Turn one call into data, "missing" (also for a malformed id) or "unavailable". */
async function load<T>(call: () => Promise<{ data?: T; response: Response }>): Promise<Loaded<T>> {
  try {
    const { data, response } = await call();
    if (response.ok && data !== undefined) return { ok: true, data };
    const missing = response.status === 404 || response.status === 422;
    return { ok: false, reason: missing ? "missing" : "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** What anybody may know about a code. Never cached: it can be withdrawn at any time. */
export function checkCertificate(code: string): Promise<Loaded<CertificateCheck>> {
  return load(() =>
    publicApi.GET("/certificates/{code}", { params: { path: { code } }, cache: "no-store" }),
  );
}

/** The visitor's certificates; none when the API can't answer (the page has other things). */
export async function getMyCertificates(): Promise<Certificate[]> {
  const found = await load(async () => (await userApi()).GET("/me/certificates"));
  return found.ok ? found.data : [];
}

/** One certificate to print: the visitor's own, or any for an admin. */
export function getCertificate(id: string): Promise<Loaded<Certificate>> {
  return load(async () =>
    (await userApi()).GET("/me/certificates/{certificate_id}", {
      params: { path: { certificate_id: id } },
    }),
  );
}

/** The students of a group or a recorded course with what they did (admins only). */
export function listCertificates(
  item: { cohort_id: string } | { course_id: string },
): Promise<Loaded<CertificateList>> {
  return load(async () =>
    (await userApi()).GET("/admin/certificates", { params: { query: item } }),
  );
}
