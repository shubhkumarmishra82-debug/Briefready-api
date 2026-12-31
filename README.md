# BriefReady backend

Team Error 314, CodeOfDuty Hackathon, Round 2. The website is in [briefready-codeofduty-frontend](https://github.com/dev-shubh-madara/briefready-codeofduty-frontend).

One rule runs the product: **if two different websites both fit the client's words, those words are not a requirement yet.**

## How a point gets its label

1. Are the words really in the message? This is an exact text search.
2. Could two different websites both fit them? This is a lookup in `app/cards.json`, our library of 12 cards.

| Result | Label |
|---|---|
| Only one kind of website fits | Confirmed |
| Both fit | Unclear, and it becomes a picture question |
| Nothing written | Missing |

A deadline needs a real date or number of days, and a budget needs a real amount. The AI never sets a label. If the optional AI step is on, it can only point at words, and those words go through the same two checks.

## The task board

Each task knows which answers it waits for. The question that holds up the most tasks is asked first, and the client gets five at most. The coaching example from our Round 1 plan is a test: 1 of 8 tasks can start before, 4 of 8 after two taps (`tests/test_brief.py`).

## Agreeing

Both people agree to one exact version. If anything changes, both agreements end and they read it again. A note from the freelancer never confirms a point alone. It counts once the client agrees.

## Accounts

Our Round 1 plan had no logins. We added an optional one, so a freelancer can open their briefs on another device. Everything still works without it, and clients never need it. A brief saved to an account keeps its private key in the database, because the account has to open it.

## Run it on your laptop

```
pip install -r requirements-dev.txt -r requirements.txt
python -m pytest
python -m uvicorn app.main:app --port 8000
```

It uses a SQLite file on a laptop and PostgreSQL online.

## Files

- `app/words.py` finds phrases, understands "we don't need", hides phone numbers and emails before the AI step
- `app/checks.py` the two checks
- `app/board.py` tasks and question order
- `app/brief.py` answers, notes, agreeing
- `app/store.py` database and private links. Only a hash of each key is stored, unless a brief is saved to an account
- `app/accounts.py` optional sign-in
- `app/ai.py` the optional Gemini step
- `app/main.py` the web addresses

## Hosting on Heroku

Connect this repo and set `DATABASE_URL` and `PROXY_KEY` from `.env.example`. Without `DATABASE_URL`, briefs are lost on every restart. `/api/health` shows which database is in use.

## What we checked

- 110 tests, on SQLite and PostgreSQL
- We ran the checks on 1,689 public website posts from Upwork. Nothing crashed, and every quote matched the post. Reading samples of the results showed wrong matches, such as "search engine" for a search box, and we fixed the ones we found.

## Known limits

- We have not measured how often the labels are right. That needs requests labelled by hand first.
- A forgotten password cannot be reset, because we do not ask for an email.
- We have not run the AI step with a real key.
- We have not tested the pictures with real clients or done interviews yet.
- The rules know English and some Hinglish phrases. Other ways of saying the same thing can be missed, so the freelancer should still read the message.

## Round 3

1. Picture questions: test pictures against text with at least 10 people, and grow from 12 to 20 cards
2. Task board: let the freelancer add their own tasks
3. Agreed brief: show what changed between two versions

## Who did what

Each of us fills in our own row.

| Member | Area | What I did myself |
|---|---|---|
| Shubh Kumar Mishra | Back end and testing | |
| Udit Kumar | Front end | |
| Anik Kumar Mahanty | Cards and client page | |
| Ishant Thakur | Research and documents | |

## Disclosure

We used Claude, an AI assistant, to write most of the code in this version. We are responsible for the result. Three of us also entered another hackathon that used the same problem statement, with a different solution. This backend is written new. The sign-in, the limits on repeated calls, the database address handling and the Heroku setup follow the approach we used there. The request study with public Upwork posts is shared between both entries.
