/**
 * Legal texts in English (#24). Arabic lives in `ar.ts`; both say the same
 * thing (the Arabic is written natively, not translated word for word).
 *
 * References (#215): the refund windows follow Maven's guarantee for live
 * cohorts (full refund until the midpoint for courses under 4 weeks, until the
 * end of week 2 for longer ones; workshops any time before they start;
 * self-paced: 14 days and under 25% completed; case by case outside the
 * window; abuse limits; up to 10 business days, original payment method).
 * The 14-day self-paced rule also matches Cloud Native Basecamp and Egypt's
 * Consumer Protection Law 181/2018; Udemy uses 30 days with abuse limits.
 * The AI-tools ban and activity logs follow Cloud Native Basecamp's terms
 * (arts. 3-5). Still to be reviewed by a lawyer before launch.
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
          'These terms are an agreement between you and Edurima ("we", "us") for using www.edurima.com, our apps, live sessions and recordings (the "Service"). By creating an account or buying a course you accept them.',
          "If you don't agree, please don't use the Service.",
        ],
      },
      {
        id: "accounts",
        heading: "Your account",
        body: [
          {
            list: [
              "You must be at least 15 to open an account yourself. For anyone younger, a parent or legal guardian creates the account from their own, agrees to it, and is responsible for how it is used.",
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
          "Your seat is held while your payment is pending. For InstaPay transfers we hold it until the time shown on your order; if we can't confirm the payment in time the seat is released, and we'll still honour a payment that arrives later if a seat is free.",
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
              "Upload, paste or feed course material into AI tools (to transcribe, summarise, translate or anything else).",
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
          "We keep activity logs (sign-ins, IP addresses and viewing activity) to detect account sharing and misuse.",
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
              "Account data: your name, email address and a secure hash of your password (we never store the password itself). If you sign in with Google, Google gives us your name, your email address and an account number, and nothing else from your Google account.",
              "Purchase data: what you bought, the amount, the payment method and the transfer reference you give us. Card details are handled by the payment provider and never reach us.",
              "Agreements: each time you agree to our terms, which texts and version, when, in which language, from which IP address, and for which order. We keep this with the purchase records, to be able to show what was agreed.",
              "Learning data: your enrollments, which sessions you joined and when, and your progress.",
              "Requests and questions: if you ask for a consultation, a review or training, or write to us from the help page, the name, email, company, phone and message you send. We delete them after one year.",
              "Applications to teach: if you apply to teach, your name and email address, what you write about yourself and what you want to teach, and our answer. If we invite you, your email address. We delete these 180 days after the decision, and an unanswered invitation 30 days after it ends.",
              "Technical data: IP address, approximate country, browser and device type, and security logs (for example sign-ins).",
              "Content-protection data: an invisible identifier linked to your account is added to the videos you watch, so a leaked copy can be traced.",
            ],
          },
        ],
      },
      {
        id: "young",
        heading: "Students aged 9 to 17",
        body: [
          "Under 15, a student's account works only with the agreement of their parent or legal guardian. We keep a record each time it is given or withdrawn: who, when, and which text. We also keep the student's date of birth, to know which courses fit their age.",
          "Our messages about the student go to the guardian. From the Family page the guardian can download or correct the student's data, withdraw the agreement, and delete the account. We never use these students' data for advertising.",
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
              "To keep the platform secure and protect our content against misuse, for example by limiting how many devices one account uses at once and spotting shared accounts (legitimate interest).",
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
          "We keep account and learning data while your account is open. When you delete your account we anonymise it straight away, and remove it from backups within 90 days. Purchase records are the exception: we keep them, without your name, email or IP address, as long as tax and accounting law requires. Payment screenshots you send us are deleted after 90 days. Security logs (sign-ins) are kept for up to 12 months. Emails we've sent are logged for 30 days.",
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
          "You can download a copy of your data and delete your account yourself, from Settings, at any time.",
          `For anything else, write to ${LEGAL_EMAIL}; we'll answer within 30 days. You can also complain to Egypt's Personal Data Protection Center.`,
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
    summary:
      "Learn without risk: a full refund within clear windows, the same way leading learning platforms do it.",
    sections: [
      {
        id: "live",
        heading: "Live courses",
        body: [
          {
            list: [
              "Before the course starts: full refund.",
              "Courses shorter than 4 weeks: full refund until the midpoint of the course schedule.",
              "Courses of 4 weeks or longer: full refund until the end of the second week.",
              "After that, requests are reviewed case by case and a refund isn't guaranteed.",
            ],
          },
        ],
      },
      {
        id: "workshops",
        heading: "Live workshops",
        body: ["Full refund any time before the workshop starts."],
      },
      {
        id: "recorded",
        heading: "Recorded courses",
        body: [
          "Full refund within 14 days of purchase, as long as you have completed less than 25% of the course.",
        ],
      },
      // Series (#326): a proposal, to be reviewed by the lawyer with the rest.
      {
        id: "series",
        heading: "Full series",
        body: [
          {
            list: [
              "Each course in the series follows its own rules above: live, workshop or recorded.",
              "While every course is still within its refund window: full refund of the series price.",
              "After that you can return the courses still within their window. We refund what you paid for the series minus the single price of the courses you keep, if anything is left.",
            ],
          },
        ],
      },
      {
        id: "ours",
        heading: "If we cancel or don't deliver",
        body: [
          "If we cancel a course or workshop, or cancel lectures without rescheduling them, you get a full refund, or a partial refund for the part that wasn't delivered.",
        ],
      },
      {
        id: "none",
        heading: "When we may refuse a refund",
        body: [
          {
            list: [
              "Accounts suspended or closed for breaking our terms of service (for example sharing an account or leaking course material).",
              "Repeated or excessive refund requests: we may limit or refuse them.",
              "A lower price after you bought: price changes aren't refunded.",
            ],
          },
        ],
      },
      {
        id: "how",
        heading: "How to ask and how long it takes",
        body: [
          `Open the order under My payments and press "Ask for a refund", or write to ${LEGAL_EMAIL} from the email on your account, with your order number. The day you ask is the one that counts for the windows above. Refunds go back to the original payment method (card, or the same InstaPay account) and can take up to 10 business days. Transfer fees charged by banks, if any, aren't refundable.`,
        ],
      },
      {
        id: "law",
        heading: "Your legal rights",
        body: [
          "Nothing in this policy limits your rights under Egypt's Consumer Protection Law No. 181 of 2018.",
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
              "Known-browser cookie: tells us that you signed in from this browser before, so we can email you about a sign-in from another one (one year, not readable by scripts).",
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

  // ------------------------------------------------- Students aged 9 to 17
  young: {
    title: "Safety, privacy and AI for ages 9 to 17",
    summary:
      "What parents can expect from us, and how students of each age use artificial intelligence in our courses.",
    sections: [
      {
        id: "account",
        heading: "The account",
        body: [
          "Under 15, a parent or legal guardian creates the student's account from their own and agrees to it first. The account works only while that agreement is in force.",
          "For an account created by a guardian we ask only for the student's name, date of birth and a username: no email address, phone number, photo, school or home address. Our messages go to the guardian.",
        ],
      },
      {
        id: "lectures",
        heading: "In live lectures",
        body: [
          {
            list: [
              "Only the students of the group, their teacher and our team can enter the room.",
              "Others see a short name: the first name and one letter. Nobody sees an email address.",
              "The camera and microphone start switched off, and the student may keep the camera off for the whole course.",
              "Only the teacher or our team can record. A recording is for the students of that group, and the student or guardian can ask us to remove a part they appear in.",
            ],
          },
        ],
      },
      {
        id: "community",
        heading: "No community with adults",
        body: [
          "Our community is for adult students. Accounts we know belong to someone under 18 can't open it, and the platform has no private messages between students.",
        ],
      },
      {
        id: "points",
        heading: "Points and the weekly board",
        body: [
          "Students earn points for lectures, exercises and lessons, and see a weekly board of their own age group. It shows a nickname that we make up, the place and the points: never a name, a photo or a school.",
          "The student can leave the board at any time. The guardian can switch it off from the Family page, and only the guardian can switch it on again. Leaving it changes nothing in the course.",
        ],
      },
      {
        id: "ai",
        heading: "Artificial intelligence, by age",
        body: [
          "The platform has no chat assistant for students, and we don't send students' data to AI services. Tools used during a course follow these rules:",
          {
            list: [
              "Ages 9 to 11: only the teacher uses a chat assistant, in front of the group. Students don't open accounts. They train small models with tools that need no account and no personal photos.",
              "Ages 12 to 14: students write and train simple models themselves. We never require an account with an AI service; a tool that asks for one is used only within its own age rules and with the guardian's permission.",
              "Ages 15 to 17: students may use AI tools for some tasks, within each tool's own age rules. They say where they used one, check its answer, and must be able to explain every part of their work.",
              "At every age: no names, photos, addresses, passwords or school details go into an AI tool.",
            ],
          },
        ],
      },
      {
        id: "guardian",
        heading: "What a guardian can do",
        body: [
          "From the Family page you can correct the student's details, change the password, download the data, withdraw your agreement or delete the account. Deleting removes the student's personal details at once; we keep only the records the law asks us to keep.",
        ],
      },
      {
        id: "report",
        heading: "If something worries you",
        body: [
          "Write to us at support@edurima.com and start the subject with the word Safety. Tell us the group and the day. We read these messages before all others.",
        ],
      },
    ],
  },
};
