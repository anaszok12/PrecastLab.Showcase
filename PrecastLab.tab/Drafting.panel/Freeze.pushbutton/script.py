# -*- coding: utf-8 -*-
__title__   = "Freeze\nView"

import os
import clr
import tempfile

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    DWGExportOptions,
    DWGImportOptions,
    ImportPlacement,
    ImportColorMode,
    ElementId,
    FilteredElementCollector,
    ViewFamilyType,
    ViewFamily,
    ViewDrafting,
    ViewType,
    Transaction,
)
from pyrevit import forms

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
active_view = uidoc.ActiveView

# 1. Check the active view is a section
if active_view.ViewType != ViewType.Section:
    forms.alert("Active view must be a section view.", exitscript=True)

# 2. Set up the temporary DWG path
temp_folder = tempfile.gettempdir()
file_name = "TempSectionExport"
full_dwg_path = os.path.join(temp_folder, file_name + ".dwg")

# 3. Export the active view to DWG (outside any transaction)
export_options = DWGExportOptions()
view_ids = List[ElementId]()
view_ids.Add(active_view.Id)

try:
    doc.Export(temp_folder, file_name, view_ids, export_options)
except Exception as ex:
    forms.alert("DWG export failed: " + str(ex), exitscript=True)

if not os.path.exists(full_dwg_path):
    forms.alert("Exported DWG file was not found on disk.", exitscript=True)

# 4. Find a drafting view family type
drafting_type = None
for vft in FilteredElementCollector(doc).OfClass(ViewFamilyType):
    if vft.ViewFamily == ViewFamily.Drafting:
        drafting_type = vft
        break

if drafting_type is None:
    forms.alert("No drafting view family type found in the document.", exitscript=True)

# 5. Create the drafting view and import the DWG
#    If anything fails, the transaction is rolled back so no empty view is left behind
drafting_view = None
error_text = None
t = Transaction(doc, "Create Drafting View and Import CAD")
t.Start()
try:
    drafting_view = ViewDrafting.Create(doc, drafting_type.Id)

    import_options = DWGImportOptions()
    import_options.Placement = ImportPlacement.Origin
    import_options.ColorMode = ImportColorMode.BlackAndWhite

    imported_id = clr.Reference[ElementId]()
    imported = doc.Import(full_dwg_path, import_options, drafting_view, imported_id)
    if not imported:
        raise Exception("Revit could not import the exported DWG.")

    t.Commit()
except Exception as ex:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    error_text = str(ex)

# 6. Delete the temporary DWG file
try:
    os.remove(full_dwg_path)
except Exception:
    pass

# 7. Open the new drafting view, or say what went wrong
if error_text:
    forms.alert("Could not create the frozen view: " + error_text, exitscript=True)

uidoc.ActiveView = drafting_view