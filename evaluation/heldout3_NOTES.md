# NOTES - heldout3 question set (120 questions, 20 per document)

Row numbers are data rows of `heldout3_questions.csv` (1 = first question):
1-20 leave, 21-40 workplace, 41-60 recruitment, 61-80 job applications, 81-100 onboarding, 101-120 benefits.
Every keyword is a case-exact substring of the one bullet or paragraph that answers the question.

## Labels I consider weak

1. **Keyword string also occurs in another section of the same document**
   - 6 `10 days` (sick leave, s3; also paternity leave, s4)
   - 7 `2 consecutive days` (doctor's note, s3; also casual-leave limit, s5)
   - 14 `5 consecutive working days` (bereavement, s5; also long-leave notice, s2)
   - 20 `48 hours` (manager approval, s7; also medical-slip upload, s3)
   - 31 `Friday` (casual Fridays, s3; also "Monday through Friday", s1). Stricter: `Fridays`.
   - 105 `25` (children's age, s2; also inside "25%", s3). Stricter: `25 years`.
2. **Keyword also occurs in another bullet of the same section**
   - 72 `10 working days` (review period; the rejection-notice bullet has the same figure)
   - 78 `email` (four times in s3). Stricter: `notified by email`.
   - 83 `Passport` (ID bullet; also "passport-size" in the photo bullet)
   - repeated only in the section heading or bullet title: 16 `compensatory`, 29 `business casual`, 46 `3-stage`, 79 `accommodations`
3. **Bare numbers**: 3 `1.67`, 5 `14`, 9 `90`, 49 `60` (with `90 minutes`), 96 `30;60;90`, 105 `25`.
   All but `25` occur once in their document. Sources: "14-day", "90 consecutive days", "60-90 minutes" (en dash in the document), "30-day, 60-day, and 90-day", "25 years old".
4. **Shortened forms** (the keyword stops inside a word of the document): 4 `March 31` (31st), 113 `January 1` (1st), 31 `Friday` (Fridays), 25 `performance review` (reviews), 42 `Department head` (heads), 75 `NEX-APP` (NEX-APP-XXXXX).
   114: `5%` is contained in `25%`, so only `25%` is really tested.
5. **Whole label is one ordinary word**: 16 `compensatory`, 31 `Friday`, 34 `compete`, 37 `termination`, 40 `retaliation`, 54 `reference`, 61 `worldwide`, 63 `discouraged`, 67 `optional`, 71 `Scanned`, 78 `email`, 79 `accommodations`, 82 `certified`, 87 `clearance`, 88 `reception`, 112 `December`.
   Apart from 31 and 78 each occurs in a single bullet of its document. (One-word names: 28 `VPN`, 66 `PDF`, 69 `GitHub`, 93 `Buddy`.)
6. **Policy phrases that a correct answer in other words would miss**: 14 `5 consecutive working days`, 18 `single sign-on` (answer may say only "SSO"), 27 `departmental manager`, 46 `3-stage` ("three rounds"), 53 `definitive offer`, 64 `up to 2`, 97 `date of joining`, 98 `month 2;month 3` ("months 2 and 3"), 102 `preceding working day`, 104 `1st of each month`, 106 `first day`, 118 `managerial approval`.
7. **Yes/no or either-or questions** (a bare "yes"/"no" is correct but lacks the keyword): 18, 36, 41, 67, 79, 111, 118.
8. **List answers, keywords cover only part of the list**: 15 (2 of 4 relatives), 33 (3 of 4), 45 (3 of 4), 58 (3 of 6), 120 (3 of 4).

## Other things to know

- **Notation**: keywords keep the document's notation (`9:30 AM`, `$1,200`, `28th`, `5%`). Answers that write "9.30am", "USD 1200", "31 March" or numbers as words ("six months") will not match. No keyword contains an en dash.
- **Same string, different fact in another document**: `People Operations` (60 recruitment, 90 onboarding), `5 business days` (39 workplace, 59 recruitment), `Talent Acquisition` (73; in the recruitment document the same team posts vacancies and runs stage 1), `9:00 AM` (21; also the first-day arrival time in onboarding). A keyword hit alone does not show that the right document was used.
- **Facts left out because they are stated twice (rule 7)**: 3-month probation and remote work only after probation (workplace s2, onboarding s5); careers portal address (recruitment s2, job applications s1 and s3); 7 days' notice for planned leave (leave s2 and s7); HR screening as the first interview step (recruitment s3, job applications s3); first-day arrival at 9:00 AM (onboarding s3; same hour as the office opening in workplace s1); the leave categories in the request form (leave s7 step 2; the leave types are the subjects of s2-s5). `NDA` is never a keyword (workplace s4 and onboarding s2; "nda" is also a substring of "mandatory" and "standard").
- **Near-overlap that I kept**: both recruitment s1 and workplace s5 contain a non-discrimination list. Rows 41 (`marital status`) and 36 (`sexual orientation`) each ask for an item that is in only one of the two lists.
- **Coverage**: 87 different bullets/paragraphs are used. Not used: leave s7 steps 2 and 4 (see above) and the general intro sentences without a checkable fact (leave s4, workplace s2 and s4, job applications s2, onboarding s1, benefits s1 and s4). So onboarding s1 has no question. 33 questions ask a second detail of a bullet already used (never the same detail, never more than two questions per bullet), because no document has 20 fact-bearing bullets.
- **Style**: questions avoid the policy's vocabulary on purpose ("trial period" for probation, "time off" for leave, "salary slip" for payslip), so word overlap with the source is low. 24 questions are all-lowercase and informal (yr, wfh, cv, u, whats, im). Spelling is British in places (mum, cheque, behaviour).
- **Files**: ASCII, LF line endings, written with `csv.writer`. `tools/build.py` holds the questions together with the line numbers of each answering bullet; `tools/selfcheck.py` repeats the self-check (`python3 -I tools/selfcheck.py <this folder>`); `tools/diagnose.py` prints the occurrence statistics used above.
