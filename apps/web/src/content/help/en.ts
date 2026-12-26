/** Help page, English (#446). */
import type { HelpTopic } from "./types";

export const helpEn: HelpTopic[] = [
  {
    id: "booking",
    title: "Booking and payment",
    items: [
      {
        id: "book",
        question: "How do I book a place?",
        answer: [
          "Open the course, choose a group and continue to payment. You need an account with a confirmed email. Your place is yours once we confirm the payment, and you get a receipt with the lecture schedule by email.",
          "Booking for a group closes one hour before its first lecture.",
        ],
        link: { href: "/courses", label: "See the courses" },
      },
      {
        id: "pay",
        question: "How can I pay?",
        answer: [
          "The checkout page shows every payment method that is open now. With InstaPay you transfer the exact amount from your bank or wallet app, write our code in the transfer note, and send us the transfer reference on your order's page. We hold your place while you do that; your order's page shows until when.",
        ],
      },
      {
        id: "waiting",
        question: "I paid, but my order still says it is waiting. What now?",
        answer: [
          "A person checks InstaPay transfers, which takes a few hours. Make sure that you sent the transfer reference on your order's page. If a day has passed, write to us with your order number.",
        ],
        link: { href: "/orders", label: "My payments" },
      },
      {
        id: "receipt",
        question: "Where is my receipt?",
        answer: [
          "Under My payments. Open the order, then Receipt: you can print it or save it as a PDF, for example for your employer. It is a payment receipt, not a tax invoice.",
        ],
        link: { href: "/orders", label: "My payments" },
      },
      {
        id: "full",
        question: "The group I want is full.",
        answer: [
          "Join the waiting list on the group's page. When a place opens we email the next person and hold it for them for a limited time.",
        ],
      },
    ],
  },
  {
    id: "lectures",
    title: "Lectures and recordings",
    items: [
      {
        id: "join",
        question: "How do I join a live lecture?",
        answer: [
          "Open My learning and choose Join now. The button works from 15 minutes before the start. The lecture opens in your browser, and we remind you by email the day before and an hour before.",
        ],
        link: { href: "/dashboard", label: "My learning" },
      },
      {
        id: "microphone-camera",
        question: "Will my microphone and camera work?",
        answer: [
          "Try them before the lecture, on the device and the network you will use. The page plays a sound, shows whether we hear you, shows your camera and checks the way to the lecture server. Nothing is recorded or sent.",
          "Nobody hears or sees you? Look for the small camera or lock next to the address in your browser and allow both. Close other programs that use them. If the lecture page doesn't open on a company network, try your phone's connection.",
        ],
        link: { href: "/device-check", label: "Check my devices", fullLoad: true },
      },
      {
        id: "recordings",
        question: "I missed a lecture. Can I watch it later?",
        answer: [
          "Yes. We email you when the recording is ready. It is next to the lecture in My learning, with the lecture's files. Recordings are for your own learning, so they can't be downloaded or shared.",
        ],
        link: { href: "/dashboard", label: "My learning" },
      },
      {
        id: "homework",
        question: "How do I hand in homework?",
        answer: [
          "Open the homework in My learning. Write your answer, add links or files, and choose Hand in. You can change it until your instructor answers, and we email you the answer.",
        ],
        link: { href: "/dashboard", label: "My learning" },
      },
      {
        id: "moved",
        question: "What happens when a lecture moves?",
        answer: [
          "We email you the old and the new time, and the schedule in My learning changes. Times are shown in the group's time zone.",
        ],
      },
      {
        id: "calendar",
        question: "Can my calendar follow the schedule?",
        answer: [
          "Yes. In Settings, make your calendar address and add it to Google Calendar, Apple Calendar or Outlook. When a lecture moves, your calendar changes too, usually within a few hours.",
        ],
        link: { href: "/settings", label: "Settings" },
      },
      {
        id: "reviews",
        question: "Can I review a course?",
        answer: [
          "Yes, once you finish it. Open My reviews, choose the stars and the name to show. Our team reads it before it is published and never changes your text. For a student under 18 the guardian writes, and no name is shown. You can take a review back at any time.",
        ],
        link: { href: "/reviews", label: "My reviews" },
      },
      {
        id: "switch",
        question: "Can I move to another group?",
        answer: [
          "Write to us with your order number and the group you want. We move you when the other group of the same course has a free place.",
        ],
      },
    ],
  },
  {
    id: "refunds",
    title: "Refunds and certificates",
    items: [
      {
        id: "refund",
        question: "Can I get my money back?",
        answer: [
          "Yes, within clear limits. A live course or workshop is refunded in full before it starts. After the start it depends on the length of the course. The refund policy has the exact rules, also for recorded courses and series.",
          'To ask, open the order under My payments and press "Ask for a refund". The page also says what the policy means for your order. You can also write to us from the email of your account, with your order number.',
        ],
        link: { href: "/legal/refunds", label: "Refund policy" },
      },
      {
        id: "certificate",
        question: "Do I get a certificate?",
        answer: [
          "We issue a certificate of completion to students who completed the course. You get an email with a link to print it or save it as a PDF. Each certificate has a code that anybody can check on our site.",
        ],
        link: { href: "/verify", label: "Check a certificate" },
      },
    ],
  },
  {
    id: "account",
    title: "Your account",
    items: [
      {
        id: "login",
        question: "I can't log in.",
        answer: [
          "Reset your password with the link below. If no email arrives, look in the spam folder and check that you typed the address of your account. After several wrong tries you have to wait a minute.",
        ],
        link: { href: "/forgot-password", label: "Reset my password" },
      },
      {
        id: "change-email",
        question: "How do I change my email, name or password?",
        answer: [
          "In Settings. A new email works after you open the link that we send to it. A certificate that was already issued keeps the name it has.",
        ],
        link: { href: "/settings", label: "Settings" },
      },
      {
        id: "devices",
        question: "Why was I signed out on my other device?",
        answer: [
          "An account belongs to one person and can be signed in on two devices at a time. Your settings show where it is signed in now, and you can sign out each place. If you don't know one of them, change your password and tell us.",
        ],
        link: { href: "/settings#sign-ins", label: "See where you're signed in" },
      },
      {
        id: "children",
        question: "Can my child learn with you?",
        answer: [
          "Edurima NextGen has courses for ages 9 to 17. You create your child's account from your own, on the Family page, and you book for them.",
        ],
        link: { href: "/legal/young", label: "Safety and privacy for ages 9 to 17" },
      },
    ],
  },
];
