# PrecastLab — Showcase

**Selected tools from PrecastLab, a pyRevit extension I build and maintain for precast concrete modelling in Autodesk Revit.**

The full extension has 37 tools in six ribbon panels (about 18,000 lines of IronPython on the Revit API). This repo shows seven of them:

- **Five with full source code.** You can install and run them in Revit.
- **Two as write-ups only.** Warp Connection and Host Updater are built around one precast company's family and parameter standard, so their code stays private. I'm happy to walk through it in an interview.

<!-- Screenshot: the PrecastLab ribbon tab -->
<!-- ![PrecastLab ribbon](docs/screenshots/ribbon.png) -->

---

## Tools with source code

| | Tool | Panel | What it does |
|---|---|---|---|
| <img src="docs/icons/clash-check.png" width="32"> | **[Clash Check](PrecastLab.tab/Audit.panel/Clash%20Check.pushbutton/script.py)** | Audit | Clash detection between two element sets that you define. |
| <img src="docs/icons/invert-selection.png" width="32"> | **[Invert Selection](PrecastLab.tab/Visibility.panel/Invert.pushbutton/script.py)** | Visibility | Selects everything visible that isn't selected now, without the clutter the stock tool picks up. |
| <img src="docs/icons/copy-filters.png" width="32"> | **[Copy Filters](PrecastLab.tab/Visibility.panel/View%20Filter.pushbutton/script.py)** | Visibility | Copies view filters, with their overrides, to many views at once. |
| <img src="docs/icons/freeze-view.png" width="32"> | **[Freeze View](PrecastLab.tab/Drafting.panel/Freeze.pushbutton/script.py)** | Drafting | Turns a live section into a static drafting view. |
| <img src="docs/icons/backup-remover.png" width="32"> | **[Backup Remover](PrecastLab.tab/Family.panel/Backup%20Remover.pushbutton/script.py)** | Family | Finds and deletes Revit family backup files in bulk. |

### Clash Check

Revit's Interference Check has no API and only works with whole categories. Clash Check replaces it with sets you define:

- **Set A and set B** are each built from a category, a family/type name filter (commas = *or*, a leading minus excludes), one parameter rule (equals, contains, greater than, is empty…), a view filter, and "visible in the active view only". Set B can come from a **linked model**.
- **Two-stage check for speed.** First, bounding boxes are sorted into a spatial search grid, so each element is only tested against its neighbours. Then the real overlap volume is measured with `BooleanOperationsUtils`. Overlaps under a minimum volume count as touching, not clashing.
- **Robust where Revit isn't.** When the solid Boolean fails, `ElementIntersectsSolidFilter` decides, and the pair is listed as "volume unknown" instead of being dropped. Linked solids are moved with the link's total transform.
- **Results you can act on.** The report window has summary tiles and grouped results. *Section Box* opens a 3D view boxed around the ticked clashes. *3D CLASH View* creates a fresh view that shows only the clashing elements, their host families and any linked models.
- The model is never changed, apart from creating those 3D views. The sets are saved between sessions.

### Invert Selection

pyRevit's own Invert Selection picks up elements you never meant to select. This one:

- treats a **group** as one element and a **host family** as one element (its nested shared families are skipped),
- leaves out anything under **Temporary Hide/Isolate**, as well as cameras, crop regions, section marks and the section box,
- **Shift+click** keeps the result to the categories of the current selection (select 3 wall panels → get all the other wall panels),
- only changes the selection, never the model.

### Copy Filters

Copies the view filters of the active view, with their graphic overrides, visibility, enabled state and priority order, to any number of views or view templates. Views whose filters are controlled by a template are flagged, so nothing is silently skipped.

### Freeze View

Exports the active section to DWG, creates a drafting view, imports the DWG into it, deletes the temporary file and opens the new view. If any step fails, the transaction rolls back, so no empty view is left behind.

### Backup Remover

Scans a folder, and optionally its subfolders, for Revit family backups (`Name.0001.rfa`). Scanning runs on a background thread so the window stays responsive. Results are listed with size and date, and the ticked files are deleted. **Deleting is permanent:** files don't go to the Recycle Bin.

---

## Tools shown as write-ups (code private)

### <img src="docs/icons/warp-connection.png" width="28"> Warp Connection

In precast parking structures, double tees are **warped** to drain water: each one has a FLAT shape (as cast) and a WARPED shape (as erected). Connections and embeds are modelled in the flat shape, but they have to work in the warped one. Warp Connection is four tools that close that gap:

| | Tool | What it does |
|---|---|---|
| <img src="docs/icons/warped-copy.png" width="24"> | **Warped Copy** | Shows where each connection ends up when the piece is warped, as plain DirectShape copies for coordination. Embeds move *and tilt* with the piece they sit in. The real elements are not touched. |
| <img src="docs/icons/warp-offset.png" width="24"> | **Warp Offset** | Walls and columns have only a flat shape, but the tee they connect to drops when it warps. This tool measures that drop at the exact embed position and writes it to the connection's offset parameter, rounded to 1/16". **It then measures again, and puts the old value back if the embed didn't move as expected.** Each family's sign convention is tested once before writing. |
| <img src="docs/icons/move-to-warped.png" width="24"> | **Move to Warped** | Moves the real connections up or down to the warped piece. When a connection sits in two warped pieces, the average is used and large differences are reported. What it did is stored on each element in **Extensible Storage**. |
| <img src="docs/icons/back-to-flat.png" width="24"> | **Back to Flat** | Uses that stored data to reverse Move to Warped *exactly*, with no re-measuring. The other two tools skip elements that are currently warped, so the tools never conflict. |

**How it works:** a shared geometry library (about 1,600 lines) finds which precast piece each embed sits in, then casts vertical rays through the piece's FLAT and WARPED solids to measure how far the concrete face moved at that exact point. Every change runs as a single undo step.

**Why it's built this way:** Revit won't tilt a family placed on a level, so a real tilt isn't possible. Instead, the tools move connections vertically and report every steep warped face for review, so the limitation is never hidden.

### <img src="docs/icons/host-updater.png" width="28"> Host Updater

The first step of a take-off pipeline (host → volume → weight → bill of materials). Precast parts like corbels, ledges and finish areas are separate elements, so production quantities need to know which panel each part belongs to.

- It finds the structural framing piece each part **physically intersects** (solid intersection, not proximity).
- It writes that host's `UniqueId` to the part, so the link survives renumbering and copying, and copies the product classification and material from the host.
- If no framing is touched, it falls back to cast-in-place foundations. This fallback only runs when the first search finds nothing, so a correct precast host is never overridden.
- Ambiguous cases are skipped, not guessed. The report window lists them in groups (no host found, more than one host, a parameter missing or read-only…). Nothing fails silently, and *Select in Revit* takes you straight to the elements that need attention.

<!-- Screenshots: add the report windows here, e.g. -->
<!-- ![Warp Offset report](docs/screenshots/warp-offset.png) -->
<!-- ![Host Updater report](docs/screenshots/host-updater.png) -->

---

## Engineering approach

- **Read-only by default.** Audit tools never change the model. Tools that do change it say so in their tooltip and run as a single undo step.
- **One shared report window.** [`lib/precastlab_report.py`](PrecastLab.tab/lib/precastlab_report.py) builds the same WPF window for every tool: summary tiles, grouped "elements to check", *Select in Revit*, *Refresh* and export to `.txt`. Each tool only supplies its data, so fixes and improvements happen in one place.
- **Dark mode in one switch.** [`lib/precastlab_theme.py`](PrecastLab.tab/lib/precastlab_theme.py) turns any light XAML window dark at load time to match Revit's dark theme. The tools keep simple light colour values in their own code.
- **Settings at the top.** Names, tolerances and defaults sit in a `SETTINGS` block in each script, not in the logic.
- **Works across Revit versions.** The code handles the Revit 2024 `ElementId.IntegerValue` → `.Value` change and the 2022+ `GroupTypeId` API.
- **AI-assisted, human-verified.** Developed with Claude Code as a pair programmer, with project conventions written down for it. Every change is tested by running it in Revit.

---

## Install

Requires [pyRevit](https://github.com/pyrevitlabs/pyRevit) and Revit 2022 or newer.

```
pyrevit extend ui PrecastLabShowcase https://github.com/anaszok12/PrecastLab.Showcase.git
```

Or clone this repo into a folder named `PrecastLabShowcase.extension` inside one of your pyRevit extension folders, then reload pyRevit. A **PrecastLab** tab appears with the five tools above.

## Repository layout

```
PrecastLab.tab/
├── Visibility.panel/   Invert Selection, Copy Filters
├── Drafting.panel/     Freeze View
├── Audit.panel/        Clash Check
├── Family.panel/       Backup Remover
├── lib/                shared report window and dark theme
└── bundle.yaml         panel order
docs/icons/             tool icons used in this README
```

## License

[MIT](LICENSE) © Anas Zokronain
