/**
 * Password rules shared by every form that sets a password (sign-up, reset,
 * change). They mirror the API's `PasswordField` (OWASP ASVS 2.1.1, #250);
 * the API stays the authority and also refuses breached passwords.
 */

/** Fewest characters a new password may have. */
export const PASSWORD_MIN_LENGTH = 12;

/** Most characters a password may have (bounds hashing cost on the server). */
export const PASSWORD_MAX_LENGTH = 128;
