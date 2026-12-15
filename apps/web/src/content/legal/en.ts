/**
 * Legal texts in English (#24). Arabic lives in `ar.ts`; both say the same
 * thing (the Arabic is written natively, not translated word for word).
 */
import { LEGAL_EMAIL, type LegalDoc, type LegalDocKey } from "./types";

export const legalEn: Record<LegalDocKey, LegalDoc> = {
  // ---------------------------------------------------------------- Terms
  terms: {
    title: "Terms of service",
    summary:
      "The rules for using Edurima: one account per person, your access is personal, and our content stays ours.",
    sections: [
      {
        id: "about",
        heading: "About these terms",
        body: [
          'These terms are an agreement between you and Edurima ("we", "us") for using learn.edurima.com, our apps, live sessions and recordings (the "Service"). By creating an account or buying a course you accept them.',
          "If you don't agree, please don't use the Service.",
        ],
      },
      {
        id: "accounts",
        heading: "Your account",
        body: [
          {
            list: [
              "You must be at least 16 years old, or have permission from a parent or guardian.",
              "An account belongs to one person. Don't share your login, and don't let anyone else attend or watch through your account.",
              "Keep your password safe and tell us at once if you think someone else used your account.",
              "The details you give us (name, email) must be true; we use them on certificates and receipts.",
            ],
          },
        ],
      },
      {
        id: "purchases",
        heading: "Buying a course",
        body: [
          "Prices are shown in Egyptian pounds (EGP) and US dollars (USD). The price you pay is the one shown at checkout, after any coupon.",
          "Your seat is held while your payment is pending. For InstaPay transfers we hold it for 48 hours; if we can't confirm the payment in time the seat is released, and we'll still honour a payment that arrives later if a seat is free.",
          "Your enrollment starts once we confirm the payment. Refunds follow our refund policy.",
        ],
      },
      {
        id: "live",
        heading: "Live sessions and recordings",
        body: [
          "Live sessions run on the dates shown on the course page, in the time zone stated there. If we have to move a session we'll tell you by email as early as we can.",
          "Your join link is personal and works only for your account. Recordings are for your own learning, and you can replay them as often as you like while you have access.",
        ],
      },
      {
        id: "conduct",
        heading: "What you may not do",
        body: [
          {
            list: [
              "Record, screenshot, download, copy or re-upload live sessions, recordings, slides, labs or any course material, by any tool.",
              "Share, sell or publish course material, or your join links, with anyone.",
              "Share your account or use another person's account.",
              "Get around the platform's protections or access limits.",
              "Harass other learners or instructors, or disrupt a session.",
            ],
          },
        ],
      },
      {
        id: "protection",
        heading: "How we protect our content",
        body: [
          "To protect our instructors' work, the Service uses technical measures that can identify the account a leaked copy came from, including invisible identifiers in video and blocking of screen recording in our apps.",
          "If we find that you broke the rules above, we may suspend or close your account without a refund, remove your access to all courses, and take legal action to protect our rights, including under Egypt's Intellectual Property Law No. 82 of 2002.",
        ],
      },
      {
        id: "ip",
        heading: "Who owns what",
        body: [
          "All course content, the Edurima name and logo, and the platform belong to Edurima or our instructors. Buying a course gives you a personal, non-transferable right to use it for your own learning; it doesn't transfer ownership.",
          "Code you write in labs and exercises is yours.",
        ],
      },
      {
        id: "liability",
        heading: "Our responsibility",
        body: [
          "We work hard to keep the Service available and the content accurate, but we can't promise it will always be uninterrupted or error-free. Course content is for education; applying it in your own systems is your responsibility.",
          "As far as the law allows, our total responsibility to you for any claim is limited to the amount you paid for the course concerned.",
        ],
      },
      {
        id: "ending",
        heading: "Closing your account",
        body: [
          `You can ask us to close your account at any time by writing to ${LEGAL_EMAIL}. We may close or suspend accounts that break these terms.`,
        ],
      },
      {
        id: "law",
        heading: "Law and disputes",
        body: [
          "These terms are governed by the laws of the Arab Republic of Egypt. We'd like to settle any problem with you directly first; if we can't, the courts of Cairo will decide.",
        ],
      },
      {
        id: "changes",
        heading: "Changes and contact",
        body: [
          "We may update these terms. If a change matters, we'll tell you by email or on the site before it applies. The date at the top shows the latest version.",
          `Questions? Write to ${LEGAL_EMAIL}.`,
        ],
      },
    ],
  },

  // -------------------------------------------------------------- Privacy
  privacy: {
    title: "Privacy policy",
    summary:
      "What personal data we collect, why, who we share it with, and your rights under Egypt's Personal Data Protection Law (No. 151 of 2020).",
    sections: [
      {
        id: "who",
        heading: "Who we are",
        body: [
          `Edurima is responsible (the "controller") for the personal data described here. For any privacy question or request, write to ${LEGAL_EMAIL}.`,
        ],
      },
      {
        id: "data",
        heading: "What we collect",
        body: [
          {
            list: [
              "Account data: your name, email address and a secure hash of your password (we never store the password itself).",
              "Purchase data: what you bought, the amount, the payment method and the transfer reference you give us. Card details are handled by the payment provider and never reach us.",
              "Learning data: your enrollments, which sessions you joined and when, and your progress.",
              "Technical data: IP address, browser and device type, and security logs (for example sign-ins).",
              "Content-protection data: an invisible identifier linked to your account is added to the videos you watch, so a leaked copy can be traced.",
            ],
          },
        ],
      },
      {
        id: "why",
        heading: "Why we use it",
        body: [
          {
            list: [
              "To run your account and deliver the courses you bought (performance of our agreement).",
              "To take payments, issue receipts and keep accounting records (legal obligation).",
              "To send service emails: confirmations, schedules and session reminders (performance of our agreement).",
              "To keep the platform secure and protect our content against misuse (legitimate interest).",
              "To send news about new courses, only if you agree; you can stop at any time (consent).",
            ],
          },
        ],
      },
      {
        id: "sharing",
        heading: "Who we share it with",
        body: [
          "We don't sell your data. We share it only with providers who help us run the Service, under contracts that oblige them to protect it:",
          {
            list: [
              "Hosting and content delivery (cloud servers, Cloudflare).",
              "Email delivery (our email provider).",
              "Payments (Paymob and banks for InstaPay transfers).",
            ],
          },
          "We may also disclose data when the law requires it.",
        ],
      },
      {
        id: "transfers",
        heading: "Data outside Egypt",
        body: [
          "Some providers store data outside Egypt. When that happens we use providers with adequate safeguards, as the Personal Data Protection Law requires.",
        ],
      },
      {
        id: "retention",
        heading: "How long we keep it",
        body: [
          "We keep account and learning data while your account is open. When you close it we delete or anonymise it within 90 days, except purchase records, which we keep as long as tax and accounting law requires. Security logs are kept for up to 12 months.",
        ],
      },
      {
        id: "rights",
        heading: "Your rights",
        body: [
          "Under the Personal Data Protection Law you can ask to:",
          {
            list: [
              "know what data we hold about you and get a copy;",
              "correct data that is wrong or incomplete;",
              "delete your data or restrict how we use it;",
              "withdraw your consent to marketing at any time;",
              "object to processing you think is unlawful.",
            ],
          },
          `Write to ${LEGAL_EMAIL}; we'll answer within 30 days. You can also complain to Egypt's Personal Data Protection Center.`,
        ],
      },
      {
        id: "security",
        heading: "How we protect it",
        body: [
          "We encrypt data in transit, hash passwords with a modern algorithm, limit staff access to what each role needs, and log access to sensitive data. If a breach affects you, we'll tell you and the authorities as the law requires.",
        ],
      },
      {
        id: "changes",
        heading: "Changes",
        body: [
          "If we change this policy in a way that matters, we'll tell you before it applies. The date at the top shows the latest version.",
        ],
      },
    ],
  },

  // -------------------------------------------------------------- Refunds
  refunds: {
    title: "Refund policy",
    summary: "When you can get your money back, how much, and how long it takes.",
    sections: [
      {
        id: "live",
        heading: "Live courses",
        body: [
          {
            list: [
              "Up to 7 days before the first lecture: full refund.",
              "From 7 days before the start until the second lecture begins: 50% refund.",
              "After the second lecture begins: no refund. You can ask to move to a later group of the same course instead, once, if seats are available.",
            ],
          },
        ],
      },
      {
        id: "workshops",
        heading: "Live workshops",
        body: ["Full refund up to 48 hours before the workshop starts; no refund after that."],
      },
      {
        id: "recorded",
        heading: "Recorded courses",
        body: [
          "Full refund within 7 days of purchase if you have watched less than 20% of the course.",
        ],
      },
      {
        id: "ours",
        heading: "If we cancel or change a course",
        body: [
          "If we cancel a course or group, or move its start by more than 14 days, you choose: a full refund or a seat in another group.",
        ],
      },
      {
        id: "none",
        heading: "When there's no refund",
        body: [
          "There's no refund for accounts suspended or closed for breaking our terms of service (for example sharing an account or leaking course material).",
        ],
      },
      {
        id: "how",
        heading: "How to ask and how long it takes",
        body: [
          `Write to ${LEGAL_EMAIL} from the email on your account, with your order number. We reply within 3 working days. Approved refunds go back the way you paid (card, or the same InstaPay account) within 14 days. Transfer fees charged by banks, if any, aren't refundable.`,
        ],
      },
    ],
  },

  // -------------------------------------------------------------- Cookies
  cookies: {
    title: "Cookie notice",
    summary: "We use only the cookies the site needs to work. No advertising or tracking cookies.",
    sections: [
      {
        id: "what",
        heading: "What we use",
        body: [
          {
            list: [
              "Sign-in cookies: keep you logged in safely (secure, not readable by scripts).",
              "Security cookie: protects forms against cross-site request forgery.",
              "Language cookie: remembers whether you chose Arabic or English (one year).",
              "Theme: your light/dark choice is stored in your browser, not sent to us.",
            ],
          },
        ],
      },
      {
        id: "no-tracking",
        heading: "What we don't use",
        body: [
          "No advertising cookies and no third-party trackers. If we ever add analytics, we'll update this notice and ask for your consent where the law requires.",
        ],
      },
      {
        id: "control",
        heading: "Your choices",
        body: [
          "You can delete cookies in your browser settings at any time. Without the sign-in cookies you won't be able to log in.",
        ],
      },
    ],
  },
};
