# Interview preparation

Questions about this code, with answers you can point to. Open the file while you practise.

**What does it do, in one minute?**
Students report maintenance problems. If someone already reported the same thing, they join it instead of
creating a copy. Admins assign work from a queue ranked by a visible formula. Staff close jobs with a note
and photo. Reporters can rate or reopen the repair.

**Why separate complaints from reports?**
A complaint is the tap. A report is one student telling us about it. With one table, ten students would
create ten jobs. With two, there is one job and an honest count of who is affected.

**Two students submit the same problem at the same instant. What happens?**
`submit_complaint` runs `SELECT … FOR UPDATE` on the location row. The second transaction waits, then runs
its duplicate check after the first has committed, so it sees the new complaint and raises
`PossibleDuplicates`. The test starts eight threads and ends with one complaint.

**Why lock the location and not the complaint?**
The complaint does not exist yet, and you cannot lock a missing row. The location exists and is as wide as
the duplicate rule needs. Serializable isolation would also work, but needs retry code.

**Is a unique constraint not enough?**
It is for exact facts, like one report per student. "These two sentences mean the same" is not something a
constraint can express.

**Then why have the constraint on reports if you already lock?**
The lock protects against code that uses it. The constraint protects against code someone writes later.

**How do you avoid deadlocks?**
Locks are always taken in one order: location, then complaints by ascending id, then the user row. The
test merges A into B and B into A at once. One wins and the other gets a validation error.

**What is `submission_key`?**
An idempotency key. The form carries a random UUID. A double click or a retry on bad Wi-Fi returns the
first complaint.

**How does duplicate detection work?**
Same location and category first, in SQL. Then word overlap after stemming and synonym mapping, with the
broken object weighted above the fault. If the objects differ, the score is capped at 0.35. The student
decides, never the system.

**Why not embeddings or an LLM?**
After filtering by room and category there are usually few candidates, so a simple method has an easy job.
It costs nothing, runs in-process and can be explained to an admin. I would reconsider once real data shows
low recall.

**How good is it?**
0.94 precision and 0.94 recall on 30 held-out pairs. I wrote those pairs, so that number is optimistic. The
real measure comes from students' answers in `DuplicateSuggestion`.

**Can you name something it gets wrong?**
"Bulb fused in corridor" and "corridor is completely dark at night" score 0.38, so the pair is missed. "Tap
leaking" and "Tap has no water" score 0.80, a false alarm the student can dismiss.

**How is recall measured in production when you cannot see misses?**
Partly. If an admin merges two complaints the matcher never linked, that counts as a miss. Duplicates
nobody notices stay invisible, and the analytics page says so.

**Where is the priority calculated, and why there?**
In SQL, in `with_priority()`. Days waiting changes on its own, so a stored score would need a scheduled job.
Computing it on read keeps it right and lets PostgreSQL sort and page.

**What is wrong with the formula?**
Danger 5 adds 50, but ten reports and ten days add 40, so a popular annoyance can outrank a hazard. That is
why open emergencies are listed first whatever their score. Also, days waiting grows without limit.

**How could a student cheat it?**
Clicking again does nothing. Extra accounts are limited by verified campus email. Choosing danger 5 is
possible, so it is shown as unreviewed until an admin confirms it.

**How do you know a student cannot call an admin endpoint?**
`PermissionTests` requests every page and action as each role. Services check the role again, so a new
endpoint that forgets its decorator still fails.

**Why 404 instead of 403 for another worker's job?**
403 confirms that the complaint exists.

**What happens to an uploaded photo?**
Size and pixel limits, decode as JPEG, PNG or WebP only, rotate, shrink to 1600 px, re-encode as JPEG and
store under a random name. That removes GPS data and anything hidden in the file.

**How do you merge without losing data or counting twice?**
Reports move to the target unless that student already reported it. Their second report stays on the merged
complaint, which still links to the target.

**How does the N+1 problem show up here?**
Listing complaints reads each location and assignee. `select_related` joins them. A test checks that a list
of eight runs the same number of queries as a list of two.

**Why does search filter through a subquery?**
Joining reports to search their text would multiply rows and break the `COUNT` used in the score.

**Why PostgreSQL even for tests?**
SQLite ignores `SELECT … FOR UPDATE`, so the race tests would prove nothing.

**Why no React?**
The pages are lists and forms. Templates mean one codebase and less to download on hostel Wi-Fi. The API is
there if a mobile app comes.

**What did you try that did not help?**
Switching the password hash to scrypt and decoding JPEGs at reduced size, both to save CPU on a small host.
Measured, scrypt took 0.24 s against 0.26 s, and the photo shortcut was not faster. Both were removed.

**What would you do for ten times the users?**
Measure first. Likely steps: a paid always-on instance, email in a background worker, a trigram index for
search, and a cached location list.

**What would you do differently?**
Give an honest answer of your own. Candidates: everyone sees complaints about private rooms, one staff
member per job, and a synonym list that only a developer can edit.
