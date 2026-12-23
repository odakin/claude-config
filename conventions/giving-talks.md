<!-- doc-meta
when: 講演・セミナー・発表の準備をするとき + 発表のデッキを仕上げる前 (= 終幕の直前に「まとめ」 の頁があるか、 #summary-slide)
category: paper
summary: 講演のしかた (= Robert Geroch "Suggestions For Giving Talks" arXiv:gr-qc/9703019 の own-words ダイジェスト、 主題選択 / 3-4 メッセージ構成 / 導入は全体の 1-5 / 視覚資料は図>言葉>式 / 1h で非自明な式 5 本・スライド 10 枚 / 質問は完全に正直に 等。 現場の追記 = 「まとめ」 の頁 (#summary-slide) / 頁の記号は、 足す前に書き下した形を組み、 残す記号は使う頁で説明する (#slide-symbols)。 セミナー・JC・卒論発表の準備時に読む、 英語本体)
-->
# Giving talks — Robert Geroch's suggestions, distilled

A practical checklist for preparing and delivering a research talk (seminar, colloquium,
conference talk, journal club, thesis defense). **Load this when** preparing slides or a
talk outline, rehearsing, or advising someone on a presentation. (For the *technical* side of
building slides — Beamer/metropolis, figure generation, reproducible PDF build, page-label
fixes — see [beamer-slides.md](beamer-slides.md). For wired projector/HDMI preflight and
recovery, see [macos-hdmi-external-display.md](macos-hdmi-external-display.md). For the *reader-side*
mirror of §2 — what a reader actually took home, as "what is new, interesting, important" — see
[manuscript-value-triage.md](manuscript-value-triage.md).)

This is an **own-words distillation** of **Robert Geroch, "Suggestions For Giving Talks,"
arXiv:gr-qc/9703019** (an essay of roughly 4500 words; written ~1973, posted to arXiv in
1997). It tries to capture every point he makes, reorganized as a working checklist — but
it is a summary, not the original text. The digest holds only what the essay says; readings and
lessons that are not in the essay go to the field notes at the end, marked as not from Geroch. For his exact wording and full reasoning, read the
source: https://arxiv.org/abs/gr-qc/9703019. In particular, before building the plan of a talk,
read his section II (about 400 words) rather than relying on §2 below: the digest is a
checklist, not a substitute for the essay.

## Core principle

A talk has one job: **to get a specific set of ideas to take hold in the listeners' minds.**
What matters is not how much information you emit but how much the audience absorbs. Talking
about physics is a different activity from thinking about physics, with a different goal — so
a talk must be organized differently from your private understanding. Aim every decision at
what the audience will actually walk away with.

Corollary on getting better: simply giving more talks does little after the first few. What
helps is deliberate reflection at two moments — right after you give a talk, and while you
sit through other people's talks.

## 1. Choosing the subject

- **Go broad.** Pick the most general version of the topic you can handle comfortably —
  deliberately broader than your own narrow research problem. The audience lacks all the
  context that makes your narrow problem feel important; the broad framing gives them a place
  to stand. (E.g. talk about "conservation laws in general relativity" — spinning and charged
  particles, particle decay, the link to stress-energy — rather than narrowly about your own
  result on "Killing tensors.")
- **Calibrate to the audience's unfamiliarity.** The fraction of your material that is new to
  the listeners depends on who they are — very roughly 90% new for non-specialists, ~60% for
  colleagues in the broad field, ~35% for specialists in your subfield. Set the level of
  generality to match.
- **The title is the single most important choice for attendance** — it is how people decide
  whether to come. A good title states the subject, signals the level, is engaging without
  being cute, and uses words the audience already knows. Questions and flat assertions both
  make good titles. (E.g. prefer "Black Holes are Stable" over the dull "Perturbations of the
  Kerr Solution" or the opaque "Linearized Fields in a Kerr Background Metric.")

## <a id="plan-three-or-four-messages"></a>2. The plan: three or four messages

Geroch's plan is a *division* of what you want to say:

1. **Start from the various things you want to say.** In your mind the subject is "innumerable
   interconnected small points"; in the talk it will be three or four main points.
2. **Divide it into three or four messages.** Three is perhaps slightly better than four, and
   either is much better than any other number: an audience will not come away from any talk
   with more than three or four essential points, and with that few they can grasp and hold the
   structure of the whole talk. A message is, for example, one important point together with its
   supporting arguments and examples, or a collection of remarks that share some common
   property. Each message will eventually become a short talk in its own right; the more
   cohesive each one is, the better.
3. **For each message, write a title and a non-technical summary of about a sentence.** The
   title names the message's subject (Geroch's example: "The Initial-Value Formulation of
   General Relativity"). The summary states the *content* of the message in plain words. His
   example: "The 'initial time' becomes, in general relativity, a spacelike three-dimensional
   surface; the 'state of the gravitational field at that time' becomes a pair of tensor fields
   on this surface, subject to certain constraint equations; the 'evolution of the system' is
   then described by equations which give the change in these fields under changes in the
   spacelike surface."
4. **Expect to recast.** The division is almost always essentially different from the way you
   think about the subject: you omit details you would have liked to say, omit connections
   between points, and add material to fill out a message.
5. **The hard part is the balance.** Each message must be specific and cohesive enough to be
   treated, and remembered, as a unit, yet general enough that taken together the messages
   tell your story.
6. **Make several, hopefully very different, organizations, then select the best for
   refinement.**

## 3. The introduction (about one-fifth of the talk)

Two jobs:

**(a) Place the subject in context.** Start at the broadest sensible level and descend to your
specific topic in three or four steps. For a general audience, open with broad recent trends
in physics; for specialists, with current directions or open problems in the wider field.
**Repeat the context even if the audience probably knows it** — it establishes the frame
everyone needs. (If there is no single natural context for the subject, make one up.) Stress
what kind of problem you address and why: Why study this? Why is it
interesting? What has it taught us about nature? Where do things stand, and where are they
heading? An optimistic framing of the future builds enthusiasm.

**(b) Announce the structure.** Tell them the three or four messages up front — each title plus
a few descriptive sentences on each. Put
the titles where everyone can see them, and check them off as you deliver them. Explain how the messages relate and how together they sum up the subject,
and state the general conclusions in advance if you can. In effect: give a short talk about
the structure of your talk.

## 4. The body

- **Mark every message boundary explicitly.** Open each message by restating its title, saying
  you are starting it, and previewing its content ("We now begin our discussion of..."). Close
  it by saying it is finished and giving your few-sentence summary of it ("To summarize,...").
  These closing summaries matter
  especially: they let the audience consolidate
  what you said, and let anyone who got lost rejoin the thread. Make transitions between
  messages unmistakable.
- **Keep re-orienting the audience.** Periodically restate the overall plan, where you are in
  it, and how the messages connect. The audience should always know where they are.
- **Treat each message as a self-contained mini-talk** with one clear objective, typically
  three to six specific points; re-summarize any earlier material you rely on.
- **Suppress everything that does not advance the current message.** Concretely:
  - **Notation:** adjust it to introduce as few symbols and variables as possible.
  - **Definitions:** rephrase them to avoid dragging in extra concepts.
  - **Framing:** present things from whatever angle keeps side issues from arising — even a
    "less correct" viewpoint, if it serves the point.
  - **Analogies:** use them to skip detailed treatment and let listeners resolve their own
    questions; especially useful for topics with many parts.
  - **Calculations:** show only the inputs and the outputs; collapse a chain of consecutive
    calculations into one and give the overall input and output.
- It is sometimes right to say something technically incomplete, or even slightly wrong, to
  keep a message clear. Clarity and forward motion beat completeness. Cut tangents entirely.

(How to decide which symbols a slide keeps, and where to explain them, is a field note, not from Geroch:
[Slide symbols](#slide-symbols).)

## 5. The conclusion

- Summarize the main points in non-technical language, restate the context, and pull the
  messages together into a single whole.
- State the questions still worth pursuing; optionally, predict where the subject is heading.

(How the conclusion becomes a slide is a field note, not from Geroch: [Summary slide](#summary-slide).)

## 6. Visual material

- **Hierarchy: figures beat words; words beat equations.**
- **Figures.** Express ideas as figures, graphs, or tables whenever you can — far more concepts
  reduce to a picture than you would expect. Keep them simple and drop inessential detail;
  label everything labelable; title every figure on a slide. Make sure every mark is
  understandable to the audience and remove anything they cannot read. Leave time to absorb a
  figure and talk through it while it is up, even when it is well labeled. One strong figure
  beats several weak ones.
- **Words on slides.** When a point or argument is verbal, put a short summary on the slide or
  board for emphasis. A full sentence is fine (one or two per slide at most); for a multi-step
  argument, list the steps as short phrases to expose the structure. (To put a theorem on a
  slide, condense its complicated conditions into a short descriptive phrase in quotation
  marks.) It is fine to read displayed text aloud. Keep each slide up for several minutes; if something would only be
  shown briefly, fold it into another slide as a phrase instead.
- **Equations.** Treat an equation as a tool for making a point, not as data for the audience
  to copy down. Present it as a "picture" to be described, discussed, and interpreted
  physically. Define and discuss every symbol — and repeat the meanings even in later
  equations. Spend a few minutes on each important equation. Use **at most about five
  non-trivial equations in an hour-long talk.** Simplify with a clever choice of variables
  (let one symbol stand for a whole complicated thing), batch terms into phrases ("+ small
  terms"), and replace terms you will not discuss with a few words about why they do not
  matter — and where possible eliminate an equation entirely via a symbol or a sentence.
- **Slide count.** Aim for **about ten slides per hour**, each on screen and under discussion
  roughly 70% of the time.

(When one symbol should stand for a whole expression on a slide is a field note, not from Geroch:
[Slide symbols](#slide-symbols).)

## 7. Delivery and general suggestions

- **Voice.** Speak loudly, firmly, with conviction. Build sentences you can stand behind;
  avoid hedging ("sort of true," trailing off). Cast even a rough physical argument as a
  deliberate, defensible statement ("In physical terms,..."). Use complete sentences while you
  think on your feet.
- **Be explicit; kill pronouns.** Say "that tensor," not "that"; "the five-gram mass," not
  "m₁." Avoid bare "this"/"that" used as nouns, and "it" for named things. Add artificial
  explicitness wherever it helps.
- **Navigate out loud.** Continuously tell the audience what you are doing, how it connects,
  where you are headed, and where you are now. Flag an example as an example, and announce when
  you return to the main line.
- **Emphasize deliberately.** Some remarks matter far more than others; signal importance by
  (1) a short, loud, single sentence, (2) repetition, (3) a pause afterward, and (4) saying
  outright "The following point is important." Combine these so that emphasis is distributed
  sensibly rather than spread evenly.
- **Manage energy and time.** Watch faces for comprehension and for boredom; if you are losing
  them, rebuild interest by restating the plan, your location in it, and why the problem
  matters. **Running over time is almost always a disaster** — people get bored and lose the
  earlier thread. Prepare optional, non-essential points (examples) you can include or drop on
  the fly to land on time; if you do run out, stop and give a few-sentence summary.
- **Notes.** Geroch's own system is a single sheet with the outline on one side — the major
  divisions (introduction, message titles, conclusion), each with about five phrase-summarized
  points — and, occasionally, one or two equations on the back. This keeps you flexible and
  not chained to a script.
- **Handle errors live.** If you realize you are seriously wrong or confused, say so and work
  it out with the audience. If you said something unclearly, announce that and rephrase.
- **Questions — be completely honest.** This is the most important rule for Q&A. If an argument
  does not convince the questioner and does not fully convince you, admit it. If asked about
  something you skipped, explain why you simplified and fill it in. If you do not know, say so
  and offer what you can. For a question mid-talk, after answering, climb back to where you
  were by starting general and getting more specific. If mid-talk discussion threatens to take
  over, firmly defer it to the end.

## Improving: watch others, and review yourself

The fastest way to get better is critical reflection at two moments: **immediately after you
speak** (analyze your own organization, clarity, engagement, pacing, and whether the audience
followed), and **while listening to others** (diagnose what works, what doesn't, and why).

## Practical addenda (field notes, NOT from Geroch)

Lessons from preparing and delivering a 2026 conference talk, kept separate from the digest above:

- **Preflight the actual projection path, with a second output path ready.** A sink name in macOS may identify only
  an EDID-emulating AV intermediary, not the projector downstream. Test the projected image, not merely display
  enumeration; carry the USB-C-to-HDMI adapter and cable that succeeded. The diagnostic and recovery source of truth
  is [macos-hdmi-external-display.md](macos-hdmi-external-display.md).

- **A live demo needs its own failure-complete version of the talk.** Put the shortest useful entry point on the slide,
  such as a QR code to a prepared room, and budget the demo as part of the talk rather than treating it as free time.
  Keep one static screen and the explanatory figure immediately after it so the same message survives a failed network,
  blocked peer connection, slow audience onboarding, or an expired service. Decode the QR and test its exact payload;
  repeat it on the final slide when the audience may continue after the talk.
- **Make optional material removable at a named boundary.** A cross-promotion slide, extra example, or second demo pass
  should have an explicit skip rule in the notes. The conclusion gets a fixed latest start time, so a slow demo removes
  the optional unit instead of consuming the summary.
- <a id="summary-slide"></a>**Every talk deck has a summary slide.** This is the one place this rule is written; other
  documents point here. Put one slide titled with the plain word "Summary" ("まとめ" in a Japanese talk) right
  before the closing "thank you" slide, after the last message. On it, list the
  three or four messages, numbered, in the same words as their titles in the body (not new slogans), and below
  them on the same slide a few bullets of outlook: the questions still worth pursuing and where the subject is
  heading. It is the slide form of §5 and gathers the closing summaries of §4 in one place. Before calling a deck
  done, check three things: the slide exists, its title is the plain word, and each numbered line matches a
  message title in the body. A deck built page by page from a plan can lose it with no build error and no
  failed check, and a summary box at the end of each message can hide the gap (measured).
- <a id="slide-symbols"></a>**Slide symbols: write the expression out before adding a shorthand, and leave no symbol
  unexplained.** This is the one place this rule is written; other documents point here. A reader of a paper can turn
  back a page. An audience cannot, so every symbol on a slide is one more thing it has to remember.
  - **Typeset the written-out slide first.** Add the shorthand only if the written-out version does not fit or cannot
    be read. Do not guess the length: a shorthand also costs a definition on the slide, and the written-out slide can
    come out shorter (measured). The criterion by number of uses is
    [writing-discipline.md#symbol-definition-economy](writing-discipline.md#symbol-definition-economy).
  - **Do not carry shorthands over from your notes, the manuscript, or a check script.** There they save the writer's
    effort. On a slide they cost the audience's memory.
  - **Say what a symbol is on every slide that uses it.** A symbol that is not standard in the field gets a short
    definition there even if an earlier slide defined it: slides are reopened in the middle, and backup slides are shown
    out of order. If the definitions would crowd the slide, move them to a definition slide right after it, and write on
    the slide itself that they are on the next one. If the deck explains a symbol nowhere, add a backup slide with its
    definition right after the slide where it first appears.
  - **One letter, one meaning; one quantity, one symbol.** Before using a letter for something new, search the whole
    deck for it, backup slides included.
  - **Definition slides and corrections need the closest check.** They are written to remove unexplained symbols, and
    they easily bring in new ones or reuse a letter that already means something else (measured). Write them with
    symbols the deck already has, and say what each new parameter and index is.
  - **When one symbol is questioned, look at all the others in the deck the same way,** not only at that one.
  - **Before the deck goes out, take each slide alone** and list the nonstandard symbols that have neither a definition
    on that slide nor a note there saying which slide defines them. Make the list again for the corrected version:
    rebuilding a table or moving a definition can drop the note that said where its symbols are defined (measured).
  - **Whoever inserts a slide drafted by someone else returns it before inserting it** if it has a symbol with neither
    a definition nor such a note, two symbols for one quantity, or one letter with two meanings. A remark sent after the
    insertion leaves the slide in front of the audience as it is (measured).
- **Label an educational use as a proposal until it has been evaluated.** A classroom activity can invite prediction,
  action, and explanation without claiming a measured learning effect. Say that it is a suggested use when no student
  data or assessment supports an outcome claim.

- **Choose the three messages from the paper's own voice, not from your recent work sessions.**
  The submitted abstract's sentence order *is* the authors' own considered ranking of what the
  paper most wants to say; the introduction's problem statement and the summary's paragraph
  order corroborate it. Weeks of intense work on one correction or detail will try to claim
  all three message slots ("recency capture") — re-read the abstract/intro/summary and map
  each sentence to a message slot before committing an organization.
- **Audit the abstract's promises before building the talk.** For each claim the submitted
  abstract makes, verify it is a delivered result of *this* paper — not something the paper
  merely raises and defers to future work. An over-promise discovered at this stage is handled
  with one honest sentence in the talk plus a prepared Q&A answer; discovered on stage, it is
  a disaster.
- **A punch line is not a message summary, and a reordering is not a different organization.**
  If a plan comes back with one-line slogans where the summaries should be, or with
  "alternative organizations" that are the same three messages permuted, §2 has not been
  followed: rewrite each summary with the message's content in it (Geroch's initial-value
  sentence is the yardstick), and make the alternatives divide the material differently.
- **A message is an assertion, not a topic; and background is not a message.** Write each
  message as a sentence with a verb — the claim the audience should take home ("the vierbein's
  kinetic term is generated by the loop, with both gauge symmetries intact") — and use its short
  form as the title. A noun-phrase title ("the induced action and its five coefficients") can
  hide the absence of a point, and a "message" that only sets the stage (the model, the
  postulate, the previous work) belongs in the introduction's context, not among the three.
  A verb alone is not enough: a sentence that could not turn out false is not an assertion.
  Test: someone who remembers only the three sentences should hold the essence of the talk.
- **When every candidate set of messages comes back flat, stop rewording and re-cut from the
  reader's three questions.** "What is new, what is interesting, what is important" (the
  reader-side triage of `manuscript-value-triage.md`) names three different *kinds* of
  message: the one line nobody had written (new; often an identification of a known object in
  known terms), the one physical picture the reader keeps (interesting; a mechanism, not a
  slogan), and whose numbers change and by how much (important; a community as the subject).
  A set that gives one kind to each slot is a genuinely different organization, not a
  permutation, and it makes the author's own ranking visible: the slot they push back on is the
  one whose kind is wrong. Field note, from a title-and-messages session where four
  organizations built by re-dividing the same material were all rejected as flat.
- **Do not require every message to carry a priority claim.** A message earns its place by being
  a cohesive idea worth remembering, not by having been discovered in the current paper. Mark
  provenance honestly: established framework may supply the physical picture, while the new
  calculation supplies the result. In a short talk, move an established framework into the
  introduction when it only sets up the question; keep it as a body message only when it is
  itself one of the ideas the audience should retain. Do not manufacture novelty to fill a slot.
- **After the talk, turn recurring Q&A questions into a backup slide for the published deck.**
  A question asked independently by several audience members maps the deck's weakest
  load-bearing claim — often an unstated order-of-magnitude assumption. Write the one-page
  answer (the assumption's provenance, its honest uncertainty band, and why the conclusions
  survive across that band) and append it to the version of the slides published on the web:
  the published deck is read for far longer than the talk was heard.

### <a id="abstract-as-invitation"></a>Writing the submitted abstract (field notes, NOT from Geroch)

A conference abstract is the talk's invitation: it is read by people deciding whether to come, and later it
fixes the promises the talk must keep (see "Audit the abstract's promises" above). Measured rules from revising
one abstract through many rounds:

- **Open with a flat claim.** A rhetorical question as the first sentence can read as if the speaker does not
  have the answer; opening with definitions is dull. The first sentence should already say what is new.
- **Keep contested vocabulary out of the opener.** If a key term is disputed between camps, open with the
  physics everyone accepts and introduce the loaded term only after the text has pinned down what it means.
  Readers from the other camp stop at a provocative first line.
- **Use familiar words to set up the result.** Picture a listener reading only the first
  sentence. Give them a physical effect or a concrete comparison they can picture.
  Introduce technical terms when they help explain it. Return to that opening at
  the end and say what the result lets the listener understand.
- **Keep the assumption that makes the result interesting.** If the surprise depends on
  a condition on the starting model, explain what the condition requires before naming it.
  Match both that statement and any promise of background teaching to what the talk can cover.
- **State the relation to known results as an operation on them.** "We extend theorem X to regime Y" tells the
  reader what is new; "X turns out to hold better than expected" does not. Check that every pronoun has one
  possible referent.
- **Price every observability claim before writing it.** "Within reach of improved resolution" is a number:
  compute the required resolution; if no planned experiment reaches it, drop the sentence.
- **Mark optional content plainly.** "If time permits, I will also discuss ..." is unambiguous; "Time permitting,"
  as an opener is parsed wrongly by many readers, and "I may" undersells.
- **Re-read for length after each revision round.** Every round of fixes adds words; the abstract that answers
  all objections is usually longer than one anyone reads.
