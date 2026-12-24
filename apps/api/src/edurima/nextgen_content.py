"""The first courses of Edurima NextGen, ages 9 to 17 (#372): text only, no logic.

``edurima.nextgen`` loads them once, as drafts without a price. After that the
admin panel is the place to change them; editing this file changes nothing in a
database that already has the course.

The secondary track covers the topics that public descriptions of the 2026/2027
school subject agree on, and those only one of them names. Those descriptions
differ (some name Python, some JavaScript), and none is the ministry's own list,
so the owner compares the two secondary courses with the school book before
publishing. They must never be called official or approved.

- https://shbabbek.com/show/280835 (topics per term, Python)
- https://snippetplatform.com/programming/first-secondary (13 topics, JavaScript)
- https://moe.gov.eg/en/what-s-on/news/koero (the ministry on the practice platform)
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Text:
    """The same text in both languages."""

    en: str
    ar: str


@dataclass(frozen=True)
class YoungCourseText:
    """One course: who it is for, what it says, and its units (title, what is taught)."""

    slug: str
    subject: str
    age_min: int
    age_max: int
    title: Text
    summary: Text
    description: Text
    needs: Text
    project: Text
    units: tuple[tuple[Text, Text], ...]
    # Also listed in the secondary school track.
    secondary: bool = False


T = Text

COURSES: tuple[YoungCourseText, ...] = (
    # ---------------------------------------------------------------- Ages 9 to 11
    YoungCourseText(
        slug="first-programs",
        subject="programming",
        age_min=9,
        age_max=11,
        title=T(
            "First programs: from blocks to Python", "برامجي الأولى: من الأوامر الجاهزة إلى Python"
        ),
        summary=T(
            "Build stories and games by joining blocks, then write the first lines of real code.",
            "يبني الطالب قصصًا وألعابًا بتركيب الأوامر، ثم يكتب أول سطور من كود حقيقي.",
        ),
        description=T(
            "The course starts with blocks, so students think about the idea and not about typing. "
            "Once loops and conditions feel natural, they write the same ideas in Python and see "
            "that nothing about the thinking has changed.\n\n"
            "Every lecture has a small thing to finish, and time to change it into something of "
            "their own.",
            "تبدأ الدورة بالأوامر الجاهزة، حتى يركّز الطالب على الفكرة لا على الكتابة. وعندما تصبح "
            "الحلقات والشروط مألوفة، يكتب الأفكار نفسها بلغة Python، فيرى أن طريقة التفكير لم تتغيّر."
            "\n\nفي كل محاضرة شيء صغير يكتمل، ووقت ليضيف إليه الطالب فكرته الخاصة.",
        ),
        needs=T(
            "No experience. The student reads comfortably and has a computer with a keyboard.",
            "لا يحتاج إلى خبرة. يكفي أن يقرأ الطالب بسهولة وأن يتوفّر له كمبيوتر بلوحة مفاتيح.",
        ),
        project=T(
            "A game with a score and levels, and a drawing made by a Python program.",
            "لعبة فيها نقاط ومستويات، ورسمة ينفّذها برنامج مكتوب بلغة Python.",
        ),
        units=(
            (
                T("Giving clear instructions", "كيف نعطي تعليمات واضحة"),
                T(
                    "What a program is, why order matters, and moving a character step by step.",
                    "ما البرنامج، ولماذا يهم الترتيب، وتحريك شخصية خطوة بخطوة.",
                ),
            ),
            (
                T("A story that moves", "قصة متحركة"),
                T(
                    "Events, talking characters and changing scenes, to tell a short story.",
                    "الأحداث، وشخصيات تتكلم، ومشاهد تتغيّر، لنحكي قصة قصيرة.",
                ),
            ),
            (
                T("Repeat without repeating yourself", "التكرار دون إعادة الكتابة"),
                T(
                    "Loops: draw shapes and make movement with a few blocks.",
                    "الحلقات: نرسم أشكالًا ونصنع حركة بأوامر قليلة.",
                ),
            ),
            (
                T("Making decisions", "اتخاذ القرار"),
                T(
                    "Conditions: what happens when the player touches a wall or reaches the goal.",
                    "الشروط: ماذا يحدث عندما يلمس اللاعب حائطًا أو يصل إلى الهدف.",
                ),
            ),
            (
                T("Keeping score", "حساب النقاط"),
                T(
                    "Variables: points, lives and a timer that the program remembers.",
                    "المتغيرات: نقاط ومحاولات ووقت يتذكّرها البرنامج.",
                ),
            ),
            (
                T("My game", "لعبتي"),
                T(
                    "Plan a game on paper, build it, and test it with a friend.",
                    "نخطّط لعبة على الورق، ثم نبنيها ونجرّبها مع صديق.",
                ),
            ),
            (
                T("Hello, Python", "أهلًا Python"),
                T(
                    "The same ideas in text: print, ask a question, and read an error calmly.",
                    "الأفكار نفسها مكتوبة: نعرض نصًا، ونسأل سؤالًا، ونقرأ رسالة الخطأ بهدوء.",
                ),
            ),
            (
                T("Drawing with code", "الرسم بالكود"),
                T(
                    "Loops and colours in Python to draw patterns, stars and a small city.",
                    "حلقات وألوان بلغة Python لنرسم زخارف ونجومًا ومدينة صغيرة.",
                ),
            ),
            (
                T("Show day", "يوم العرض"),
                T(
                    "Finish the project and explain to the family how it works.",
                    "نكمل المشروع، ويشرح الطالب لأهله كيف يعمل.",
                ),
            ),
        ),
    ),
    YoungCourseText(
        slug="how-computers-learn",
        subject="ai",
        age_min=9,
        age_max=11,
        title=T("How computers learn", "كيف يتعلّم الكمبيوتر"),
        summary=T(
            "Teach a computer to recognise pictures and sounds, and find out why it makes mistakes.",
            "يعلّم الطالب الكمبيوتر أن يميّز الصور والأصوات، ويكتشف لماذا يخطئ.",
        ),
        description=T(
            "Students collect examples, train small models in the browser, and test them on things "
            "the model has never seen. They learn that AI is built from examples chosen by people, "
            "so it can be wrong.\n\n"
            "The tools need no account and no personal photos. When a chat assistant is shown, the "
            "teacher uses it in front of the class; students don't open accounts.",
            "يجمع الطلاب أمثلة، ويدرّبون نماذج صغيرة داخل المتصفح، ثم يختبرونها على أشياء لم يرها "
            "النموذج من قبل. فيتعلّمون أن الذكاء الاصطناعي مبني على أمثلة اختارها أشخاص، ولذلك قد "
            "يخطئ.\n\nلا تحتاج الأدوات إلى حساب ولا إلى صور شخصية. وإذا عرضنا برنامج محادثة، يستخدمه "
            "المعلّم أمام المجموعة ولا يفتح الطلاب حسابات.",
        ),
        needs=T(
            "No experience. A computer with a camera and a microphone helps.",
            "لا يحتاج إلى خبرة. ويفيد أن يكون في الكمبيوتر كاميرا وميكروفون.",
        ),
        project=T(
            "A sorting helper that recognises objects at home and says what it sees.",
            "مساعد يتعرّف على أشياء في البيت ويقول ما يراه.",
        ),
        units=(
            (
                T("Is it AI or not?", "هل هذا ذكاء اصطناعي؟"),
                T(
                    "Sort everyday things: a calculator, a map, a voice assistant, a lift.",
                    "نصنّف أشياء من حولنا: آلة حاسبة، وخريطة، ومساعد صوتي، ومصعد.",
                ),
            ),
            (
                T("Learning from examples", "التعلّم من الأمثلة"),
                T(
                    "Play the part of the computer: guess the rule from examples only.",
                    "نلعب دور الكمبيوتر: نستنتج القاعدة من الأمثلة وحدها.",
                ),
            ),
            (
                T("My first model", "نموذجي الأول"),
                T(
                    "Train a model that tells two objects apart, then test it.",
                    "ندرّب نموذجًا يفرّق بين شيئين، ثم نختبره.",
                ),
            ),
            (
                T("Why is it wrong?", "لماذا أخطأ؟"),
                T(
                    "Change the light, the background and the examples, and watch the answer change.",
                    "نغيّر الإضاءة والخلفية والأمثلة، ونلاحظ كيف تتغيّر الإجابة.",
                ),
            ),
            (
                T("Being fair", "أن يكون عادلًا"),
                T(
                    "What happens when a group is missing from the examples, and how to fix it.",
                    "ماذا يحدث عندما تغيب مجموعة عن الأمثلة، وكيف نصلح ذلك.",
                ),
            ),
            (
                T("Computers that listen", "كمبيوتر يسمع"),
                T(
                    "Train a model on sounds, and use it to control a game.",
                    "ندرّب نموذجًا على الأصوات، ونستخدمه للتحكّم في لعبة.",
                ),
            ),
            (
                T("Asking a chat assistant", "كيف نسأل برنامج المحادثة"),
                T(
                    "The teacher asks, the class improves the question and checks the answer.",
                    "المعلّم يسأل، والمجموعة تحسّن السؤال وتراجع الإجابة.",
                ),
            ),
            (
                T("Staying safe", "نستخدمه بأمان"),
                T(
                    "What we never share, and when to ask a parent.",
                    "ما الذي لا نشاركه أبدًا، ومتى نسأل الوالدين.",
                ),
            ),
            (
                T("Show day", "يوم العرض"),
                T(
                    "Finish the helper and show where it works and where it doesn't.",
                    "نكمل المساعد، ونعرض متى ينجح ومتى يخطئ.",
                ),
            ),
        ),
    ),
    # ---------------------------------------------------------------- Ages 12 to 14
    YoungCourseText(
        slug="python-games-and-tools",
        subject="programming",
        age_min=12,
        age_max=14,
        title=T("Python: games and tools", "Python: ألعاب وأدوات"),
        summary=T(
            "Learn Python from the first line, and use it to build games and useful small tools.",
            "تعلّم Python من السطر الأول، وابنِ بها ألعابًا وأدوات صغيرة مفيدة.",
        ),
        description=T(
            "Each unit adds one idea and uses it at once in a program that does something. Students "
            "read other people's code, find mistakes, and learn to ask a precise question when "
            "they are stuck.\n\n"
            "By the end they can turn an idea into a plan, and the plan into a program with "
            "several files.",
            "تضيف كل وحدة فكرة واحدة، ونستخدمها فورًا في برنامج يؤدي عملًا. يقرأ الطالب كود غيره، "
            "ويبحث عن الأخطاء، ويتعلّم أن يسأل سؤالًا محددًا عندما يتوقف.\n\nوفي النهاية يستطيع أن يحوّل "
            "الفكرة إلى خطة، والخطة إلى برنامج من عدة ملفات.",
        ),
        needs=T(
            "No programming experience. The student types comfortably on a keyboard.",
            "لا يحتاج إلى خبرة في البرمجة. يكفي أن يكتب الطالب بسهولة على لوحة المفاتيح.",
        ),
        project=T(
            "A complete game with saved high scores, designed by the student.",
            "لعبة كاملة من تصميم الطالب، تحفظ أعلى النقاط.",
        ),
        units=(
            (
                T("First lines", "السطور الأولى"),
                T(
                    "Run Python, show text, ask for input, and read error messages.",
                    "نشغّل Python، ونعرض نصًا، ونطلب إدخالًا، ونقرأ رسائل الخطأ.",
                ),
            ),
            (
                T("Values and names", "القيم والمتغيرات"),
                T(
                    "Numbers, text and variables, used in a small calculator.",
                    "الأرقام والنصوص والمتغيرات، ونستخدمها في آلة حاسبة صغيرة.",
                ),
            ),
            (
                T("Choices", "الشروط"),
                T(
                    "if, elif and else, in a quiz that answers the player.",
                    "الأوامر if وelif وelse، في مسابقة تردّ على اللاعب.",
                ),
            ),
            (
                T("Loops", "الحلقات"),
                T(
                    "for and while, in a number guessing game.",
                    "الأمران for وwhile، في لعبة تخمين الأرقام.",
                ),
            ),
            (
                T("Lists and dictionaries", "القوائم والقواميس"),
                T(
                    "Keep many things together: players, scores and words.",
                    "نحفظ أشياء كثيرة معًا: لاعبين ونقاطًا وكلمات.",
                ),
            ),
            (
                T("Functions", "الدوال"),
                T(
                    "Split a long program into parts with clear names.",
                    "نقسّم البرنامج الطويل إلى أجزاء بأسماء واضحة.",
                ),
            ),
            (
                T("Finding mistakes", "البحث عن الأخطاء"),
                T(
                    "Read the traceback, test one thing at a time, and explain the cause.",
                    "نقرأ مسار الخطأ، ونختبر شيئًا واحدًا في كل مرة، ونشرح السبب.",
                ),
            ),
            (
                T("Files", "الملفات"),
                T(
                    "Save and load data, so the program remembers after it closes.",
                    "نحفظ البيانات ونقرؤها، حتى يتذكّرها البرنامج بعد إغلاقه.",
                ),
            ),
            (
                T("Graphics and movement", "الرسوم والحركة"),
                T(
                    "A game window, the keyboard, movement and collisions.",
                    "نافذة اللعبة، ولوحة المفاتيح، والحركة، والاصطدام.",
                ),
            ),
            (
                T("The final game", "اللعبة النهائية"),
                T(
                    "Plan, build and test the student's own game, then present it.",
                    "نخطّط ونبني ونختبر لعبة من فكرة الطالب، ثم يعرضها.",
                ),
            ),
        ),
    ),
    YoungCourseText(
        slug="train-your-first-models",
        subject="ai",
        age_min=12,
        age_max=14,
        title=T("Train your first AI models", "درّب أول نماذج ذكاء اصطناعي"),
        summary=T(
            "Collect data, train simple models with Python, and measure how good they really are.",
            "اجمع البيانات، ودرّب نماذج بسيطة بلغة Python، وقِس مدى دقتها الحقيقية.",
        ),
        description=T(
            'The course goes behind the word "AI". Students clean a small data set, train models '
            "that classify and predict, and check them on data kept aside.\n\n"
            "They also look at chat assistants: why an answer can sound sure and still be wrong, "
            "and how to check it. Tools that ask for an account are used within their age rules "
            "and with a parent's permission.",
            "ندخل في هذه الدورة إلى ما وراء كلمة «ذكاء اصطناعي». ينظّف الطالب مجموعة بيانات صغيرة، "
            "ويدرّب نماذج تصنّف وتتوقّع، ثم يختبرها على بيانات لم تُستخدم في التدريب.\n\nوننظر أيضًا إلى برامج "
            "المحادثة: لماذا تبدو الإجابة واثقة وهي خاطئة، وكيف نراجعها. أما الأدوات التي تطلب حسابًا، "
            "فنستخدمها حسب العمر المسموح وبإذن الوالدين.",
        ),
        needs=T(
            "Basic Python: variables, conditions, loops and lists.",
            "أساسيات Python: المتغيرات والشروط والحلقات والقوائم.",
        ),
        project=T(
            "A model trained on data the student collected, with a short report on its mistakes.",
            "نموذج مدرّب على بيانات جمعها الطالب، مع تقرير قصير عن أخطائه.",
        ),
        units=(
            (
                T("Rules or learning", "قواعد أم تعلّم"),
                T(
                    "Solve one problem with written rules, then with examples, and compare.",
                    "نحل مشكلة واحدة بقواعد مكتوبة، ثم بالأمثلة، ونقارن.",
                ),
            ),
            (
                T("Looking at data", "النظر في البيانات"),
                T(
                    "Tables in Python: count, sort, draw a chart, and spot what is strange.",
                    "الجداول في Python: نعدّ ونرتّب ونرسم مخططًا، ونلاحظ القيم الغريبة.",
                ),
            ),
            (
                T("Collecting data well", "جمع البيانات بعناية"),
                T(
                    "Ask for permission, leave out private details, and label carefully.",
                    "نستأذن، ونترك التفاصيل الخاصة، ونكتب التصنيف بدقة.",
                ),
            ),
            (
                T("Nearest neighbours", "أقرب الجيران"),
                T(
                    "A first classifier that can be drawn on paper, then written in code.",
                    "أول نموذج تصنيف: نرسمه على الورق، ثم نكتبه بالكود.",
                ),
            ),
            (
                T("Training and testing", "التدريب والاختبار"),
                T(
                    "Why we keep data aside, and what accuracy hides.",
                    "لماذا نحتفظ ببيانات للاختبار، وما الذي تخفيه نسبة الدقة.",
                ),
            ),
            (
                T("Decision trees", "أشجار القرار"),
                T(
                    "A model that explains its answer, and how it can learn too much.",
                    "نموذج يشرح إجابته، وكيف يحفظ الأمثلة بدل أن يفهمها.",
                ),
            ),
            (
                T("Predicting numbers", "توقّع الأرقام"),
                T(
                    "Fit a line, predict, and measure the error.",
                    "نرسم خطًا يناسب البيانات، ونتوقّع، ونقيس الخطأ.",
                ),
            ),
            (
                T("How a chat assistant writes", "كيف يكتب برنامج المحادثة"),
                T(
                    "Guessing the next word, clear requests, and checking against a source.",
                    "توقّع الكلمة التالية، والطلب الواضح، والمراجعة من مصدر موثوق.",
                ),
            ),
            (
                T("Fair and private", "عدالة وخصوصية"),
                T(
                    "Who a model can treat unfairly, and what must stay private.",
                    "من قد يظلمه النموذج، وما الذي يجب أن يبقى خاصًا.",
                ),
            ),
            (
                T("The final project", "المشروع النهائي"),
                T(
                    "Choose a question, collect, train, test and present the result.",
                    "نختار سؤالًا، ثم نجمع وندرّب ونختبر ونعرض النتيجة.",
                ),
            ),
        ),
    ),
    # ---------------------------------------------------------------- Secondary school track
    YoungCourseText(
        slug="secondary-programming",
        subject="programming",
        age_min=15,
        age_max=17,
        secondary=True,
        title=T("Secondary school programming, step by step", "برمجة الثانوية خطوة بخطوة"),
        summary=T(
            "Understand the programming part of the school subject, and practise until it is easy.",
            "افهم جزء البرمجة في مادة المدرسة، وتدرّب عليه حتى يصبح سهلًا.",
        ),
        description=T(
            "Extra help for secondary school students in Egypt who study programming and AI. We "
            "explain each topic from the beginning, solve questions together, and then write a "
            "program that uses it.\n\n"
            "Code is written in Python. Where a school or its practice platform uses JavaScript, "
            "we show the same idea in both. This course comes from Edurima; it isn't an official "
            "ministry course.",
            "دعم إضافي لطلاب الثانوية في مصر في مادة البرمجة والذكاء الاصطناعي. نشرح كل موضوع من "
            "بدايته، ونحل الأسئلة معًا، ثم نكتب برنامجًا يستخدمه.\n\nنكتب الكود بلغة Python، وإذا كانت "
            "المدرسة أو منصة التدريب تستخدم JavaScript نعرض الفكرة نفسها باللغتين. هذه الدورة من "
            "إديوريما، وليست مقررًا رسميًا من الوزارة.",
        ),
        needs=T(
            "No programming experience. Bring the school book to the first lecture.",
            "لا تحتاج إلى خبرة في البرمجة. أحضر كتاب المدرسة في المحاضرة الأولى.",
        ),
        project=T(
            "A program that solves a real school problem, such as a timetable or a grade tracker.",
            "برنامج يحل مشكلة حقيقية في المدرسة، مثل جدول الحصص أو متابعة الدرجات.",
        ),
        units=(
            (
                T("Algorithms", "الخوارزميات"),
                T(
                    "Break a problem into steps, and draw the flowchart before the code.",
                    "نقسّم المشكلة إلى خطوات، ونرسم مخطط التدفق قبل الكود.",
                ),
            ),
            (
                T("Programming languages", "لغات البرمجة"),
                T(
                    "How languages developed, where each is used, and how code runs.",
                    "كيف تطوّرت اللغات، وأين تُستخدم كل لغة، وكيف يعمل الكود.",
                ),
            ),
            (
                T("Starting with Python", "البداية مع Python"),
                T(
                    "The rules of writing code, input and output, and common mistakes.",
                    "قواعد كتابة الكود، والإدخال والإخراج، والأخطاء الشائعة.",
                ),
            ),
            (
                T("Variables and data types", "المتغيرات وأنواع البيانات"),
                T(
                    "Numbers, text and true or false, and changing one type to another.",
                    "الأرقام والنصوص والقيم المنطقية، والتحويل من نوع إلى آخر.",
                ),
            ),
            (
                T("Text and lists", "النصوص والقوائم"),
                T(
                    "Read, cut and join text; add, remove and search in a list.",
                    "نقرأ النص ونقطّعه وندمجه، ونضيف إلى القائمة ونحذف منها ونبحث فيها.",
                ),
            ),
            (
                T("Conditions", "الشروط"),
                T(
                    "Comparisons and logic, and following the path a program takes.",
                    "المقارنات والمنطق، وتتبّع المسار الذي يسلكه البرنامج.",
                ),
            ),
            (
                T("Loops", "الحلقات التكرارية"),
                T(
                    "for and while, loops inside loops, and tracing them by hand.",
                    "الأمران for وwhile، والحلقات المتداخلة، وتتبّعها على الورق.",
                ),
            ),
            (
                T("Functions", "الدوال"),
                T(
                    "Built-in functions and your own, with inputs and results.",
                    "الدوال الجاهزة والدوال التي تكتبها، بمدخلات ونتائج.",
                ),
            ),
            (
                T("Practice for the exam", "تدريب على الامتحان"),
                T(
                    "Read code and say what it prints, find the mistake, complete the program.",
                    "نقرأ الكود ونحدد ما سيعرضه، ونكتشف الخطأ، ونكمل البرنامج.",
                ),
            ),
            (
                T("The project", "المشروع"),
                T(
                    "Build the program, explain it, and answer questions about it.",
                    "نبني البرنامج، ونشرحه، ونجيب عن الأسئلة حوله.",
                ),
            ),
        ),
    ),
    YoungCourseText(
        slug="secondary-ai-and-information",
        subject="ai",
        age_min=15,
        age_max=17,
        secondary=True,
        title=T(
            "Secondary school AI and information technology",
            "الذكاء الاصطناعي وتكنولوجيا المعلومات للثانوية",
        ),
        summary=T(
            "Information, networks, security, data and AI: the ideas behind the school subject.",
            "المعلومات والشبكات والأمان والبيانات والذكاء الاصطناعي: الأفكار التي تقوم عليها المادة.",
        ),
        description=T(
            "The part of the subject that students usually memorise, explained with things they "
            "can see and try: catch a fake message, follow a request across a network, read a "
            "chart that misleads, train a small model.\n\n"
            "This course comes from Edurima; it isn't an official ministry course.",
            "الجزء الذي يحفظه الطلاب عادةً، نشرحه بأشياء يرونها ويجرّبونها: نكتشف رسالة مزيّفة، ونتتبّع "
            "طلبًا عبر الشبكة، ونقرأ مخططًا مضلّلًا، وندرّب نموذجًا صغيرًا.\n\nهذه الدورة من إديوريما، وليست "
            "مقررًا رسميًا من الوزارة.",
        ),
        needs=T(
            "Nothing. It can be taken with the programming course or alone.",
            "لا شيء. ويمكن دراستها مع دورة البرمجة أو وحدها.",
        ),
        project=T(
            "A small study: a question, real data, a chart, and what a model adds to it.",
            "دراسة صغيرة: سؤال، وبيانات حقيقية، ومخطط، وما يضيفه النموذج إليها.",
        ),
        units=(
            (
                T("What is information?", "ما المعلومات؟"),
                T(
                    "Data and information, sources, and how to judge what we read.",
                    "الفرق بين البيانات والمعلومات، والمصادر، وكيف نحكم على ما نقرأ.",
                ),
            ),
            (
                T("Rights and laws", "الحقوق والقوانين"),
                T(
                    "Personal data, copyright, and using other people's work correctly.",
                    "البيانات الشخصية، وحقوق الملكية، والاستخدام الصحيح لعمل الآخرين.",
                ),
            ),
            (
                T("Security", "الأمن السيبراني"),
                T(
                    "Threats, strong passwords, two-step sign-in, encryption and signatures.",
                    "التهديدات، وكلمات المرور القوية، والتحقق بخطوتين، والتشفير، والتوقيع الرقمي.",
                ),
            ),
            (
                T("Inside the computer", "داخل الكمبيوتر"),
                T(
                    "The main parts, binary numbers, and how images and sound are stored.",
                    "الأجزاء الأساسية، والنظام الثنائي، وكيف تُخزَّن الصور والأصوات.",
                ),
            ),
            (
                T("Networks and the internet", "الشبكات والإنترنت"),
                T(
                    "Addresses, the path of a message, and what happens when a page opens.",
                    "العناوين، ومسار الرسالة، وماذا يحدث عندما تُفتح صفحة.",
                ),
            ),
            (
                T("Databases", "قواعد البيانات"),
                T(
                    "Tables, keys and simple questions to the data.",
                    "الجداول والمفاتيح وأسئلة بسيطة نطرحها على البيانات.",
                ),
            ),
            (
                T("Reading data", "قراءة البيانات"),
                T(
                    "Averages, spread, relations between two values, and honest charts.",
                    "المتوسط والتشتت والعلاقة بين قيمتين، والمخططات الصادقة.",
                ),
            ),
            (
                T("Models and simulation", "النماذج والمحاكاة"),
                T(
                    "Describe something real with a simple model, and see its limits.",
                    "نصف شيئًا حقيقيًا بنموذج بسيط، ونعرف حدوده.",
                ),
            ),
            (
                T("Artificial intelligence", "الذكاء الاصطناعي"),
                T(
                    "Learning from data, training and testing, and what generative AI does.",
                    "التعلّم من البيانات، والتدريب والاختبار، وما يفعله الذكاء الاصطناعي التوليدي.",
                ),
            ),
            (
                T("Review and project", "مراجعة ومشروع"),
                T(
                    "Exam-style questions on every topic, then the student's own study.",
                    "أسئلة على نمط الامتحان في كل المواضيع، ثم دراسة من عمل الطالب.",
                ),
            ),
        ),
    ),
    # ---------------------------------------------------------------- Ages 15 to 17
    YoungCourseText(
        slug="build-applications-with-python",
        subject="programming",
        age_min=15,
        age_max=17,
        secondary=True,
        title=T("Build applications with Python", "ابنِ تطبيقات بلغة Python"),
        summary=T(
            "Go from short scripts to an application with a database that other people can use.",
            "انتقل من البرامج القصيرة إلى تطبيق له قاعدة بيانات ويستخدمه الآخرون.",
        ),
        description=T(
            "Students work the way a small engineering team does: they plan, keep the history of "
            "their code, test it, review each other's work and publish it.\n\n"
            "The course is a good next step after the school subject, and a real taste of software "
            "engineering before choosing a university.",
            "يعمل الطلاب كما يعمل فريق هندسي صغير: يخطّطون، ويحفظون تاريخ الكود، ويختبرونه، ويراجع "
            "بعضهم عمل بعض، ثم ينشرونه.\n\nالدورة خطوة مناسبة بعد مادة المدرسة، وتجربة حقيقية لهندسة "
            "البرمجيات قبل اختيار الكلية.",
        ),
        needs=T(
            "Basic Python: conditions, loops, lists and functions.",
            "أساسيات Python: الشروط والحلقات والقوائم والدوال.",
        ),
        project=T(
            "A web application with accounts and a database, published online.",
            "تطبيق ويب فيه حسابات وقاعدة بيانات، منشور على الإنترنت.",
        ),
        units=(
            (
                T("Working like an engineer", "العمل كمهندس"),
                T(
                    "The editor, the command line, and a clean project folder.",
                    "المحرّر، وسطر الأوامر، ومجلد مشروع مرتّب.",
                ),
            ),
            (
                T("Git", "Git"),
                T(
                    "Save the history of the code, go back, and work on a branch.",
                    "نحفظ تاريخ الكود، ونعود إلى نسخة سابقة، ونعمل على فرع.",
                ),
            ),
            (
                T("Data and functions, deeper", "البيانات والدوال بعمق"),
                T(
                    "Dictionaries, modules, errors, and splitting code by its job.",
                    "القواميس والوحدات البرمجية والأخطاء، وتقسيم الكود حسب وظيفته.",
                ),
            ),
            (
                T("Classes", "الفئات والكائنات"),
                T(
                    "Model the things in the application, and when a class isn't needed.",
                    "نمثّل عناصر التطبيق، ونعرف متى لا نحتاج إلى فئة.",
                ),
            ),
            (
                T("Testing", "الاختبار"),
                T(
                    "Write tests that catch a mistake before the user does.",
                    "نكتب اختبارات تكتشف الخطأ قبل المستخدم.",
                ),
            ),
            (
                T("Databases", "قواعد البيانات"),
                T(
                    "Tables, relations and SQL, and why input is never trusted.",
                    "الجداول والعلاقات وSQL، ولماذا لا نثق في المدخلات أبدًا.",
                ),
            ),
            (
                T("The web", "الويب"),
                T(
                    "Requests and answers, pages, forms and a small API.",
                    "الطلب والرد، والصفحات، والنماذج، وواجهة برمجية صغيرة.",
                ),
            ),
            (
                T("Accounts and security", "الحسابات والأمان"),
                T(
                    "Sign-in, stored passwords, and who is allowed to see what.",
                    "تسجيل الدخول، وحفظ كلمات المرور، ومن يحق له أن يرى ماذا.",
                ),
            ),
            (
                T("Publishing", "النشر"),
                T(
                    "Put the application online, read its logs, and fix a live problem.",
                    "ننشر التطبيق على الإنترنت، ونقرأ سجلاته، ونصلح مشكلة وهو يعمل.",
                ),
            ),
            (
                T("The final application", "التطبيق النهائي"),
                T(
                    "Finish, review a colleague's code, and present the work.",
                    "نكمل التطبيق، ونراجع كود زميل، ونعرض العمل.",
                ),
            ),
        ),
    ),
    YoungCourseText(
        slug="ai-projects",
        subject="ai",
        age_min=15,
        age_max=17,
        secondary=True,
        title=T(
            "AI projects: from data to a working result",
            "مشروعات ذكاء اصطناعي: من البيانات إلى النتيجة",
        ),
        summary=T(
            "Train and measure models with Python, and build an application that uses one safely.",
            "درّب نماذج بلغة Python وقِس أداءها، وابنِ تطبيقًا يستخدم أحدها بأمان.",
        ),
        description=T(
            "Students follow a project from the question to the result: real data with its "
            "problems, a simple model first, honest measurement, and only then something bigger.\n\n"
            "The second half covers neural networks and language models, and ends with an "
            "application built on one of them. Tools that ask for an account are used within "
            "their age rules.",
            "يتابع الطالب المشروع من السؤال إلى النتيجة: بيانات حقيقية بمشكلاتها، ونموذج بسيط أولًا، "
            "وقياس صادق، ثم ننتقل إلى ما هو أكبر.\n\nيتناول النصف الثاني الشبكات العصبية والنماذج اللغوية، "
            "وينتهي بتطبيق مبني على أحدها. أما الأدوات التي تطلب حسابًا، فنستخدمها حسب العمر المسموح.",
        ),
        needs=T(
            "Python with functions and lists, and school algebra.",
            "لغة Python مع الدوال والقوائم، والجبر المدرسي.",
        ),
        project=T(
            "An application that answers questions about a set of documents and shows its sources.",
            "تطبيق يجيب عن أسئلة حول مجموعة مستندات ويعرض مصادره.",
        ),
        units=(
            (
                T("Tools of the work", "أدوات العمل"),
                T(
                    "Notebooks, tables and charts in Python.",
                    "الدفاتر التفاعلية والجداول والمخططات في Python.",
                ),
            ),
            (
                T("Real data", "بيانات حقيقية"),
                T(
                    "Missing values, wrong values, and questions to ask before training.",
                    "القيم الناقصة والخاطئة، والأسئلة التي نطرحها قبل التدريب.",
                ),
            ),
            (
                T("A simple model first", "نموذج بسيط أولًا"),
                T(
                    "Regression and classification, and a baseline to beat.",
                    "الانحدار والتصنيف، ونتيجة أولية نحاول أن نتجاوزها.",
                ),
            ),
            (
                T("Honest measurement", "قياس صادق"),
                T(
                    "Training and test data, precision and recall, and overfitting.",
                    "بيانات التدريب والاختبار، والدقة والاستدعاء، والحفظ الزائد.",
                ),
            ),
            (
                T("Neural networks", "الشبكات العصبية"),
                T(
                    "What a layer does, how a network learns, and a first one in code.",
                    "ماذا تفعل الطبقة، وكيف تتعلّم الشبكة، وأول شبكة نكتبها.",
                ),
            ),
            (
                T("Images", "الصور"),
                T(
                    "Recognise pictures, starting from a model that is already trained.",
                    "نتعرّف على الصور، بدءًا من نموذج مدرّب من قبل.",
                ),
            ),
            (
                T("Language models", "النماذج اللغوية"),
                T(
                    "Tokens, context, clear requests, and why models invent answers.",
                    "الرموز والسياق والطلب الواضح، ولماذا تختلق النماذج إجابات.",
                ),
            ),
            (
                T("Answers with sources", "إجابات بمصادر"),
                T(
                    "Search in documents, give the model what it needs, and check the answer.",
                    "نبحث في المستندات، ونعطي النموذج ما يحتاجه، ونراجع الإجابة.",
                ),
            ),
            (
                T("Responsible use", "الاستخدام المسؤول"),
                T(
                    "Bias, privacy, honesty at school, and when not to use AI.",
                    "التحيّز والخصوصية والأمانة الدراسية، ومتى لا نستخدم الذكاء الاصطناعي.",
                ),
            ),
            (
                T("The final project", "المشروع النهائي"),
                T(
                    "Build the application, measure it, and present what it can't do.",
                    "نبني التطبيق ونقيس أداءه، ونعرض ما لا يستطيع فعله.",
                ),
            ),
        ),
    ),
)
