# proekti

Project management platform: a Django + Django Ninja API with a React + Material UI frontend.

## Requirements

- Python 3.15 and the packages from `requirements.txt`
- Node.js LTS (for the frontend)

## Backend

```bash
python -m venv venv                              # once
venv/Scripts/pip install -r requirements.txt     # once (Windows)
venv/Scripts/python manage.py migrate
venv/Scripts/python manage.py runserver
```

The API is served at `http://127.0.0.1:8000/api/`, with interactive docs at `/api/docs/`.
The Django admin is at `/admin/`.

`SECRET_KEY` is read from the `DJANGO_SECRET_KEY` environment variable. Without it a development key is used, which is fine locally only.

## Frontend

```bash
cd frontend
npm install                                      # once
npm run dev
```

The app runs at http://localhost:5173 and forwards `/api` and `/admin` to the backend on port 8000, so both servers have to run. Keep port 5173: it is listed in `CSRF_TRUSTED_ORIGINS` and other ports fail the CSRF check.

| Command          | What it does                            |
| ---------------- | --------------------------------------- |
| `npm run dev`    | Starts the development server           |
| `npm run build`  | Type-checks and builds into `dist/`     |
| `npm run lint`   | Runs oxlint                             |

All texts shown in the interface are in `frontend/src/messages.ts`.

## Roles and access

Anyone can register, which only creates a profile: a new user sees no project until a project lead adds them to it.

Only the lead of a project adds and removes its participants. A removed participant keeps no access; the tasks assigned to them stay in the project without an assignee.

The participants of a project see each other's names, positions and emails. A project lead who is only looking into a project sees names, positions and usernames, but no emails: the API answers an empty email for them. Changing such a project from outside is refused with a 403; a project that cannot be seen at all stays a 404.

Changing a project, a participant or a task with an empty body is refused with a 400.

Only the lead of a project adds its tasks and assigns them, and edits or deletes them. The other participants work on the tasks and cannot add any. The person a task is assigned to, and the lead, set how far it is: to do, in progress or done.

The person a task is assigned to can send it to the lead for review once it is done. It then waits for the lead, who finds it under „За проверка“, until its status leaves done.

The lead answers a task that waits: it is approved, or it comes back to its assignee for correction together with a note of what to correct. Whoever may work on tasks in a project can comment on a task; a lead who is only looking into the project reads the comments and writes none. A comment stays after the account that wrote it is deleted, and then says so.

The person a task is assigned to writes its report, saying how it was done, and only they write it. They cannot set their task to done without a report, and a task goes to the lead for review only with one. The lead may still finish a task without a report. While the task waits for the lead or is approved, its report stays as it was. A report is credited to whoever wrote it, even after the task is given to somebody else.

A task the lead has approved is not sent for review again until it has been worked on anew.

The card „Моите срокове“ on the project page shows, for everybody who is in the project, the tasks assigned to them that are not done and whose deadline is at most three days off or has passed: the passed ones are marked „Просрочена“ and come first, the near ones are marked „Срокът наближава“, and each group reads earliest deadline first. A finished task is not listed, and a task the lead sends back for correction is listed again. In the list of tasks, a task that is not done and whose deadline has passed says „Срокът е минал“ in red. The number of days is `TASK_DUE_SOON_DAYS` in `config/settings.py`. The card is read when the page is opened or loaded anew; nothing is sent by e-mail.

The same tasks wait under a bell „Моите срокове“ in the top bar of every page, with their number, and only for the signed-in user: a task that is not done, is assigned to them and has its deadline near or passed, in every project. Pressing the bell lists them with their project and deadline, and a passed deadline says how many days have gone by since; choosing one opens its project and its window. The number is read when a page is opened or loaded anew and after anything changed in a project, and it stays until the tasks are finished. `GET /api/tasks` answers that list.

Only project leads see the overview of the reports in a project, „Отчети“: the tasks that wait for the lead's decision, oldest first, and the latest report of every participant. A participant who has tasks in the project and no report is marked „Без отчет“. A lead who is only looking into the project sees the same overview, with the emails left out.

Only the lead of a project sets its planned budget, „Бюджет“: one sum in euro with at most two places after the comma, which may be left out, set later or taken away. Whoever works in the project adds, changes and deletes its lines, each a name and a sum in euro above zero; viewers only read them. Everybody who sees the project reads the planned sum, the lines with who changed each last and when, their total, and what is left of what was planned or by how much it was gone over. Every change of the budget is written into the history.

Only the lead of a project makes, changes and deletes its checkpoints; everybody who sees the project reads them. A checkpoint has a name, an expected result, a responsible participant, a deadline and tasks of the project linked to it. Its status is the lead's word alone: „Недовършена“, „Завършена“ or „Просрочена“. A deadline that passes changes nothing; next to an unfinished checkpoint whose deadline has passed, the page only says „Срокът е минал“. A new checkpoint cannot be given a deadline that has already passed, and one that is there may stay. A participant who leaves the project is cleared from the checkpoints they were responsible for, and deleting a checkpoint keeps its tasks.

Whoever works in a project uploads documents to it, „Документи“; viewers and a lead who is only looking in read and download them. A document is a file of at most 20 MB (`DOCUMENT_MAX_BYTES` in `config/settings.py`), listed under the name given while uploading or else under its own name, with its size and who uploaded it when, newest first. A name without the file's ending gets it, and only the name is kept: no folder can come along. Executable files and scripts are not taken, whatever they are named (`DOCUMENT_REFUSED_SUFFIXES`). Everybody who sees the project downloads a document under its listed name; whoever uploaded it, or the lead of the project, deletes it, and the file goes with the entry. The files are kept under `media/documents/<project id>/`, which is not part of the repository. Every upload and deletion is written into the history.

Whoever may add a document may give it a newer version, „Нова версия“: a file of the same kind, since the document keeps its name, and a note of what changed, which cannot be left out and may be 500 letters. The new file becomes the document and the older one stays as a version. Next to the name the page says which version it is, and pressing it lists every version from the newest, with who uploaded it, when, its size and what changed; „Изтегли“ saves any version of it. Only the newest version can be deleted, and it takes the older ones and their files with it. A new version counts as activity and is written into the history as `document_new_version`.

Every change made in a project is written into its history, „История“: making or changing the project, participants coming and going, and everything done to its tasks and checkpoints, from making and changing them to sending, approving, returning, commenting, reporting and deleting. Each entry says who did what and when, and for every changed field what it was before and after; a text is kept cut to 200 characters. Nobody can change or delete an entry. Everybody who sees the project reads it, and a lead who is only looking in reads it without the emails. The history starts with the first change made after this was added; nothing older is reconstructed.

Only project leads can create projects. An administrator marks them in the Django admin: open `Users`, open the user, tick "Is project lead" and save. The first administrator is made with `venv/Scripts/python manage.py createsuperuser`.

Five wrong passwords in a row lock a username for 15 minutes. The limits are `LOGIN_FAILURE_LIMIT` and `LOGIN_FAILURE_WINDOW` in `config/settings.py`. The count is kept in the cache, so servers running several processes need a cache they share.

## Tests

```bash
venv/Scripts/python manage.py test
```
