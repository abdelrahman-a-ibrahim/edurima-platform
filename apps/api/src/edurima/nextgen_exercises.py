"""A first exercise for each Edurima NextGen course (#376): text only, no logic.

``edurima.nextgen`` loads them once as drafts, to show what an exercise can do
and to give the teacher a start. The admin panel is the place to change them.
Every explanation says why, because it is what a student reads after a wrong
answer.
"""

from typing import Any

from edurima.nextgen_content import T, Text

Question = dict[str, Any]


def _question(kind: str, prompt: Text, why: Text, code: str = "", **answer: Any) -> Question:
    """The fields the admin form sends for one question."""
    return {
        "id": None,
        "kind": kind,
        "prompt_en": prompt.en,
        "prompt_ar": prompt.ar,
        "code": code,
        "options": [],
        "accepted": [],
        "tolerance": 0,
        "explanation_en": why.en,
        "explanation_ar": why.ar,
        **answer,
    }


def _options(options: tuple[Text | str, ...], right: tuple[int, ...]) -> list[dict[str, Any]]:
    """Options as the form sends them; plain strings are the same in both languages."""
    texts = [o if isinstance(o, Text) else T(o, "") for o in options]
    return [
        {"id": None, "text_en": o.en, "text_ar": o.ar, "right": i in right}
        for i, o in enumerate(texts)
    ]


def one(prompt: Text, options: tuple[Text | str, ...], why: Text, code: str = "") -> Question:
    """Choose one. The texts below list the right option first, which is easy to review.

    Here it moves to another place, so students don't learn where it always is.
    """
    place = len(prompt.en) % len(options)
    mixed = (*options[1 : place + 1], options[0], *options[place + 1 :])
    return _question("one", prompt, why, code, options=_options(mixed, (place,)))


def many(
    prompt: Text, options: tuple[Text | str, ...], right: tuple[int, ...], why: Text, code: str = ""
) -> Question:
    """Choose every right option; ``right`` counts from 0."""
    return _question("many", prompt, why, code, options=_options(options, right))


def order(prompt: Text, lines: tuple[Text | str, ...], why: Text) -> Question:
    """Lines in their right order; students see them mixed."""
    return _question("order", prompt, why, options=_options(lines, ()))


def number(prompt: Text, right: str, why: Text, code: str = "") -> Question:
    """Write a number."""
    return _question("number", prompt, why, code, accepted=[right])


def write(prompt: Text, accepted: tuple[str, ...], why: Text, code: str = "") -> Question:
    """Write a short answer."""
    return _question("text", prompt, why, code, accepted=list(accepted))


# Course address: (title, questions). Each opens with the first lecture.
EXERCISES: dict[str, tuple[Text, tuple[Question, ...]]] = {
    "first-programs": (
        T("Steps in the right order", "خطوات بالترتيب الصحيح"),
        (
            order(
                T("Help the cat cross the road safely.", "ساعد القطة على عبور الطريق بأمان."),
                (
                    T("Stop at the edge of the road", "قف عند حافة الطريق"),
                    T("Look both ways", "انظر في الاتجاهين"),
                    T("Wait until no car is coming", "انتظر حتى لا تأتي أي سيارة"),
                    T("Walk to the other side", "اعبر إلى الجانب الآخر"),
                ),
                T(
                    "A computer follows steps exactly in the order we write them. If walking came "
                    "first, the cat would walk before looking.",
                    "ينفّذ الكمبيوتر الخطوات بالترتيب الذي نكتبه تمامًا. لو جاء العبور أولًا، "
                    "لعبرت "
                    "القطة قبل أن تنظر.",
                ),
            ),
            number(
                T(
                    "The cat moves 10 steps, and this repeats 4 times. How many steps in all?",
                    "تتحرّك القطة 10 خطوات، ويتكرّر ذلك 4 مرات. كم خطوة تحرّكت كلها؟",
                ),
                "40",
                T(
                    "Repeating 10 steps 4 times is 10 + 10 + 10 + 10 = 40.",
                    "تكرار 10 خطوات 4 مرات يعني 10 + 10 + 10 + 10 = 40.",
                ),
            ),
            one(
                T(
                    "You want the cat to jump only when a key is pressed. What do you need?",
                    "تريد أن تقفز القطة فقط عند الضغط على مفتاح. ماذا تحتاج؟",
                ),
                (
                    T("An event: when the key is pressed", "حدث: عند الضغط على المفتاح"),
                    T("A loop that never ends", "تكرار لا ينتهي"),
                    T("A new costume", "مظهر جديد"),
                ),
                T(
                    "An event starts a group of steps when something happens, like pressing a key.",
                    "يبدأ الحدث مجموعة من الخطوات عندما يحصل شيء ما، مثل الضغط على مفتاح.",
                ),
            ),
            one(
                T("What does this line show?", "ماذا يظهر عند تشغيل هذا السطر؟"),
                ("Hello", '"Hello"', "print"),
                T(
                    "print shows what is inside the quotation marks. The marks only tell Python "
                    "where the text starts and ends.",
                    "يعرض print ما بين علامتي التنصيص. والعلامتان تقولان للغة Python أين يبدأ النص "
                    "وأين ينتهي فقط.",
                ),
                code='print("Hello")',
            ),
        ),
    ),
    "how-computers-learn": (
        T("Learning from examples", "التعلّم من الأمثلة"),
        (
            one(
                T(
                    "How does a computer learn to tell a cat from a dog?",
                    "كيف يتعلّم الكمبيوتر أن يفرّق بين القطة والكلب؟",
                ),
                (
                    T("It sees many labelled examples", "يرى أمثلة كثيرة مكتوبًا على كل منها اسمها"),
                    T("It was born knowing", "يعرف ذلك من البداية"),
                    T("It asks the animal", "يسأل الحيوان"),
                ),
                T(
                    "People collect pictures and write what is in each one. The computer looks for "
                    "what the cats have in common.",
                    "يجمع الناس الصور ويكتبون ما في كل صورة، ثم يبحث الكمبيوتر عن الأشياء المشتركة "
                    "بين القطط.",
                ),
            ),
            one(
                T(
                    "All your cat pictures are of white cats. What may happen with a black cat?",
                    "كل صور القطط عندك لقطط بيضاء. ماذا قد يحدث مع قطة سوداء؟",
                ),
                (
                    T("The computer may get it wrong", "قد يخطئ الكمبيوتر"),
                    T("It will always be right", "سيصيب دائمًا"),
                    T("The picture will be deleted", "ستُحذف الصورة"),
                ),
                T(
                    "It learned from white cats only, so it may think that being white is part of "
                    "being a cat. Examples should be varied.",
                    "تعلّم من قطط بيضاء فقط، فقد يظن أن اللون الأبيض جزء من كونها قطة. لذلك ننوّع "
                    "الأمثلة.",
                ),
            ),
            many(
                T(
                    "Which of these should you never type into an AI tool?",
                    "ما الذي لا تكتبه أبدًا في أداة ذكاء اصطناعي؟",
                ),
                (
                    T("Your home address", "عنوان بيتك"),
                    T("Your password", "كلمة مرورك"),
                    T("A question about planets", "سؤال عن الكواكب"),
                    T("The name of your school", "اسم مدرستك"),
                ),
                (0, 1, 3),
                T(
                    "Anything that tells who you are or where you are stays private. A question "
                    "about planets tells nothing about you.",
                    "كل ما يدل على من أنت أو أين أنت يبقى خاصًا. أما سؤال عن الكواكب فلا يقول "
                    "شيئًا "
                    "عنك.",
                ),
            ),
            order(
                T("Put the steps of training in order.", "رتّب خطوات التدريب."),
                (
                    T("Collect examples", "اجمع الأمثلة"),
                    T("Write the right name on each one", "اكتب الاسم الصحيح على كل مثال"),
                    T("Train the computer on them", "درّب الكمبيوتر عليها"),
                    T("Test it with new examples", "اختبره بأمثلة جديدة"),
                ),
                T(
                    "We test with examples it has not seen, to know that it learned and did not "
                    "just remember.",
                    "نختبره بأمثلة لم يرها من قبل، لنعرف أنه تعلّم ولم يحفظ فقط.",
                ),
            ),
        ),
    ),
    "python-games-and-tools": (
        T("Variables and input", "المتغيّرات والإدخال"),
        (
            number(
                T("What does this program print?", "ماذا يطبع هذا البرنامج؟"),
                "7",
                T(
                    "score starts at 5. The second line takes the value it has, adds 2, and keeps "
                    "the result under the same name.",
                    "يبدأ score بالقيمة 5. ويأخذ السطر الثاني قيمته الحالية ويضيف 2 ويحفظ الناتج "
                    "بالاسم نفسه.",
                ),
                code="score = 5\nscore = score + 2\nprint(score)",
            ),
            one(
                T(
                    "The player types 3. What does the program print?",
                    "يكتب اللاعب 3. ماذا يطبع البرنامج؟",
                ),
                ("33", "6", T("An error", "خطأ")),
                T(
                    "input always gives text. Multiplying text by 2 repeats it. To get 6, turn it "
                    "into a number first: int(answer) * 2.",
                    "يعطي input نصًا دائمًا، وضرب النص في 2 يكرّره. وللحصول على 6 حوّله إلى رقم "
                    "أولًا: int(answer) * 2.",
                ),
                code='answer = input("Number? ")\nprint(answer * 2)',
            ),
            order(
                T(
                    "Order the lines: ask for a name, then say hello.",
                    "رتّب السطور: اسأل عن الاسم ثم رحّب به.",
                ),
                (
                    'name = input("Your name? ")',
                    'message = "Hello " + name',
                    "print(message)",
                ),
                T(
                    "Each line uses what the line before it made, so a name must exist before the "
                    "message, and the message before printing.",
                    "يستخدم كل سطر ما أنشأه السطر السابق: الاسم قبل الرسالة، والرسالة قبل الطباعة.",
                ),
            ),
            many(
                T("Which are good names for a variable?", "أيها يصلح اسمًا لمتغيّر؟"),
                ("player_score", "2nd_player", "lives", "high score"),
                (0, 2),
                T(
                    "A name can't start with a digit and can't have a space. Use an underscore "
                    "between words.",
                    "لا يبدأ الاسم برقم ولا يحتوي على مسافة. استخدم الشرطة السفلية بين الكلمات.",
                ),
            ),
        ),
    ),
    "train-your-first-models": (
        T("Data before models", "البيانات قبل النماذج"),
        (
            one(
                T(
                    "Why do we keep some data aside and not train on it?",
                    "لماذا نترك جزءًا من البيانات ولا ندرّب عليه؟",
                ),
                (
                    T(
                        "To test the model on things it has not seen",
                        "لنختبر النموذج على أشياء لم يرها",
                    ),
                    T("To make training slower", "لنجعل التدريب أبطأ"),
                    T("Because there is too much data", "لأن البيانات كثيرة جدًا"),
                ),
                T(
                    "Testing on the training data is like an exam with questions you already "
                    "solved: the mark says little about what you understand.",
                    "الاختبار على بيانات التدريب يشبه امتحانًا بأسئلة حللتها من قبل: لا تقول "
                    "الدرجة "
                    "كثيرًا عن فهمك.",
                ),
            ),
            number(
                T(
                    "A model is right in 45 of 50 test examples. What is its accuracy, in percent?",
                    "أصاب النموذج في 45 مثالًا من 50 مثالًا للاختبار. ما دقته بالنسبة المئوية؟",
                ),
                "90",
                T("45 ÷ 50 = 0.9, which is 90%.", "45 ÷ 50 = 0.9 أي 90%."),
            ),
            many(
                T(
                    "Which rows should you check before training?",
                    "أي الصفوف تراجعها قبل التدريب؟",
                ),
                (
                    T("Age: -4", "العمر: -4"),
                    T("Age: 13", "العمر: 13"),
                    T("Age: (empty)", "العمر: (فارغ)"),
                    T("Age: 400", "العمر: 400"),
                ),
                (0, 2, 3),
                T(
                    "Negative, missing and impossible values teach the model wrong things. Correct "
                    "them or remove the row, and write down what you did.",
                    "القيم السالبة والناقصة والمستحيلة تعلّم النموذج أشياء خاطئة. صحّحها أو احذف "
                    "الصف، واكتب ما فعلته.",
                ),
            ),
            number(
                T("How many items does this list have?", "كم عنصرًا في هذه القائمة؟"),
                "4",
                T(
                    "len counts the items. Repeated values count too.",
                    "يعدّ len العناصر، وتُحسب القيم المكرّرة أيضًا.",
                ),
                code="ages = [12, 13, 12, 14]\nprint(len(ages))",
            ),
        ),
    ),
    "secondary-programming": (
        T("Algorithms and variables", "الخوارزميات والمتغيّرات"),
        (
            order(
                T(
                    "Order the algorithm that finds the average of two numbers.",
                    "رتّب خوارزمية حساب متوسط رقمين.",
                ),
                (
                    T("Read the first number", "اقرأ الرقم الأول"),
                    T("Read the second number", "اقرأ الرقم الثاني"),
                    T("Add them", "اجمع الرقمين"),
                    T("Divide the sum by 2", "اقسم المجموع على 2"),
                    T("Show the result", "اعرض الناتج"),
                ),
                T(
                    "Input comes first, then the calculation, then the output. Dividing before "
                    "adding would give another number.",
                    "الإدخال أولًا ثم الحساب ثم الإخراج. ولو قسمنا قبل الجمع لاختلف الناتج.",
                ),
            ),
            number(
                T("What is printed?", "ماذا يُطبع؟"),
                "11",
                T(
                    "Multiplication comes before addition: 3 * 3 = 9, then 2 + 9 = 11.",
                    "الضرب قبل الجمع: 3 * 3 = 9 ثم 2 + 9 = 11.",
                ),
                code="print(2 + 3 * 3)",
            ),
            one(
                T("What is the type of this value?", "ما نوع هذه القيمة؟"),
                (T("Text (string)", "نص (string)"), T("Integer", "عدد صحيح"), "Boolean"),
                T(
                    "Quotation marks make it text, even when what is inside looks like a number.",
                    "علامتا التنصيص تجعلانها نصًا، حتى لو كان ما بينهما يشبه الرقم.",
                ),
                code='"2027"',
            ),
            write(
                T(
                    "Complete the condition: print Pass for a mark of 50 or more. "
                    "Write only the missing sign.",
                    "أكمل الشرط ليطبع Pass للدرجة 50 أو أكثر. اكتب العلامة الناقصة فقط.",
                ),
                (">=",),
                T(
                    "> alone would leave out 50 itself. >= means greater than or equal.",
                    "العلامة > وحدها تستبعد 50 نفسها، أما >= فتعني أكبر من أو يساوي.",
                ),
                code='if mark ___ 50:\n    print("Pass")',
            ),
        ),
    ),
    "secondary-ai-and-information": (
        T("Information you can trust", "معلومات تثق بها"),
        (
            many(
                T(
                    "A message says you won a phone. Which signs suggest it is fake?",
                    "رسالة تقول إنك فزت بهاتف. أي العلامات تدل على أنها مزيفة؟",
                ),
                (
                    T("It asks for your password", "تطلب كلمة مرورك"),
                    T("It says you must answer in ten minutes", "تقول إن عليك الرد خلال عشر دقائق"),
                    T(
                        "Its link looks like a known site with a letter changed",
                        "رابطها يشبه موقعًا معروفًا مع تغيير حرف",
                    ),
                    T("It is written in Arabic", "مكتوبة بالعربية"),
                ),
                (0, 1, 2),
                T(
                    "Hurry, secrets and look-alike addresses are the usual tools of a fake "
                    "message. "
                    "The language says nothing.",
                    "الاستعجال وطلب الأسرار والعناوين المشابهة أدوات معتادة في الرسائل المزيفة. "
                    "أما "
                    "اللغة فلا تدل على شيء.",
                ),
            ),
            number(
                T("How many bits are in 2 bytes?", "كم bit في 2 byte؟"),
                "16",
                T("One byte is 8 bits, so 2 × 8 = 16.", "كل byte يساوي 8 bits، إذن 2 × 8 = 16."),
            ),
            number(
                T(
                    "Write the binary number 101 in decimal.",
                    "اكتب العدد الثنائي 101 بالنظام العشري.",
                ),
                "5",
                T(
                    "From the right, the places are worth 1, 2 and 4: 1×4 + 0×2 + 1×1 = 5.",
                    "قيم الخانات من اليمين 1 ثم 2 ثم 4: 1×4 + 0×2 + 1×1 = 5.",
                ),
            ),
            one(
                T(
                    "A chat assistant gives you a date for an event. What do you do first?",
                    "أعطاك برنامج محادثة تاريخًا لحدث ما. ما أول شيء تفعله؟",
                ),
                (
                    T("Check it in a reliable source", "تراجعه في مصدر موثوق"),
                    T("Use it: it sounds sure", "تستخدمه لأنه يبدو واثقًا"),
                    T("Ask it whether it is sure", "تسأله إن كان متأكدًا"),
                ),
                T(
                    "These programs write what is likely, not what they checked. Asking again "
                    "gives "
                    "another likely answer, not a proof.",
                    "تكتب هذه البرامج الكلام المحتمل، لا ما تحقّقت منه. وسؤالها مرة أخرى يعطي "
                    "إجابة "
                    "محتملة أخرى، لا دليلًا.",
                ),
            ),
        ),
    ),
    "build-applications-with-python": (
        T("Functions and data", "الدوال والبيانات"),
        (
            number(
                T("What is printed?", "ماذا يُطبع؟"),
                "12",
                T(
                    "The function gives back price * count. With 4 and 3 that is 12.",
                    "ترجع الدالة ناتج price * count، ومع 4 و3 يكون الناتج 12.",
                ),
                code="def total(price, count):\n    return price * count\n\nprint(total(4, 3))",
            ),
            one(
                T("What does this print?", "ماذا يطبع هذا الكود؟"),
                ("None", "5", T("Nothing", "لا شيء")),
                T(
                    "The function calculates but never returns, so its result is None. Add return "
                    "before a + b.",
                    "تحسب الدالة ولا ترجع شيئًا، فيكون ناتجها None. أضف return قبل a + b.",
                ),
                code="def add(a, b):\n    a + b\n\nprint(add(2, 3))",
            ),
            write(
                T(
                    "Which key gives Mona's city? Write the whole expression.",
                    "كيف تحصل على مدينة منى؟ اكتب التعبير كاملًا.",
                ),
                ('user["city"]', "user['city']", 'user.get("city")', "user.get('city')"),
                T(
                    "A dictionary finds a value by its key: user followed by the key in square "
                    "brackets.",
                    "يجد القاموس القيمة بمفتاحها: user ثم المفتاح بين قوسين مربعين.",
                ),
                code='user = {"name": "Mona", "city": "Cairo"}',
            ),
            many(
                T(
                    "The user types letters where a number is needed. What are good answers?",
                    "كتب المستخدم حروفًا في مكان رقم. ما التصرفات الجيدة؟",
                ),
                (
                    T("Show a clear message and ask again", "تعرض رسالة واضحة وتسأل مرة أخرى"),
                    T("Let the program crash", "تترك البرنامج يتوقف"),
                    T("Catch the ValueError", "تلتقط الخطأ ValueError"),
                    T("Save 0 without saying so", "تحفظ 0 دون أن تخبره"),
                ),
                (0, 2),
                T(
                    "Expect wrong input, catch the error and tell the user what to do. A silent 0 "
                    "is worse than an error: nobody knows it is wrong.",
                    "توقّع الإدخال الخاطئ، والتقط الخطأ، وأخبر المستخدم بما يفعله. أما حفظ 0 في "
                    "صمت "
                    "فأسوأ من الخطأ لأن أحدًا لن يعرف أنه خاطئ.",
                ),
            ),
        ),
    ),
    "ai-projects": (
        T("Measure honestly", "قِس بصدق"),
        (
            one(
                T(
                    "Of 100 messages, 95 are normal and 5 are spam. A model that always says "
                    "“normal” is 95% accurate. Is it good?",
                    "من بين 100 رسالة، 95 عادية و5 مزعجة. نموذج يقول «عادية» دائمًا دقته 95%. هل "
                    "هو جيد؟",
                ),
                (
                    T("No: it never finds spam", "لا، فهو لا يكتشف أي رسالة مزعجة"),
                    T("Yes: 95% is high", "نعم، فنسبة 95% عالية"),
                ),
                T(
                    "When one group is rare, accuracy hides the failure. Ask how much of the spam "
                    "was found: here, none.",
                    "عندما تكون إحدى الفئات نادرة، تخفي الدقة الفشل. اسأل كم رسالة مزعجة "
                    "اكتشفها: هنا "
                    "لا شيء.",
                ),
            ),
            number(
                T(
                    "There are 5 spam messages and the model finds 4. What is its recall, "
                    "in percent?",
                    "هناك 5 رسائل مزعجة، واكتشف النموذج 4 منها. ما قيمة recall بالنسبة المئوية؟",
                ),
                "80",
                T(
                    "Recall is what was found out of what exists: 4 ÷ 5 = 80%.",
                    "يقيس recall ما اكتشفناه من الموجود فعلًا: 4 ÷ 5 = 80%.",
                ),
            ),
            order(
                T("Order the start of an AI project.", "رتّب بداية مشروع الذكاء الاصطناعي."),
                (
                    T(
                        "Write the question and how you will measure success",
                        "اكتب السؤال وكيف ستقيس النجاح",
                    ),
                    T("Collect and clean the data", "اجمع البيانات ونظّفها"),
                    T("Try the simplest model", "جرّب أبسط نموذج"),
                    T("Compare a bigger model with it", "قارن به نموذجًا أكبر"),
                ),
                T(
                    "Without a measure you can't tell whether the bigger model is better, and "
                    "without a simple one you have nothing to compare with.",
                    "دون مقياس لا تعرف هل النموذج الأكبر أفضل، ودون نموذج بسيط لا تجد ما تقارن به.",
                ),
            ),
            many(
                T(
                    "Which are signs that a model memorised the training data?",
                    "أي العلامات تدل على أن النموذج حفظ بيانات التدريب؟",
                ),
                (
                    T(
                        "99% on training data, 60% on new data",
                        "99% على بيانات التدريب و60% على بيانات جديدة",
                    ),
                    T(
                        "88% on training data, 86% on new data",
                        "88% على بيانات التدريب و86% على بيانات جديدة",
                    ),
                    T(
                        "The result on new data gets worse while training goes on",
                        "تسوء النتيجة على البيانات الجديدة مع استمرار التدريب",
                    ),
                ),
                (0, 2),
                T(
                    "A big gap between the two results means the model learned the examples, not "
                    "the idea. This is called overfitting.",
                    "الفرق الكبير بين النتيجتين يعني أن النموذج حفظ الأمثلة ولم يتعلّم الفكرة، "
                    "ويسمى "
                    "ذلك overfitting.",
                ),
            ),
        ),
    ),
}
