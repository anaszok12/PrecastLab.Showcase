# -*- coding: utf-8 -*-
__title__ = "Invert\nSelection"
__doc__ = """Selects everything visible in the active view that is NOT selected now.

Skips elements inside groups (the group is taken), nested shared families
(their host is taken) and anything under Temporary Hide/Isolate.
Only the selection changes; the model is not modified.

Shift+click: invert only within the categories of the current selection
(e.g. select 3 wall panels -> get all the other wall panels)."""

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    FilteredElementCollector,
    ElementId,
    CategoryType,
    BuiltInCategory,
    TemporaryViewMode,
    FamilyInstance,
    ViewSchedule,
)
from pyrevit import forms, EXEC_PARAMS

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
view = doc.ActiveView


# ElementId.IntegerValue became .Value in Revit 2024+, so handle both
def eid(element_id):
    try:
        return element_id.Value
    except AttributeError:
        return element_id.IntegerValue


# --- 1. Checks -------------------------------------------------------------
if isinstance(view, ViewSchedule):
    forms.alert("Invert Selection does not work in a schedule.", exitscript=True)

sel_ids = uidoc.Selection.GetElementIds()
if sel_ids.Count == 0:
    forms.alert("Select some elements first.", exitscript=True)

selected = set(eid(i) for i in sel_ids)

# Shift+click: remember which categories the selection uses
only_cats = None
if EXEC_PARAMS.config_mode:
    only_cats = set()
    for i in sel_ids:
        el = doc.GetElement(i)
        if el is not None and el.Category is not None:
            only_cats.add(eid(el.Category.Id))

# Categories never worth picking up: cameras, crop regions / section marks,
# the 3D section box
SKIP_CATS = set([
    int(BuiltInCategory.OST_Cameras),
    int(BuiltInCategory.OST_Viewers),
    int(BuiltInCategory.OST_SectionBox),
])

# Temporary Hide/Isolate is not filtered by the collector, so check it here
temp_mode = view.IsTemporaryHideIsolateActive()

# --- 2. Everything visible in the view, minus the selection ---------------
result = List[ElementId]()
for el in FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType():
    cat = el.Category
    if cat is None or el.Id == view.Id:
        continue                                   # internal Revit objects
    if cat.CategoryType not in (CategoryType.Model, CategoryType.Annotation):
        continue                                   # analytical / internal
    cat_id = eid(cat.Id)
    if cat_id in SKIP_CATS:
        continue
    if eid(el.Id) in selected:
        continue                                   # was selected -> drop it
    if el.GroupId != ElementId.InvalidElementId:
        continue                                   # group member -> group is taken
    if isinstance(el, FamilyInstance) and el.SuperComponent is not None:
        continue                                   # nested shared family -> host is taken
    if temp_mode and not view.IsElementVisibleInTemporaryViewMode(
            TemporaryViewMode.TemporaryHideIsolate, el.Id):
        continue                                   # temporarily hidden
    if only_cats is not None and cat_id not in only_cats:
        continue                                   # Shift+click: other category
    result.Add(el.Id)

# --- 3. Swap the selection -------------------------------------------------
if result.Count == 0:
    forms.alert("Nothing else is visible in this view to select.", exitscript=True)

uidoc.Selection.SetElementIds(result)
