---
name: pdf-tools
description: Use when a job needs a PDF read, filled, made or changed. Covers scans and OCR, tables out of a PDF, fillable and printed forms, joining, splitting, shrinking, passwords, editing the wording, blacking out private details, and turning notes into a clean PDF.
license: Apache-2.0. See LICENSE.txt and NOTICE.md.
---

# PDF tools

One script does the everyday PDF jobs and avoids the mistakes that quick PDF code makes without showing an error. Use it before you write your own code.

`SKILL_DIR` is the folder that holds this file. Use `python` if `python3` isn't found. Page numbers start at 1. The script never changes the input file.

## Procedure

### 1. Get ready

Once on each computer:

```sh
python3 SKILL_DIR/scripts/pdf.py setup
```

It puts what it needs in a private folder, `~/.cache/pdf-tools-venv`. If setup can't download anything, tell the user which part failed.

### 2. Look at the file first

```sh
python3 SKILL_DIR/scripts/pdf.py look file.pdf
```

Read every line. It tells you which pages are scans, blank or sideways, whether there are form fields, and whether the owner locked the file.

### 3. Run the command for the job

Each line starts with `python3 SKILL_DIR/scripts/pdf.py`. Add `--help` after a command to see its other options.

| Job | Command |
|---|---|
| Read it | `text file.pdf` |
| Get a table | `table file.pdf --columns "Date,Item,Amount" -o rows.csv` |
| Make a scan searchable | `ocr scan.pdf -o searchable.pdf` |
| Join files | `merge a.pdf b.pdf:1-2,4- -o all.pdf` |
| Split by a name on the page | `split all.pdf --by "Employee: (.+)" -o folder` |
| Split by page | `split all.pdf --parts cover=1 rest=2- -o folder` |
| Make it smaller | `shrink big.pdf --max-mb 5 -o small.pdf` |
| Add or remove a password | `lock file.pdf --set "the password" -o locked.pdf`, or `--password "the password" --remove` |
| Fill a form | See step 4 |
| Change some words | `replace file.pdf "old words" "new words" -o fixed.pdf` |
| Black out private details | See step 5 |
| Make a PDF from notes | `make notes.md -o report.pdf` |

- **Table:** give the headings exactly as the page prints them. The CSV keeps every printed row, so take out lines such as "Balance forward" or "Total" yourself. Then check the numbers against a total or a running balance on the page.
- **Make:** write the content as Markdown first. Tables wrap and repeat their headings, and page numbers are added. For a special design, such as a poster or a brochure, write your own HTML or code instead, then do step 6.
- **Replace:** the same words often show up again lower on the page. `replace` changes every copy, so give it each form the words take ("March 4, 2027" and "3/4/27").

If the job isn't in the table, use a PDF library directly, then do step 6.

### 4. Fill a form

1. List the places to write:

   ```sh
   python3 SKILL_DIR/scripts/pdf.py form form.pdf --json answers.json
   ```

   This works for forms with real fields and for forms that are only printed lines and boxes.
2. Match each answer to the label shown, never to the field's name. Names like `f1_07` mean nothing and can be out of order. Look on every page, because some forms ask for the same thing twice.
3. Edit `answers.json`. Use text for text, `true` for a tick box, and the words shown for a choice. Delete the lines you leave blank.

   ```json
   {"f1_02": "Zoë", "f1_10": "Hourly", "c1_1": true, "p2-4": "2 test leads"}
   ```
4. Fill it:

   ```sh
   python3 SKILL_DIR/scripts/pdf.py fill form.pdf answers.json -o filled.pdf
   ```

   Add `--flatten` if nobody should be able to change the answers.
5. If it stops, it says why and saves nothing. Fix the answers and run it again.

Leave signatures, and anything the user didn't tell you, blank. Then tell the user what is blank.

If a printed form has a place that isn't listed, run `form form.pdf --images pics`, read the position from the ruler in the picture, and use `"at 1 120 340": "text"` as the name (page, points from the left, points from the top).

### 5. Black out private details

1. Read the whole file with `text`, and write down every way the private thing appears: the full address, the street alone, the last four digits alone.
2. Run it with all of them in one command:

   ```sh
   python3 SKILL_DIR/scripts/pdf.py redact letter.pdf "512-00-4093" "77 Tanbark Road" "Versailles, KY 40383" -o safe.pdf
   ```

   It deletes the words from the page, pictures, comments, bookmarks and the file's hidden details. A black box drawn on top would leave them all in the file.
3. Read what it prints. `FAILED` or `NOT FOUND` means that it isn't safe to send. `LOOK` shows pieces that are left. If they are private too, run it again on the original with the longer list.
4. Look at the result. The script can't read handwriting or faces in a picture. Cover those with `--box 2:72,130,532,320` (page, then left, top, right, bottom in points).

### 6. Check the result

```sh
python3 SKILL_DIR/scripts/pdf.py check result.pdf --against original.pdf --images pics
```

Leave out `--against` for a new file. Fix every `PROBLEM`. If you can look at pictures, look at each one in `pics`.

## Pitfalls

- **A page reads as empty:** it's a scan. `text` and `table` read scans and say so. Compare any number you will rely on with the picture, because scans can turn 8 into 3.
- **The file is locked by its owner:** the script still works on it, and the new copy has no lock. Tell the user, in case the lock was someone else's wish.
- **A password is needed to open it:** ask the user. Don't try to guess it.
- **An answer is longer than the field allows:** shorten it, or add `--allow-long` if the form will be printed.
- **`replace` says the words aren't there:** they run over two lines, or sit in a picture or a form field. Try a shorter piece. Rebuild the page from its source if there is one.
- **It says a font isn't on this computer:** the new words may look a little different. Look at the picture, and tell the user.
- **Setup fails on a phone or an old computer:** one of its parts, PyMuPDF, may have no version for that machine. Say so, and use what the machine has.

## Verification

- `check` printed no `PROBLEM`, and with `--against`, only the parts you meant to change were changed.
- For numbers from a table: they add up to a total or balance printed in the file.
- For a filled form: every answer the user gave is on the page, and nothing was made up.
- For blacked-out details: the last lines said the words are gone.
- The original file is still there, unchanged.
- You told the user about scans you read, locks, blanks you left, and anything that looked wrong in their own content.
