# terms

Remembers who agreed to which legal texts, and when (#486). If a buyer disputes a refund or the bank asks, the order's record shows the exact version they accepted.

- `models.py`: `TermsRecord`, one row per agreement; rows are only added.
- `service.py`: `TERMS_VERSION`, `TermsIn`, `check_version`, `record`, `list_for`.
- `privacy.py`: the records are in the person's data export; deleting the account keeps them without the IP address.

| Place | Texts | How they agree |
| --- | --- | --- |
| `signup` | Terms, privacy | A box on the sign-up form |
| `google` | Terms, privacy | A sentence under the Google button, recorded when the account is created |
| `instructor` | Terms, privacy | A box on the page that opens an instructor's account; not for an account that exists already |
| `checkout` | Terms, refunds | A box on the checkout; the record names the order |

It has no endpoints. `auth`, `instructors` and `billing` call `record` in their own transaction, and the admin's page about a person shows `list_for`. Guardians agree for their children in [`family`](../family/README.md), which has its own text and records.

## When a legal text changes
Change `LEGAL_UPDATED` in `apps/web/src/content/legal/types.ts` and `TERMS_VERSION` in `service.py` to the same date; a test compares them. Release the API and the web app together. A page opened before the change sends the old date and gets `terms_changed`: it asks the person to refresh and read again. Git keeps the text of every version.

## Tests
`tests/modules/test_terms.py`.
