# Bidline Offline

Upload construction drawings and get a quantity takeoff, a bill of materials with purchase quantities, ML-predicted prices and lead times, order-by dates, and value-engineering alternates with priced savings. Retaining-wall and geotechnical projects read the civil set and the soil report into a union retaining-wall estimate, with a bid deck and the full Excel workbook. Data center projects are priced in the 90-tab data center workbook, every formula live, with a cost check against published benchmarks and an Energy & Operations tab. Residential and commercial projects open a builder-developer's 29-tab development model (pipeline, conceptual and detailed estimates, a full GMP, bids, buyout, change orders, risk, cash flow, pro forma and project finance). Framing subcontract bids open FrameOps (a crew quote or unit rates priced at four margins, the bid register, the crew bench and the side-business model). Retail store projects open the owner's store model (site selection, the location pro forma, timeline and build-out budget, staffing, opening day and post-opening performance). Every project type has the same project controls (RFIs, submittals, change orders, insurance, procurement, punch list, risk, pay applications and draws, earned value and WBS, bid comparison, lessons learned and one status report). Every project gets a bid submission package, a proposal letter, a client estimate summary, progress invoices with retainage, change orders and ready-to-import QuickBooks files. Bidline starts by asking what you want to model; each model opens in a program window with its own screens, and every workbook tab stays available as a report. Everything runs on your own PC, and Bidline sends nothing over the internet.

## Install (Windows, once)

1. Install **Python 3.10 or newer** from python.org. Tick "Add python.exe to PATH".
2. Unzip this folder somewhere permanent, for example `C:\Bidline`.
3. Double-click **setup.bat**. It:
   - creates a private Python environment;
   - installs the libraries (needs internet this one time);
   - trains the starter ML models;
   - starts Bidline once by itself, and says so if it cannot start on this PC;
   - if you choose, installs Ollama with winget and downloads the vision model `qwen2.5vl:7b` (about 6 GB).
4. Double-click **Bidline.bat**. Bidline opens in its own window. Closing the window closes Bidline.

After setup it works with the network unplugged.

**Its own window.** Bidline.bat runs `app\desktop.py`: the local server starts inside the program and the interface opens in
a native window (Microsoft Edge WebView2, through the `pywebview` library that setup.bat installs), with no browser tabs or
address bar. Downloads (Excel exports, the estimator's workbook and PowerPoint) ask where to save. If pywebview is missing,
Bidline opens in an Edge app window instead and stops by itself a few seconds after its last window closes.
`app\desktop.py --estimator PAGE.html` opens the offline wall estimator page in its own window the same way.
**run.bat** still starts Bidline with a console window, for troubleshooting; `userdata\desktop.log` records the window app's
messages.

**GPU:** an NVIDIA card with 8 GB VRAM runs `qwen2.5vl:7b`. With 24 GB or more, set the model to `qwen2.5vl:32b` on the Local AI setup page (`ollama pull qwen2.5vl:32b` first) for better reading of dense sheets.

## The program window

Bidline opens on a start screen that asks **What do you want to model?** Pick the type of project from the dropdown
(retaining walls, shoring and excavation support, foundations, slopes and embankments, earthwork and dewatering, data
center, residential & commercial, framing subcontract, or retail store), give it a name and a city, and **Create the project** opens that model on its **Setup** screen, ready to
fill in: the project's name, location and start date are already on it. Recent projects are listed beside the form, and
opening one goes straight back to its model.

Each model works like an ordinary desktop program rather than a spreadsheet:

- **Sidebar: the same 47 modules in every window.** Every model (walls, data center, residential & commercial,
  FrameOps, retail store, project controls) and Bidline's own project pages list their screens under the standard
  modules of the construction software structure, in eight groups: **A** Project setup and business development,
  **B** Plans, documents and technical interpretation, **C** Quantity takeoff and estimating, **D** Bidding and
  procurement, **E** Construction planning and project controls, **F** Contract administration and financial closeout,
  **G** Developer and portfolio-level financial analysis, **H** Reporting and administration. A module has the same name
  and number everywhere (14 is always Detailed Estimating, 34 always RFIs and Issue Management); a module a model has no
  screen for is left out. The module's name opens its first screen, and the open module lists all of its screens below
  it (module 11 of the wall model: Geotechnical check, Earth pressure, Bearing capacity, Slope stability, Earthwork &
  water, Stress & settlement, Soil & exploration, Geo formula index). The project pages and the project controls
  (Status report, RFIs, Submittals, Change orders, Pay applications, Earned value & WBS, Bids & procurement, Insurance &
  risk, Closeout & lessons) sit in their modules in every model and open inside the window. Every workbook tab stays
  under Reports. The map of screens to modules is `SCREEN_MODULES` in `app\static\shell\shell.js`; **Knowledge
  library → Modules A to H** shows it.
- **Methods.** The top bar's **Methods** button opens the knowledge library at the module of the screen you are on,
  inside the window: the methods and formulas Bidline uses there, that screen's own first (on the wall model's
  Bearing capacity screen: the footing, Terzaghi, general, eccentric, inclined and settlement-limited blocks). Press it
  again to go back.
- **Top bar.** The screen and the project, the live total (it changes as you type), whether the estimate is saved (it
  saves with the project as you work), **More** (open a saved Excel workbook, reset the inputs, read the plans again,
  all projects) and **Export**.
- **Reports.** Every tab of the workbook is a report in the colour convention below, with fitted columns, frozen
  headings and a colour key. Frozen rows and columns are fitted to the window: where a tab freezes more than fits (Pay
  App Review freezes 34 rows), only its column headings stay pinned, sticking to the top while their table scrolls
  beneath them, and a merged heading that crosses the freeze line is split there so it stays over its own columns as the
  sheet slides sideways.
- **Everything that is not a formula can be changed.** Click any cell of a report to type over it: the blue inputs,
  and also labels, descriptions, codes, units and fixed figures. Formulas (black, green, red, purple) and empty cells
  that are not inputs are locked: they don't answer a click (a link to another tab with something in it still opens
  that tab). On the screens, descriptions and figures that are not formulas read as text
  until you point at them, then take typing the same way. A cell you have changed gets a blue corner (and blue text
  where the workbook had a label or a fixed figure). Each tab says how many cells you have changed and can put them
  back; **Ctrl+Z** (or **More → Undo last change**) undoes the last change, and **More → Reset every change** returns
  the whole model to the template. Every change is saved with the project and written into the Excel workbook, and
  **More → Open an Excel workbook** reads back every cell of a saved copy that is not a formula.
- **Questions to the documents.** On the Documents page, **Ask** answers a question from the pages read for the project
  ("What concrete strength is required?", "Who pays for unsuitable soil?"), cites each point to its sheet, section or
  page, and opens the page with the words marked in yellow. Without the local AI the answer is the documents' own
  sentences; with it running, the AI words the answer from the cited pages only. A question the documents do not settle
  is flagged and becomes an RFI in one click. **By division** gathers the specification sections, drawings, scope-sheet
  trades and open findings for each CSI division; the data center Estimate links each division to them.
- **The library beside the answer.** Under the documents' answer, **From Bidline's library** shows up to three notes from
  the knowledge library on the same question, each with its book or manual and page, its formula and limits, and a link
  to the full note. It is general practice and marked so: it never counts as the documents answering, and a question
  the library cannot answer, or one about this job's own people, dates and places, gets no note. The Takeoff
  Workbench's Ask tab shows the same, and an AI agent can look things up with `look_up_library`. The notes were read
  by AI and stay marked as not reviewed until you review them. The review workbook's Questions sheet carries them too.
- **A scale printed in a picture.** On a scanned sheet, and on a sheet with a pasted picture and no scale of its own, Bidline
  reads the scale note out of the picture and says on the sheet where it came from. A pasted picture may have been
  resized, so check that scale against a dimension.
- **Reading plans.** Add the drawings and soil report on Plans & uploads. When the reading is done, **Apply to the
  estimate** goes back to the estimate with the plans window open: tick what to apply and press Apply.
- **Export.**
  - *Excel*: the full workbook with your inputs, every formula kept.
  - *PDF*: the bid submission package (cover sheet, bid form, proposal letter and client estimate summary in one file,
    numbered straight through), the bid form, the proposal letter and the estimate summary.
  - *PowerPoint*: a client proposal deck (project, price, scope, allowances, alternates, schedule, next steps) and a
    monthly owner status deck (cost report, earned value, change orders, risk, milestones). Slides with nothing to show
    are left out. Walls projects also keep the detailed wall bid deck, where you pick the sections.
  - *QuickBooks*: the customer and products (QuickBooks Online CSV), the invoices (one per pay application, CSV) and the
    QuickBooks Desktop IIF file; Pay applications opens the page where you make them.
  PDFs and QuickBooks files use the project's Proposals & billing details, so enter your company profile and the client
  there first.

## How it reads a drawing

| Step | What it does | Accuracy |
|---|---|---|
| Scale | Finds notes like `1/4" = 1'-0"`, `1" = 20'` or `1:100`. You can override it per sheet. | Exact when present |
| Rooms | Closes doorways and windows between the walls and measures each enclosed space, wall face to wall face. Works from the walls the wall reader kept when that names more rooms, else from every line on the sheet. Names come from the sheet. Shown on the Sheets page, not priced. | On test plans 48-81% of rooms found, with areas within about 1.5% |
| Doors, windows, sinks, toilets, urinals, ranges, refrigerators, stairs, elevators | Names each stroke from its shape and neighbors, then groups them. Shown on the Sheets page, not priced. | On drawings it had never seen, 73% found and 86% of what it reported was right |
| Walls | Judges every pair of parallel lines a wall thickness apart by what surrounds it, so stair treads, casework and dimension lines are left out. Walls at an angle, hatched or shaded walls, walls drawn as one line (when the legend says so) and dashed foundation walls are read. Each drawing on a sheet uses the scale under its own title. 3-5/8" and 6" stud partitions are priced; walls over 8" are reported as existing or exterior. When the drawings name wood studs and not metal ones, the walls are priced as 2x4 or 2x6 wood studs with gypsum board, outside walls also with sheathing, insulation, building wrap and the siding, brick or stucco the drawings name most (`app/elevations.py` reads the windows, doors and gables from the outside elevations: the openings come out of the siding, brick or stucco and the gables go in; the sheet notes say what was counted), at the ceiling height printed in the rooms, or 9 ft when none is printed. Every floor of a house is added up, one sheet for each floor (`app/woodwalls.py`). On a remodel the walls that are there already are told from the new ones by the wall key on the sheet, by the plan of the house as it is, or by a gray pen, and are not priced; a box on the Takeoff page prices them too (`app/oldwalls.py`). New walls drawn filled in gray or black are found on the picture of the sheet as well, short ones and crowded ones included, when the key or the plan of the house as it is says that the fill means new (`app/newfill.py`). A notice on the Project and Takeoff pages says how sure Bidline is of the walls and why: a floor not found, an outline with gaps, a sheet that is not named as a floor plan, a remodel it could not read, and everything it assumed (`app/surety.py`). The walls are also held against what is printed on the sheet: where the printed dimensions start and end, whether each named room has walls round it, and the printed floor areas (`app/proof.py`). Decks, eaves and roof edges priced as walls, plans of the old house beside the new one, and a home priced with metal studs are named as well. The Fix the walls button in the notice opens the plan, where you confirm the scale, tick the floor plans, trace the outside walls, mark walls as existing, new or not a wall and draw missing ones; the price follows each click, every step can be undone, and the corrections stay when the drawings are read again (`app/planfix.py`). It asks about one group of walls at a time, the one that can change the price the most first, with the dollars on the biggest walls; one answer settles the group or the whole floor, a click on a wall changes it, and it asks about the studs, the scale and missing walls as well (`app/wallask.py`). In a basement the framed sides of a walk-out and the stud walls along the foundation are told from the foundation by how they are drawn and how thick they are (`app/cellar.py`). A scanned plan has no lines to measure, so Bidline finds the level, upright and 45 degree lines on the picture first (`app/scanlines.py`) and reads the walls from those with a model taught on scans; such a price always says that it needs a look. The scale note is held against the printed dimensions, which also give the scale when there is no note or the sheet was printed smaller. The model (`app/data/wallsense`) is for noncommercial use and can be deleted. `app/doorscale.py` holds the scale against the width of the doors and offers the scale they point to. `app/secondlook.py` boxes places where a separate, noncommercial model (`app/data/secondlook`, removable) sees wall and the reader found none; it only asks. | On drawings kept out of training: 87% of wall lines found, 81% of measured feet on real walls; with walls 1.8 times as thick 82% and 80%, with floor tiles drawn in 82% and 76% Lines with the open air on both sides (the edges of a deck or porch, planting beds, lines outside the house) are switched off and not priced; the sheet says how many feet, and marking one as new on the Fix the walls page brings it back. A floor that the drawings name and whose walls are not in the price is told as a warning, also when the floor is named only under its drawing. A site, plot, planting or grading plan is never priced as a floor of the house, and a price that rests on fewer than 10 walls is told as doubtful. Curved walls drawn as two arcs round one centre (bow windows, rounded corners) are read as short straight pieces, and straight lines that a drawing program stored as curves are read as lines. |
| Symbols | Groups identical small shapes (fixtures, devices, diffusers) and counts them. You label a symbol once and the label is saved to the symbol library for future jobs. | Exact count; the label is yours or the AI's |
| Schedules | Reads ruled door, plumbing, lighting and equipment schedules, then counts each mark (`WC-1`, `L-1`…) on the plans. | Good on ruled tables |
| Legend and abbreviations | Reads the project's own abbreviation list and symbol legend (headings such as ABBREVIATIONS, LEGEND or SYMBOLS on the drawings), keeping each legend symbol as drawn. The **Legend & abbreviations** page (module 8) sets each abbreviation beside the knowledge library's generic meaning: the project's governs where they differ, and the assistant is given the project's. One abbreviation defined two ways in the set is listed as a conflict. | Good on lists laid out in columns; check the sheet |
| Vision model | Qwen2.5-VL in Ollama reads each sheet: the whole sheet, four zoomed quarters and close-ups of unlabeled symbols. It identifies symbols and lists the remaining scope (finishes, ceilings, equipment, keynotes). | Approximate. Check it. |

If two sources measure the same item, the priority is: your edits, then schedule, then symbol count, then geometry, then vision. The other readings are shown as "also:" on the Takeoff tab.

Scanned or photographed sheets have no vector geometry, so they are read by the vision model only.

## Telling plans from specifications

A bid file often mixes plans, specifications, bid forms and contract papers. Bidline sorts each file page by page, in order (`app/pagesort.py`):

- A section heading starts a specification, and the pages after it stay with that section until the next heading, even when they print no number. Both six-digit and older five-digit section numbers are read; a five-digit section also shows today's division.
- Bid forms, addenda, wage tables and contract papers get their own labels. A sideways page counts as a drawing only when something is drawn on it, so a wide bid table stays a bid form.
- Pages with no readable text still need OCR before they can be sorted.
- **The plan stays on screen while it is read.** The Sheets page shows each sheet as it is worked on, with the rooms, walls,
  symbols and schedules drawn on it as they are found. Pick any sheet, zoom and move about while the read goes on; *Follow the
  reading* goes back to the sheet being read. The read runs in a program of its own (`app/readapart.py`), so the window keeps
  answering. In the Takeoff Workbench a line says which sheet an AI agent is working on, and its new areas are boxed.

## Reduced-size prints and civil quantities

- Bidline compares a sheet's scale note with its stations and graphic bar (`app/planchecks.py`) and warns when the sheet looks printed at another size. Check the warning before measuring.
- In the Takeoff Workbench, Set tab, **Civil quantities** lists earthwork from cross sections, pipe runs from stations and the quantities printed on the plans. These come from the text on the sheets, so compare them with the plans before pricing.
- **Which sheets are plans.** The title beside the sheet's own number decides, so a big GENERAL NOTES heading no longer turns a floor plan into a notes sheet. Sheets of casework or enlarged plans with details, and letter-size pages of text, are not counted on.
- **Door counts.** Doors and windows are looked for on the architect's floor plans. Detail numbers beside a scale note, rows of a room or device list, keynotes on other sheets and the 1 of OFFICE 1 are left out. Where doors are lettered with nothing drawn round them, **check_schedule** and the schedule check say so: look at those on the sheet. A keynote drawn over a door line can still be counted; it shows under "found more than once".
- **Schedules.** The **Schedules** page (Drawing Review and Interpretation) lists the door, window, room finish, plumbing, lighting, accessory and equipment schedules found on the plans, row by row, as quantities. Counts come from the schedule's own count column, else from the tags on the trade's own plans. Only new work counts: existing, salvaged and cased-opening rows are left out. A row Bidline isn't sure of says why, and **See it** shows the row as printed. Room finishes are multiplied by the rooms measured on the floor plans; pick what each finish is priced as and put them in the takeoff. A row with no count, or a room with no measured size, adds nothing until you type one. One-letter marks are counted on lighting and plumbing plans by the size of their lettering, and marked to check; where the letters can't be told apart, no count is given. Tables with no title, legends with no headings or set out in small boxes, tables pasted in as a picture, tables whose lettering is drawn as lines, store fixture lists (count, code, new or existing, description), whole sheets pasted in as one picture, tables with one column for each unit, titles set letter by letter, equipment and plumbing tables whose title leaves out the word schedule, side-by-side tables under one frame, sheets printed small or lying on their side, and picture tables whose headings stand on end are read too. A sheet that has to be read from a picture can take a minute or two. Listed fixtures are shown but not priced. Tables read from a picture are always marked to check. Projects read by an earlier version need their plans read again. **Fix this table** opens the sheet beside the rows: change, add or remove rows, say what the table lists or which column holds the marks, or take a table off the list that is no schedule. **A table is missing** lets you drag a box round one that was not read; it is read there, or you type its rows. Each change can be taken back, prices follow at once, and corrections stay when the drawings are read again, unless the sheet has changed there: then the correction is set aside and you are asked. Tables are now found from their ruled boxes first, so a table whose title stands elsewhere, a second table under one title, lines that lean a little, a tag split over two lines, and tables set on their side (marks along the top, headings down the left) are read. A box above the list, **Check these against the sheets**, names the tables Bidline is unsure of and why (read from a picture, headings missing, marks that look wrong or repeat, boxes mostly empty, rows run together), and the titled tables it could see but could not read: **Read it now**, **Leave it out**, **Check it on the sheet** or **It is right** settle each one, and **Undo** takes it back. A table marked right loses its warning until you undo that. Picture tables on a faint copy (a worn print, a light pencil scan) are read as well: the darkness that counts as ink is set by the sheet's own lines. The box **Check these against the sheets** makes a second count of its own: every schedule name, every row of ruled headings and every table on its side must be met by a table that was read, or it is named there; so are a table whose rows run on below the last one read, a schedule whose name stands inside a table read under another name, and a table that is crossed out on the sheet. Further columns of a table set under it in blocks are not counted as more tables. The ruled rows of every table are also counted again without the reader: where the sheet shows more or fewer rows with a mark than were read, the box says both numbers. A room finish schedule that carries no name of its own is read from its headings, also where narrow columns break a heading over two lines; toilet accessory legends and lists named FINISH TYPES are read; a note that only points to a schedule ("RE: DOOR SCHEDULE") is not taken for one; finish tables are held to the second count of their rows, and a list of finish codes set out without boxes is named when it was not read. Finish legends and finish indexes count as tables: one that was not read is named in the check box, a material list read without its codes or with codes that came out letter by letter carries a warning, and a legend's line in the list of sheets or a numbered note that only speaks of a schedule is not named. Sheets whose lettering comes out one letter at a time are put back into words first; a finish legend set out as a plain list of codes with no headings is read; and a list of drawings is neither read as a schedule nor named as missed. Door and window tables whose column names are lettered up the sheet are read; a row whose last boxes are drawn as one stays a row; hardware sets are not taken for schedules; a specialties schedule is read as accessories. A sheet whose only table is a toilet accessories legend is read too, also where the legend has no lines. A finish list set out as blocks (a code, then lines such as MANUFACTURER: and COLOR:) is read one row a code, an opening schedule's number is its mark, and a sheet index is not taken for a schedule. A schedule lettered with lines on a sheet whose title block is ordinary text is read from the picture and says so. Door and window sizes in millimeters are turned into feet and inches, a door's width is told from the widths of its panels, a size taken from the rough opening says so, and a table whose sizes are written but could not be understood is named in the check box. A finish list set out as cards, or as a code box beside a box of text over the whole sheet, is read one row a code; the areas and codes beside patches of floor hatching are not taken for one. Where a finish schedule gives each wall a material and a finish, the finish counts, once for each wall. Two leaf widths in one box, or a hinged door 5'-0" wide or more in a single box, make a pair, and a pair told only by its width says so. Where a table gives a building or floor number before the door or room number, the second is the mark. Columns that say who provides and who installs are followed: what the owner furnishes is labor only, and what the owner also sets is left out until you pick New. A door whose remark says the door itself is to remain is existing. Material lists with the code run into the line, two-column lists without headings and finish charts with a dot for every material of a room are read, and so is a table pasted in as two pictures side by side. Sign, locker and bench lists are read as lists without a price. Where a base or a wall finish is given for each wall, it is counted on the walls that have it, and where a schedule names the existing material beside the new one, only the new one is priced. A table with rows that are struck through or printed over each other says how many, so you can check them against the sheet. Schedules written out in sentences, small finish lists headed KEY and the part of the room, and legends for flooring, outside materials and light fixtures are read too, and two tables drawn side by side stay apart. The tables of the building code summary are left out. Names cut short (DR SCHED, RM FIN SCHED) are understood, and on sheets that give every name in two languages the first one counts. Door types that come in ones and twos, such as SF and DF, tell the pairs, and the row says so. A remark that is only a number is looked up in the notes under the door table, finish lists drawn as cards are read down every column of the sheet, and hidden lettering that runs wider than the drawn one is put where it is seen. Headings lettered at a slant, short door and accessory lists in plain lines, and stars that mean *existing to remain* are understood. On a scanned sheet that a copier has read before, the better of the two readings of every table is used, door sizes that lost their foot marks in the picture (26 by 70) get them back and say so, and a window's own size counts before its rough opening.
- `/api/plan-collection` shows which public plan sets Bidline was tested on, by trade and design firm. No drawing is stored and no model is trained on them.

## Machine learning

- **Unit prices:** a gradient-boosted tree model trained on log(unit cost). Inputs are material, group, CSI division, state, quantity (volume discount), date (escalation) and the reference cost.
- **Lead times:** quantile gradient boosting gives p50 and p90 weeks, learned as a residual against the catalog reference. Order-by date = date needed on site − p90 − 1 week.
- **Description matcher:** a TF-IDF character n-gram model maps your own price and lead records onto the material catalog when you import them.
- **Correction learner:** every quantity you change on a machine-read line is logged. Future readings of that assembly and method are scaled by a learned factor, shrunk toward 1.0 until there are several corrections.
- **Symbol library:** shapes you label are recognized automatically on new drawings.

The models start from **seed data generated from the reference catalog**, so they work on day one. They only know reference prices until you import real data. On the **ML models** page, import your quotes, invoices, past bids or supplier lead times (`.xlsx`, `.csv`, or a supplier quote PDF) and press **Retrain**. Your records count five times as much as the seed data. Prices quoted per MSF or per ton go into the catalog's unit; prices still 4× off the catalog (a decimal slip, an unknown unit) are listed and, by default, left out; a row repeated word for word in one file counts once. When a description matches the wrong material, fix it in the match list: Bidline uses your match for that wording from then on.

## AI learning (practice sets with answer keys)

The **AI learning** page makes practice sets at three levels (Easy, Medium, Hard) for five things Bidline learns or reads: price history and lead times (the machine-learning models and the matcher), and supplier quotes, subcontractor proposals and specification sections (the document readers). Each set has an answer key. **Run it** and Bidline is scored against the key: the ML runs import the data into a practice copy of the learning store and train practice models, so your own price history and models are never touched, and report the matching, the problem rows handled and how far the model is from the practice world's true prices before and after; the document runs read every PDF and list what was wrong or missed. **Teach Bidline from the key** and it keeps the corrections, as it does when you correct something yourself:

- **Matches:** supplier wording matched to a catalog material (or to "not a catalog item"), used before the matcher guesses; the same words with a typo match too, sizes must agree.
- **Cues and unit conversions:** the words that stood before a value a reader missed ("our price for this work is", "prices firm for", "f'm net >=") are looked for next time; a supplier's unit ("per 10-ft piece") is converted.
- **Worked examples:** corrected readings; the two closest go into the local AI's prompt when it reads a similar document.

Correcting an amount on **Bid leveling** after the assistant read a proposal teaches the proposal reader the same way, and the assistant reads proposals even with the local AI off. Everything learned is listed on the AI learning page, where it can be forgotten one by one, or all that came from practice sets at once. The practice data is synthetic: invented companies, practice prices, not market prices.

## Contractor names (every project)

Every company name the projects show is kept in one place: your company, each project's owner / client, general contractor and architect, its bidders (Contractor A to D) and the subcontractors and vendors its type starts with. The **Contractor names** page (Bidline's home pages, and each project's pages) edits them; the model windows show them wherever their placeholders sit (`[GC Company Name]`, `[Excavation Sub]`, the wall estimate's Company Profile, the data center's Owner / Client, the store's Key Contacts) and a name typed over in any of those cells changes it everywhere. Open windows follow a change made elsewhere within a few seconds.

- **The linked workbook:** `Bidline contractor names.xlsx` in your Documents\Bidline folder (the page shows where, and can move it) lists your company, the demo companies and every project's parties. Edit it in Excel and save: Bidline reads it within seconds. Names changed in Bidline are written back; while Excel has it open, Bidline waits until it is closed.
- **Every export:** the Excel workbooks the model windows and Bidline export carry a **Names** tab, and each name cell reads it by formula (`=IF('Names'!$C$7="","[Owner]",'Names'!$C$7)`), so one edit in Excel updates every tab.
- **Demo mode:** pick a prospect's company on the Contractor names page (or put Yes beside it in the workbook) and every proposal, deck, model window and export shows it in place of yours until you switch back. Your own profile is not changed.

## General-contractor modules and the assistant

Each project has nine tabs. Bidline Assist, the AI assistant, is docked beside every one; use "Hide assistant" to close it.

| Tab | What it does |
|---|---|
| Bid leveling | Bids are grouped into buyout packages: the 17 fit-out packages (drywall, ceilings, flooring, electrical and so on), and for any other scope the trade it belongs to (a line a trade estimate added stays in that trade). Each bid is compared with your own estimate plus the subcontractors' overhead and profit (21% to start, set on the Takeoff page). Any scope a bidder leaves out gets a plug at your in-house cost, so bids compare on the same scope. Click a scope chip to toggle it. Outliers and written exclusions are flagged. |
| RFIs | "Draft RFIs" turns everything the drawing reader couldn't settle into RFI drafts: missing scales, sheet notes, low-confidence quantities and unpriced items. When the local AI is on, it rewrites them as clean questions. The log tracks status, due date, answer and cost impact, and has a Copy button. |
| Change orders | Build a change order line by line from assemblies, or describe it in plain English and the local AI breaks it into quantities. It is priced on the estimate's own unit costs, with material tax and your markup (15% by default). |
| Submittals | One row per spec section from the bill of materials. Submit-by = order-by − 2 weeks for review. Status is tracked and late items are flagged. |

The assistant's shortcuts are: draft RFIs, read a sub proposal (paste the text and it fills bidder, price, inclusions and exclusions into leveling), price a change, and run a bid-day risk check. You can also chat about the project. The assistant answers from the project's own data using the same local model in Ollama, so nothing leaves the PC.

Without Ollama running, everything still works except chat, proposal reading and AI change-order drafting. RFI drafts are then built from templates.

The Excel export adds Bid Leveling, RFIs, Change Orders (with live total formulas) and Submittals sheets.

## Value engineering

18 rules in `app/data/ve_rules.json`. Swap rules reprice a share of an assembly as another assembly, for example porcelain to LVT outside wet areas. Percentage rules apply cost and lead-time reductions, for example spec-grade equivalent fixtures or reusing existing RTUs. On top of the rules:

- **Procurement risk:** every material whose p90 lead time runs past its need date is flagged for early release.
- **AI ideas:** the local model suggests further project-specific ideas. These are not priced.

Tick suggestions to accept them. The Excel Summary shows the revised total.

## Retaining walls

Pick **Retaining walls** as the project type and add the civil sheets and the geotechnical report on **Plans & uploads** (drop them on the page or **Choose files**). Reading starts as soon as files are added; **Re-read the drawings** reads them again. **Walls read from the plans** shows what was read, and **Apply to the estimate** prices it in the wall model.

**Wall systems.** The estimate builds CIP cantilever, SRW / geogrid, soldier pile and lagging and modular block walls with its own crews. Soil nail walls and sheet pile walls are priced from a starter price per SF of face or of steel sheet (Materials B), an assumption fitted to public highway bids, so a wall of either kind is read, priced and marked with a question asking for a specialty subcontractor's quote. A sheet pile wall's buried depth is 1.5 times its exposed height until the depth from the plans is typed into the **Sheet buried ft** column. A precast face set in front of timber lagging is the lagging type **Timber + precast face**. A soldier pile wall bid to a state highway agency can be switched to **Agency wall = Yes** on its row: that adds the contractor's sealed design, galvanized piles, stud connectors, No. 57 stone behind the face, the cut in front of the wall, and closer or heavier piles above 14 and 18 ft, which is what an agency's price per SF covers (its pay height also runs down to the leveling pad). The sizes and the three prices behind it are assumptions on the Takeoff and Materials tabs. Estimates saved before these systems existed keep their prices; opening one in the estimator and saving writes a new workbook with the added rows.

**Adding files.** Each file is checked as it arrives: an empty file, a damaged PDF, a .zip and a second copy of a file already in the project are refused, and the page says why. A PDF dragged straight out of a .zip in File Explorer can arrive empty: extract the zip first. File sizes show in KB or MB. If a read fails, the reason stays under the Read button, also after Bidline restarts.

| Source | What it reads | Accuracy |
|---|---|---|
| Wall schedule | Ruled schedule tables: wall, type, location, stations, length, average and maximum exposed height, cut or fill, remarks. | Exact on ruled tables |
| Wall profiles | Station labels along the profile axis, TW over BW labels at each station, and the "RW-1 PROFILE" title. The average height is weighted by station. | Exact on vector PDFs |
| Callouts and notes | `STA 10+00 TO STA 14+20`, separate BEGIN and END station labels, `L = 640'`, wall-type words, CUT or FILL, railroad zones, shoring lengths, trees and paving to remove. | Good |
| TW/BW spots on plans | Spot elevations next to a wall line. | Approximate |
| Wall lines | Heavy wall lines measured at the sheet scale. | Approximate |
| Vision model | Scanned pages, and wall sheets when the PDF text leaves a gap (a wall without its system, length, heights or cut/fill). When the text gives every wall, as on the example plan sets, it is skipped and a set reads in under a minute. | Approximate. Check it. |

The best source wins, in the order of the table. Hover a value on the Retaining walls tab to see where it came from; `*` means another source disagrees, and the other reading is listed.

**Soil report.** Groundwater and rock depths, bearing pressure, friction angle, unit weight, frost depth, backfill reuse, the OSHA soil type and the seismic site class are read as numbers. Soil that is not suitable for reuse sets the estimate's backfill reuse to 0%, and the OSHA soil type sets the back-cut slope. These raise open questions: groundwater above the deepest wall excavation, rock where there is a soldier pile wall, and a frost depth that differs from the project location's.

**Project location.** The reading picks the estimator location from the project's city and state: a city inside one of the union CBA markets (for example Paramus or Jersey City for North New Jersey) uses that market's wage library; otherwise the metro area whose name holds the city, otherwise the state's average. Change it on the model's Setup screen.

**Scope checklist.** Plan notes and soil findings are matched to the estimator's 113-item scope checklist: form liner, coated reinforcing, fences, tiebacks, night work, regulated fill, rock, dewatering and so on. A note that says something is not required ("TIEBACKS ARE NOT REQUIRED") does not change a status.

**Wall estimator.** The union retaining-wall estimating workbook v1.7 (34 tabs, 13,393 formulas) runs in the browser from Bidline, with no internet. v1.7 adds a **Pavers** tab: paver flatwork (patios, walks, driveways and permeable pavers) priced by area like the walls - box-out and export, geotextile, base and subbase, bedding, pavers with pattern waste, laying with pattern, cut and site factors, edge restraint, joint fill, underdrain and sealing - feeding the same estimate, scope checklist, schedule, schedule of values and bid. The reading's scope items are matched to the checklist by name, so a project read before an update still lands on the right items. v1.6 added a **Geotechnical Check** tab: every wall checked at the size being priced with the methods of Das & Sobhan, Principles of Geotechnical Engineering (Rankine and Coulomb earth pressure; the general bearing-capacity equation with groundwater and eccentricity) for overturning, sliding, middle third and bearing, plus soldier-pile embedment. The soil report's design values the reading finds (friction angle, unit weight, allowable bearing, groundwater depth, equivalent fluid pressure, base friction coefficient, cohesion) fill its inputs when you apply the reading, each routed to the backfill or the foundation soil by the wording around it. Quantities change only if its pricing switches are set to Yes; geogrid length stays the contractor's or engineer's input. v1.5 added a **Company Profile** tab: the contractor's name, address, contacts, license, union locals and surety, entered once and shown on every tab header, the Cover, pay applications, certified payroll and the proposal deck, plus the company figures (revenue, overhead, bonding) that drive the **Profitability** tab (job P&L, break-even and margin of safety, sensitivity, chance of a loss, peak cash and IRR, overhead recovery and bonding headroom). Estimates saved by v1.2 to v1.4 reopen in the v1.5 layout. It prices any U.S. location: every metro area (once per state it covers) and a statewide average for each state, plus the union CBA markets, with a union scaling setting from 0% (local market average) to 100% (full union). The **Locations** tab holds the factors; **Import CSV** there loads a refreshed table. It opens with the reading and you tick what to apply: walls, project details, scope statuses and soil inputs. The estimate saves with the project and the bid shows in the top bar. **Export → Excel workbook** writes your inputs into the full workbook; Excel recalculates it on opening. **Export → Detailed wall bid deck** makes the full bid deck. One estimate holds 8 walls.

**RFIs.** **Draft RFIs for the open questions** sends missing heights, cut or fill, conflicts and the soil questions to the RFI log.

## Project builds: geotechnical & site, data center, residential & commercial, framing and retail store

A new project picks its type from five builds (retail fit-out is kept for old projects but hidden; `SHOW_RETAIL` in
`app/store.py` turns it back on):

| Build | Types | Priced in | Drawings feed |
|---|---|---|---|
| Geotechnical & site | Retaining walls, shoring, foundations, slopes, earthwork | the wall & geotechnical estimator (`/walls/`) | the walls read, soil values, scope checklist, documents, review, RFIs |
| Data center | Data center | the data center estimator (`/datacenter/`) | documents, review, scope sheets, RFIs and the visual takeoff |
| Residential & commercial | Residential & commercial | the development model (`/gc/`) | documents, review, scope sheets, RFIs and the visual takeoff |
| Carpentry & framing | Framing subcontract (FrameOps) | FrameOps (`/framing/`) | documents, review, scope sheets, RFIs and the visual takeoff |
| Retail stores | Retail store | the store model (`/retail/`) | documents, review, scope sheets, RFIs and the visual takeoff |

Every type also has the **Project controls** group (below).

**Data center estimator.** The data center workbook (90 tabs, 59,957 formulas: construction budget, campus rollup,
unit cost database with Low/Mid/High pricing tiers, scenario presets, power and space capacity, procurement, schedule,
commissioning, change order log, draw schedule, pay application review, total development cost, capital stack, PE
underwriting and the rest) runs in the browser from Bidline, with no internet and no Excel. Every tab is live: change a
blue input anywhere and all 90 tabs recalculate (about a third of a second). **Setup** holds the
project, the configuration (archetype, pricing tier, cooling, tier, redundancy, rack density, contingency, escalation),
the campus program by building and your firm's name on the proposal tabs; the **Dashboard** shows the price by section
and the mix. **Export → Excel workbook** writes your inputs back into the workbook with every formula kept and the
results refreshed; **More → Open an Excel workbook** loads one saved earlier. The estimate saves with the Bidline project as you work; a new project's name and
location go on the workbook's cover cells and the company profile fills the firm fields of the Client Proposal and the
GC Bid Form. The engine was checked against LibreOffice's recalculation of the workbook on all 59,957 formulas, for the
template and for three changed sets of inputs (`node tests/test_dc_engine.js`).

**Energy & operations (data center).** Bidline's copy of the workbook adds an **Energy & Operations** tab (listed on the
Index, after Carbon & Sustainability; 47 formulas), and its screen shows that tab. It runs the campus as configured
for a year, every figure a formula linked to the model's inputs: IT and facility energy and its cost (tied to the TCO
tab's year-1 electricity), the cost of each 0.1 of PUE, water use from a WUE (litres per IT kWh) and its cost against
the TCO's water allowance, CUE (kgCO₂e per IT kWh, from the carbon tab's grid intensity after the PPA), the downtime a
tier's availability implies, racks at the band's kW per rack and whether the cooling technology suits that density,
the supply-air temperature against the recommended 64.4–80.6°F (18–27°C) inlet range, and the cooling plant (tons and
units), generators, UPS modules and diesel on site at the configured redundancy, checked against the power-chain tab.
Its assumptions (water rate, supply air, losses, unit sizes, fuel autonomy and diesel use, and optional overrides of
the WUE, availability and kW per rack, which otherwise come from planning tables on the tab by cooling type, tier and
density band) are cells of the tab: typed on the screen or the report, saved with the project like any other change
and written into the Excel export. The methods are the standard conversions and the industry's PUE, WUE and CUE
definitions, written for Bidline (no handbook text or tables are copied); the planning values are typical figures to
replace with the design's. It is a sense check, not a design. An older project's own energy assumptions move onto the
tab the first time it opens.

**Residential & commercial development model.** A builder-developer's workbook (29 tabs, 32,525 formulas): nine
sample residential, commercial and mixed-use projects (fictional, in Westchester County) from pipeline to pro forma; a conceptual estimator
on a historical cost database with a regression check; Sound Shore Lofts priced in full (program and takeoff, a
122-line detailed estimate, general conditions, the GMP with alternates and value engineering, twenty bid packages, bid
leveling with plugs and prequalification, a cost-loaded schedule and the reconciliation to the pro forma); buyout and
long-lead releases, change-order pricing against an owner contingency, a three-point risk range and key issues, crew
build-ups, labor escalation and the means, methods and critical path; the developer's and the contractor's cash flow,
ROIC and IRR, opportunity screening and the estimating team's standards. It runs in the browser from Bidline the same
way as the data center workbook: every tab live and editable, every tab a report, **Export → Excel workbook** writes the
changes into the workbook with its formulas and its six charts kept, and **More → Open an Excel workbook** reads one
back. On **Setup**, pick the pipeline project this Bidline project stands for: its current estimate is the price on
proposals, bid forms and billing (Sound Shore Lofts' GMP by default, whose 28 lines, the divisions and every markup of
the GMP build-up, become the schedule of values). A project renamed on Setup is renamed everywhere the workbook names it.
The engine matches the workbook on all 32,525 formulas, for the template and for three changed sets of inputs
recalculated by LibreOffice (`node tests/test_gc_engine.js`).

**Project finance (development model).** Bidline's copy of the workbook adds a **Project Finance** tab (listed on the
Index): refinance a stabilized project with a non-recourse term loan sized on its cash flow instead of selling it. Cash
flow available for debt service is NOI less a replacement reserve; the loan is the lowest of what that cash flow
services at a target DSCR, a maximum loan-to-value and a minimum debt yield; it repays on a sculpted profile (debt
service = each year's CFADS ÷ one cover ratio) or as an annuity; ADSCR, LLCR and PLCR are tested every year; and a
cascade pays debt service, tops up a debt-service reserve account and applies a distribution lock-up before cash
reaches equity, with the sale at the end of the hold. It reports the cash to (or from) equity at the refinance, the
cover ratios and the equity IRR, multiple and profit of holding against selling at stabilization, and a refinance
capacity table for all nine projects. The structure follows the standard project-finance methods (Yescombe, *Principles
of Project Finance*); the tab's formulas and wording are Bidline's own. Its results were checked against an independent
calculation and against LibreOffice for three sets of inputs.

**FrameOps (framing subcontract).** One Bidline project is one framing bid. **Project & scope** holds the GC, the market
(its factor scales labor and materials), the framing system, labor-only or labor-and-materials, the quantities (wood
and metal framing area, wall length, sheathing, openings) and waste and complexity. **Estimate** prices it the FrameOps
way: a crew's lump-sum quote plus the insurance audit on sub payments (unit rates then become a cross-check, flagged
beyond ±20%), or unit rates × market × complexity with payroll burden; materials with waste; equipment, delivery,
supervision; contingency and overhead; and four margin scenarios (Aggressive, Competitive, Target, Premium; any below
your minimum is flagged). The scenario you pick is the price; its schedule of values spreads contingency, overhead and
margin over the cost lines so they add up to it. **Proposal** writes the proposal to the GC (number, validity, terms,
schedule, inclusions, exclusions, clarifications) with a preview; Bidline's proposal letter, bid form and bid package
use the same scope and wording. The business screens are shared by every framing bid on the computer
(`userdata/frameops.json`): the **Bid register** (every framing project, status changes, the weighted pipeline, a CSV),
the **Crew bench** (certificates of insurance with expiry alerts, W-9, sub agreement, a classification review for an
individual, and a confirmation before approving a crew with open items), the **Financial model** (year one as a side
business, and the full-time contractor), **Rates & settings** (margins, which re-price every saved bid, default rates
and proposal wording) and the company and compliance checklist. **Export → FrameOps workbook** writes the estimate with
live formulas, the register, the crews, both financial models and the checklist to Excel. The starter rates are
planning placeholders, not supplier quotes or wage determinations.

**Colour coding.** Every tab follows the financial-model convention, worked out from each cell's formula when the
workbook is compiled, so it is the same on all 90 tabs whatever colours the workbook file uses. Blue figures are inputs
and assumptions you can change, with yellow behind the key ones (the cells the workbook shades for entry, and its
bright-yellow contingency and escalation drivers). Black figures calculate on their own tab; green ones come from
another tab or link to one; red would mark a link to another file and purple a live data feed (the workbook has
neither). Green and red shading mark favourable and unfavourable variances, read the way each tab defines them: under
budget, earned value ahead or returns up is green; a cost, bid, date or spend over its budget, estimate, baseline or
plan is red, even where that figure is positive. Tie-out differences that should be zero are checks and stay
unshaded. Only inputs can be typed over. The workbook file's own colours are close but not consistent: 25,076 links to
other tabs are black, and 4,254 typed numbers that formulas read (the Unit Cost Database's unit prices among them) are
not marked as inputs. The Dashboard's **Model check: colour coding** card gives the counts. The reports use
Bidline's type and two neutral section tints instead of Excel's gridlines, fonts and fills, keeps frozen panes (fitted to the window), shows
each tab's description from the Index, and widens a column until its widest figure fits rather than clipping it.

**Cost check.** The data center Dashboard compares the estimate with published figures, each with its source link:
construction cost per watt against Turner & Townsend's 2026-27 index for the market you pick (13 North American markets
and the US average of $12.08/W; $14-16/W for the most advanced AI facilities), with and without the workbook's soft-cost
section; all-in development cost per MW, power infrastructure share and land per MW against Cushman & Wakefield's 2026
Data Center Development Cost Guide ($17.6M/MW excluding chips and GPUs; 21%; $584K/MW powered land); the electrical,
mechanical and shell shares against T&T's indicative US allocation for air- or liquid-cooled facilities; and the
escalation carried against recent North American inflation (T&T: +13% cost per watt year on year). Benchmarks are
market averages with their own scope boundaries: a sense check, not a price. They were current in December 2026; update
`TT_MARKETS` and the constants beside it in the estimator's `app.js` source when new editions come out.

## Spec library (UFGS)

Bidline carries the Unified Facilities Guide Specifications (USACE, NAVFAC and AFCEC; November 2026 edition) and the
Unified Master Reference List (October 2026), the guide specifications federal projects build their specifications from.
Open it from **Spec library (UFGS)** on the start screen.

- **Every section.** All 680 sections in the November table of contents: number, title, edition and change, preparing
  activity, the section it supersedes, its outline, its submittal list by SD type with the Government-approval (G) and
  sustainability (S) marks, and its reference list with each standard's current UMRL edition. The full text of
  divisions 01-05 and 31-33 (general requirements, existing conditions, concrete, masonry, metals, earthwork, exterior
  improvements, utilities) ships too, article by article, and can be searched.
- **What changed.** The August and November 2026 tables of contents are compared: sections added, removed, redated
  and retitled.
- **UMRL.** 4,955 publications by issuing organization; a standard is found however it is written (ASTM D 698,
  ASTM D698-12, ASTM D698/D698M).
- **Your project's specifications.** When Bidline reads a project manual, each section is matched to its UFGS master.
  **Documents > Specifications** shows the match, the submittals the designer added or left out against the master, the
  SD list item by item with who approves it, and the standards cited with any edition older than the UMRL's. The
  submittal register in **Register & review Excel** lists every SD item with its approval, and the **Submittals** log
  shows each bill-of-materials line's spec items and how many need the owner's approval. The project's own text governs.
- **Source.** The UFGS and UMRL are U.S. government works. `packaging\ufgs\build_ufgs_data.py` rebuilds `app\data\ufgs`
  from the PDFs.

## Knowledge library (every model)

One library of construction knowledge that every model reads, organized by the master structure Bidline was given: the
47 modules in groups A to H, 15 knowledge categories (drawing interpretation, materials, methods and means, CSI
MasterFormat, estimating, assemblies, value engineering, scheduling, project controls, procurement, risk, contract
administration, geotechnical and structural engineering, building systems and MEP, financial management) and its tables:
sources, records, their source references, application and CSI mappings, symbols and conventions, materials, assemblies,
estimating formulas, productivity, methods, cost rates, schedule templates, value-engineering alternatives and
project-controls methods. Open it from **Knowledge library** on Bidline's start screen, or with **Methods** in any model.

- **Records.** Each has the master structure's fields: id (KNW-SCHED-000001 is Critical Path), category and
  subcategory, concept, definition, procedure, formula, inputs, outputs, units, checks, limits, the applications and
  modules that use it, CSI divisions, trade, confidence, verification status and version. They are written in Bidline's
  own words from the methods its models already use: earned value, CPM, PERT, unit-price and crew-day estimating,
  burdened and union labor, markups and margins, contingency, AACE-style estimate classes, quantities (concrete, rebar
  weights, studs, board, CMU, earthwork swell, asphalt), the standard units and their conversions (square yards, tons,
  board feet, metric to US by the exact defining factors), assemblies (unit cost from their parts, height-based factors,
  lead time), bid leveling and buyout, long-lead release dates, risk (EMV,
  P x I, P80), pay applications and retainage, change orders, RFIs and submittals, NPV and IRR, the development returns,
  project finance (CFADS, ADSCR, LLCR, PLCR, sculpting, debt sizing, the cascade), WIP, retail occupancy cost and
  percentage rent, data center energy (PUE, WUE, CUE), availability and redundancy, and one record for each of the 42
  geotechnical calculation blocks with the textbook's equation numbers and the reference's page. Trade scopes, the
  wall scope checklist and the drawing conventions (sheet-number designators, sheet types, about 90 abbreviations,
  graphic symbols, line types) are records or tables too.
- **Formulas you can run.** The formulas carry test cases; **Formula tests** runs them all, and every record with a
  formula has a calculator. A formula is arithmetic on its named inputs only (the library refuses anything else).
- **Catalogs.** The tables hold Bidline's starter materials (with pack sizes and lead times), the 83 program assemblies with
  their material explosions, the wall estimator's productivity library, crews, equipment rates, union wage and fringe
  by market and trade, materials, the state location factors, the bid-form unit price items, the VE swap rules and
  alternates, the build plan and long-lead items, and the retail opening timeline. Prices and productivity are planning
  values, not current market prices.
- **Sources and licenses.** Each record cites its sources and says how each was used: *Read for this record* (the method
  was taken from it and restated, never copied) or *Related reference (not read)*. The books the master structure lists
  are cataloged with their editions and ISBNs and their license field open; **Sources & licenses** records what each
  license permits before anything is taken from a book. Three books were read for the models' methods (Das, Principles of
  Geotechnical Engineering; Yescombe, Principles of Project Finance; Geng, Data Center Handbook): methods only, cited by
  section, with no text, table, figure or worked example reproduced.
  In December 2026 the print-reading, rebar-detailing, retaining wall and framing chapters of the Navy and Army manuals
  (NAVEDTRA 14040A Blueprint Reading and Sketching, NAVEDTRA 14044 Builder 3 & 2 vol. 2, TM 5-704 Construction Print
  Reading in the Field), the UFGS sections on submittals, earthwork and segmental walls, and chapters of ACI 315-99
  (superseded edition), Weidhaas, Ching (Architectural Graphics; Building Construction Illustrated), Architectural Graphic
  Standards (11th ed.), Jefferis and Madsen, Kilmer and Allen were read for 26 notes in Bidline's own words, cited by page
  (KNW-DWG/EST/GEO/MTH/MAT/RISK/CA-000201 on; `packaging\ufgs\notes.jsonl`), with seven tested formulas from them
  (rafter length, pitch, bars from spacing, segmental wall pay area, density test count, minimum reinforcement length,
  geosynthetic design strength) and six more drawn line types. The books' licenses are not confirmed; the government
  manuals are cataloged as U.S. government works. `packaging\ufgs\add_ufgs_knowledge.py` adds them to the seed.
  Later in December 2026 Allen (Fundamentals of Building Construction, 7th ed.) and Ching (Building Construction
  Illustrated, 7th ed.) were read cover to cover for 344 more notes (AL01-AL147 and CB01-CB197, numbered
  KNW-<category>-001001 on), each citing the pages read and flagging misprinted figures found in the books, with 137 more
  tested formulas from them (`packaging\ufgs\book_formulas.py`, numbered after the first seven from 000251). They are
  library records that the estimators and checks can draw on; no estimator uses them automatically yet.
- **Review.** Records ship as *AI-extracted*. A person sets *Human-reviewed* or *Approved* with their name and a note;
  editing a record keeps your version beside the shipped one, bumps its version, records every change in its history and
  sets it back to *Unverified* until it is reviewed again. **Add a record** writes your own (KNW-EST-U00001 and so on) and
  files it under the modules you name. A new version of Bidline replaces the shipped records but never what you added,
  edited or reviewed.
- **Kinds of knowledge.** Every record is one of the seven kinds the master structure keeps apart: textbook knowledge,
  industry standards, engineering calculations, project requirements, market pricing, historical project data and
  AI-generated recommendations, each with how Bidline treats it (**Formula tests** lists them). A record you add is your
  historical project data unless you choose another kind.
- **Symbols as drawn.** The generic graphic symbols and line types carry Bidline's own small drawings of them (the
  symbols table shows them); a project's own legend symbols are read from its drawings as drawn there.
- **Subject index of the sources.** Each source is indexed by the library categories it covers, its MasterFormat divisions
  and the software modules those categories serve. Chapters and pages are recorded only for books that were read.
- **Governance.** The project's own drawings, legends, specifications and addenda govern over any generic record: the
  **Legend & abbreviations** page shows where the project's abbreviations differ from the generic ones.
- **Used by the rest of Bidline.** The drawing reader takes its sheet-number discipline designators from the library;
  the assistant is given the records that match each question and cites their ids.
- **Excel.** **Export to Excel** writes the whole library: a read-me, the records, the formula tests, and a tab for every
  table, the screen map and the revision history.

The library lives in `userdata\knowledge.sqlite`, built from `app\data\knowledge\seed.json`; `klw\build_kl.py` in the
model builders source rebuilds the seed.

## Building model

Open **Building model** from any project's sidebar. It is BidLine's own building modeler: levels, walls, doors, windows,
floors, roofs, stairs, railings, rooms, columns, beams, footings, ducts, pipes, trays and placed items, drawn on a plan and shown in 3D.

- **Start** from a few sizes (a whole house, office building, warehouse, detached garage or metal shop building), from the walls BidLine read on a drawing sheet,
  from an opened Revit or IFC model, or from an empty page. *An empty house* lists what a home builder uses first (house walls,
  doors, windows, slab, cabinets and fixtures, at house prices); *An empty building* starts with commercial types.
- **Drawing to the tape**: *Measured to* says whether the lengths you type run to the middle of a wall or to its outside or
  inside face; outside walls start on the outside face. Toilets, cabinets, panels and other things that stand against a wall turn
  their backs to the nearest one and stop at the walls beside them. Cabinets go end to end and are shortened to the space that is
  left, and a range set down on a run of cabinets takes its place in it. Hold Alt or turn the item with Space to place it freely.
- **One click for the usual things**: *Under the outside walls* puts footings and a foundation wall under a level, *In every room*
  places lights, alarms or receptacles at the spacing you type and none on a glass front. Existing rooms
  beside new ones are left as they are; in a home outlets skip closets, wet rooms get GFCI outlets, and alarms go in bedrooms and the
  hall outside them. Rooms with bare concrete or block walls are listed in one line of *To check*: click it and one pick at *Bare
  walls* finishes them all, and what stands against those walls comes forward with the board. *Add all four elevations* sets up the outside views for
  the sheets. A room takes the finishes its name calls for, such as tile in a bath, until you pick your own.
- **The next floor**: *Build the next floor on this one* puts the outside walls and windows on the level above, with a framed floor
  that is open at the stair, and lifts the roof. Over an existing building the old roof is marked to come out and a new one goes on.
  *Copy to levels* leaves the foundation and the outside doors where they are. Inside walls and rooms are measured up to the
  underside of the floor above, and rooms are numbered by floor: 101, 102, then 201.
- **Draw** with snapping, typed lengths (`12'6`), copy, mirror, copy to levels, and undo. Elevations are the 3D view looked at
  from a side; *Cut* slices the building open.
- **Draw in 3D** too: every tool except Dimension and Note works in the 3D view. A grid shows the level you are on, and what
  you are about to place shows see-through with its size. Doors and windows go on the wall you point at. Drag what is
  selected to move it along its level, or along its wall. *Measure* in 3D goes between any two points, with the rise and the run.
- **Walk through the building**: *Walk* over the 3D view puts you at eye height outside the entrance door. W A S D or the arrow keys
  move, Shift is faster and dragging looks around. Doors let you through, walls and equipment stop you, and stairs are climbed step by step.
  *Floor up* and *Floor down* (or Page Up and Page Down) change floors without a stair. The name of the room shows at the bottom, and
  the plan beside it follows you with a blue dot. Rooms show their floor, wall paint or tile, base and ceiling. It works in opened Revit and IFC buildings too, starting in the largest room. Esc stops.
- **Curved walls**: set *Draw* to *Curved*, then click the start, the end and where the curve goes, or type a radius. Doors,
  windows, rooms, floors and roofs follow the curve, and length, area and volume are measured along it.
- **Roofs**: flat, shed, gable, hip, one-way slope, barrel vault and flat with raised or lowered points, on any outline that
  does not cross itself. Each side can have its own slope and eave height. Dormers, Dutch gables and joined roofs are measured
  as built: area on the slope, eaves, rakes, ridges, hips, valleys, flashing and dormer walls.
- **Stairs** are straight, L, U or spiral. BidLine works out the number of risers from the height between levels and the type's
  highest riser, and warns when a riser or tread is outside the type's limits. *Open the floor above* cuts the stair opening.
  Treads, risers, stringers, landings and concrete are measured. The turn of an L or U stair
  is a landing or 2 to 12 winding steps. BidLine points out that these come to a point at the inside corner, which most codes limit.
  *Width at the top* makes the first flight narrow or widen on its way up, on both sides or with one side straight. Stair prices go
  by the riser whatever the width, so check the price of a stair much wider or narrower than its type.
- **Railings** sit on one or both sides of a stair and move with it, or are drawn on their own along any line. They count
  posts, balusters, glass or cable, and length along the slope.
- **Ducts, pipes, trays and conduit** are drawn as runs with a size and a height. Click another run of the same system to
  join it: BidLine works out the elbows, tees, crosses, wyes, takeoffs, transitions and reducers and counts them. Change the
  height while drawing, or pick *Riser to* a level, to go up or down; a riser shows as a ring on every floor it passes. An
  orange ring marks an end with nothing on it. Drag a run and what is joined to it follows. Each size is priced as its own
  size, and each system goes to its trade (HVAC, plumbing, fire protection or electrical).
- **Sprinkler heads** go in one at a time, or *Fill a room* spaces them for the use you pick and adds the branch pipes and
  a main, stepped down as fewer heads are left to feed. *Join to a riser* then runs one main to every room from the place you click. *To check* lists rooms without heads once a level has some, heads that cover too much floor, and
  heads closer than 6 feet. Pipe sizes come from a table of heads fed. This is for estimating: a fire protection designer
  has to lay out and calculate the real system.
- **System layout** lays out a whole duct or pipe system for a level. Pick supply, return or exhaust air, cold or hot water, or
  waste, then click where it starts: the unit, the riser, the water heater or the stack. BidLine finds a main and branches to every
  outlet or fixture, follows the direction of the walls, picks a height clear of the runs already there, and sizes each piece by
  the flow past it. Rooms with no air outlet get them if you want. A summary shows sizes, lengths, sheet metal weight, price
  and labor hours before you keep it, and says when runs are in the way, leave the building or hang below the ceiling. Select outlets or
  fixtures first to connect only those. Air is 1 CFM a square foot unless you type another figure, or an airflow on an outlet.
- **Size by flow** sizes ducts and pipes you drew by hand. Select one of them and press the button: BidLine follows everything joined
  to it from where the flow starts out to the outlets, fixtures or sprinkler heads, gives each stretch the size its flow needs and cuts a
  main where it steps down. You see the feet of each size before and after, the change in price and hours, and what is not connected,
  and nothing changes until you press *Use these sizes*. If BidLine starts from the wrong end, pick another one. Runs marked as
  existing keep their size, and the ones too small for the flow are listed. Runs that close a loop have to be opened first.
- **Ceilings** are objects with a type, a height and openings. Click inside a room and the ceiling fills it and follows its walls,
  draw an outline for a soffit or a cloud, or fill every room of a level at once. *Ceilings* above the plan turns it into a ceiling plan
  with the tile lines, lights, air outlets and heads. A drawn ceiling takes the place of the room's own ceiling finish, so it is not
  priced twice, and one button brings the lights and heads to its height. The PDF gets a ceiling plan.
- **Remodels**: *Mark everything as existing* sets what stands today apart from what you draw next. *Demolish* (Z) marks what comes
  out; a wall takes its doors and windows along. Existing work is not priced, new work is, and what comes out is priced by removal
  lines, which *Edit type* can change. Taking a door out of a wall that stays adds the closing of the hole, and a new door or window
  in a standing wall adds the cutting. In a room, tick the floor finish or ceiling that has to come out first. In a room that
  stands already, a finish you change is new work and the others stay; *New here* shows which ones are priced. Its paint and base are
  also priced on new walls and where an opening is closed. Outlets, alarms and fixtures on a wall come out with it; click one to
  keep it. *Finish the estimate* then starts with only the cost of running the job, for the rooms with work in them. The plan and
  the 3D view can show the building before or after the work, schedules add up each phase, and the PDF starts with a removal plan.
- **Custom shape** is for what no other tool draws: an odd pier, a curb, a ramp, a molding, a bulkhead, a desk, a planter, a pit.
  Pull an outline up to a height, with straight sides, sides that lean in, or a top that falls to one side. Run a section along a path, with
  mitered corners, or turn a section around a center, all the way or part of it. Start from a ready section and change its corners
  with *Edit section*. BidLine measures volume, length, top, sides and underside, so concrete, forms, finish, stone or paint are each
  priced by the face they cover. What a shape shares with a wall, floor, ceiling, roof, footing, concrete column or another shape is counted once.
  *Meets other objects* says who gives way: the shape cuts them, gives way to them (fill inside a foundation), leaves them whole (moldings and
  desks), or only digs soil. Soil that two digs or a footing share is dug once. Faces of a shape against another object are not formed or painted.
  Steel and glass walls are never cut, and *To check* lists glass walls a shape runs into and shapes without a price.
- **Types** carry layers and price lines. *Edit type* copies a starter type and changes it.
- **Schedules** lists every object with its quantities; **Estimate** prices them with the project's rates and sends them to the
  takeoff as one group that can be sent again or taken out.
- **Sloped roofs, stacked columns and Revit terrain.** *Joists and beams* also frames a shed or gable roof whose type has no trusses in
  its price: the joists run down the slope and tilt with it, a beam goes under the ridge, columns grow toward the high side, and joists are
  priced by their length on the slope. Under a hip roof on a rectangle the joists run down the two long slopes, level joists fill the
  two ends, and a beam goes under each hip from the corner to the end of the ridge. A roof whose price holds wood trusses is laid out as
  trusses 2 ft apart from wall to wall: they are counted and shown on the framing plan, and not priced again. Under a hip or gable roof on an L, T or U shape, and under a roof with dormers,
  every side of the roof gets joists down its own slope, beams go under the ridges, hips and valleys, and the joists a dormer cuts end
  on beams beside it. A roof cut off flat gets a beam round the cut for its joists to end on, and the *Opening* tool also cuts
  a roof (for a skylight, a hatch or a shaft): the opening comes out of the roof's area and price, and the joists stop at it on beams
  round it. Roofs with roof points are not offered without trusses. Each column passes its load to the
  column under it, so after a floor is framed the columns and pads below are made larger where the levels above ask for it (they are never
  made smaller). When you make an opened Revit or IFC file editable, tick *Ground, pads and paving*: its terrain becomes the editable
  ground with a height at every point that matters, and its building pad, paving, walks and lawn become pads cut into it. A sloping pad is
  drawn flat at its mean height and listed. Hauling soil away or in is not priced: the estimate shows cut and fill for you to balance.
- **Joists and beams** lays out what carries a flat roof or an upper floor. Pick it, and set which way the joists run (or let BidLine
  take the way that costs less), the widest spacing, the longest joist and beam, and the loads. It places open-web joists on steel beams under steel
  deck, steel beams under a concrete floor on deck, and wood beams and posts under wood joists, with columns and pads where nothing else carries them.
  Outside walls carry it when their type can, inside walls when you say so, and a beam you drew across the joists is used. The window shows pieces, feet, price
  and hours before anything goes in. Joists inside a wood floor are counted but not priced again, because that floor's price has them. Lay it
  out again at any time: it replaces only its own pieces. The PDF gets a framing plan for each such level. The sizes are for an estimate; connections, bracing, wind and
  earthquake are left out, columns carry one level's load, and an engineer has to design the real frame. Every joist costs the same by the foot, whatever its depth.
- **The ground, pads, cut and fill.** With the *Ground and site* tool, pick the type *Existing ground*, click the corners of the lot, and
  type a height at each corner on the right. *Add spot heights* puts more heights inside it: type the height, click the place. The plan
  shows lines of equal height. Draw a *Building pad*, *Asphalt paving*, *Concrete walk* or *Lawn* on it (or press *Pads under the slabs on
  grade*): each is measured against the ground down to its own underside, and its cut and fill go on the estimate by the cubic yard, with
  fine grading and its surface by the square foot. The PDF starts with a site plan that lists them. The ground is flat triangles between
  the heights you give, so more spot heights make a truer surface. Soil that has to leave or come to the site is named in a note and not
  priced; rock, shoring, dewatering and swell are not considered. Lengths can be typed in meters or millimeters anywhere (`2.4m`, `900mm`).
  Paving, walks and lawn lie on the ground as it slopes and are dug out by their thickness; choose *Flat, at one height* where they should
  not. *Lawn on the rest* (on the ground's own panel) covers the lot with topsoil and seed and leaves out the building, paving and walks.
  *Retaining walls round it* (on a pad's panel) puts walls where the ground is more than 2 ft (or your own height) above or below the pad,
  stepped with the ground in courses of 8 in, and shows their price first. Digging the bench behind them, surcharge and an engineer's
  design are not counted.
- **Additions.** After *Mark everything as existing*, draw the new walls from the corner of the old house: they stay in line with its
  walls. *Fill inside the outside walls* and *Cover the outside walls* then cover only what has no floor or roof yet, and the old floor
  and roof stay as they are. If the old part has no floor or roof drawn yet, it gets one marked as existing.
  *Build the next floor* and *Put a basement under this floor* ask whether the old part has one already. The new roof goes on from the roof it touches, with the same type, slope and overhang; against an eave it
  runs up the old slope and the two are joined. An old outside wall that now stands between rooms is named under *To check*, and
  *Make it an inside wall* prices the siding coming off, the board going on and the closing of its windows. New rooms are checked for
  heat, outlets, lights and a smoke alarm.
- **New roofing, siding or windows on a house that stands.** After *Mark everything as existing* the Remodel panel has a button for each. The
  old roofing or siding comes off and new goes on over the frame and sheathing that stay, and each window gets a new one in the same
  hole. Pick another roofing, siding or window on the right. Single roofs, walls, windows and doors have the same choices.
- **Deck or porch.** One click on a wall of the house places a deck of the size typed in the bar (16 x 12 ft to start with): the floor, posts
  at most 8 ft apart on concrete piers, a railing where it stands more than 30 in up, steps down to the ground, and a shingled roof on
  posts if you want one. Against an eave the roof goes up over the old eave and joins the roof of the house; under a gable or a second
  floor it stops at the wall. With a concrete slab it is a patio cover. Clear the two sizes to place it with two corners, also away from
  the house. *Build it another way* asks the same questions again for a deck that stands. The parts are ordinary objects you can change.
- **Remodel of a building opened from Revit.** When you make an opened building editable, tick *This building stands already*: all of it is
  marked as existing, so only what you change is priced. Its outside walls are told from its partitions, so a deck, an outside door or new
  siding finds them, and a building with bedrooms, a kitchen or a bath is treated as a house, with house parts first in every list. The removal
  plan also lists the old roofing and siding that come off.
- **New kitchen or bath.** Select a room of a house that stands and press *New fixtures and cabinets*: the old ones come out and new ones like them
  go into the same places. Click one to pick another type, such as a tiled shower. Cabinets, counters and backsplashes take the *Length* typed
  in the bar, stop at the corner and line up end to end. *To check* names a new fixture that stands into another one.
- **Row houses.** Draw the outside walls and the walls between the houses, lay out one house with its stair, make it a unit and press *Place in
  all spaces that fit*: each house gets its rooms, fixtures and stair, turned or mirrored, and the floor above opens over every stair. *Build the
  next floor on this one* takes the walls between units up, the roof tool runs them to its underside, and *Foundation* puts a footing under them.
  On the upper floor a unit is turned so that its stair opening lies over the stair. A name like *Room 3* does not keep a unit out. The hall
  between the bedrooms of one home belongs to the unit; a hall that several homes open to does not.
- **Stairs by a wall, and what a wall runs into.** A stair drawn near a wall stands right against it. A wall drawn beside a stair opening takes the
  place of its railing. *To check* names a partition that ends in a door or a window; the buildings you start from have none. Upper plans show the
  stair that arrives from below with DN and its risers, sliding glass doors show their two panels, garage doors a dashed line.
- **Detached garage.** *Start from a few sizes* makes one from its width and depth: garage walls on a frost foundation, a slab,
  the garage doors that fit the front (9 ft, 16 ft or both), a side door, a window, lights and receptacles. Its roof is priced
  without attic insulation, and so is a roof you put over garage walls yourself. *Not in the model yet* asks a garage for its
  electric feed only, and for heat, water and alarms once you name a room in it that is lived in.
- **What an opened building is priced as.** A concrete floor type used on several stories gets two rows in the price list: on the ground
  a slab on grade, over a story an elevated slab by its volume. Pile caps are footings, piles wait for your pick, and a stair landing is priced
  only when its stair is of concrete, since the other stairs hold theirs. German names are read too: *Mauerwerk* by its thickness,
  *Trockenbau*, *Fliesen*, *Teppich*, and a wall named *Bestand* stands already and gets no price. Suggestions stay suggestions: check them.
- **Metal shop building.** *Start from a few sizes* makes one: steel frames 25 ft apart with a pier under each column, insulated metal walls and
  roof, a sealed slab, overhead doors between the frames, high-bay lights and a unit heater. To draw your own, use *Metal building wall*: the
  roof over such walls becomes a metal building roof, and *Place frames* on that roof puts in the columns, rafters and piers at the
  distance you type. The price per SF of floor sits on the roof and holds the frames, girts, purlins, panels and trim, as in the trade window's
  metal building section; insulation, piers, framed openings, sealed drawings and crane days are lines of their own. *To check* says when a frame
  stands in a door, and when the roof changed and the frames no longer fit.
- **Mezzanine, loft or gallery.** *Add level* asks for a height and a name, and the height may lie between two levels you have. Draw the floor
  there, and draw the stair on the level below toward its edge: the top step meets the edge. *To check* lists the feet of floor edge without a
  wall or railing, and *Railing along the open edges* on that floor closes them and leaves the way in from the stair free. *Lay out joists and
  beams* works for it as for any floor. In a metal building the floor ends at the inside of the girts, and rooms against the metal walls can get
  studs and board.
- **Several objects at once.** With several walls, rooms, doors or other objects of one kind selected, the right side shows what they share.
  A height, a finish, a lining or a size typed there goes to all of them.
- **Basement.** *Put a basement under this floor* makes the level, the concrete walls, their footings and the slab, and frames the floor over it. *Dig the basement out*, on the basement level, then measures the pit: 2 ft past the walls, from the ground down to the stone under the slab. Without it only the trenches of the footings are priced, and the estimate says so.
  To finish one, select a room and pick studs or furring with board at *Bare walls*; one wall can also get its own kind. The Item tool has
  a window well, a trench through the slab for drains and a bath fan. A new bedroom without a window to climb out of is listed in *To check*.
- **The edge of a flat roof.** Select a flat roof and pick its *Edge*: coping at the roof, edge metal on a wood nailer, or a parapet. With a
  parapet the outside walls run past the roof, 3 ft or as high as you type, the coping goes on top and the roofing is flashed up the inside.
  Walls of glass stop at the roof. *Roof drains* puts one for about each 7,500 SF, at least two, for the plumbing engineer to size.
- **A ceiling that slopes with the roof.** Select a room under a sloped roof and press *Slope the ceiling with the roof*, or pick *Slopes
  with the roof* on a drawn ceiling. Under trusses it starts at half the slope of the roof, which is what a scissor truss leaves, and under
  rafters at the full slope; type another slope or height if you want. Board and paint are counted along the slope, the walls of the room
  up to the ceiling, and the inside walls round it go up to the roof. Lights and air outlets placed later hang from the ceiling where they
  stand. The starter price is for ordinary trusses, and scissor trusses cost more.
- **A restroom at one click.** Name a room *Restroom*, *Men's restroom* or the like and select it: *Put in the fixtures* places toilets,
  compartments, urinals, sinks and a set of accessories, clear of the door, with the floor a wheelchair needs beside the toilet and to turn.
  How many is picked beside the button. When the room is too small for a wheelchair the message says so.
- **A gas station.** Fuel pumps, a tank, its gauge and a card reader are in the Item list under *On the lot*, double wall fuel pipe is under Pipe
  or conduit. A *Canopy roof* drawn over paving stands 14 ft 6 in clear for trucks, its columns run up to it, and it is dashed on the plan.
- **Where customers walk in** (a room named Sales, Store, Lobby, Reception and so on), the Door tool puts a glass entrance and the Window
  tool a storefront window in an outside wall, until you pick a type yourself.
- **Things look like themselves.** Toilets, sinks, tubs, cabinets, kitchen equipment, tables, desks, shelves, water heaters, lights and
  rooftop units have their own figure on the plan, on the printed sheets and in 3D, made from the width, depth and height of their type.
- **What the model still lacks.** On the *Estimate* page, *Not in the model yet* lists what a building of this kind usually has. Click a line
  to open the tool that adds it. A rooftop unit is refused on a steep roof, and a building with sinks and no water heater is told so.
- **Wood buildings for the public.** In a building with wood-framed outside walls, inside walls are 2x4 wood partitions and the roof starts as
  shingles on trusses. Its rooms start with the finishes of a house, until one of them is named as a room for the public, such as
  Sanctuary, Women, Classroom or Waiting: then they get the finishes such rooms usually have.
- **Canopies.** The Item tool has a metal canopy and a fabric awning for over a door, as wide as you type. *Canopy roof*, in the Roof tool,
  is a flat metal roof on columns for a drive-through or a covered walk. A roof you draw by its corners lands on the level above, over the
  walls; over a lower wing it stays on the level you are on. Columns without a footing are listed on the Estimate page.
- **Take a room out.** Select an existing room and press *Take everything out of this room*. The floor finish, ceiling and wall board come off,
  the fixtures, cabinets, lights and outlets in it are marked to be removed, and new board, insulation in the outside walls and the finishes
  you pick go in. Untick what stays. *New fixtures and cabinets* then puts new ones like the old into the same places. Taking off wall board
  is priced as plaster and lath, the slower of the two.
- **Dark rooms.** When some rooms have lights or receptacles and others have none, the Estimate page names the ones without.
- **Landings.** A stair or a flight of deck steps that climbs over 12 ft gets a landing halfway, and *To check* lists one without it.
- **A door on a window.** A door placed where a window stands takes its place. An existing window is marked to be removed.
- **Demolish part of a wall.** The *Demolish* tool takes out the stretch between the walls that meet it. *The whole wall* in the bar
  takes all of it.
- **Retaining walls from the plan's heights.** Draw the line of the wall, select it and choose *Heights and work behind it*. Type or
  paste the rows of the civil plan: distance or station, top of the wall, ground in front, in the plan's own heights. BidLine builds the
  wall in level pieces that step with them, in 8 in courses, buried a tenth of what it holds and at least the depth you give, with a
  railing or a fence on top where it holds more than 30 in. The same window counts the bank dug out behind it, the backfill, a drain
  with an outlet every 50 ft and a sealed design; how far the digging reaches is a BidLine assumption shown there. Leftover soil is
  counted and its hauling is not priced. A sheet shows every wall unrolled with its heights, and *Select the whole wall* takes all its
  pieces. When a project has no walls read from plans, the retaining wall window (`/walls/`) and *Wall quote with my rates* start from
  the walls drawn here (`app/bimretain.py`).
- **What stands on the lot.** The *Item* tool has parking stalls (a whole row in one click, turned to the edge of the paving), accessible
  stalls, curb ramps, trees, shrubs, site lights, inlets, manholes, a hydrant, bollards, a dumpster enclosure and a gate; the *Railing*
  tool has fences and a guide rail. Each stands on the ground as drawn and a fence follows its slope. Paving can have a curb round it,
  left open where a drive or a walk joins it. A retaining wall drawn by hand starts under the lower ground, and *A railing on top* puts one
  on walls that hold more than 30 in. The site plan draws and counts all of it. Pipes between inlets and wires to the lights are not
  included. Paving of an opened Revit file that slopes with its terrain lies on the ground too. A lot whose paving reaches more than 20 ft
  past the building gets a site plan at an engineer's scale even when no ground is drawn; it then says that cut and fill are not counted.
- **Rooms that repeat.** Draw one apartment (or a store in a row, a hotel room, an exam room), name its rooms, select one of them and press *Make a unit*. With
  *Repeating unit* in the toolbar, a click in an empty space puts it there, turned and mirrored so that its entrance meets the corridor and
  its windows the outside wall; one button fills every space on the level that fits, with baths back to back. A space may differ by up to
  1 ft: walls, tubs and cabinets go with the side they stand against. *Build the next floor with the same rooms* takes the units along and
  numbers them 201, 202. Change one, and *Make the others the same* carries the change to all of them; each keeps its number. The Schedules
  page and the PDF list every unit with its rooms and net area, and the plans show its number beside its door. A stair inside its rooms
  goes along; a stair in a hall of its own, columns and the walls round a unit are not part of it. For the walls and floors between units there are types with insulation and double studs; their
  names promise no fire rating, because that comes from the tested design your architect picks. What was put in every room at once, such as
  ceilings or lights, counts as part of each. A closet whose door is not drawn yet is offered with the rooms it lies among.
- **A motel, or rooms entered from outside.** When the only way into a unit is a door in an outside wall, *Build the next floor with the same
  rooms* takes that door along, and *Deck or porch* draws the walkway it needs: type its length and 5', pick the steps, and it stands on
  posts with a railing, 42 in high unless the building is a house. Its posts and steps are on the ground floor plan too. Beside a slab on the
  ground the ground counts as 6 in lower, not 2 ft. A door to a guest room or an apartment swings in. A floor you draw outside the
  walls of an upper level is a wood deck, or concrete on steel deck, until you pick another. *Through-the-wall heating and cooling unit* is
  an item. A new ceiling follows the ceiling finish of its room. Rooms with no door are listed on the Estimate page.
- **Stairs, elevators and roofs over several floors.** *Build the next floor with the same rooms* takes a stair on to the next level and
  opens the floor over a stair and an elevator. An elevator counts its stops from the floors over it, and every stop past the two in its
  price is added. *Walls round the shaft* on a selected elevator draws block walls round it on every floor it serves, with a door on each
  side that people come from; the door costs nothing of its own, because it is in the elevator's price. The pit is not counted. For a
  doorway without a door there is an opening type under Door. With the empty top level open, *Cover the outside walls* and *Fill inside
  the outside walls* work from the walls of the level below.
- **Doors that swing the right way.** A new door opens into the room and not into the hall, out of a small closet, and out of the building
  unless it is a house. It is hinged on the side of the nearer cross wall. Space turns it. *Name every closed space* calls long narrow
  ones Corridor (Hall in a house).
- **Units without a window.** Click *Repeating unit* in a space inside the building that has the right size: the unit goes in without its
  outside windows, as a unit of its own, and the button fills the other spaces like it. Units beside each other open to the same corridor.
- **Columns in partitions, ducts under beams.** *Joists and beams* moves the columns of a flat roof or floor into the partitions below
  when one is within a quarter of a bay, clear of the doors, unless there are grid lines or columns to follow. *System layout* takes the
  height that clears the beams, and says how deep a duct fits when there is none.
- **Dimension a whole wall.** Select a straight wall (or several) and press *Dimension it*: one line of dimensions goes along its
  outside, from end to end, with every door and window in it and every wall that meets it, and the overall length beyond.
- **Single panels of a glass wall.** A storefront or curtain wall with mullion and rail spacing shows its panels on the right. Click a
  panel to make it solid (spandrel glass or an insulated panel) or glass again. Solid panels are drawn dark, measured less any door
  in them, and add the spandrel panel price on top of the wall's own.
- **Stairs and the floor above.** Drawing a stair opens the floor above it with room for 80 in of headroom and puts a railing round the opening, except beside a wall. Drag the stair and both go with it. If a floor leaves too little headroom, the notes say how much, and *Open the floor above* makes the opening longer. The starter houses and offices come with stairs, openings and railings that fit; if the building is too small for one, BidLine tells you.
- **Opening a building file, long lists and details.** When a Revit or IFC file is the first thing in a model, its tools stand first on the right, your model takes over its levels, and the Schedules and Estimate pages show the file at once. The item and pipe lists are grouped by trade, with what fits the building first. *Add all four elevations* stays available after you draw a section, and an enlarged part prints the names of its rooms whole.
- **Small helps on bigger models.** The 3D view fits the building the first time you open it. With the Dimension tool, clicking the same wall twice measures that wall from end to end. After a double-click selects everything of one type on a level, *Select the ones on other levels too* takes in the rest of the building, so one pick changes the type everywhere.
- **From the model to the project, and floors that repeat.** After *Send to the project*, the Estimate page links to the project, and it says when the model has changed since it was sent and how many price lines no longer match. *Build the next floor with the same rooms* takes the fixtures, lights and outlets up too. A stair drawn on the top floor says that it climbs to the roof, and a stair copied to another level opens the floor over it.
- **Remodels and services drawn by hand.** Until you pick a wall type yourself, a wall drawn inside the building is a partition. The Room tool will not put a second name in a space that has one, and names come in numbered. In a remodel, *Foundation* leaves existing walls alone and puts footings only under new ones. A pipe or duct is drawn a foot above the ceilings of the level unless you type a height, a waste pipe a foot under the floor, and a rooftop unit lands on the roof over the spot you click.
- **Harder buildings and changes after the fact.** An elevator opens the floors above it the way a stair does. An office or store starts with a steel pan stair, not a house stair. Slipping a level in between two others (a mezzanine) leaves the outside walls at their full height. Filling a basement floor turns the slab-on-ground floor above it into a framed floor. *Foundation* puts a footing right under concrete or block basement walls, and footings under a basement are dug from the bottom of the basement pad, not from the yard. Dragging a wall takes along the walls that end on it and the strip footings under it. Changing a storey height keeps pipe and duct risers reaching the level they went to.
- **Fewer steps for a first building.** Until you pick a door type yourself, a door fits the wall it goes in: an inside door in a partition, an aluminum entrance in a storefront or curtain wall, an entry or hollow metal door in a solid outside wall. A stair drawn under a floor opens that floor over itself. *Build the next floor with the same rooms* takes the inside walls, their doors, the rooms and the ceilings up with the shell. The plan zooms to fit again when opening the 3D pane would cut it off.
- **Schedules of your own for an opened Revit or IFC file.** With an opened file chosen on the Schedules page, *Add a schedule of your own* lists that file's objects your way: one kind of object (doors, walls, pipes), all levels or one, only types whose name holds some words, and a row for every object or the objects counted together by type, by type on each level, or by level. Lengths, areas and volumes are added up as the file gives them. The schedules are kept with the file in the project, are the first sheets of the file's Excel download, and leave out objects you made editable.
- **A restaurant kitchen.** The Item tool holds cooking equipment, sinks, walk-in coolers, exit signs and store fixtures. Select a piece of
  the cook line and *Put a hood over it* hangs the hood and puts its fans, ducts and makeup air in place, sized for an estimate. The
  Estimate page lists what a kitchen still lacks. Things that stand in the way of a door are pointed out under *To check*.
- **Small gaps.** An inside wall that ends a few inches short of the wall ahead goes on to it, and one that leaves two spaces open to
  each other by less than 1'-9" is pointed out under *To check*.
- **Trace over a plan.** *Trace a plan* in the modeler's tools (or *Trace over a plan* when you start a building) lays a drawing sheet of the project, a page of a PDF, or a photo or scan under the level you are on, and you draw over it. A PDF of several pages shows a small picture of each, and you click the one with the floor plan. When the page has its scale printed, the plan lies true to scale at once. When it has none, click both ends of something with its length written on the plan and type that length; a photo taken a little crooked is turned straight by the same two clicks. On a PDF made on a computer the pointer catches the plan's wall corners, the middle of a partition when the wall is measured to its middle, and the openings: point at a door or window on the plan and it lands in the middle of the drawn opening, as wide as it is drawn. A door swings the way the plan draws it, and a drawn pair comes in as a pair. A photo or scan is only looked at; over it the pointer goes by the inch. The plan of the next floor from the same set lands where the one below lies. On the right you can hide it, make it fainter, move it, straighten it, turn it or keep only a part of it. *From a drawing sheet* lays the sheet under the walls it read, so you can check them. *Name every closed space* gives rooms the names printed on the plan. A traced plan is never counted, priced or printed, and it stays on your computer.
- **Revisions.** When the drawings change after they went out, *Revisions* on the right of the modeler keeps the list: a number, a date and what changed. Every sheet of the PDF then prints the newest three in its title strip. The *Revision cloud* tool, under On the plan, draws a cloud round what changed with two clicks; it prints on that level's plan with its revision's number in a triangle. A click on a cloud with the tool takes it away, and deleting a revision takes its clouds with it.
- **Ramps.** The Custom shape tool has a fourth way to make a shape: *A ramp from its foot to its top*. Click the foot, then the top. It makes the wedge at the width and rise in the bar (with no rise typed it climbs 1 in 12, up to 30 in) and a sloping railing along each side, and says its slope. The ramp is priced and measured like any custom shape of its type. The wheelchair access list now looks at these ramps: steeper than 1 in 12, more than 30 in of rise in one run, under 36 in wide, or over 6 in of rise without a sloping railing on both sides. A typed rise over 30 in is made in equal runs with a 5 ft level landing between them, in one line, with railings that run on over all of it.
- **Flat roofs with roof points are framed.** *Joists and beams* used to refuse a roof with raised or lowered points. It now lays a level frame under the roof's lowest point and says that the points are taken as slope built up on top, such as tapered insulation.
- **Schedules of your own.** On the Schedules page, *Add a schedule of your own* starts from one of BidLine's schedules and shows what you choose: one level, only types whose name holds some words, some of the columns, and a row for every object or the objects counted together by type, by level or by both. It is kept with the model, prints first on the Schedules sheets, can go on a sheet of your own, and is a sheet of the Excel file. Clicking a row selects its objects.
- **Skylights and roof hatches.** The Item tool has two skylights and a roof hatch. Placed on a roof's level over the roof, each cuts its own opening in the roof, sits on the roof there, moves its opening with it, and is priced by count at BidLine's existing starter price for a skylight or a roof hatch.
- **3D pictures on your own sheets.** Under *Sheets of your own*, *Keep the 3D view as a picture* saves what the 3D view shows now (trimmed, on white) beside the project. The picture can then go on a sheet with plans, sections and schedules, at one of six sizes, and prints in the PDF with its name.
- **Long schedules on your own sheets.** A schedule with more than 60 rows goes on in parts. Put the schedule on a sheet twice (or on two sheets) and the second one starts at row 61; each part names its rows and says where the rest are, and the total closes the last part.
- **Alternates.** Select objects in the building model and press *Save as an alternate*, with a name and whether the objects are in the base bid (the alternate leaves them out) or not (the alternate adds them). The Estimate page lists each alternate with its price and labor hours, and *Send to the project* keeps them with the estimate at the selling price. They print in the proposal only when *Print them in the proposal* is ticked for that estimate; it starts unticked.
- **What it costs.** Select any part of the building, one wall or a whole floor, and press *What it costs*: BidLine prices the building
  with and without it and shows the difference with the lines behind it. That is the quick way to price an alternate. The amounts are
  direct cost at the project's prices, before overhead, profit and job costs.
- **Repeat, rotate, split, corner.** Under what is selected: *Repeat* makes a row of copies at a step you type (a door or window on its
  own repeats along its wall), *Rotate by an angle* turns it about its middle, *Split* makes a straight wall into two at a distance you
  type, and with two walls selected *Bring to a corner* makes each longer or shorter until they meet. *Parallel copy* puts a copy of a
  wall, beam or strip footing beside it. *Line up* puts several objects on one line or spaces them evenly, and *Repeat* can also go
  around a circle.
- **Sheets of your own.** On the right, *Sheets of your own*, *Add*: choose plans, sections and elevations, drag each to its place on
  the sheet and give it a scale. Schedules and enlarged details can go on such a sheet too: a schedule has three lettering sizes, and a
  detail comes with its number, title and list at its own scale. These sheets print with the PDF set, after the ones BidLine makes by itself.
- **Wheelchair access** (on the right, *Check*) lists doors that open less than 32 in clear, halls narrower than 36 in and toilet rooms
  too small for a 60 in turning circle or for the 60 by 56 in kept clear at a toilet, and says when a lot's parking stalls include too
  few accessible ones (208.2). The measurements are those of the 2010 ADA Standards
  for Accessible Design (sections 404.2.3, 403.5.1, 403.5.3, 603.2.1, 604.3.1; access-board.gov/ada). Click a line to select what it names.
  Halls and toilet rooms are found by their room names, and a door's clear opening is taken as its leaf less 2 in, which is BidLine's round figure.
  It is a list to check, not a code review: heights, hardware, slopes, thresholds, grab bars and the space beside a door's latch are
  not looked at, state and local rules can ask for more, and the ADA does not cover a private house.
- **To check** lists openings that do not fit, spaces that are not closed, and ducts or pipes that run through beams or columns.
- **Make it editable** turns the walls, glass walls, floors, roofs, stairs, railings, columns, beams, footings, ducts, pipes, trays, conduit, fixtures, equipment, lights and furniture of an opened Revit or IFC
  building, with their doors, windows, air outlets, sprinkler heads and the rooms they close, into BidLine's own objects that can be moved, resized, retyped and priced. A window first
  shows how many of each kind convert and their area against the file's, and you tick the kinds you want. One object can be
  done alone: pick it in 3D. Shapes BidLine cannot follow stay as opened, and the window says how many and why. A roof no
  single slope rule describes keeps its own faces: it is measured and priced, but its outline cannot be dragged. Converted
  objects leave the opened model's plan, schedules and prices, so nothing is counted twice, and Undo puts them back.
- **Opened ducts and pipes** keep their route, height, size and system. Straight pieces of one size become one run, and the file's
  elbows, tees, taps and reducers become places where BidLine's runs meet, so lengths go through the fittings and come out longer
  than the file's straight pieces. Each size takes the price of the same or the next larger size BidLine has; the window names
  sizes that are larger than any BidLine prices. A model opened with an earlier BidLine has no systems stored: open the file again first.
- **Glass walls** have mullions and rails at a spacing you set, measured in feet for pricing. *Space evenly* replaces the
  opened layout with equal bays.
- **Edges follow** ties a floor or roof outline to the outside walls of a level, so moving a wall moves the floor and roof.
  **Top at** ties a wall's top to a level, so changing the level changes the wall.
- **Tags** (Q): one button tags every door, window and room, on every level, and also those you draw later. A tag shows the mark,
  or the mark and size; a room's shows its name, number, area and, if you like, ceiling height. BidLine finds each a clear spot,
  away from walls, door swings and other tags. Drag a tag to move it; a line then leads back to its door. Click a door with the
  tool to hide its tag or show it again. Sections, elevations and the PDF show the tags too.
- **Section, elevation**: click both ends of a line on the plan. Through the building it opens a section, outside it an elevation,
  as wide as the line and looking to the left of the way you drew it. *Look the other way* turns it around and *Sees as far as* limits its
  depth. Everything the line cuts shows at its real size with an outline, what stands behind shows as it is seen from there, and grid lines,
  levels and rooms are named. The view follows the model. In it you can pick objects, measure, and drag a level by its name.
  Opened Revit and IFC buildings that are on screen are cut too. The views are on the PDF drawings, or print one alone.
  *Add a step* makes the line jump sideways, so one section can pass through a door in front and a stair farther back; drag the step on
  the plan or type where it is and how far it goes. Heights stay to scale across a step, and the plan shows the bent line.
- **Enlarged detail**: draw a box on a plan or a section. It prints on a detail sheet at a larger scale, with a number at each thing in it
  and a list beside it that names the type and its layers, so a wall foot or a door jamb can be priced from one picture. Pick the scale, or
  leave it to BidLine. Drag a corner to change the box. The names come from your types: BidLine does not add flashing, sealant or
  fasteners that nobody modeled.
- **Colors** paint the plan, the 3D view and sections by what is priced, by trade, by cost, by type or by remodel phase, with a legend that
  counts each color. *What is priced* shows in orange what has no price line yet. Click a color to select what has it. *Print 3D view*
  makes a PDF with the legend, and a saved view keeps its colors. Opened buildings are colored too.
- **Dimension** measures between the walls, openings, columns and grid lines you click, on one line. **Note** puts words on the
  plan, with an arrow if you want one. Both stay on their level's plan, are saved with the model and print on the PDF, also over
  an opened Revit or IFC plan. Points on an object are tied to it: move the wall and the dimension changes. Points on nothing
  stay where they are, and points on an opened building become tied once that object is made editable. Both also work in a section
  or elevation: click corners, edges, levels or grid lines. *Dimension the levels* adds the floor heights in one click.
- **Views** holds quick looks (South, North, West, East, Roof, 3D) and views you save, with their level, cut and hidden objects.
  *Hide* takes one object out of sight without deleting it; it is still counted.
- **Open** `.rvt`, `.ifc` and `.ifczip` files, several at once for a building kept in separate files. They can be viewed, cut,
  picked, counted, priced and traced over. A `.rfa` family adds its types with their sizes.
- **Export** PDF drawings to scale (a floor with ducts, pipes or heads gets a separate services plan), Excel schedules, and an IFC model that Revit and other programs can open.

Limits: `.rvt` files are read by the optional open-source package `rvt`, on this computer. It calls its support for Revit 2026
files experimental; objects whose drawn volume is more than 10% off the volume the file states are marked. Sheets, notes and
dimensions in a Revit file do not come through, and BidLine does not write `.rvt` files. System layout and Size by flow give sizes for an estimate, not a design: airflow comes from floor area
and not from a heating and cooling load, vents, cleanouts, dampers and equipment are not added, and one level is laid out at a time.
*To check* lists objects marked to come out that have no removal price, and beams, whose shoring is not priced. Its fixture loads and airflows are BidLine's own round figures to check for your job. Usual fittings
and hangers are already in the starter pipe prices, so pipe fittings are counted but not priced again. A ceiling diffuser's price includes 8 ft of flexible duct, so only
the length beyond that is priced. In an opened model
valves, curved railings and curved beams can be viewed, priced and traced, but not made editable. A column, beam,
joist, brace or footing that is made editable keeps the outline of its section, but a hollow one is drawn solid; its weight is right.
Fixtures, equipment, lights, cabinets and furniture go by the words in their type name: BidLine keeps their size, place and turn, a simplified shape, and a
starter price where one fits. Equipment sold by size (panels, transformers, rooftop units, chillers, cooling towers) is priced by the size in its name, and comes without a
price when there is none; heat pumps, fans and pumps have one starter price whatever their size. Loose furniture and appliances come without a price. People, cars, voids and lettering stay as opened. Curved walls are
drawn as short straight pieces of at most 5 degrees each. The starter types are BidLine's own make-ups and use starter prices; check them for your job.

## Generated drawings

Open **Make drawings** from any project's sidebar. Describe a house in words or fill in the boxes, and BidLine lays out the
rooms and draws a set to scale: cover and general notes, site plan, floor plan, roof plan, four elevations, building and wall
sections, schedules, foundation plan, roof framing plan, electrical plan, panel schedule, plumbing plan and riser diagrams, heating and cooling plan and schedules. Download it as a PDF, or open the house in the building model
window, change it there and draw the sheets again. A building drawn by hand in that window can be drawn as a set too.

- Every sheet is marked **not for construction** until a licensed professional has reviewed, corrected and sealed it.
  Footings, framing, reinforcing and loads are placeholders for pricing.
- The layouts are houses with 1 to 5 bedrooms, 1 to 3 baths and up to a 2-car garage.
- **Two-story houses.** Choose two stories, or write it in the description, for 2 to 5 bedrooms and 1,500 to 3,200 SF. The
  set has 21 sheets: a floor plan, an electrical, a plumbing and a heating and cooling plan for each floor, a floor framing plan, elevations, a section up the stair and one from side to
  side, and a sheet with the wall and stair sections at a larger scale. The checks cover riser, tread, width and headroom, and
  that every bedroom is reached from the hall upstairs. A garage is a one-story wing with its own roof, unless you ask for rooms over it.
- **Small two-story houses.** From 1,500 to 1,850 SF BidLine draws a narrow house, about 23 to 27 ft wide, around a stair that turns
  back on itself (the smallest comes to about 1,570 SF). It holds 2 or 3 bedrooms and 1 or 2 baths upstairs, with a half bath on the first floor. More rooms
  or rooms over the garage need 1,850 SF or more, and BidLine says so. A basement's stair turns back right under the main one, behind
  a door beside the front hall.
- **Townhouses.** For a two-story house, *Where it stands* offers one home at the end of a row or in the middle of it, or write
  "end townhouse" or "townhouse" in the description. It is the small two-story house, 1,500 to 1,850 SF, with one or both side walls shared
  with the next home. No window, pipe, vent or outdoor unit goes on a shared wall, and the roof slopes to the street and the yard. Each home carries its own
  half of a shared wall: 2x4 studs, sound insulation and two layers of 5/8 in Type X board, up to the roof. That build-up is for a first
  price; the designer picks a rated wall that has been tested, and the town or the state says whether the homes need sprinklers (see the next line). The lot, the street work and
  the pipes to the street serve the whole row, so they are not in the set or the price.
- **Townhouses with a garage.** Pick *1 car* under *Garage* for a home of a row, or write "townhouse with a garage". The garage, 20 ft deep
  and at least 11 ft 6 in wide inside, stands at the street beside the front door, under the primary bedroom. The hall runs past it to
  the living room and the kitchen at the back, the laundry moves upstairs, and the home gets deeper (about 38 to 45 ft). The floor area you
  ask for leaves the garage out. The ceiling of the garage has two layers of 5/8 in Type X board and the floor over it is filled with
  insulation; the walls to the house have one layer and insulation; the door to the hall closes by itself. New Jersey lists that board
  as one way to its one-hour rule. A detail on sheet A-302 shows it. A townhouse with a garage stands on the ground: it has no
  basement. Two cars, a garage at the back and a third floor over a garage are not drawn yet, and the driveway is not priced.
  A two-story house with rooms over its garage now has the same insulation and second layer of board in its price.
  The garage door of every house BidLine draws is priced once, as a residential door with its opener. Before, *Finish the estimate* added it a second time.
- **Footings under inside walls.** In a two-story house on a slab, one or two long inside walls carry the second floor. The slab is 12 in deep and
  16 in wide under them, on the foundation plan with a mark, dimensions and a detail, and in the price. The size is a placeholder until an engineer sets it.
- **Window glass.** A large kitchen or living room of a one-story house gets another window when the usual ones come to less than 8% of its floor.
- **Ducts and pipes in the attic.** Near the eaves the metal duct stops where the roof still clears it, and flexible duct goes on down to
  the outlet. Water, gas and refrigerant pipes bend down under the roof there. BidLine checks this in every set and says so on the set if one still reaches the roof.
- **The first sheet you see.** A new set, and a set you open again, starts on its first floor plan. A set drawn again stays on the sheet you were on.
- **Sprinklers in houses.** Tick *Fire sprinklers* for a house or a townhouse, or write "with sprinklers" in the description. BidLine puts a
  head in every room that needs one, a 1 in plastic pipe from the water service to each of them, and the valves beside the water shutoff.
  Baths up to 55 SF, closets up to 24 SF that are 3 ft deep or less, garages and attics get none, but a gas furnace in the attic has a dry
  head over it. Each head reaches a square of 16 or 18 ft, 20 where nothing else does, and stands clear of lights, fans, air outlets and
  boxed ducts where the room allows it. There is a sprinkler plan for each floor (FP-101 and on) and a sheet (FP-601) with the whole
  system in a slanted view, the heads by room, the least flow and what is priced. The pipe over the top ceiling lies under the attic
  insulation. It all uses starter prices that BidLine had already; the price for a whole home system by the square foot (FP-RES13R) is left out, so nothing
  counts twice. It is a layout by rule for a first price: a licensed designer picks the listed head, tests the water and sizes the pipe.
  A tank and pump, a larger meter, a backflow preventer and a flow switch are not counted. Sprinklers start switched off. Some states and towns want them in
  new homes, and New Jersey wants them in new townhouses, so ask first.
- **Gas or electric.** Choose natural gas under *Heating, hot water and cooking*, or write "gas heat" in the description. The house
  then has gas furnaces with cooling coils, a gas water heater, range and dryer, a meter, the pipe between them and the water
  heater's vent, all counted and priced with the prices BidLine already has. Each furnace has its own vent and a pipe for
  the air it burns, through the roof or the wall; the furnace's price covers both. Sheet P-602 shows the pipe on each floor and in a
  slanted diagram, each size worked out from what the appliances burn and the longest run. The plumber and the gas company decide
  the real sizes. Without a choice the house is electric with a heat pump.
- **Basements.** One box for a house of one or two stories. The basement lies under the house but not the garage, with its own
  stair, a steel beam on columns, an escape window in a well and steps outside. A one-story house with one has 21 sheets, a
  two-story house 26.
  - *Finished* adds framed and insulated walls, a recreation room, a bedroom with a window to climb out of, a bath whose drains go
    to a sewage pump, boxes around the ducts and the beam, and ductless heat pumps with an electric heater in the bath. The
    mechanical room stays open.
  - *Open to the back* is for ground that falls a full story behind the house: a framed back wall on a deeper footing, a patio door
    and larger windows, and a deck in place of the back steps. The fall is assumed. Shaping the lot, and walls to hold the slope,
    are not priced.
- **Rooms over the garage.** A box for a two-story house with a garage: a bonus room, and a study with a 2-car garage, reached by a
  passage from the upstairs hall.
- **Floor framing plans.** Joists, beams, headers and the stair opening, with a schedule. Every size there is a placeholder:
  no load is calculated, and an engineer or the joist maker sets the real ones.
- **Roof framing plan.** Houses get their roof trusses drawn one by one, 24 in on center: common and gable end trusses, hip girders,
  flat-topped hip trusses, jacks and valley trusses, with a schedule of marks, spans and counts, and the headers under them. The
  estimate prices trusses by the area they cover, and now also the connectors, a ridge vent on gable roofs, and a header at each
  outside opening. Marks and sizes are placeholders: the truss maker and an engineer set the real ones. A roof drawn by hand is laid out when
  it is a plain gable or hip on wood trusses.
- **Site plan.** A house stands on an assumed lot with a driveway, a front walk, a lawn, water and sewer lines to the street and a
  silt fence, all counted in the estimate. Give the lot and the setbacks in the boxes or in the description ("80 x 120 lot, 30 ft
  front setback"), or let BidLine pick a lot that fits. There is no survey behind it, the ground is taken as flat (or falling to the back, with a basement that opens there), and taps, fees,
  clearing, moving soil and electric, gas and phone lines are not priced. Untick the box to leave the site out of the drawings and the
  estimate.
- **Grading and drainage plan.** Type in the heights of the ground at the corners of the lot, and of the house if you know them, from a
  survey. BidLine draws the ground as it is and as it should end up, with a line for each foot, spot heights, the way water runs, and
  the soil to dig, place and haul. The ground falls away from the house and meets the neighbor's ground no steeper than 1 in 3. With no
  heights, the lot is assumed and the sheet says so. A basement gets a footing drain that runs to open air at the back, or to a pit with
  a pump where the ground is not low enough. BidLine says when a driveway is too steep, when the ground can't meet a lot line, and when
  water would stand at a basement door. Roof drains, dry wells and storm basins are not drawn.
- **Retaining walls beside a walk-out basement.** Where the ground stays high along the house, two block walls hold it beside the low
  ground at the back. They step down with the slope and come with a cap, geogrid, drain, swale, guardrail, engineer's design and soil
  tests in the estimate. Choose them, or let the surveyed heights decide. An engineer has to design any wall this high.
- **Buildings from the modeler.** A building you built by hand in the modeler prints as the same kind of set, and the set now follows
  what the modeler holds. Ground you drew gets a site plan with lines of equal height, spot heights, and each pad, paving, walk and
  lawn with its cut and fill. Joists, beams and columns from the Joists and beams tool get a framing plan for each level, also under hip
  roofs, with every run lettered once and a list of the pieces. A curved wall is drawn curved, with its radius and its length along the
  curve. Alternates get a sheet with a list and key plans that mark their objects. The amounts stay in the estimate. Sheets you laid out
  by hand join the end of the set inside its border, and say so when they print smaller than the scales under their views. Leave any of
  these out under Choose sheets and notes. Nothing here adds a price.
- **Fuller roof and foundation plans.** Measured against real plan sets, these two sheets carried the least. The roof plan now names
  the ridge, hips and gutters, marks places for downspouts and the plumbing vents through the roof, names the roofing, and gives the
  overhangs, the walls below and where the ridge lies. The foundation plan gives a dimension to every wall between and every pad, and
  to each pipe through the slab from the nearest walls, puts a mark on each kind of footing that the table repeats, and points to the
  wall section. Downspout places are a suggestion to move with the grading.
  Both sheets also gained line work: the roofing drawn in courses along each slope with a gutter line outside each eave, concrete
  walls hatched, the partitions of the floor above a slab dashed in, and a mark and note at each outside door above. The basement
  plan shows the beam overhead with its columns measured, the house above where it reaches past the basement, and names the window well.
  The site plan and the grading plan are drawn at 1/8 in to the foot where the lot fits the sheet, a quarter larger than before. The
  site plan gives the size of the house and the width of the driveway, and a nearly flat lot gets a line of equal height each half foot.
- **Typical details and fuller sections.** Every house set has a sheet A-501 of typical details at 3 in to the foot: the eave, a
  window's head and sill, and the wall on its foundation (the slab edge, or the basement wall with the floor joists on it). They use
  the model's studs, siding, roof slope, overhang and foundation wall, and show how the parts go together, not sizes. The typical
  wall section names each level with its height. The framing plans measure the columns along their beam, give the clear size of the
  stair opening and where it starts, and name the rim board and the bearing walls below. The basement heating plan gives the size of
  each duct overhead. The sheet can be left out under Choose sheets and notes. Nothing here adds to or changes a price.
- **What real sets carry.** A generated house set and a store set were gone through against real plan sets, and the largest
  gaps closed. Houses gain sheet A-401, Kitchen and bath walls: each wall with cabinets or fixtures seen from inside the room,
  drawn from the model's own cabinets, appliances, fixtures, windows and doors. Stores and offices gain sheet A-501, Partition and
  door details: the partition at the ceiling and at the floor, a door frame seen from above, and the clear floor at a hinged door
  (2010 ADA Standards, section 404.2.4). In every set the schedule sheet draws each kind of door and window once to scale, the panel
  sheet has a one-line diagram from the street to the panel's large circuits, and in house sets the wall section points to the
  details and the detail sheet lists what each wall, floor and roof is made of. Mirrors and bath accessories are not in
  the model, so they are not drawn or priced. Either sheet can be left out under Choose sheets and notes. No price changed.
- **Wall cabinets, and a sheet for the reviewers.** A generated kitchen now has wall cabinets over the base cabinets, clear of the
  window over the sink and of the hood over the range. They are objects of the model, priced by their length with the cabinet price
  BidLine already had, so a house costs about $2,600 to $3,000 more than before; no starter price changed. Every house set also has
  sheet G-002, Notes for the engineer and the energy review: the live loads the residential code fixes for every house (IRC Table
  R301.5, to confirm), blanks for snow, wind, seismic category, frost depth and soil, what BidLine drew as placeholders, structural
  notes, and an energy table of the model's own walls, windows and doors with a blank for what the code asks. BidLine fills in no
  energy value and designs nothing on that sheet. It can be left out under Choose sheets and notes.
- **Offices and buildings from the modeler.** An office building, a warehouse or any other flat-roofed building made in the
  modeler now gets a Wall section sheet (A-302): the typical outside wall from the footing to the roof, drawn from the layers of
  the model's own wall, floor and roof types at the model's heights, with a table of what each is made of. Every building from the
  modeler also gets the sheet for the engineer and the energy review; for a building that is not a house it lists the live loads
  of the building code (IBC Table 1607.1, to confirm) and leaves snow, wind, seismic, frost, soil and every energy value blank.
  An office set gains a Cabinet walls sheet with the break room cabinets seen against their wall. Parapets, roof drains, lintels
  and flashing are not in the model and the notes say so. No price changed.
- **Galleries, outside stairs, large rooms and tall walls.** A building with a walkway and a stair outside, such as a motel, gets
  outside views, plans and an exits sheet that count them: the views no longer overlap, the dimensions stay clear of the posts, and the
  stair is a way out of the upper floor. The building section goes through the largest room, the typical outside wall has the wall's real
  heights and a ceiling that slopes with the roof, and guest rooms, classrooms, child care rooms and rooms of chairs count their own
  number of people. The engineer's sheet lists the loads for those rooms.
- **Exits and occupants for buildings from the modeler.** A building from the modeler that is not a house gets an Exits and
  occupants sheet: each floor's plan, the people counted by floor area (150 SF each for offices, 500 for a warehouse, 60 for
  sales, 15 where people gather, common model-code figures to confirm), the outside doors and stairs each floor leaves by with
  their clear width, the farthest walk to an outside door on the ground floor, and a list of checks that says Fix where a
  floor has too few ways out, as an upper floor with no stair in the model does. When a panel is placed in such a building,
  its panel schedule now reads as a new 225 A, 120/208 V panel instead of a home's load center. A list to check, not a code
  review.
- **Light fixture schedule.** The panel sheet of every set now has a light fixture schedule under the one-line diagram: a mark,
  the fixture, where it mounts, the count from the model (the same count the estimate prices) and the price code, with a blank
  column for lamp, watts and color that the designer fills from the fixture chosen. BidLine holds no watts and fills none in.
- **Door hardware sets.** Every set has a Door hardware sets sheet (A-602) after the schedules, and the door schedule names each
  door's set. BidLine sorts the doors by their type and the rooms they join (entrance, outside, restroom, storage, private
  office, plain inside door; in a house outside, garage, bedroom or bath, closet pair) and lists the parts for each with counts.
  The sheet also says what the price holds: one round hardware allowance a leaf, with thresholds, weatherstrip, keying, panic bars
  and openers left out, and names the lines to add. The owner and a hardware supplier choose makers and may move a door to
  another set. No price changed.
- **Stair details.** A set whose model has a stair of real height gets a Stair details sheet: three steps cut through at the
  model's own rise and run, in the way that stair is built (wood, steel pan, middle stringer, precast), a handrail on a wall, the
  top of the stair at the upper floor, and the guard at the opening from the model's railing type. A table sets riser, tread,
  width, rise between landings, headroom and rails beside the usual limits and says OK, Check or Fix.
- **Roof edge details.** A flat-roofed building from the modeler gets a Roof edge details sheet: the edge as the model stands, the
  same edge with a parapet, a roof drain and a curb under a rooftop unit. When the outside walls stand above the roof the
  parapet is drawn from them. Edge metal, nailers, coping, drains and curbs are not in the model or the price; the sheet says so
  and names the BidLine lines to add, with the length of the roof's edge. It also names rooftop equipment that stands within 10 ft
  of the edge, where a guard is usually needed.
- **Sales counter and reception desk.** A store set has a Sales counter sheet and an office set a Reception desk sheet: the counter
  from above with the clear floor in front of it, the customers' side, the clerk's side, a cut through it and the back counter, at
  the model's sizes, with checks for the low section, the floor in front and the way behind. Drawers and shelves are drawn evenly;
  the cabinet maker divides them.
- **Light marks, storefront sizes, walks from upper floors, rooftop unit circuits.** Every light on a lighting plan now carries its
  mark from the light fixture schedule with its circuit, as in L1-18. The storefront elevation has the widths and heights of its
  openings and a table of the glass in the front that says which panes must be safety glass and why, by size and by distance from
  a door. The exits sheet of a building from the modeler measures the farthest walk from every floor, down the stairs and on to an
  outside door, not only the ground floor's; a floor no stair reaches says so. When a panel is placed in such a building, each
  rooftop unit gets a three-pole circuit in its schedule and on the one-line diagram, with a common breaker size by tons to
  replace from the nameplate. No price changed.
- **Stair plans and section.** A building with a stair between floors gets a sheet (A-401 or the next free number) with the stair
  enlarged on every floor it serves and cut from the lowest floor to the highest: treads, risers and heights of each flight,
  landings, floor openings, and the least headroom under the floor, the next flight or a beam over the steps. Stairs that stand over each other share a
  sheet, and the floor plans point to it. A house with one straight stair keeps its section on the wall section sheet. Headroom
  is measured on stairs that turn, the same way as in the modeler, and the walk to an exit counts the landing.
- **Truss spacing and sheets of your own.** The roof framing plan uses the truss spacing and direction laid out in the modeler, and
  24 in on center where nobody did. Sheets laid out by hand print each view at the scale written under it when the views fit
  beside each other; a sheet too full for that is shrunk whole and says by how much.
- **Stores and offices.** Choose a store or an office and BidLine lays out new work inside an existing one-story space, 900
  to 6,000 SF for a store and 1,500 to 6,500 SF for an office. Past 50 people an office gets four restrooms, a wider back hall, a larger break room and a copy room if there is width for one; 100 people is the most. The set has exits and people, floor plan, ceiling and lighting
  plan, storefront with section and partition types, restroom plan with accessible heights, schedules, a power and data
  plan, panel schedule, plumbing plan and riser diagrams, and a heating and cooling plan with schedules. The building around the suite is assumed until someone measures it, and the code figures are common ones to confirm.
  - *The whole building.* Give the width of the building along the street and where the space is in it, in the boxes or in the
    sentence ("in a 180 ft wide strip mall, 60 ft from the left end"), and the set gets a sheet with the whole front, a plan of
    where the space is, and its rear. The other tenants are outlines at the same height and depth, since nobody measured them.
  - *What stands there now.* Choose an old store or an old office, or write "a store in a former office". BidLine assumes the usual
    rooms of such a place, takes them out on a demolition plan with a numbered key, and prices the removal: partitions, doors, storefront,
    floor finish, ceiling, lights, air outlets, duct, rooftop unit and fixtures. Nobody has measured the space, so move, add or delete parts
    in the building model afterwards. Testing for asbestos, dust walls and capping at the building's mains are not in it. A remodel
    drawn by hand in the building model, with parts marked to be removed, gets the same sheet.
  - *Sprinklers.* Tick the box for a building that has them. Every room gets heads by the usual spacing rule for its use, clear of lights
    and air outlets, and pipe sized by the number of heads it feeds back to the building's own main at the rear wall. Two sheets
    show the plan, the piping diagram, the heads room by room and the quantities in the estimate, with drain-down, test and design. The
    riser, valves and street service are taken as there already. A licensed fire protection designer does the real calculation.
- **Small restaurants.** Choose a restaurant, 1,200 to 4,000 SF inside an existing one-story space, with the number of seats (16 to
  110) and service at the table or at an order counter. BidLine lays out booths and tables, a kitchen with a cook line under an exhaust hood, sinks,
  dish area and walk-in cooler, storage, restrooms and the way out to the rear. Besides the sheets of a store, the set has a
  kitchen equipment plan with a numbered schedule (K-101), a hood sheet with the cook line, a section, the roof units and the air worked
  out from the heaviest equipment under the hood (K-102), and gas piping (P-602). Drains from the kitchen go to a grease interceptor.
  From 50 people the rear exit gets a panic bar; from 100 the checks ask for sprinklers. Prices are the ones BidLine already
  has; most equipment is one average price for each piece, so get a quote for the kitchen. Not drawn: a bar, a drive-through, outdoor seating, pizza ovens,
  a coffee counter without cooking, gas to the rooftop units, and the grease line outside. The health department, fire marshal, engineer and kitchen designer decide the real ones.
- **Small clinics.** Choose a clinic, 1,700 to 3,600 SF inside an existing one-story space, with 2 to 6 exam rooms (or let BidLine
  fit as many as the space holds), provider offices and a procedure room. BidLine lays out a waiting room, a check-in desk, the exam rooms
  with a table, sink and cabinets, a lab with a clean work counter, soiled holding, restrooms, a break room in larger ones and the way out to
  the rear. One exam room has room for a wheelchair to turn. Besides the sheets of an office, the set has a sheet of larger exam room plans
  with the clear floor at the table, a list of every exam room and the air changes of the rooms that need them. If the rooms asked for don't fit, BidLine says which
  size does. Prices are the ones BidLine already has; exam tables, chairs and the
  refrigerator come from the owner and are not priced. Not drawn: x-ray rooms, surgery, dental chairs, a pharmacy, medical gas,
  animal clinics. The state health department, the owner's equipment supplier, an engineer and an architect decide the real ones.
- **Electrical and plumbing.** Outlets, switches, lights, alarms and appliance outlets carry the number of their circuit, and
  the panel schedule lists each circuit. The plumbing plans show water, drain and vent pipes with sizes, the shutoff, cleanouts and
  hose bibbs, and the riser sheet shows how they connect. All of it is objects in the building model, so the sheets and the estimate
  hold the same counts, and moving or deleting one changes both. Locations, circuits, sizes and routes come from rules for a first
  estimate, not from a load or pressure calculation: a plumber and an electrician have to design the real systems. Houses are
  all electric unless you choose gas. In a store, office, restaurant or clinic, the service and the feeder are not drawn.
- **Heating and cooling.** A house gets a split heat pump, and a second one in the attic when it has two stories. A store or an
  office gets rooftop units, each with its own part of the floor. The plans show units, ducts with their sizes, registers and
  returns with their airflow, thermostats, refrigerant lines and vents. The schedules list the units, the air for each room and
  the quantities in the estimate. Unit sizes come from the floor area and duct sizes from the airflow, not from a load
  calculation. Where ducts and pipes cross, BidLine steps one over, under or around the other, and the extra length is in the
  estimate. Drains keep their slope. In about one layout in ten a crossing is left where there was no room, and the notes on the
  sheet say which of the two moves.
- **What it learns.** From plan sets it measures numbers: sheet size, lettering, line weights, scales, which subjects the
  general notes cover, and room sizes where room names can be read. From you it keeps corrections: room sizes, sheets and
  notes to leave out, your own notes, usual materials, and which layouts you liked. Each one is listed and can be removed.
- **What it does not do.** No picture model is trained. No drawing, detail or wording from a plan set is kept or copied.
  The PDF you add is measured on this computer and then deleted.
- Three starting room sizes come from a dataset whose terms may be noncommercial. They are labeled in
  `app/data/drawing_habits.json` under `rooms_collection`; delete that entry to remove them.

## Finance (twelve modules)

Open **Finance** from the start screen's sidebar, or from any project's sidebar (the inputs are then saved with that project;
opened on its own, they stay on this computer). The overview shows one card per module with its key number; each module has
its inputs on the left and its results, findings, chart and tables on the right, and lists the knowledge library records
it uses under Methods. Every module starts from an illustrative example; *Reset to the example* puts it back. Export saves a
module as CSV, or every module's inputs as a JSON file that *More > Load saved inputs* reads back.

| Module | What it works out |
|---|---|
| Contractor profitability | Price from a markup, gross margin, burdened labor cost and burden markup, overhead rate and under-recovery, revenue needed for the year |
| Bid evaluation | Minimum acceptable price (contingency, overhead, minimum profit, bond), target price, a weighted bid/no-bid scorecard, expected value of bidding |
| Cash flow | Monthly cost, billing, retainage and payment lags; peak working capital, cost of carrying it, retainage held |
| Development feasibility | Total development cost with borrowed construction interest, NOI, yield on cost, value, profit on cost, residual land value, rent needed for the permanent loan, development NPV |
| Investment analysis | Year-by-year DCF, unlevered and levered IRR and NPV, equity multiple |
| Joint ventures | Preferred return and two-hurdle waterfall, LP and GP IRRs and multiples, the GP's promote |
| Exit strategy | Sell now, hold, or refinance and hold, valued today; return from holding; break-even exit cap |
| Construction financing | Monthly draws (equity first), capitalized interest (the interest reserve), loan fee, commitment fees |
| Debt underwriting | Loan allowed by LTC, LTV, DSCR and debt yield, which test binds, pass or fail at the requested loan, break-even ratio, the supervisory LTV limit for the property's stage |
| Risk analysis | Seeded Monte Carlo of three-point cost lines and risk events, P50/P80/P90, contingency to a confidence, tornado |
| Data centers | Phased capital, all-in cost per MW and per watt, power cost from PUE and utilization, NOI, IRR, NPV |
| Heavy civil | Availability-payment concession with sculpted debt: DSCR, LLCR, average life, project and equity IRR, the payment needed for a target return, whole-life cost |

Six public sources back the modules alongside the textbooks, as Bidline's own notes in `packaging/finance_kit/online_notes.jsonl`
(cited by page, section or chapter): GAO's *Cost Estimating and Assessment Guide* (sensitivity, risk and contingency), FHWA's
*P3-VALUE 2.3* guide (concession debt, availability payments, lifecycle costs, value for money), DOE/NREL's *Best Practices Guide
for Energy-Efficient Data Center Design* (PUE benchmarks, power-chain losses), the OCC *Commercial Real Estate Lending* handbook
(supervisory LTV limits, interest reserves, equity), Hendrickson's *Project Management for Construction* chapters 6-7 (evaluation
and financing) and MIT OpenCourseWare 11.431J lectures 12 and 15 (underwriting, development feasibility). The GAO, FHWA and OCC
works are U.S. government works; the DOE guide's reuse terms are not stated, and the MIT course is licensed for non-commercial use
only, so nothing from any of them is copied.

The calculations are in `app/finmodules.py` (on `app/devfinance.py`); `tests/test_finmodules.py` checks each module against
hand-worked figures. The twelve modules are for screening: they leave out income tax and, in heavy civil, interest during
construction and reserve accounts. The full development model below has the taxes.

### Development model (monthly)

*Finance > Development model (monthly)* is the full month-by-month model of one development, from closing to sale. It starts
from the finance kit's invented retail example and recomputes as you type. Its inputs come in groups:

- **Land and development cost**: land, soft cost at closing and per month, hard cost budget and an overrun factor, tenant
  improvements and leasing commissions, capital reserve. Opened from a project, *Use this project's bid* puts the project's bid
  total in as the hard cost.
- **Schedule**: the hard cost spread by month (type it, or spread it as an S-curve over any number of months), opening delay and
  its carrying cost, and the sale month.
- **Leasing and operations**: area, rent, recoveries, expenses, stabilized occupancy, the lease-up ramp, rent and expense growth.
- **Construction loan and equity**: equity paid first, loan commitment and rate, origination fee, mortgage recording tax, and an
  interest reserve (interest drawn on the loan until opening).
- **Property tax**: rate, assessment ratio, assessed on cost or on value (NOI / exit cap, solved directly because the tax
  lowers NOI), and the share billed to tenants. While building, the tax is on the land.
- **Income tax**: federal ordinary, capital gains and recapture rates, the 3.8% net investment income tax, a state rate added
  to each, the building's life (39 years nonresidential, 27.5 residential), the improvements' life, and whether losses wait for
  the sale (a passive investor) or are used each year.
- **Sale**: exit cap rate on the forward year's NOI, sale cost, transfer tax.
- **Discount rates, partnership waterfall** (any number of hurdles up to five), **permanent loan screen**, and **stress tests
  and Monte Carlo** (stress sizes, trials, seed, and the spread of each shock).

It shows the headline returns (equity and property IRR before and after tax, cost, yield on cost, peak loan, equity calls,
NPV, value at sale), what the numbers say and any warnings (the loan running out, yield on cost below the exit cap, a
permanent loan too small to repay the construction loan), the monthly equity cash flow and loan balance, sources and uses,
the income tax results (basis, depreciation, gain, recapture, tax on the sale, after-tax IRR and NPV, the loan rate at which
leverage stops helping), the waterfall, the permanent loan limits, the stress tests (each relative to your case), the tax and
the cash flow by year, and the whole monthly ledger. *Run trials* shakes rent, exit cap, hard cost and the opening date together
around your case and shows percentiles, the share of trials below zero, a histogram and which shock matters most. Export saves it
all as CSV.

Income tax follows simplified U.S. federal rules: straight-line depreciation with the mid-month convention (26 U.S.C. 168, IRS
Publication 946), land not depreciated, construction interest and loan fees capitalized, unrecaptured section 1250 gain at
up to 25%. It is a planning estimate for one investor, not tax advice. The calculations are in `app/devfinance.py` and
`app/devmodel.py`; `tests/test_devmodel.py` works each new input by hand, re-works the tax independently and checks that the
Monte Carlo reproduces the kit's own 5,000 trials on the kit's example.

## Project controls (every project type)

Every project, whatever its type, has the same **Project controls** group in its sidebar: Status report, RFIs,
Submittals, Change orders, Pay applications, Earned value & WBS, Bids & procurement, Insurance & risk, and Closeout &
lessons. Behind them is one workbook, twelve project-controls logs merged into one (33 tabs, 3,404 formulas), running
live the way the models do, so a retaining-wall job, a data center, a development, a framing bid and a store keep their
RFIs, submittals and change orders in the same columns and report them the same way:

- **Setup & lists** (the Controls Setup tab) holds the project once, since every log's header reads it, the contract
  terms, and the lists behind the dropdowns and summaries: trades, parties, punch areas, change-order reasons, risk
  categories and cost-breakdown lines. Each type of project starts with its own lists and entries.
- **The logs**: the RFI log with its summary and aging; the submittal log and summary; the change-order log, summary and
  form; the COI tracker, renewals and insurance requirements; the procurement log; the punch list, final inspection and
  closeout checklist; the risk register, heat map and response log; the pay application, draw history and lien waivers;
  the earned-value dashboard, periods and WBS breakdown with the WBS dictionary; the bid comparison, scorecard and notes;
  lessons learned and the vendor scorecard. Each entry opens its log with the log's tabs above the sheet.
- **Status report**: one page across every log.
- **The logs talk to each other.** An RFI typed in is numbered, dated and due its response time later. An approved
  change order moves the revised contract, the pay application's change-order line and the draw history; the logs'
  counts go into the lessons-learned summary; and Bidline's forecast reads the approved change orders and the RFIs' cost
  impacts. On a project's RFI drafts page, **Log it** puts a draft on the RFI log.
- **Fixed from the template workbooks**: totals that counted typed columns with COUNTA − COUNTBLANK (an empty RFI log
  showed −200 RFIs and the submittal log −130), empty COI rows read as "Missing", savings that set pending change orders
  against approved ones, a cost per SF fixed at 2,500 SF, and a bid ranking written over a broken union of cells.
- **Export → Excel** writes the logs with every formula kept; every cell that is not a formula can be typed over, as in
  the models.

## Retail store

Type of project **Retail store** opens the store model (`/retail/`; 21 tabs, 3,031 formulas), six retail workbooks
merged into one: site selection (scorecard, site data and instructions); the location pro forma (assumptions, store
opening costs, lease analysis, 5-year P&L, year-1 by month); the project timeline and build-out budget with the key
contacts; staffing (plan, hiring timeline, training curriculum, interview scorecard); opening day (checklist, emergency
contacts, opening-week log); and post-opening performance (monthly dashboard, daily sales tracker, 12-month trend). The
store is entered once, its name and GLA on the pro forma's Assumptions and the opening date from the timeline's grand
opening, and every tab reads them. Bidline's project page shows the net investment and the opening-cost lines, which
proposals and billing use. Fixed from the templates: the lease analysis and opening costs read the assumptions one row
off (rent escalating at the CAM rate, the TI allowance taken from the percentage-rent breakpoint, the build-out priced
on the selling area), sales per SF divided by the rent, the target opening date pointing at a recruiting task, a ranking
over a broken union of cells, and an opening-day task count that counted typed cells. The assumptions are the
templates' sample figures (with them, year 2 shows an EBITDA loss); replace them with the store's.

## License and source code

Bidline is free software under the GNU Affero General Public License, version 3 or (at your option) any later version.
Copyright (C) 2026 Bidline. See `LICENSE.txt` and `NOTICE.txt`. Parts come from other projects and keep their
own licenses and notices, none removed: JSZip,
PptxGenJS, the Tesseract language data, and the Takeoff Workbench's PDF.js, ExcelJS, jsPDF and Tesseract.js, and the Python libraries setup.bat installs (PyMuPDF among them, itself
under the AGPL). `THIRD-PARTY-NOTICES.txt` lists them. The source of this copy travels with it: `app\` is Bidline itself,
`source\` holds the model builders (the workbook compiler, the four model builds and the knowledge library's builder) and the Takeoff Workbench's source. The **About & licenses** page (in the Start screen's menu) shows the licenses and
offers the same downloads, Bidline's own source as one zip among them. If you give Bidline to anyone, or let people use
a changed copy over a network, pass its source on with it.

## Proposals, billing and QuickBooks (every build)

The **Proposals & billing** tab of every project works from the estimate of its build: the wall estimator's bid and its
SOV & Pay App lines, the data center workbook's construction total and its 24 budget sections, the development model's
GMP lines (or the current estimate of the pipeline project picked), FrameOps' price and its cost lines, or the takeoff
estimate by CSI division. Enter the **company profile** once (home page, Company profile): it heads every document, fills the
data center workbook's firm fields and names the QuickBooks accounts. Then the **client** and the **contract terms**
(contract number and date, retainage on work and on stored material, payment days, invoice number prefix).

- **Proposal PDF**: letterhead, client and project, scope of work, base bid in figures and words, the price breakdown,
  alternates (add or deduct), unit prices, allowances, inclusions, exclusions, clarifications, schedule, payment terms,
  validity and signature blocks. Every box starts from the estimate (the data center workbook's Basis of Estimate and
  Allowances & Alternates tabs, the wall estimator's scope checklist) and can be rewritten.
- **Bid submission PDF**: one file to send with a bid: a cover sheet (project, bidder, base bid, contents), the bid
  form (base bid in figures and words, alternates, unit prices, allowances, the addenda received, completion, bid
  conditions and the bidder's signature block), then the proposal letter and the estimate summary, numbered straight
  through. The bid form also downloads on its own (**Export → Bid form**). Addenda the document register has found are
  listed as received; otherwise there are blank lines to fill in.
- **Estimate summary PDF**: the key figures, the estimate by section with share and cost per MW, allowances,
  alternates, the cost check with its sources (data centers) and the basis, inclusions and exclusions.
- **Schedule of values**: the estimate's lines, editable. The first payment application fixes it.
- **Payment applications**: % complete to date and stored material per line; approved change orders bill on their own
  lines. **Invoice PDF**: the application summary (original contract sum, change orders, completed and stored to date,
  retainage, earned less retainage, previous applications, current payment due, balance to finish) and a continuation
  sheet. Amounts are kept to the cent so the PDF and the QuickBooks files agree.
- **Change orders**: added as a lump sum on this tab (any build) or priced from assemblies on the retail Change orders
  tab; the **Change order PDF** shows the contract sum before and after and the change in contract time.
- **QuickBooks Online** (CSV): the customer, the products and services (one per line), and the invoices (one per
  application). Import them in that order from the gear menu, Import data. Turn on custom transaction numbers so the
  invoice numbers carry over. QuickBooks Online takes at most 100 invoices and 1,000 lines a file and refuses negative
  lines, so each line is billed net of retainage and the memo states the retainage withheld. With sales tax turned on,
  US QuickBooks Online does not import invoices: key them from the invoice PDF.
- **QuickBooks Desktop** (one IIF file; back up the company file, then File, Utilities, Import, IIF Files): the income
  and Retainage Receivable accounts (optional), the customer, one service item per line, a Retainage item, the estimate
  (a non-posting transaction; turn on Estimates under Preferences, Jobs & Estimates) and one invoice per application,
  each balancing to zero, with retainage on its own line to Retainage Receivable. Item names are cut to 31 characters
  and invoice numbers to 11, the Desktop limits.

PDFs are made with PyMuPDF, which Bidline already installs; nothing new is needed.

## The four builds: what Bidline does with a document set

**Build 1: core application.** `Bidline.bat` (its own window) or `run.bat` (with a console) starts the local browser
dashboard. Add any number of drawings, specifications, reports and addenda at once. Every page's text is extracted and
indexed; the **Documents** tab is the register (type, discipline, sheet number and title, issue, revision and date,
scale, how the text was read, references in and out), **Ask** (questions answered from the pages, each point cited),
a full-text **Search** over every page (open a hit to see the words marked on the sheet), **By division** (sections,
drawings, trades and findings for each CSI division), the **References** list (each detail, section and sheet callout
and whether it resolves) and the revision history by sheet. A page with no readable text (a blank page, a photo, a scan
without OCR data) is marked *No text* in the register and listed on the Review tab, since nothing on it is searched
or checked. **Register & review Excel** exports the register, a **Review Log** of every open item (findings,
unreadable pages, scope gaps and unanswered questions, each with priority, disposition and status to fill in),
revisions, addendum changes, references, conflicts, scope gaps, specification requirements, a submittal register,
the documents by division, the questions asked with their cited answers, and the text of every page.

**Asking the documents.** Each page is cut into passages and ranked against the question (BM25 with construction
synonyms, so "rebar" also finds "reinforcing" and "compaction" finds "Proctor" and "D1557"; whole phrases and the
sheet or section title count extra). The answer lists the sentences that hold most of the question's words, figures
and requirements first, each cited [1], [2] to its page; headings and title blocks are left out. With the local AI
(Ollama) running and the box ticked, the model is given only the numbered passages, must cite them, and an answer that
cites none is not used. Questions are kept with the project, newest first. `python tests/test_docqa.py` checks the
answers, the citations, the AI's rules, the marks on PDF and scanned pages, the unreadable pages, the divisions and the
workbook sheets.

**Build 2: construction AI.** Scanned pages are read by OCR (the Tesseract engine inside PyMuPDF with the English data
in `app/data/tessdata`, so nothing extra is installed); the OCR text feeds every reader, so a scanned soil report or
wall schedule is read like a digital one. Specification sections are split into parts and articles and their
requirements extracted (products, execution, testing, submittals, standards cited, related sections). The **Scope
sheets** tab builds one scope sheet per trade (sections, sheets, drawing notes, quantities, inclusions, exclusions,
submittals, open items), exported to Excel for bid packages. With Ollama running, **Interpret with local AI** reads a
spec section or a sheet, and writes a trade's scope narrative and buyout questions. Everything else works without it.

**Build 3: estimating automation.** On the **Sheets** tab, **Measure** draws lengths, areas and counts on any sheet
(calibrate the scale on a known dimension when the sheet has none). Each measurement is priced as an assembly:
concrete (footings, walls, slabs, curbs, walks, lean fill, rebar, form liner, waterstop), masonry (CMU, brick),
steel (structural, miscellaneous, deck, railings, galvanizing, H-piles), earthwork (excavation, fills, export,
undercut, trenching, dewatering, silt fence, geotextile), paving, fences, segmental walls, storm pipe, underdrain,
inlets and restoration, plus the retail fit-out assemblies. A depth, cross-section, height or weight turns the measured
LF, SF or count into CY, TON or LB. Material and labor come from the ML unit prices and the assembly labor rates.
Every takeoff line lists the sheets it came from; click one to open the sheet at the measurement. **Estimate (Excel)**
gives the estimate by CSI division with live formulas, every line's file, page and issue, the measurements, the
forecast and the cash flow.

**Build 4: advanced intelligence.** Mark each file's issue (Bid set, Addendum 1, Revision 2...) when you add it, or
next to the file afterwards; a file named "Addendum 1" is marked for you. The newest version of each sheet becomes
current and the old one is kept as superseded. The **Review** tab compares versions: text added, deleted and revised,
numbers changed (340 → 380), and the changed areas of the drawing (outlined in red on the sheet); the wall reading is
taken from the current sheets and its changes (length, height, type) are priced on the forecast. It lists possible
conflicts (drawings vs specifications on concrete strength, reinforcing grade and coating, compaction and cover;
references to sheets not issued; spec sections cited but missing; duplicate sheet numbers; plan sheets without a scale)
and the **scope gaps**: work the documents show that the estimate does not price, items commonly missed per trade that
the documents never mention, specified sections with nothing priced, and work the notes give to others. Each gap can
carry an allowance. **Draft RFIs** turns conflicts, gaps and addendum items (such as sheets an addendum names but did
not include) into RFI drafts. The **Forecast** tab starts from the wall estimator's saved bid (or Bidline's takeoff
estimate) and adds addendum changes, change orders, RFI cost impacts and carried allowances: forecast at completion,
a risk-adjusted forecast, margin, and a monthly cost, billing and cash curve with retainage. In the wall estimator,
**Bidline changes** brings those items into its Change Orders log, so its own job cost, EAC and profitability carry them.

`python tests/test_docintel.py` checks all of this on the Harborview set with a short project manual, Addendum 1 and two
scanned report pages (`tests/make_doc_examples.py` writes them to `tests/doc_examples`).

**Allowances and alternates.** The reading also picks out the allowances and alternates the bid documents call for:
numbered items (Allowance No. 2, Alternate No. 1, Add Alternate 3, Deduct Alternate 2) in the specifications (01 21 00
Allowances, 01 23 00 Alternates or wherever they are scheduled), the bid form, addenda and drawing notes, and sentences
such as "include an allowance of $5,000 for signage". Each item keeps its type (lump sum, unit cost, contingency or
quantity; add or deduct), its amount and unit, the base-bid and alternate scope, and the pages it came from. When an
addendum restates an item with a new amount, the new amount stands and the change is shown. On **Review → Allowances &
alternates** you carry each allowance (lump-sum and contingency allowances are carried by default; a unit-cost allowance
needs a quantity and a quantity allowance needs a price) and price each alternate. Carried allowances go into the
forecast at completion and the proposal's Allowances; priced alternates go into the proposal's Alternates (deducts as
credits). The proposal checklist names alternates with no price and allowances not carried, and the review workbook
has an Allowances & Alternates sheet. `python tests/test_biditems.py` checks this on a small project manual, bid form
and addendum it writes itself.

## Trade estimates (every trade)

The **Trade estimates** tab on every project (after Takeoff) prices any trade, not only the ones the drawing reader
measures. There are 45 trades covering MasterFormat Divisions 01 to 14, 21 to 28 (24 is reserved) and 31 to 35: general
conditions, demolition, abatement, concrete, precast, masonry, metals, wood, six envelope trades, openings and glazing,
five finish trades, specialties, equipment, furnishings, special construction, conveying, fire suppression, plumbing,
HVAC, building automation, electrical, communications, electronic safety and security, five earthwork trades, paving,
fences, landscaping, site walls, utilities, transportation and marine work. Each has its MasterFormat and UniFormat
numbers (`app/data/trades.json`).

- **The form.** Each trade has drivers (a plan area, a pitch, a number of weeks, a sprinkler coverage) and quantities you
  type (LF, SF, EA...). The form turns them into takeoff lines. Some lines use a formula from the knowledge library, and
  the line names it with a link: roof area from plan area and pitch, sprinkler heads as ceil(area / coverage), roof
  drains by area, footing volume L x W x D / 27, carpet SF / 9 and export bank CY x (1 + swell). "How each line is
  worked out" lists every line's expression.
- **Brick veneer and clay pavers.** The masonry form takes the veneer's openings, wall length and height and adds the
  accessories the Brick Industry Association notes call for: anchors (net area over 2.67 SF per anchor, with a code
  factor, plus anchors around openings), lintels sized from opening width plus bearing, head and sill flashing, weeps on
  every flashing run, vertical expansion joints spaced from the joint width and sealant rating (25 ft at most), a soft
  joint under every shelf angle, rowlock sills and a sample panel. The paving form counts sand-set clay pavers from their
  actual size plus joint and adds bedding sand, base, geotextile with 12 in laps and edge restraint. All of these new
  lines are starter prices.
- **Pricing.** **Preview prices** prices the lines without saving; **Add to bid** puts them in the takeoff, where they
  are priced the same way as every other line: material from the catalog with the state factor, escalation and volume,
  labor as crew hours x wage (open shop or prevailing wage by county), with your markups. Type your own material or
  labor $ per unit on any line; the side you leave blank keeps its price and crew hours. Adding the form again replaces
  its lines, Remove takes them out, and re-reading the drawings keeps them.
- **Starter prices.** The 83 program assemblies keep their material prices; the labor hours of some were corrected (see Labor below). The 1,230 trade assemblies have starter material,
  crew, hours and equipment figures, written on each as an assumption and marked "starter" on the page, which also shows
  the share of each trade still at starter prices. The learned price model is trained on the program's own 110
  materials only; a starter material is priced from your own records of it when you have any, otherwise its starter
  price x the state factor x escalation x volume. Superintendents and project managers are priced as salaried staff
  (BLS construction managers' median), not at union or prevailing rates; elevator installers and abatement workers
  have their own BLS reference wages.
- **Checklist.** Each trade lists what to quantify, where bids lose money, what else to check, the usual submittals and
  commonly missed items, with links to the UFGS sections for its numbers and to the library notes it came from.
- **Totals.** "All trades in this estimate" splits the whole takeoff by trade (material, labor, hours, share), and
  Bid leveling groups the lines into the same trades.

Routes: `GET /api/trades/catalog`, `GET /api/projects/<pid>/trades`, `POST /api/projects/<pid>/trades/<trade>/preview`,
`POST` and `DELETE /api/projects/<pid>/trades/<trade>`. `tests/test_trades.py` checks them.

## Trade windows (every trade in its own bidding window)

Set "Who is bidding" on Start to "Every trade, each in its own window" and pick the type of construction, or open **Trade windows** in any project. The board lists all 45 trades. The ones usual on that type of construction come first, and changing the type reorders them. Each trade opens in a window of its own with its own total.

**Into the project's estimate.** A window changes nothing outside itself until you press "Put in the project's estimate" on the board. Then every window with a price goes into the project's total and the client's files at its bid price, and Finish the estimate leaves those trades alone. Quantities that a window took from the drawings are in the takeoff already and stay at the takeoff's price. Change a window later and the board says so; press the button again to bring the estimate up to date. "Take out of the estimate" removes them, and the windows keep everything typed in them.

- **Calculator.** Each trade asks for its own sizes (wall lengths, rooms, roof areas, pipe runs, bays) and works out its items. Starting values change with the type of construction, such as floor area per ton of cooling or per data drop. Any count can be typed instead. Quantities read from the drawings come in by themselves.
- **Line items.** Each line has a number (MasterFormat section, group and line, such as 26 51 00.10-010), a description in the order item, kind, size or type, then crew, daily output, labor-hours, unit, material, labor, equipment, total, and total with overhead and profit. The numbers, crews and wording are BidLine's own. A crew such as LAB1-OPE1 is one laborer and one operator for an 8 hour day; output and labor-hours follow each other (crew size x 8 / labor-hours).
- **Prices.** They start at BidLine's prices. Most are starter prices, which are assumptions: type over any material, labor or equipment price. "What these numbers rest on" says what would make that trade's numbers better.
- **Files.** Excel and PDF estimates and a proposal for the one trade. "Send to bid leveling" puts your number beside the subcontractors'.
- **Building area and public estimates.** Type the building's gross area on the board and each window shows its bid per square foot beside what published estimates of public jobs of that type carried for the trade, with the jobs, dates and links. An estimate that gives one amount for several trades is compared with those windows together. A bid more than 30% under the lowest job or 50% over the highest one is listed under "Settle before you submit". The figures are a check and never a price. They cover houses, apartments, offices, fit-outs, schools and libraries, police and fire stations, vehicle garages and recreation centers (`app/publiccost.py`; the jobs are in `packaging/trades/build_public_costs.py`, which writes `app/data/public_costs.json`). The area also fills in the floor area of the sprinkler, HVAC, electrical, data and security calculators until they have been used.
- **Heating and cooling system.** The HVAC window starts with rooftop units. Once the building's area is known, a panel offers five other systems next to them: rooftop units with boilers and VAV boxes, boilers and a chiller with air handlers, boilers and a chiller with fan coil units, a variable refrigerant system, and ground source heat pumps. Each shows what the whole bid would come to with it. Pick one to see its parts with counts for your area, taken from published estimates of seven public buildings with links, correct them, and use it with one click. The rooftop units go out (the first of the five keeps them), the ducts and everything you typed stay, and you can change back at any time. Offered for offices, schools, clinics, laboratories, stations, recreation buildings, garages and hotels.
- **Usual parts not in this bid yet.** Once the building's area is known, the sprinkler, plumbing, heating, electrical, communications and security windows list the parts such a building usually has and the bid does not: water closets, exit signs, the sprinkler riser, the fire alarm panel, tests and permits. Each comes with a suggested count for the building's area, taken from the counts in published estimates of seventeen public buildings, with links; buildings of the same type and a quarter to four times the size are used where there are any. Stations and public works buildings get their generator. A school also gets its generator, the wiring of its heating and kitchen equipment, clocks, classroom sound systems and refuge call system, counted in three schools. A clinic gets a sink for each exam room, eyewashes, clinical sinks and fire dampers, counted in two health buildings. Untick what the job does not have, correct the counts, and add the rest with one click. Nothing is added by itself. The list shows for offices, schools, clinics, laboratories, police and fire stations, garages and recreation buildings.
- The windows keep their own prices and quantities. They never change the project's estimate, and the board's total is the sum of the windows with their markups.

The items and calculators are text in `packaging/trades/windows/*.txt` (the format is explained in `packaging/trades/trade_windows.py`); names of the older items are in `packaging/trades/more/names.py`, and `line_codes.json` keeps each item's number. After a change run `python packaging/trades/build_trade_data.py`, then `python packaging/build_labor_data.py`. Routes: `GET` and `PUT /api/projects/<pid>/tradewindows`, `POST /api/projects/<pid>/tradewindows/<trade>`, `GET /api/projects/<pid>/tradebids/<bid>/estimate.xlsx` and `.pdf`. `tests/test_trade_windows.py` checks them.

## Trade bids (one trade only, for subcontractors)

A subcontractor can bid one trade of a project and nothing else. There are three ways:

- **Your own project.** On Start, set "Who is bidding" to "A subcontractor, one trade only", then pick the type of construction and the type of subcontractor. The second list changes with the first: the trades usual on that work come first and every other trade is below them. The project then shows only that trade's bid, and its total, proposal, schedule of values and invoices follow it.
- **Inside a whole project, on this computer.** Open Trade windows, pick the subcontractor under Bids from subcontractors and press "Bid it on this computer". "Open for the subcontractor" opens the bid with the project's other pages and total left out. That keeps the view simple; it is not a lock, and anyone at this computer can open the full project.
- **A package to send.** "Make a package to send" builds a zip with a bid form that opens in any browser without the internet, and a PDF of the trade's sheets and specification sections. You choose the pages. BidLine sends nothing: email the zip yourself. The subcontractor saves a bid file and emails it back, and "Add a returned bid file" reads it.

The bid takes the trade's quantities from the takeoff and keeps its own prices and markups (sales tax on material, contingency, overhead, profit, bond, each on the running total). It never changes the project's estimate. A typed quantity or price stays when the drawing quantities are updated. Inside a whole project prices start blank, because BidLine's prices can include your own cost history.

Submitted and returned bids go to Bid leveling, where the trade's lines are compared together. Items a bid leaves out are plugged at your cost, and quantities more than 10% from yours are flagged. A returned file's price is added up again from its lines.

A package holds the project name and location, your company name and contact, the chosen pages, the trade's items and quantities (you can hide the quantities), notes, addenda and scope lists. It does not hold your costs, markups, estimate total, other bids or other trades' items. A drawing sheet goes in whole, so it can show other trades' work. Code: app/tradebid.py, app/tradebid_routes.py, app/static/tradebid.js, app/static/tradebid_form.html; tests/test_tradebid.py.

## Finish the estimate (a house, an office or another building from its plans)

Start a **House, office or other building, from plans** project and upload the drawings. Reading prices what is drawn to measure: walls, siding, doors and counted symbols.
The foundation, the framing, the finishes and the mechanical trades are usually on the plans only as notes and room names, so the total then says which trades it lacks. **Finish the estimate** (`app/finish.py`) lists
a starting quantity for each usual item, how it was worked out (from the rooms, the outside wall and the schedules that were read, or an ordinary allowance), today's price and a tick box. Type over any
figure or quantity; an item already measured starts unticked. **Add to the estimate** puts the ticked lines in the takeoff and replaces the ones this page added before. A trade marked as by others is not asked
for again and goes on the client's exclusions. These are conceptual allowances for a first number: replace them with measured quantities and quotes before you rely on the price. The client package names any trade that
still has no price before it is sent, and its total is the program's total.

The kinds are a house, an office or store, a warehouse, shop or metal building, and a fit-out. A warehouse gets a sealed slab, gas unit heaters, high-bay lights and overhead doors, with ceilings, cooling and
desks only for the offices inside it (*Offices, restrooms and break rooms*: type the area). Sprinklers start unticked up to 12,000 SF, where the model building code does not ask for them in storage or factory
space. From three floors of 3,000 SF up an office gets elevators. All of these are BidLine's own allowances.

The allowances for a house were compared line by line with a U.S. Department of Energy takeoff of a 2,418 SF two-story house (Residential Report on energycodes.gov, 2011) and with the home builders' 2024 cost survey
(NAHB, Cost of Constructing a Home), and the cooling tonnage with published load calculations (houses average about 1,430 SF per ton; small offices about 500 to 560). On BidLine's own sample drawings the house comes to about
$217 per SF open shop and $241 union, the office fit-out to $152 and $168. The superintendent's share of a house, temporary utilities and the lengths to the street have no public figure behind them and are assumptions.
The driveway, walk, lawn and the pipes to the street start ticked for a house: untick what the owner or another contractor does.

The state of a project follows its city ("Naperville, IL"), and the sales tax starts at that state's rate (July 2026; add the county's and city's). A rate you typed stays.

On a retaining wall set, a paver schedule on the drawings is read too: each area, its paver, pattern and use go to the Pavers report when the reading is applied, and the drawings' pavers become an open question.
The client's file and the proposal list only the work this job has; the scope checklist's own costs, percentages and reminders stay in the estimate.

When a sheet holds the plans of two floors, each room goes to the plan title it stands over. When only a small part of an open plan could be closed into rooms, the page uses the area its walls spread over and says so. A building from the Building model (drawn there, or opened from a Revit or IFC file) gives its own floors, rooms and windows once its prices are sent to the project. A floor whose name stands only in the title block, or over or under its plan with no scale note, is counted too; sheets that only add up areas for zoning are not priced. On a remodel, each new floor is held against the plan of the same floor as it is, wherever in the set that is drawn; a wall key is believed only where the drawings follow it.

## Structural quantities and the client package

**Structural quantities** (`#p/<project>/structural`, `app/structqty.py`) lists members: footings, grade beams, walls, columns, beams,
slabs and steel. Each gives its net concrete, formwork contact area, rebar by size (count or spacing, cover at each end, a lap where a bar
is longer than the longest bar) and steel weight. *Read from the drawings* reads footing, column and beam schedules that are real text in
a table, counts their marks on the plans, and counts the steel shapes named on them. Members it reads do not count until you confirm them.
*Add to the takeoff* makes separate lines for concrete, forms, bars, slab finish, slab base and steel (four of them new starter-priced
assemblies: `CONC-PLACE`, `FORM-SFCA`, `CONC-FINISH`, `SLAB-BASE`). The bar list is for pricing, not fabrication: hooks and dowels are not added.

**Client package** (`#p/<project>/client`, `app/clientpack.py`) makes the finished files: an Excel estimate with working formulas, the same
estimate as a PDF, and the marked plans (`app/planmarks.py`): each drawing with what was measured on it in color and a legend beside it. When the price
comes from a building drawn in BidLine (Make drawings or the building model), the zip also holds its drawings, and the marked plans are plans of
that model (`app/modelmarks.py`): one sheet for each floor and part of the work, a color for each kind of object, and the estimate lines it gives
with their quantities, which add up to the estimate over all sheets. They are left out, and the page says so, when the model has changed since its
price was sent. An opened Revit or IFC building gets the same from its own floor plans (`app/refmarks.py`). Retaining
walls (`app/wallstrips.py`) are followed when a plan draws them as single lines, as thin closed shapes, or between BEGIN and END labels on a sheet with no scale; a name
may stand beside the wall or point at it with a leader line. A wall drawn as an elevation has its face colored. A wall whose line was not
found is listed as such, never guessed. When the wall drawn differs from the schedule's length by more than 5% and 3 ft, that is a question.
Marks are PDF annotations. Choose quantities only, one price per line, or markups spread into the unit prices. The page lists what to fix
first; none of that, and none of BidLine's own notes, goes in the files. A contractor or store project uses its takeoff when that has prices,
because those models open on a sample portfolio; the page lets you choose. `clientpack.from_lines` makes the same files for one trade's lines.

`python tests/test_clientpack.py` checks members against hand-worked quantities, the marks against the walls (also on a page stored sideways),
and the workbook's calculated total against the program's.

Schedules are read from ruled tables with a heading such as FOOTING SCHEDULE, PIER SCHEDULE or COLUMN SCHEDULE. Bars along the width and the length are kept apart, and T&B counts them twice. Tags on part plans (ZONE A, ZONE B) are added together, and each such count carries a note to check the match lines. The length of a continuous footing, the height of a pier and the length of a steel column are not in the tables, so they are left for you to type. Lettering drawn as lines cannot be read.

Estimate files use the cost-book layout (option "Crew, daily output, labor-hours and equipment columns", on unless you turn it off): line code,
description with variations under their parent, crew, daily output, labor-hours, unit, material, labor, equipment, bare total and total with
overhead and profit, then quantity and amounts. That last unit price carries every markup, so the lines add up to the estimate. The summary runs
general requirements, sales tax, overhead and profit, contingency, bond and location. The ones BidLine has no rate for start at 0% and can be
changed in the workbook only. The PDF has the same lines on sideways pages at the end. A typed labor price shows no crew or hours, because it did
not come from them. The columns are left out when prices are off, shown as one price, or carry the markups inside them.

## Labor: crew hours x wage rates, and prevailing wage by county

Every assembly's labor is its crew's hours per unit times the crew's hourly cost (`app/labor.py`, data in
`app/data/labor.json`). Each of the 83 program assemblies has a crew (for example drywall installers; or 50% laborers and 50%
operating engineers) and labor hours per unit. Where the wall estimator's productivity table (in the knowledge library)
has the same work, the crew and hours come from it: structure excavation is 520 CY per 8-hour day for one laborer and
one operator, so 16 / 520 = 0.031 h/CY; rebar is 1.6 tons a day for four ironworkers, 0.010 h/lb. Nine assemblies are
built that way. For the rest the hours are worked back from the assembly's reference labor $/unit at the open-shop
crew rate, so nothing changes for an open-shop estimate; the hours can then be priced at any wage. Where part of the
reference price is equipment (earthwork, paving, piles, steel erection) that share is named as an assumption and kept
apart from the crew's wages. `packaging/build_labor_data.py` rebuilds the file.

- **Open shop:** hours x the craft's reference wage x (1 + open-shop burden, 33%) x the state labor factor. The
  reference wages are the BLS Occupational Outlook Handbook's median pay for May 2025 / 2,080 hours (national, not
  prevailing rates). Type your own wage for any craft, and set the burdens, on the **Labor rates** page.
- **Union / prevailing wage:** each craft's rate is base x (1 + payroll burden, 18%) + fringe from the wage determination
  that covers the project's county (set the county, or pick a determination, in the Labor panel on the Takeoff page).
  Bidline ships the 40 union wage + fringe rows of the wall estimator's Labor Rates tab as starter sets for New York
  City, North New Jersey, Boston, Chicago and Seattle (unverified; heavy and highway trades only). North New Jersey
  uses the unions' 2026 wage sheets, except the cement mason rate, which is the January 2026 federal one. To add a
  determination, copy the whole text of a SAM.gov wage determination and paste it on the Labor rates page: Bidline
  reads the decision number, modification, state, counties, construction types and every classification with its base
  rate and fringe (including fringes such as 3%+36.70), and matches each classification to a craft. Where one
  classification has several groups or county areas you can pick which one a craft uses. With two determinations for a
  county, a geotechnical job takes the heavy / highway one and other jobs the building one. A craft the determination
  does not list is priced at the open-shop reference x state factor x union multiplier, and the estimate names it.
  With no county and no determination the old pricing applies (state factor x union multiplier).
- **Starter union rates:** the New York City, Boston, Chicago and Seattle rates were checked in December 2026 against the
  public wage lists. The source and date of each rate are on its line in the wall estimator's Labor Rates tab.
- **Productivity factor:** on the project, scales crew time (1.10 = 10% slower than the reference).

The Takeoff page shows each line's crew hours per unit and a Labor panel with hours, rate, cost and the rate's source for
every craft; the Excel estimate has a Labor by Craft sheet. `python tests/test_labor.py` checks open-shop prices against
the old ones for every assembly, the hand-worked hours, a sample determination (`tests/labor/sample_wd.txt`, invented
rates in the SAM.gov layout) and the prevailing-wage prices worked by hand.

**When BidLine changes its own labor hours.** The old and new hours are kept in `app/data/labor_revisions.json`. An estimate made before the change keeps its price until it is priced again. Then a note at the top of the page lists each line that moved, with the old and new hours, labor and total. "Go back to the old hours" puts that project and its unsubmitted trade bids back. A price you typed never changes. The list of Dec 23 2026 holds 44 items across the trades, each with the tasks its new hours are built from.

**When BidLine changes a starter price.** Ductwork, stud partitions, 8 and 12 inch block walls, vinyl tile and 6 ft chain link fence got new starter prices on Dec 23 2026, because the old ones were outside what public building estimates and road agency bid prices show. `app/data/price_revisions.json` keeps the old figures. An older estimate keeps its price until it is priced again; a note then lists each line that moved. "Use the old prices" and "Use the new prices", at the top of the Takeoff page and of Trade windows, switch one project and its unsubmitted trade bids. Prices you typed, and materials you have price records for, never change.

**House prices and counts.** Later the same day the starter prices of house windows, doors, casing, baseboard, window trim, wall paint, PEX and PVC pipe and the 200 A service changed the same way, with the same switch. Houses also count differently: doors, windows and cased openings come out of the painted walls, openings over 30 SF come out of the wall board (`app/openings.py`), and a house gets plank flooring and a patio door in place of glued vinyl tile and a storefront entrance. The switch changes prices, not counts; type over a count on the Takeoff page.

**Sprinkler heads and superintendents.** A third round the same day raised the sprinkler head with branch pipe and put the superintendent on a wage of its own, below the project manager's, with the same notice and switch. The wage is an assumption: set your own on the Labor rates page.

**Taking things out.** The demolition, plumbing, heating and electrical windows price removing steel, stairs, railings, inside pipe, pipe insulation, diffusers, lights, conduit and cable tray. These are starter prices. Shoring under a beam that comes out is a line of its own, and asbestos is never in them.

**Every project can use either set of hours.** The top of the Takeoff page and of Trade windows says which ones the project uses, with a button for the other: "Use the old hours" or "Use the new hours". In a contractor's estimate the subcontractors' overhead and profit goes with the new hours: it comes off with the old ones, and a percent you typed is back when you return. Submitted trade bids keep their price.

**Retaining wall and site projects start on the old hours.** Shoring, foundation, slope and earthwork projects do too, so none of these estimates drops on its own. "Use the new hours" on the Takeoff page switches the project and shows both totals. The wall estimate window has its own prices and uses neither. A subcontractor's own trade bid starts on the new hours.

**Subcontractors' overhead and profit.** BidLine prices a line at material plus the crew's wages and equipment. In a general contractor's estimate (residential and commercial, retail, data center) subcontracted work also carries what the subcontractors add for themselves: 21% to start, which is 10% overhead and then 10% profit, an assumption to replace with your own. It has its own line and its own rate under "How the price adds up" on the Takeoff page, apart from your overhead and profit. It is left off prices you typed, general conditions, and trades you tick as done by your own crews. Bid leveling and change orders use the same rate. Trade windows and trade bids have their own markups, and retaining wall and framing projects start without it. A project that goes back to the old labor hours goes back to the old price, without this markup.

## Everything is editable

These files in `app/data/` are plain JSON:

| File | Contents |
|---|---|
| `materials.json` | 110 program materials: reference cost, pack size, lead p50/p90 (the ML models retrain by themselves when materials are added), plus 356 starter material bundles (`tr_*`, marked `"starter": true`) for the trade estimates, priced outside the models |
| `assemblies.json` | 83 program assemblies (site, concrete, masonry, steel, earthwork, paving, utilities and retail fit-out), with the reference labor $/unit and material explosion factors (a factor can use `h`, wall height), plus 377 starter trade assemblies (`"starter": true`, with the starter basis written on each) |
| `ve_rules.json` | Value-engineering rules |
| `regions.json` | State material and labor multipliers, and the union multiplier |
| `labor.json` | Each assembly's crew and labor hours per unit, the open-shop reference wage for each craft and the burdens |
| `prevailing_wages.json` | The starter union wage + fringe sets (imported determinations are kept in `userdata\`) |
| `walls_rules.json` | Plan-note and soil-report patterns matched to the retaining-wall scope checklist |
| `walls_scope.json` | The retaining-wall estimator's scope checklist items and their default statuses |
| `public_costs.json` | What published estimates of 19 jobs carried per square foot for each trade, with their sources |
| `usual_parts.json` | How many of each usual part six public buildings had, with their sources (made by `packaging/trades/build_usual_parts.py`) |
| `trades.json` | The 45 trades: MasterFormat and UniFormat numbers, keywords, inclusions, exclusions, commonly missed items for scope sheets and gap checks, and each trade's estimate form (drivers, lines, formulas) and checklist. Rebuilt by `packaging/trades/build_trade_data.py` |
| `walls_locations.json` | The estimator's project locations (metro areas, statewide averages, CBA markets) with frost depths, used to pick the location from the project's city and state |

After editing `materials.json`, retrain on the ML models page.

Your projects, models and learning data live in `userdata\`. Back that folder up.

## Takeoff Workbench (every project)

**Takeoff Workbench** is the measuring page. It sits beside **Takeoff** in module 12 of every project, and the Takeoff tab
has an **Open the Takeoff Workbench** button, which is also the way to it from inside a model's window.

- **It opens the project's own plans.** Whatever is on Plans & uploads is what it shows; nothing is added twice. Add or
  remove drawings on Plans & uploads and open the Workbench again. PDF, PNG, JPG and TIFF are shown. A browser cannot
  draw a TIFF, so Bidline hands the Workbench a PDF of the same pages, made once and kept in the project's
  `workbench_cache` folder.
- **Its takeoff is kept with the project**, in `userdata\projects\<project>\workbench.json`, saved as you work. It does not
  depend on what one browser window remembers, and it is copied with the project folder.
- **Measuring.** Scale from the sheet's note, a standard scale or two points, with a dimension check. Area, Deduct,
  Length and Count by hand, with rectangles, curved edges and corner editing; Room outlines a room from one click;
  Wall and Walls trace wall runs; Find counts a symbol from one example; Doors finds door swings; Table reads a
  schedule. PDF layers can be hidden by what they carry, two or four sheets shown side by side, and a floor drawn on
  two sheets stitched into one. Anything a tool makes by itself is dashed and pending until you approve it in Review.
- **Send to Bidline.** The button in the Workbench's header lists each item that has approved work, with the Bidline
  assembly suggested for its name (FLR-LVT for "LVT flooring"); change it, or leave it as OTHER to keep it as its own
  line. Send, and each approved measurement becomes a measured line on the Takeoff tab, on its sheet, priced by that
  assembly. Both figures are shown side by side: "96.0 SF here, 96.0 SF in Bidline". Pending work is never sent.
  Sending again replaces what the Workbench sent before, so nothing is counted twice, and leaves your own lines and
  measurements alone. **Take back what it sent** on the Takeoff tab removes those lines; the Workbench's takeoff stays.
- **Nothing has to be read first.** If Bidline has not read a plan yet, sending lists its sheets (id, size, picture)
  so the measurements have a sheet to sit on, and marks them as listed. Read the plans on Plans & uploads whenever you
  want Bidline's own reading (schedules, walls, text): it replaces the listed sheets in place and the measurements stay. While a read is running, a send is refused
  and says so, because the read saves its own copy of the project when it ends; send again once it has finished.
- **Scales.** Every measurement goes with the scale it was measured at, so its quantity in Bidline is the Workbench's
  whatever Bidline's own scale for the sheet is. A sheet Bidline has no scale for takes the Workbench's. Where the two
  differ, the result says so; tick "Also set Bidline's own scale" and send again to change Bidline's sheet too, which
  then also applies to measurements you draw on Bidline's Sheets tab.
- **What goes with an item.** Its multiplier and its rise and drop are part of the installed quantity (a run that
  has its own rise and drop in the Workbench carries its own). Its waste
  percentage, or its roll-goods order, goes as the quantity to buy: Bidline prices the line's materials on that
  quantity in place of the assembly's own waste allowance (so waste is never added twice) and its labor on the
  installed quantity. Tick **Price it at this item's own rates** to use the item's material and labor rates in place
  of Bidline's prices; the line then costs in Bidline what it costs in the Workbench. That is on by default for a line
  with no assembly (OTHER) and off under a Bidline assembly. Rates you type on the Takeoff tab for a measured line
  with no assembly are kept, through sending again too.
- **Stitched sheets.** A measurement on a stitched sheet is divided between the sheets it lies on, each piece going to
  the first sheet that covers it, so every piece sits on the drawing it was traced over and the pieces add up to the
  whole. Each piece keeps its own sheet's scale.
- **Examples for training.** Each time you approve or reject a measurement a tool or an agent made, Bidline also keeps
  that decision (the outline, the item, the sheet, how it was made) as one line in the project's
  `workbench_capture.jsonl`. It stays on this computer; it is the raw material for training a detector later.
- **Trade suites.** Estimate > **Trade suites** figures what a trade derives from what was traced: acoustical ceilings
  (tiles, mains, tees, hangers, wall angle), roofing (sloped area and squares from the pitch, true rake, hip and valley,
  drip edge, starter, cap, underlayment), siding, soffit and fascia, glazing, plumbing and electrical. **Add to the
  takeoff** writes the results as supporting-material rows on the item; running a suite again replaces its own rows
  and leaves yours. Figures from the drawings or the spec (pitch, module, spacing) are yours to enter, and an
  allowance used in place of one is named as an allowance. With the Workbench set to metric the suites ask and answer
  in metres, millimetres and square metres. Tick **Draw what follows traced work on the sheet** and wall angle, drip
  edge, starter, cap, fascia, opening trim and sealant are drawn on the sheet as pending runs under their own items,
  in place of rows.
- **Markups.** The Markup tool now also draws an arrow, a highlight box and a bubble with a tag, beside notes, clouds,
  highlights, dimension lines, freehand ink and callouts.
- **Seam check.** After you align a stitched sheet, the Workbench compares the lines both sheets draw where they
  overlap (real area plans show a little past the match line), slides the later sheet that last bit on to them and
  says by how much, then says how far apart the two drawings still are. If the lines do not line up at all it says
  so instead of passing the join. Checked on a real floor split across real sheets and beside OpenTakeoff's own
  check; the Workbench's `PARITY.md` has the figures.
- **Lines first.** On a PDF that carries its own linework, the Room tool, Detect rooms and Find symbol read the
  drawing's strokes before its picture: corners land on real line ends, hatch and door swings are seen through, a
  doorway is closed where the walls stop, and a look-alike symbol (strokes missing, or more linework inside it) is
  held back for you to look at, not counted. Door swings drawn as short straight chords, doors drawn part open,
  walls painted as clipped fills, sheets drawn in one fine pen and the box round a room number are all read for what
  they are; each came from a real sheet that got a room wrong. Scans, stitched sheets and rooms walled by one thick
  stroke use the picture as before. The Workbench's `VECTOR-UPGRADE.md` and `PARITY.md` say what was checked and
  what was not.
- **Views at another scale.** A sheet often carries an enlarged plan at its own scale beside the main plan. Each scale
  note is taken to govern the view above it. The Room tool and Detect rooms read a room in such a view from that view's
  own lines and measure it at the scale printed under it; the measurement keeps that scale and says so. If the same room
  is also outlined on the main plan, keep one of the two.
- **Counting a symbol.** Box one symbol with the Symbol tool. Every copy is found from the drawing's own lines at any
  angle or mirrored, with a wire through it or with edges drawn in pieces. A look-alike is held with its reason and not
  counted: strokes missing, much more linework inside, lighter or darker ink, a fill, or other lettering; at most 40
  are listed. A short code inside a frame (CR, OS, a keynote number) is part of the symbol, so CR and OS are different
  items; a room or door number is not, so every door tag is counted from one. A box round a lone letter counts that
  letter where it stands alone. On the Set tab, **Count the last symbol on the other sheets** shows what each sheet would give before
  anything is added: tick the sheets to keep, then step through the counts on each with the arrows, or take a sheet
  back off. **The same, boxed on a legend** leaves the legend sheet out. Everything waits in Review.
- **Undo by name.** The list button beside Undo shows every step in words; a click goes back to before that step.
- **Part and join areas.** With an area selected, **P** and two clicks part it in two; **J** and a click on a neighbouring
  area of the same item joins them, across a wall up to a foot thick. **Shift+J** leaves the wall between them out as a
  deduct.
- **Ring for counts, pictures of matches.** A count item can be drawn as a ring of a printed size. In the count across
  the set, **Look** shows a picture of each match, and a click leaves one out before keeping.
- **Tile, stairs, showers.** On the Takeoff tab: tile laid out piece by piece in every room of an item (whole and cut
  tiles, slivers, boxes, grout, a cut sheet, the layout drawn on the room), stairs from a flight drawn as a rectangle
  and the plan's note, and a shower or tub surround for each count. One room can have its own tile, patterns include basketweave, a border
  course can run round a room, stairs take landings, and a surround's walls can be laid out piece by piece. A border can be set in
  from the wall as a band, a surround's walls are drawn as elevations, and a membrane roll width gives a cut plan. The
  tile figures were run beside OpenTakeoff's own tile engine and follow it: layout counts, cut sizes, the balanced start,
  offcuts, order and grout. The Coverage and grout figure uses the same chart formula.
  A metric project fills the form in millimetres and metres. Agents have these as five more tools, in feet and inches.
- **Markups and SVG.** On the Set tab, **Bring in the PDFs' markups** turns areas and lengths already marked up on a PDF
  into pending measurements. A drawing saved as SVG opens as a sheet. A tile layout can repeat colours ("A B / B A").
- **Schedules.** On the Set tab, **Find the schedules** lists every ruled schedule with its trades. Door, window and
  equipment schedules are read into rows by mark, checked against the plans and counted. Set the plan's scale first: the
  linework then tells a door's number from a room's, pairs each door with its swing, and tells door marks from window
  marks when both use the same numbers. **Rows** shows what was read and lets
  you type over a cell. Two issues of one schedule can be compared.
- **Assemblies.** In the item dialog a part can be figured by a formula over the item's measures and named inputs
  (studs at a spacing, board on both sides of a wall), tested on a quantity you type, and saved for other items.
- **Trade takeoff.** In a project's Workbench, **Trade takeoff** lists the trades of the Trades screen. Picking one shows
  its checklist and library notes, makes an item for each quantity of its form that can be measured on the drawings, and
  sends the approved measurements to that form, which prices them. Figures typed in the form are kept; nothing is saved
  until Send is pressed. Cubic yards need a thickness on the item, rates stay typed, and agents can read each trade's
  progress with `trade_status`.
- **CAD drawings.** The Workbench opened on its own (not from a project) takes a DXF file through **Open plans**: the
  model becomes a vector sheet with its scale set from the file's units. A project's plans still come from Plans &
  uploads, which does not take DXF. A DWG is refused with the reason.
- **Methods from the library.** Inside Bidline, **Methods from the library** on the Workbench's Takeoff tab searches the
  knowledge library for the active item. It is reference only and changes no quantity or price.
- **Sized runs and 3D.** A selected run takes a size and a system; the item reads by system and size with its elbows
  and tees. **3D view of this sheet** on the Takeoff tab draws the takeoff as a picture you can turn.
- **Check before it goes out.** The Bid box's check lists what must be fixed before a client copy and what to look at.
  Marking a bid sent with something to fix takes a reason; the proposal is written as an internal draft until it is clear.
  A won bid writes a budget for accounting by cost code and account.
- **Bid board.** **Bid board** in the Bid box lists every job whose bid was touched in this browser, by stage and bid
  date, with open bids and their worth, what is due this week and overdue, and the win rate.
- **Change orders and purchase orders.** On a won bid the Bid box shows the contract (the award plus approved
  changes). A change order can be priced from what the takeoff moved, at the bid's own rates. Purchase orders are
  drafted one for each supplier and moved along by you; nothing is sent from the program.
- **Bid sent.** The Bid box above the estimate's totals holds the bid's status and date. Marking it sent keeps the
  figure; later changes to the takeoff are shown against it and replace it only when you say so.
- **Library.** Estimate > Price book > Library is the price list in a grid you can search, filter and edit, with a
  review before any change is taken. It makes items from ticked lines and keeps items for other jobs.
- **Price list.** A new price list is shown for review before it replaces anything, items priced from a line that has
  changed are listed for you to take or leave, and the list and your saved assemblies export as one library file.
- **Concrete.** In Trade suites, **Concrete** figures slabs by thickness, footings by section and pads by size in cubic
  yards, with the order quantity, edge forms, form area, bars by weight and a vapour barrier. An item can carry a thickness
  (item dialog, Volume) and a part can be priced per CY or per foot of outline.
- **Structural steel.** In Trade suites, **Structural steel** figures each steel item by weight from its callout (W14X30)
  or a weight you give, in pounds and tons with a connection allowance, and the estimate shows each item's weight.
- **Split by tag.** On the Set tab, **Split a count by the tag beside each symbol** sorts a count's pending marks by the
  short code beside each one (SD-1, SD-2). You choose which groups move and what their items are called.
- **Bid office.** On the Estimate tab: a cost code on each item with the estimate by division, labour classes (wage,
  fringe, burden, prevailing wage or not) and a production rate that price an item's labour, a regional factor, addenda
  that the estimate warns about until each is acknowledged, and allowances under the total.
- **Merge, repeat, running totals.** An item's settings can merge it into another item of the same kind. With a
  measurement selected, **N** places another like it wherever you click, until Esc. The **Σ** button on the toolbar
  shows every item's total on this sheet and in the set as you draw.
- **Room labels.** With no schedule to go by, rooms are read from the sheet's own convention first: a number in a box
  with a name over it. BUNK #1 and DISPATCH are found as readily as OFFICE.
- **Rooms open to each other.** Where the drawing's lines put two or more room labels in one space with no wall or
  door between (a kitchen and its pantry, a lounge off a corridor), Detect rooms lists them as open to each other and
  does not measure them: trace those yourself, or click each with the Room tool and check the outline.
- **Ruled schedules.** A room finish schedule drawn with rules is read from the rules themselves, so narrow finish
  columns stay apart and a heading across several columns (WALL FINISH over NORTH, EAST, SOUTH, WEST) leads each of
  them. A schedule split by floor with the same columns is read as one, and Detect rooms offers a schedule from any
  sheet of the set, so rooms on the plan sheet can be sorted by a schedule on the schedule sheet.
- **Walls drawn in grey.** When the Room tool reads a space as open because the walls are drawn light, it tries
  again counting lighter line work and says that is what it followed.
- **Roll goods.** In an item's settings, rolls can run across the sheet, up it, or whichever way takes less off the
  roll for the item as a whole (one direction for all its rooms); narrow strips can be cut as fills, and strips left
  over in different rooms are nested on one length of roll unless you turn that off (side by side, and a short one on
  the end of another where there is no room beside); and with a roll length the order includes what is left on the
  end of every roll but the last. On items of several rooms these figures agree with OpenTakeoff's in most cases,
  not all: check the roll order on a job that matters.
- **Profit as a margin.** On the Estimate tab, under Profit, choose whether profit is a markup on cost and overhead or
  a margin (that share of the price).
- **Bid proposal.** Estimate > **Bid proposal** keeps who the bid is from and for (with your contact lines and their
  reference), an optional scope note, what is included and excluded, terms and how long the price holds, and writes
  the proposal as a PDF from the estimate, with a price beside each item if you tick that.
- **Agent server.** An AI agent can measure on the project through the Workbench's agent server, a small Node.js
  program in `workbench-agent\`. It has 109 tools, and one more on a project that looks things up in the knowledge library; started with `--opentakeoff-names` it also answers to every one of
  OpenTakeoff's 79 tool names, takes OpenTakeoff's arguments (positions in image pixels, sheets named by file or
  title-block number) and answers in the shape OpenTakeoff's own server answers, with its own fields beside them. A
  stitched sheet has a sheet number of its own, so an agent measures across the join; aligning a stitch checks the
  seam against the drawings' own lines, and a join that is out is held until it checks. It reads a room and a symbol from the drawing's own lines first, keeps a room name you give with a traced area, can find a symbol by
  its own drawn lines across the whole set, sort rooms under the floor finish their schedule row gives, take layer
  choices for one call, and set up roll goods in full. Prices and estimate settings an agent proposes are held in Review for you to accept,
  and an agent can open a message thread that shows on the Workbench's Ask tab. What it measures is saved in the Workbench as pending; nothing reaches the takeoff
  until a person approves it there and sends it. It needs Node.js 18 or newer and its libraries, installed once by
  `setup.bat` or by **Set up** under **Agent server** on the Takeoff tab (that step needs the internet). The same
  place starts it on the open project (**Run a check**), stops it, and shows the lines an agent application needs to
  start it itself. Any program on this computer can also call its tools through Bidline:
  `POST /api/projects/<id>/workbench/agent/call` with `{"name": "...", "arguments": {...}}` as JSON. An open
  Workbench notices the agent's changes within a few seconds, and a save from a window that had not seen them is
  merged, never written over them. Files the agent writes go to the project's `workbench_out` folder only.
- **By itself.** `http://127.0.0.1:8765/takeoff/` with no project is the Workbench on its own: open any PDF, nothing is
  saved to a project. Its exports (Excel, CSV, marked set, project file) work the same either way.
- **Rooms joined through open doorways.** The Room tool outlines one room at a time even where the doorways are drawn
  as bare openings and the rooms carry no numbers: it goes by the walls. Untick **Part rooms at openings with no door**
  on the tool to take the whole joined space.
- **How accurate it is on your job.** Review > **How accurate is the Room tool on this job?** scores the Room tool
  against the rooms you traced or corrected by hand and approved, and changes nothing. **Answers file** saves those
  outlines so the same plans can be scored again later.
- **The assistant on Bidline's own local model.** If setup.bat installed the local model (step 4), the Workbench's Ask tab
  says it is running and offers **Use it**: one press, no address or model name to type. Each question then goes to
  Bidline and on to the model service on this computer, nowhere else. **Test the assistant**, beside it, asks the model
  questions with known answers and reports how many it got right and whether to depend on it. Run it before relying on
  a model's suggestions. `tests\test_assistant.py` checks Bidline's side.
- **Spoken commands** are off until you turn them on (Ask > **Spoken commands**). Bidline has its own speech recogniser
  for them: press **Set up** there once (it fetches a speech library and a 113 MB English speech model, and checks the
  model against a known SHA-256), then tick the box and Save. After that it works with no connection, and the sound goes
  to Bidline on this computer and to no other address. Say the whole name ("Room tool", "Estimate tab"): one short word
  alone is misheard most. A tool, sheet, tab or view change runs on being heard; a command that changes the takeoff
  waits for Enter. A whisper.cpp or OpenAI-style recogniser of your own on this computer can be used instead; an
  address that is not on this computer is refused.
  The speech library has ready-built files for 64-bit Windows on Python 3.10 to 3.14, so Set up compiles nothing. If
  Bidline's own window never asks to allow the microphone, open the same page in Edge or Chrome (the message gives the
  address) and allow it there. `tests\test_speech.py` checks the recogniser's side.
- **Wider openings and the two figures.** Where the plan has room numbers, rooms joined through a cased opening up to
  8 ft wide are still outlined one at a time. With no numbers, the Room tool parts at doorways up to 3 ft 6 in. through
  gaps up to 1 ft 6 in. deep; both figures are on the tool, and **Find the best figures for this job** (Review, under
  the Room tool score) tries others against the rooms you traced by hand and offers the pair that matches them best.

`tests\test_workbench.py` checks the joins (the plans handed over, the saved takeoff, sending, replacing, taking back,
scales, what an item carries, TIFF plans, saves that cross) and `tests\test_agent.py` the agent server (it skips the
part that runs it where Node.js is not installed). The Workbench's own source, tests and method notes are in `source\takeoff-workbench-source.zip`.

## Wall quotes with your own rates

**My wall rates** (start page) reads one of your own quote workbooks and keeps its material prices, wages, crew schedule,
equipment, markups, notes and terms as a set you can edit. The set is saved on this computer (`wall_rates.json` in Bidline's
user folder); your workbook is not changed, and nothing from it is in the installer. The customer, people, addresses, phone
numbers and emails are left out, and the names inside the terms become {company}, {customer} and {address}. After reading,
Bidline prices the workbook again and shows its total next to a list of things to check, such as an activity list that
disagrees with the crew schedule.

**Wall quote with my rates** (retaining wall and shoring projects) prices the workbook's own walls, or new walls from their
face area and length. A new wall takes each material by its amount per SF or LF, and the crew setup nearest to its size, with
the longest stage scaled by SF a day. Everything can be edited. The quote prints with your table, notes, numbered terms and
signature lines. The project keeps the price of its own estimate until you tick **Use this price**.

It reads block wall quotes with a sheet for each wall, a wage build-up and a crew schedule, found by their headings. Crew
speeds come from quotes, not from finished jobs. `python tests/test_wallquote.py` checks it with an invented workbook.

## Limits to know

- Wall detection handles orthogonal walls. Angled walls are left to the vision model.
- Single-letter fixture marks (`A`, `B`) are not counted from text because they are too ambiguous. Label those symbols instead.
- The "Combining sheets" setting is "max" by default, to avoid double counting enlarged plans. Switch it to "sum" for multi-floor sets.
- Reference prices are national 2026 ballparks and the regional factors are approximate. Import your own data before bidding with these numbers.
- No current Davis-Bacon determination ships with Bidline: SAM.gov serves them only through its web page, so import the one for each county you bid in (Labor rates). The starter union sets are the wall estimator's unverified rows. The 18% payroll burden on prevailing base rates and the 33% open-shop burden are assumptions; set your own.
- Crew hours for most assemblies are worked back from the reference labor prices, not measured; the nine taken from the productivity table are the wall estimator's national base for normal conditions.
- The 1,033 trade assemblies carry starter prices: material $ per unit, crew and hours per unit and equipment $ per unit that are Bidline's own planning assumptions, not quotes, published costs or measured productivity. The Trade estimates page marks every line still at a starter price and shows how much of each trade's total sits at starter prices. Replace them with your own costs, sub quotes or productivity before you bid (type a price on the line, or record your own prices for the `tr_*` materials).
- The MasterFormat numbers are the 2018 edition's section numbers, used as tags only; CSI's list itself is not shipped.
- Retaining-wall heights are exact only from a schedule or from profiles with TW and BW labels above a station axis. Walls shown only as lines, with no stations, schedule or profile, are measured approximately.
- The data center workbook's own checks: on Power Delivery & Delay, B80 (water) and B83 (financing) count matches with `(ISNUMBER(SEARCH(...)))>0`. Excel ranks TRUE and FALSE above every number, so in Excel each counts all 50 rows (instead of 9 and 4) and the shares in D80 and D83 read 100%; the estimator counts the matches, as LibreOffice does. `--ISNUMBER(SEARCH(...))` fixes the workbook. SQL & Python Results holds results pasted from outside, so its tie-out breaks once inputs change.
- Where Excel and LibreOffice round a value exactly one ulp below a half differently in TEXT() (for example 22.4999999999999980%), the data center estimator shows Excel's result.
- The wall estimator has union CBA rates for five markets: New York City, North New Jersey, Boston, Chicago and Seattle. Everywhere else it estimates union rates from BLS metro wages, a location labor factor and a union ratio; replace them with the local's agreement before bidding. Suburbs not named in a metro's title fall back to the state's average until you pick the metro. It holds 8 walls per estimate.

## Testing without drawings

`python tests/test_billing.py` builds a data center, a retaining-wall and a retail project and checks the schedules of
values, two payment applications with a change order and two retainage rates to the cent, the four PDFs, and the
QuickBooks files (every IIF transaction balancing to zero, the QBO invoice lines adding up to each payment due).
`node tests/test_dc_engine.js` recalculates the data center workbook in the estimator's engine and compares all 59,909
formulas with LibreOffice's values (`tests/dc/`), for the template and three changed sets of inputs.
`node tests/test_wall_staff.js` checks the wall estimate's staff, sized to the job (`app/static/walls/staff.js`).
`node tests/test_gc_engine.js` does the same for the development model's 32,525 formulas (`tests/gc/`). The billing
test also covers a residential & commercial project and a FrameOps bid (schedule of values, proposal wording, margins
re-pricing saved bids, the register and the FrameOps workbook).

`python tests/test_walls_reader.py` reads two sample retaining-wall sets and the four example plan sets the installer puts in `Example plan sets` (each a drawing set read together with its separate geotechnical report), and checks every wall (length, heights, cut/fill, rail, lagging, shoring, trees, pavement), soil value, scope flag and Geotechnical Check input against their known answers. `tests/make_sample_wall_plans.py` and `tests/make_sample_wall_profiles.py` rebuild the sample PDFs; `tests/make_example_plans.py` redraws the four example drawing sets and reports (the drawing code is in `tests/example_sets/`) and writes their drawn values to `tests/example_plans_expected.json` and every quantity they show to `tests/example_sets.json`.


`python tests/test_devfinance.py` checks `app/devfinance.py`, the development finance model added from the Construction
Finance AI Kit: the kit's six scenarios match its monthly ledgers (`tests/finance_kit/`) to the cent, its seeded 5,000-trial
simulation matches exactly, changed assumptions move the results the right way, and `GET /api/devfinance/case` and
`POST /api/devfinance/model` run it over HTTP. `python tests/test_finance_eval.py` puts the kit's 30 held-out evaluation
questions (`tests/finance_eval/`, never loaded into the knowledge library) to Bidline's finance code and the library's search:
all 30 numeric fields must pass the kit's grader, and search must reach a cited note for at least 22 questions. To grade the
assistant itself, fill in a copy of `tests/finance_eval/response_template.jsonl` and run `python tests/finance_eval/score.py`.
`packaging/finance_kit/add_finance_kit.py` rebuilds the finance records in the knowledge seed: the kit's 59 notes, 36 notes Bidline wrote from complete copies of Peterson's *Construction Accounting and Financial Management* (3rd ed.), Brueggeman & Fisher's *Real Estate Finance and Investments* (16th ed.), Yescombe's *Principles of Project Finance* (2nd ed.) and Finnerty's *Project Financing* (3rd ed.), cited by printed page, section or chapter and restated in Bidline's own words (`textbook_notes.jsonl`), and 42 formula records. `tests/test_devfinance.py` checks the methods taken from those books against their own worked results where the copy prints them.

`python tests/make_sample_plan.py` writes a vector sample floor plan. Its measured answers are: 154 LF of 3-5/8" partitions, 10 LF of 6" chase, 260 LF of existing walls, 30 downlights, 24 troffers, 16 receptacles, 2 HM and 3 WD doors, and WC-1 ×2, L-1 ×2, MS-1 ×1.
