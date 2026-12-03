# Study Mate Documentation — Updated Text

Paste these sections into the source of *Study-Mate-System-Documentation*, replacing the old versions. Text in [square brackets] is a note for you; remove it before you submit.

---

## Cover page

[Two fixes:]

- [**Date:** the cover says MAY 2026, but the prompts section says the work happened from October to December 2026. Use the month you actually submit, for example **DECEMBER 2026**.]
- [**Author names:** remove student names and other personal details from the public copy before sharing it.]

---

## Introduction

Study Mate is a web application designed for students, instructors, and administrators at Colegio de Kidapawan. It addresses the problem of class announcements, schedules, assignments, and study notes being scattered across separate channels by bringing them into one school portal. Instructors share work with the students in their assigned class sections, and students have one place to find class information, hand in their work, and see their grades.

---

## System Functionalities

**1. Account access and profile**
Users sign in with their registered email and password; students can also sign in with their Student ID, and instructors with their Instructor ID. Students can create their own account from the sign-up page by entering their full name, Student ID, email, and password, with an optional course and department. Before the account is created, they must confirm that they are a student of Colegio de Kidapawan and agree to the Terms and Conditions, which explain how their data is used under the Data Privacy Act of 2012 (RA 10173). Accounts created this way are always student accounts; instructor and administrator accounts are created only by an administrator. Every page shows the signed-in user's name, initials, and role, and the profile page shows their account details, which they can update. Password recovery uses email when the school configures SMTP; in development, the reset link is shown by the local system.

**2. Class section and roster management**
Administrators create sections with a department, course, section name, subject, academic year, instructor, and student roster. They can search, edit, and remove sections. Sections connected to assignments are protected from deletion so assignment access is not accidentally removed.

**3. Assignments and submissions**
Instructors create assignments for one or more sections assigned to them. Students enrolled in those sections can view the assignment and submit a written response or a PDF, Word, text, or image file up to 10 MB. Before the due date, students can update their submission or unsubmit it and hand it in again. Once the due date passes, or once the instructor grades the work, the submission is locked and can no longer be changed or unsubmitted. A student who has not yet submitted can still hand in late work, but that submission is locked straight away. A due date without a time stays open until the end of that day. Instructors open submitted files in the browser without downloading them and record a grade from 0 to 100 with feedback. Grades are colour-coded so students and instructors can read them at a glance: red for 1–49, yellow for 50–74, and green for 75–100. Existing school-wide assignments remain visible to students.

**4. Announcements and notifications**
Instructors publish school announcements and can edit or delete their own; an edited announcement shows when it was last changed. Students see each announcement as a card with its author and a short preview, and can open it to read the full text. Students see notification counts for new announcements and assignments targeted to their sections, which refresh automatically while the dashboard is open and clear once they open that page. Students are also notified by email, as described under Email notifications.

**5. Class schedule**
Instructors add schedule items for one of their class sections, with a day, subject, colour, and optional start and end times. Students see only the schedule items for sections they are enrolled in, grouped by day.

**6. Personal study notes**
Students create, edit, search, and delete personal notes saved to their account, so the notes are available from any device. Notes support bold, italic, and underlined text, lists, and inserted images. Notes are private to the student account.

**7. Calendar sync**
Students can add their class schedule and assignment due dates to the calendar app they already use: Google Calendar, Outlook, or the iPhone and Mac calendar. Each student gets a private calendar link that stays up to date automatically, with reminders 15 minutes before each class and 1 day before each due date. Students can reset the link at any time, which turns off the old one. When Study Mate runs on a local server, which Google and Outlook cannot reach, students can download the calendar as an .ics file and import it instead.

**8. Email notifications**
Study Mate emails students from the school’s email account. When an instructor posts an assignment, the students in the targeted sections receive an email with the title, instructor, due date in Philippine time, instructions, and a link to open it. When an instructor posts an announcement, every active student receives an email with the announcement and a link to read it. A reminder task emails each student who has not handed in an assignment due within the next 24 hours, and never sends the same reminder twice. Each email is addressed to one student only, so no one sees another student’s address. Emails are sent in the background, so posting stays fast, and a mail problem never stops work from being posted. Students can turn email notifications off or on with a switch on their profile page. The same email account also sends password reset links.

**9. Appearance and devices**
Every page works on desktop, tablet, and phone screens, with a side menu on larger screens and a bottom menu on phones. Users can switch between light and dark mode, and their choice is remembered. The sign-in pages feature photos of the Colegio de Kidapawan campus, and the school seal appears throughout the system and as the browser tab icon.

---

## Scope and Limitations

### Scope

Study Mate supports one school portal with student, instructor, and administrator roles. It stores user accounts, class sections and rosters, assignments and submissions, grades and feedback, announcements, schedule items, notifications, email preferences, and student notes. It sends email notifications to students through the school’s email account. The interface is designed to work in desktop, tablet, and phone browsers, in light or dark mode.

### Limitations

- The system needs an available application server. Users can reach it over the internet or, for a classroom demo, over the same local Wi-Fi network. It is a web application, not an offline or native mobile app.
- Administrators maintain section rosters manually. Students receive section assignments and schedule items only when their active account is included in the roster.
- Password reset and notification emails require an SMTP email account. Without it, no emails are sent and the development setup displays the reset link locally.
- A free Gmail account can send about 500 emails a day. One announcement uses one email per student, so a whole school would need the school’s Google Workspace account or a dedicated email service.
- Due-date reminder emails are sent only when the reminder task runs, so the server must schedule it, for example every hour. Students need a real email address on their account to receive emails.
- Subscribing to the calendar link from Google Calendar or Outlook requires Study Mate to run on a public address. On a local server, students must download and import the calendar file, which does not update by itself.
- Calendar reminders are delivered only through the student's own calendar app after they add their Study Mate calendar. Study Mate does not send text (SMS) messages.
- The current system does not provide live video classes, chat, attendance tracking, or automatic import from an external student information system.

---

## AI Prompt Provided

[Replace the opening sentence with:]

These are the prompts given to the AI coding assistant that built and changed Study Mate, from October to December 2026, in the order they were sent. Their original wording, spelling, and line breaks are kept unchanged.

[Keep prompts 1–24, then add the ones below. **Check the numbering first:** the sign-up page, calendar sync, Docker setup, demo data, and security updates were built in sessions between prompt 24 and these. If you have the prompts from those sessions, add them after 24 and renumber the list below to follow them.]

25. run it
26. this part it should be the background picture of the building of the cdk also for the admin login
27. replace the student login with this picture also crop the white part that i box
28. and thisfor the admin
29. fix this remove the staff icon it should be menimalist dont change the color nor the design
30. also add those buildings in alternate into forgot password and sign up page
31. dont copy the right picture make mine my own version
32. what happen to the logo it so small and also in the sign up fixx it looks like shit
33. WHY IS THE SIGN UP LIKE THAT WHY ITS LEFT SIDE NOT MOVING FIX IT AND WHY CAN YOU JUST CENTERED THE LOGO?
34. okay fix the logo just move it to left like earlier make it abit bigger to
35. fix this i think just remove the left panel i think
36. also put an terms and coditions to sign up
37. fix this the instructor should can edit the announcement, also in the student dashboard all you can see is a flat card you cannot view the announce
38. make it to other page also that have profile menu
39. fix this looks like plain and also the active status of the admin im the admin right is it need to have the active display or not?
40. fix this 1-49 red, then 50-74 yellow, 75-100 green
41. also the submission once you submit it and the duedate is over you cannot unsumbit it
42. Yes, lock graded
43. THIS ALSO
44. NO THIS ONE
45. Yes, restore them
46. ALSO THE SCHEDULE SHOULD BE MANUALLY CREATED BY INSTRUCTOR NOT AUTOMATICALLY MAKE WHEN MAKING A CLASS SECTION
47. nevermind just fix the duplication of schedule
48. my bad gets
49. but remove it first so i can start  fresh for demonstration
50. remove this its not usefull anymore
51. also change the icon of my website it should png this one
52. change the background into floating CDK LOGO Make it 3d
53. remove this from the login as student
54. change also its background but not an floating logo
55. the login page change it also remove the floating logo
56. what system integration did you add to this?
57. its not about the documentation its about the system
58. what system integration can u suggest?
59. Email notifications
60. how can it work to real email connected to it?
61. you fill it yourself
62. fix this
