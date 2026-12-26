# Glossary

The words Edurima uses for its products, in code, the UI and docs. Use them the same way everywhere, in both languages. Arabic is Modern Standard Arabic, written by meaning, not translated word for word.

## Products

| Term (code) | English | Arabic | Meaning |
|---|---|---|---|
| `live` | Live course | دورة مباشرة | Several live lectures over days or weeks, of any total length (2, 4, 8+ hours). Sold as cohorts. |
| `workshop` | Live workshop | ورشة عمل مباشرة | A one-time short live event with a single session, e.g. a 2-hour "Build an MCP server". Sold as cohorts. |
| `recorded` | Recorded course | دورة مسجّلة | Self-paced videos (phase 2). |

**Series** (سلسلة, `series` in code): courses of one topic in order, such as "Kubernetes" with Level 1 and Level 2. A series can mix the three kinds above. Students buy one course or the full series; a course belongs to one series at most.

The value in the first column of the table is `courses.kind` in the database (`modules/catalog/models.py`).

**Edurima NextGen** (إديوريما للناشئين, `nextgen` in the web app, `young` in the API): programming and AI courses for ages 9 to 17. Never write "kids" or "أطفال": teenagers use it too. **Secondary school track** (مسار الثانوية): the part of it that supports the Egyptian school subject; never call it official.

## People who run things

| Term (code) | English | Arabic | Meaning |
|---|---|---|---|
| admin | Admin | أدمن | Runs the platform. Never «مدير» or «مشرف». Their pages are «لوحة الإدارة». |
| manager | Manager | مدير | Runs a school's, university's or company's classes on the platform. |
| instructor | Instructor | مدرّب | Teaches groups of Edurima. |

## Running a product

| Term (code) | English | Arabic | Meaning |
|---|---|---|---|
| cohort | Group (in the UI), cohort (in code) | مجموعة | One run of a live course or workshop, with its own start date, schedule, seats and price. |
| session | Lecture (course), session (workshop) | محاضرة | One scheduled live meeting of a cohort. A workshop has exactly one. |
| seats | Places | الأماكن | How many students a cohort takes (`seat_limit`). |

## Community

| Term (code) | English | Arabic | Meaning |
|---|---|---|---|
| community | Community | المجتمع | Where members talk and help each other. |
| space | Space | مساحة | One area of the community: for everyone, or for one course. |
| post | Post | منشور | A discussion (نقاش) or a question (سؤال). |
| comment | Comment, reply | تعليق، رد | Text under a post; replies go one level deep. |
| answer | Accepted answer | الإجابة المعتمدة | The one comment that solved the question. |

## Rules

- Never write "دفعة" for a cohort; always use "مجموعة".
- Course titles and technical terms (Kubernetes, DevOps, MCP) stay in English in both languages.
- Live courses and workshops share one booking flow, and the URL `/courses/live/<cohort-slug>`. The catalog splits them into tabs: `/courses` and `/courses/workshops`. Recorded courses have no group or seats: `/courses/recorded/<course-slug>`.
