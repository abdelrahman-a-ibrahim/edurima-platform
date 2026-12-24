/** Sample curriculum, English. Keep the same shape as `ar.ts`. */
import type { Curriculum } from "./types";

export const en: Curriculum = {
  steps: [
    {
      title: "We look at what you have",
      body: "Your timetable, computers, internet, current books, and what teachers and students already know.",
    },
    {
      title: "We agree on a plan for each grade",
      body: "Units, outcomes, number of lessons and projects. You approve the plan before we write a single lesson.",
    },
    {
      title: "We write, unit by unit",
      body: "Your teachers read each unit and send their notes. We correct it, then start the next one.",
    },
    {
      title: "We try it in one class",
      body: "One unit is taught to real students. What was too easy, too hard or too long gets changed.",
    },
    {
      title: "We hand over and train",
      body: "Teachers get the final files and a training on them. After the first term we review the plan together.",
    },
  ],
  deliverables: [
    "A plan for each grade: units, outcomes and number of lessons",
    "A page for the teacher for every lesson, with times and answers",
    "Exercises and worksheets for students, on our platform or on paper",
    "A project for each grade, with a clear way to mark it",
    "Rules for using AI tools that fit each age",
  ],
  stages: [
    {
      id: "primary",
      title: "Primary",
      body: "Thinking in steps, then the first games and stories. Blocks before typing.",
      grades: [
        {
          id: "grade-4",
          grade: "Primary 4",
          ages: "9–10",
          title: "Thinking in steps",
          sessions: 24,
          units: [
            {
              title: "Clear instructions",
              sessions: 5,
              body: "Games without a computer: guide a friend through a maze and find the wrong step.",
            },
            {
              title: "My first scenes",
              sessions: 7,
              body: "Blocks, characters, movement and sound in the right order.",
            },
            {
              title: "Repeat and react",
              sessions: 7,
              body: "Loops, and what happens when a key is pressed.",
            },
            {
              title: "My story",
              sessions: 5,
              body: "Plan, build and show a short animated story.",
            },
          ],
          project: "An animated story with at least two characters and one choice for the viewer.",
          outcomes: [
            "Breaks a task into steps in the right order",
            "Uses a loop instead of copying the same steps",
            "Finds and fixes a wrong step",
          ],
        },
        {
          id: "grade-5",
          grade: "Primary 5",
          ages: "10–11",
          title: "Games that decide",
          sessions: 24,
          units: [
            {
              title: "If this happens",
              sessions: 6,
              body: "Conditions: touch, compare, win and lose.",
            },
            {
              title: "Keeping score",
              sessions: 6,
              body: "Variables for points, time and lives.",
            },
            {
              title: "Smart machines around us",
              sessions: 5,
              body: "How a machine learns from examples, and why it makes mistakes. No accounts, only shared demos with the teacher.",
            },
            {
              title: "My game",
              sessions: 7,
              body: "Design on paper, build, let a friend test it, improve it.",
            },
          ],
          project: "A small game with a score, a time limit and an end.",
          outcomes: [
            "Uses conditions and variables in a game of their own",
            "Explains in simple words how a machine learns from examples",
            "Improves work after somebody else tests it",
          ],
        },
        {
          id: "grade-6",
          grade: "Primary 6",
          ages: "11–12",
          title: "From blocks to text",
          sessions: 24,
          units: [
            {
              title: "Own blocks",
              sessions: 6,
              body: "Put repeated steps in one named block and use it again.",
            },
            {
              title: "First lines of Python",
              sessions: 8,
              body: "Drawing shapes with code: the same ideas as blocks, now typed.",
            },
            {
              title: "Safe on the internet",
              sessions: 4,
              body: "Strong passwords, personal information, and who to tell when something is wrong.",
            },
            {
              title: "My drawing machine",
              sessions: 6,
              body: "A program that asks the user and draws what they chose.",
            },
          ],
          project: "A Python program that draws a pattern from the user's choices.",
          outcomes: [
            "Reads and changes a short Python program",
            "Names a group of steps and uses it again",
            "Knows which information never to share online",
          ],
        },
      ],
    },
    {
      id: "preparatory",
      title: "Preparatory",
      body: "Python for real: data, web pages, and AI tools used with a critical eye.",
      grades: [
        {
          id: "grade-7",
          grade: "Preparatory 1",
          ages: "12–13",
          title: "Python basics",
          sessions: 24,
          units: [
            {
              title: "Talking to the program",
              sessions: 5,
              body: "Print, input, variables and simple calculations.",
            },
            {
              title: "Decisions",
              sessions: 6,
              body: "Conditions, comparing values, and joining conditions.",
            },
            {
              title: "Loops",
              sessions: 7,
              body: "Repeat a known number of times, or until something happens. The sample lesson below is from this unit.",
            },
            {
              title: "Quiz program",
              sessions: 6,
              body: "Build, test with classmates, and fix.",
            },
          ],
          project: "A quiz that asks questions, counts the score and gives a message at the end.",
          outcomes: [
            "Writes a program of about 30 lines without help",
            "Chooses the right loop for a problem",
            "Reads an error message and finds the line",
          ],
        },
        {
          id: "grade-8",
          grade: "Preparatory 2",
          ages: "13–14",
          title: "Lists, functions and data",
          sessions: 24,
          units: [
            {
              title: "Lists",
              sessions: 6,
              body: "Store many values, go through them, find the largest and the average.",
            },
            {
              title: "Functions",
              sessions: 7,
              body: "Split a program into named parts that are tested alone.",
            },
            {
              title: "Questions to data",
              sessions: 6,
              body: "Read a small file of real numbers, and draw a chart.",
            },
            {
              title: "What the numbers say",
              sessions: 5,
              body: "Present a result, and say what the data can't prove.",
            },
          ],
          project: "A short report on a question from school life, with a chart made in Python.",
          outcomes: [
            "Uses lists and functions together",
            "Draws a chart from a file and explains it",
            "Tells a fact from an opinion about data",
          ],
        },
        {
          id: "grade-9",
          grade: "Preparatory 3",
          ages: "14–15",
          title: "Web pages and AI",
          sessions: 24,
          units: [
            {
              title: "Pages people can read",
              sessions: 7,
              body: "HTML and CSS: structure, colours, phones, and readers with weak sight.",
            },
            {
              title: "How AI models learn",
              sessions: 6,
              body: "Train a small classifier on pictures the class made, and see where it fails.",
            },
            {
              title: "Working with an AI assistant",
              sessions: 5,
              body: "Ask clearly, check the answer, say where help came from. Under the teacher's supervision.",
            },
            {
              title: "A page for our school",
              sessions: 6,
              body: "Teams plan, build and present.",
            },
          ],
          project: "A small website about something at school, that works on a phone.",
          outcomes: [
            "Builds a web page with a clear structure",
            "Explains why a model gives wrong answers for data it never saw",
            "Checks an AI answer before using it",
          ],
        },
      ],
    },
    {
      id: "secondary",
      title: "Secondary",
      body: "Work that looks like an engineer's: larger programs, databases, and a project to show a university.",
      grades: [
        {
          id: "grade-10",
          grade: "Secondary 1",
          ages: "15–16",
          title: "Problem solving",
          sessions: 24,
          units: [
            {
              title: "Clean programs",
              sessions: 6,
              body: "Functions, files, tests, and Git to keep every version.",
            },
            {
              title: "Search and sort",
              sessions: 6,
              body: "Classic algorithms, and why one is faster than another.",
            },
            {
              title: "Dictionaries and records",
              sessions: 5,
              body: "Model real things: students, products, trips.",
            },
            {
              title: "Command line tool",
              sessions: 7,
              body: "A tool for a real person, from the first interview to delivery.",
            },
          ],
          project: "A tool that solves a small daily problem for someone at school or at home.",
          outcomes: [
            "Compares two solutions by speed and clarity",
            "Uses Git for daily work",
            "Writes tests for the important parts",
          ],
        },
        {
          id: "grade-11",
          grade: "Secondary 2",
          ages: "16–17",
          title: "Applications and data",
          sessions: 24,
          units: [
            {
              title: "Databases",
              sessions: 6,
              body: "Tables, relations, and asking questions in SQL.",
            },
            {
              title: "A web application",
              sessions: 8,
              body: "Python on the server, pages for the user, and a database behind them.",
            },
            {
              title: "Machine learning in practice",
              sessions: 6,
              body: "Prepare data, train, measure on data the model never saw, and look for bias.",
            },
            {
              title: "Security basics",
              sessions: 4,
              body: "How passwords are stored, and how common attacks are stopped.",
            },
          ],
          project: "A web application with accounts and a database, built by a team.",
          outcomes: [
            "Designs a small database and queries it",
            "Measures a model honestly",
            "Names the main risks of an application and how to reduce them",
          ],
        },
        {
          id: "grade-12",
          grade: "Secondary 3",
          ages: "17–18",
          title: "Graduation project",
          sessions: 12,
          units: [
            {
              title: "Choose and plan",
              sessions: 3,
              body: "An idea with a real user, cut to a size that fits an exam year.",
            },
            {
              title: "Build and review",
              sessions: 6,
              body: "Short lessons, with a review of each student's code by a mentor.",
            },
            {
              title: "Show your work",
              sessions: 3,
              body: "A page for the project, a clear explanation, and practice for interviews.",
            },
          ],
          project: "One project of their own, published with its code and a page that explains it.",
          outcomes: [
            "Finishes a project from idea to delivery",
            "Explains technical decisions to someone who isn't technical",
            "Has work to show with a university or job application",
          ],
        },
      ],
    },
  ],
  lesson: {
    grade: "Preparatory 1",
    unit: "Loops",
    title: "Repeat without copying",
    minutes: 45,
    goal: "The student uses a for loop to repeat steps a known number of times, and can say which numbers it goes through.",
    before: [
      "Open the exercise on one computer for each two students, or print the worksheet.",
      "Write on the board: print the word Hello five times. How many lines do you need?",
    ],
    steps: [
      {
        minutes: 5,
        title: "The problem",
        body: "Students write five print lines, then the teacher asks for a hundred. Nobody wants to copy: that is why loops exist.",
      },
      {
        minutes: 10,
        title: "Together",
        body: "The teacher types the first loop slowly. Before running it, each pair writes down what they expect. Then they compare.",
      },
      {
        minutes: 15,
        title: "In pairs",
        body: "Three small tasks: count from 0 to 9, count from 1 to 10, print a multiplication table. The teacher walks around and asks, but doesn't type for anybody.",
      },
      {
        minutes: 10,
        title: "On your own",
        body: "The exercise below. Each student answers before touching the keyboard.",
      },
      {
        minutes: 5,
        title: "What did we learn?",
        body: "One student explains to the class why the last number is one less than the number in the brackets.",
      },
    ],
    exercise: {
      question: "How many lines does this program print, and what is the last one?",
      code: 'for step in range(4):\n    print("Step", step)',
      answer: "Four lines, and the last one is: Step 3. range(4) starts at 0 and stops before 4.",
    },
    mistakes: [
      "Expecting the loop to reach the number in the brackets.",
      "Forgetting the colon, or the spaces before the second line.",
    ],
    support:
      "Give the program with the lines mixed up, and ask the student to put them in the right order.",
    stretch: "Print a triangle of stars whose height the user chooses.",
    check:
      "The student is ready for the next lesson if they solve the exercise alone and explain the last number.",
  },
};
