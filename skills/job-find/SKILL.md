---
name: job-find
description: Finds open jobs that fit one person, on employers' own hiring pages and job boards, and checks that each is still open. Use when someone asks for jobs, looks for work, wants to see what is new, or asks whether a company is hiring, for themselves or someone they are helping, even if they just say "anything out there for me?". Not for writing a job ad, hiring someone, or general pay and career questions.
---

# Find jobs

Two failures ruin a job search: throwing out a good job on its title or location label, and passing on a job that is closed or was never open to this person. Both cost the person real chances and hours, and they can't see either one happen.

## Before searching

1. Read the profile at `~/job-seeker/<name>/profile.md`. With none, use the job-profile skill first, or ask for the work, the place and the deal breakers.
2. Read `jobs.jsonl` in the same folder if it exists, so you don't show what has been seen.
3. If you can run Python and it can reach the internet, `scripts/jobs.py` in this skill's folder reads live boards and pages:

```
python scripts/jobs.py board gh:NAME lv:NAME ab:NAME --words word,word   # openings on employers' boards
python scripts/jobs.py remote "job title" --country VN                   # or --worldwide
python scripts/jobs.py page URL URL --save FOLDER                        # is it open now, and the full text
```

## Search

Run every title in the profile, plus the neighbouring ones employers use for the same work, each as its own search. One title shows one slice of the market. For work in a place, do the same for each sizeable town the person could travel to, not only the one they live in.

Search in plain words, with job facts only: title, trade, town or region, shift, remote or not. Leave out the person's name, contact details, employers, citizenship and resume text, because searches are logged by others. Minus signs often do nothing, so "driver -night" can bring in night jobs.

Use at least two kinds of source:

- **Employers' hiring pages** are the most current. The company's short name is in its careers link, and these addresses list everything it has open:
  - Greenhouse: `https://boards-api.greenhouse.io/v1/boards/NAME/jobs?content=true`
  - Lever: `https://api.lever.co/v0/postings/NAME?mode=json`
  - Ashby: `https://api.ashbyhq.com/posting-api/job-board/NAME`

  When one good job turns up at a company, look at the rest of its board.
- **Remote boards**, for remote work. Himalayas is free: `https://himalayas.app/jobs/api/search?q=WORDS&country=CODE`, or `&worldwide=true`.
- **General and local boards**, for work in a place, and the careers pages of large employers nearby.

At this stage drop a job only when something it states breaks a deal breaker. The title never decides it, because employers name the same work in many ways. Nor does a skill they ask for that the profile doesn't mention: that's a question for the person. "Remote" alone says nothing about where, so keep it. A region counts when the person lives in it.

## Is it open today?

Search tools and page readers often hand back a copy that is weeks old and looks just like the live page. In tests, jobs picked from such copies were already filled, gone, or moved to another shift.

So load the employer's own page for each job you keep, and take the shift, place and pay from what loads now. Use your page-fetching tool first, then `jobs.py page` or a browser if you have one. If a site turns you away, or the machine you run on isn't allowed to reach it, stop there. Don't fetch it through a mirror, a proxy or someone else's service. The person can open the link in a second, so give it to them as not confirmed.

- **Open:** the employer's page or feed shows the job now and nothing says it is closed. It doesn't have to say "open". A copy your tool dates to today or yesterday counts.
- **Closed:** page not found, "expired", "no longer active", "filled", or the link lands on the home page. Employers often repost a job under a new number, so look for it on their list before you drop it.
- **Not confirmed:** nothing could load it, all you have is a job board or an undated copy, or two of the employer's own pages disagree. Say which.

If a job was posted more than three months ago, say so. It may be open and nobody reading.

Then judge the full text with the job-check skill, starting with what the person would do all day, since a fitting title can sit on other work. Without that skill, compare the text with each deal breaker, quote the line that settles it, and call anything unstated a maybe.

Stop at ten jobs worth showing, or when new searches only bring back jobs you have seen. Two or three finds mean you stopped early more often than that the market is empty, so before you settle for them, go through the titles, towns and large employers you haven't tried.

## Report

Ten jobs at most, counting any you mention in passing, because more than that doesn't get read. Mention only jobs whose page you opened. Put them in these groups, best first in each:

1. **Apply:** it fits and it is open.
2. **Maybe:** it is open, with one thing to ask.
3. **Fits, not confirmed open:** open the link before spending time on it.

The first line says how many you are showing and which one to start with, an open one if there is any. The person may see nothing but this reply, so every job carries its full web address here, not a file name. Each gets at most three short lines:

1. title and company, place, pay if stated, and the address: `Night baker, Acme Foods, Leeds, £14 an hour: https://acme.example/careers/1234`
2. the quote that makes it possible for this person
3. the catch, or the one question to ask

End with how many you opened, how many you dropped and why, any sites you couldn't reach, and how many more are in the record. If nothing fits, say so, and say which deal breaker removed the most.

Record every job you opened, dropped ones too, as the job-track skill says.
