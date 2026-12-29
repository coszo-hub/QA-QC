# Gap matrix

For 73 geophysical instruments on OOI's Regional Cabled Array: how much of each day has data, and every gap.
(75 rows: the two HPIES have a second row for their echo sounding.)

![Gap matrix](results/matrix.png)

| File in `results/` | What it holds |
|---|---|
| `daily_percent.csv` | a row per instrument, a column per day: percent of the time in the water that has data |
| `gaps.csv` | each gap of an hour or more: start, end, hours, what else stopped with it |
| `summary.csv` | one line per instrument: mean percent, days without data, longest gap, last sample |
| `deployments.csv` | when each instrument was in the water, from OOI's asset records |
| `matrix.png` | the picture above (weekly means), committed on Mondays |

In `daily_percent.csv`, blank means not deployed, `late` not delivered yet, and `no source` deployed, but before the server's first data.

## Run it every day

Needs Linux, git, Python 3.12 or later, about 1.5 GB of disk, and the right to push to this repo. No keys: every source is public.

```bash
git clone https://github.com/coszo-hub/QA-QC.git
cd QA-QC
gap_matrix/setup.sh          # once: Python packages, in gap_matrix/venv
gap_matrix/run.sh            # the first run reads everything (about 25 minutes); later ones take 2 to 6
crontab -e
```

and in the crontab, with the clone's own path:

```
30 6 * * * /path/to/QA-QC/gap_matrix/run.sh >> $HOME/gap_matrix.log 2>&1
```

`git push` has to work there without asking for a password: a deploy key with write access, or `gh auth login` followed by
`gh auth setup-git`. `NOPUSH=true gap_matrix/run.sh` tries it out without pushing. Run it from cron on one machine only.

Each run adds a line to the cron log; the whole log of the last run is `work/update.log`. `work/` holds what has been read so far.
It is not in git and can be deleted: the next run reads everything again.

## When something goes wrong

- **A source does not answer:** its days after the last good reading say `late`, never a gap. The rest is saved.
- **Data from long ago disappear** (more than 30 days of one instrument): OOI may be rewriting a stream. Nothing is saved, and the
  log names the instrument. If the data are really gone: `ACCEPT=true gap_matrix/run.sh`.

## Data held back by the Navy

The Navy holds back stretches of the fast channels and returns some of them later.

- **Seismometers, SCTA and low-frequency hydrophones:** the percent is that of the 8 Hz channel (`MHZ`, `MNZ`), which is not held
  back, so it shows whether the instrument was working. **On a day at 100, some of the 200 Hz data may still be missing at EarthScope.**
  Where the fast channel has more, it counts instead: the 8 Hz channels began some weeks after the fast ones, and a few later days lack them.
- **Broadband hydrophones** have no slow channel. Their percent is what the server has, and a gap can be the Navy's or the
  instrument's. When pieces are returned, the matrix fills in by itself: the folders of the last 90 days are listed daily, and all of
  them once a week.

## Sources

| Instruments | Source | What is read |
|---|---|---|
| 40 | OOI's public bucket (`ooi-data`), then the Gold Copy for gaps of 12 h or more | time stamps of the samples |
| 13 seismometers, SCTA | EarthScope, MUSTANG `percent_availability`, 8 Hz channel | a percent for each day |
| 5 low-frequency hydrophones | the seismometer in the same package | the same percent |
| 7 broadband hydrophones | rawdata.oceanobservatories.org | names and sizes of the five-minute files, and the indexes of packed days |
| THSPHA301 | rawdata.oceanobservatories.org | sizes of daily files |
| SCPR, A0A, CTDPFA110 | piweb.ooirsn.uw.edu | sizes of daily files |
| COVIS, overview and quantification sonars | piweb.ooirsn.uw.edu | a day with a sweep or scan counts as 100 |

Deployment dates come from OOI's asset records (`oceanobservatories/asset-management`), read on each run.

## Rules

- The percent is of the time in the water that day. Blank: not deployed. `late`: not delivered yet. `no source`: deployed, but
  before the server's first data (broadband hydrophones before 3 Sept 2015; seismometers before 5 to 12 Nov 2014; low-frequency
  hydrophones before 15 Jan 2015, the same day at all five stations). Those days are not counted as gaps.
- A gap in the bucket is a minute or more without a sample (HPIES 15 min, its sounding 30 min, deep profilers 3 h). The list
  holds gaps of an hour or more. Its `times` column says how exact they are: "within a minute", "within five minutes" (broadband
  hydrophones) or "whole days" (daily sources, where a part of a day lost lowers the percent but is not in the list).
- Short losses (bucket only): samples in the day times the usual spacing. The spacing comes from the nearest clean days on either
  side. Losses under 1% are ignored. Not done for HPIES or deep profilers.
- Deep profilers: a day with a profile counts as 100.
- Broadband hydrophones: a file's size against a full file near that date gives the part of the five minutes recorded (48 files
  checked against their headers). The missing part is put at the end of the five minutes; where it really was is not known.
- Daily files: size against the usual size within 30 days. Several days of one smaller size are a slower
  setting, not a loss; a day beside them is measured against that size.
- SCPR: one sample a second, 80 characters a line, or 47 when the time stamp is missing. Days without time stamps count as data
  and are listed in `summary.csv`.

## Checks (29 December 2026)

- Against daily gap files made separately for 3 bottom pressure sensors and 5 current meters: within 2 points on 98.1 to 100% of days.
- Against an hourly SCPR file: within 2 points on 98.8% of 3,057 days, and the same 139 days without data.
- `check_sources.py` asks the servers again for random days: three seismometers and a low-frequency hydrophone (six days each, 12 moments a day) within 4 points,
  but for one day on which only the 200 Hz channel has data;
  three broadband hydrophones and six daily sources agree on every day with no data and every full day.

## Known limits

- A time stamp shows that a sample exists, not that it is good.
- A gap is a gap in the archive. The instrument may have recorded: A0A has no files on piweb for August and December 2019.
- The low-frequency hydrophone was compared with its seismometer in 180 sampled hours; 169 agreed within 10 seconds. Most of
  the others fall before 15 Jan 2015.
- After the last day the Navy returned for a broadband hydrophone, missing time is `late`; before it, a piece may still arrive.
- The Gold Copy's server gives an error for 98 files, so 441 of the 469 long HPIES gaps, and 166 others, could not be checked there
  ("could not be read" in `gaps.csv`).
- How often the sonars were meant to scan is not known here, so a day without a scan is not always a failure.
- FETCH is not included yet.
