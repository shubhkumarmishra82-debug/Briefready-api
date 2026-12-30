# Shubh: back end and testing

CodeOfDuty Hackathon, Round 2, team Error 314

| No. | Repo | File | Commit name |
|---|---|---|---|
| 1 | backend | `research` folder (new) | `Add a script that compares our labels with the tool` |
| 2 | frontend | `public/cards.html` | `Correct the line about the pictures on the cards page` |
| 3 | backend | `README.md` (pencil on GitHub) | `Add my work to the team table` |

**Do number 1 first.** Ishant needs these files.

## 1. Research folder

Open the `backend` folder in this zip and drag `research` into https://github.com/dev-shubh-madara/briefready-codeofduty-backend with **Add file, Upload files**.

`compare.py` reads the labels Ishant wrote by hand, asks the tool for its own labels and counts how many are the same. It also counts wrong Confirmed labels, because those are the dangerous ones. Run it with `python research/compare.py`.

## 2. Cards page

The page said "We drew every picture ourselves", but a script draws them and the README says so. The new line is "Every picture comes from our own library of 12 cards."

Open the `frontend` folder in this zip and drag `public` into https://github.com/dev-shubh-madara/briefready-codeofduty-frontend.

## Before the others start

1. In both repos open **Settings, Collaborators** and invite Anik, Udit and Ishant.
2. Make both repos public. Judges need it, and Vercel then also publishes commits from the others.
3. After a change in `app/`, test it first and then press **Deploy Branch** in Heroku.

The main code is already there from your account: 2 backend and 5 frontend commits.
