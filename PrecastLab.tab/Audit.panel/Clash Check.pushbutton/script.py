# -*- coding: utf-8 -*-
__title__ = "Clash\nCheck"
__doc__ = ("Finds clashes between two sets of elements that you define yourself: by category, "
           "family name, type name, a parameter rule or a view filter. Set B can come from a "
           "linked model. Read only: it does not change the model (Section Box makes one 3D view).")

# Shared PrecastLab helpers live in PrecastLab.tab/lib.
# These lines find that folder, so the script also works before pyRevit is reloaded.
import os
import sys
_folder = os.path.dirname(os.path.abspath(__file__))
for _step in range(6):
    if os.path.isdir(os.path.join(_folder, "lib")):
        break
    _folder = os.path.dirname(_folder)
if os.path.join(_folder, "lib") not in sys.path:
    sys.path.append(os.path.join(_folder, "lib"))

import clr
import json
import math
import time
from datetime import datetime

clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System.Collections.Generic import List
from System.Windows import MessageBox
from System.Windows.Input import Key
from System.Windows.Markup import XamlReader

from Autodesk.Revit.DB import (
    BooleanOperationsType,
    BooleanOperationsUtils,
    BoundingBoxXYZ,
    BuiltInCategory,
    CategoryType,
    Element,
    ElementId,
    ElementIntersectsSolidFilter,
    ElementMulticategoryFilter,
    FamilyInstance,
    FilteredElementCollector,
    GeometryElement,
    GeometryInstance,
    ImportInstance,
    Options,
    ParameterFilterElement,
    Reference,
    RevitLinkInstance,
    Solid,
    SolidUtils,
    StorageType,
    UnitUtils,
    View,
    View3D,
    ViewDetailLevel,
    ViewFamily,
    ViewFamilyType,
    XYZ,
)
from pyrevit import revit, forms, script
from precastlab_report import (report_xaml, fill_report, fill_kpis, export_report,
                               collect_selected_ids, eid, fmt, is_nested)
from precastlab_theme import dark_xaml

doc = revit.doc
uidoc = revit.uidoc

# ------------------------------------------------------------------
# SETTINGS
# ------------------------------------------------------------------
TOOL = "Clash Check"
SECTION_VIEW_NAME = "PrecastLab Clash Check"   # 3D view made by the Section Box button
CLASH_VIEW_NAME = "3D CLASH"     # new view per click: "3D CLASH", then "3D CLASH 2", "3D CLASH 3" ...
SECTION_MARGIN_FT = 1.0          # space around the clashes in those views (1 ft = 305 mm)
BOX_SHRINK_FT = 0.5 / 304.8      # boxes overlapping less than 0.5 mm are not tested at all
DEFAULT_MIN_OVERLAP = 1.0        # in the unit shown in the window (in3 or cm3)
GRID_MIN_FT = 1.0                # cell size limits of the search grid
GRID_MAX_FT = 30.0
BIG_CELLS = 4000                 # an element covering more cells is tested against every element
PROGRESS_STEP = 5                # update the progress bar every N set A elements
MAX_ROWS = 200                   # rows shown per group in the window (the group box covers all)

# Categories that are never checked: no real solids, or they would double the results
SKIP_CATEGORIES = [
    BuiltInCategory.OST_Rooms, BuiltInCategory.OST_Areas, BuiltInCategory.OST_MEPSpaces,
    BuiltInCategory.OST_Lines, BuiltInCategory.OST_RvtLinks, BuiltInCategory.OST_Cameras,
    BuiltInCategory.OST_Levels, BuiltInCategory.OST_Grids, BuiltInCategory.OST_IOSModelGroups,
    BuiltInCategory.OST_Assemblies, BuiltInCategory.OST_SectionBox,
]

ANY_CATEGORY = "Any category"
NO_FILTER = "None"
THIS_MODEL = "This model"
OPERATORS = ["equals", "does not equal", "contains", "does not contain",
             "has a value", "is empty", "greater than", "less than"]
NO_VALUE_OPS = ("has a value", "is empty")

CM3_PER_FT3 = 28316.846592
IN3_PER_FT3 = 1728.0


def _skip_ids():
    out = set()
    for bic in SKIP_CATEGORIES:
        try:
            out.add(int(bic))
        except Exception:
            pass
    return out


SKIP_IDS = _skip_ids()


# ------------------------------------------------------------------
# UNITS
# ------------------------------------------------------------------
def uses_imperial(d):
    # True when lengths are shown in feet or inches in this project
    try:
        from Autodesk.Revit.DB import SpecTypeId
        uid = d.GetUnits().GetFormatOptions(SpecTypeId.Length).GetUnitTypeId().TypeId.lower()
        return ("feet" in uid) or ("inch" in uid)
    except Exception:
        pass
    try:
        from Autodesk.Revit.DB import UnitType
        shown = str(d.GetUnits().GetFormatOptions(UnitType.UT_Length).DisplayUnits)
        return ("FEET" in shown) or ("INCH" in shown)
    except Exception:
        return False


if uses_imperial(doc):
    VOL_UNIT, VOL_FACTOR = u"in\u00b3", IN3_PER_FT3
else:
    VOL_UNIT, VOL_FACTOR = u"cm\u00b3", CM3_PER_FT3


def vol_text(ft3):
    return u"{:,.2f} {}".format(ft3 * VOL_FACTOR, VOL_UNIT)


# ------------------------------------------------------------------
# WHAT THE WINDOW OFFERS: categories, linked models, view filters
# ------------------------------------------------------------------
def model_categories():
    # Name -> ElementId of every model category of this project. Built-in category ids
    # are the same in linked models, so the same id works there too.
    out = {}
    for cat in doc.Settings.Categories:
        try:
            if cat.CategoryType != CategoryType.Model or eid(cat.Id) in SKIP_IDS:
                continue
            out[cat.Name] = cat.Id
        except Exception:
            pass
    return out


def loaded_links():
    # [(key, name, link instance)] for every link that is loaded
    out = []
    for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
        try:
            if link.GetLinkDocument() is None:
                continue
            name = Element.Name.GetValue(doc.GetElement(link.GetTypeId()))
        except Exception:
            continue
        out.append(("link:{}".format(eid(link.Id)), "{}  (Id {})".format(name, eid(link.Id)), link))
    out.sort(key=lambda x: x[1].lower())
    return out


def view_filters():
    out = {}
    for f in FilteredElementCollector(doc).OfClass(ParameterFilterElement):
        try:
            out[Element.Name.GetValue(f)] = f
        except Exception:
            pass
    return out


CATEGORIES = model_categories()
LINKS = loaded_links()
FILTERS = view_filters()


def source_of(key):
    """(document, transform to this model, link instance or None) for a source key."""
    for k, name, link in LINKS:
        if k == key:
            return link.GetLinkDocument(), link.GetTotalTransform(), link
    return doc, None, None


def source_name(key):
    for k, name, link in LINKS:
        if k == key:
            return name
    return THIS_MODEL


# ------------------------------------------------------------------
# RULES: which elements belong to a set
# ------------------------------------------------------------------
def split_terms(text):
    """'PANEL, -CORBEL' -> (['panel'], ['corbel']). Commas mean 'or', a minus leaves out."""
    include, exclude = [], []
    for part in (text or "").split(","):
        term = part.strip().lower()
        if not term:
            continue
        if term.startswith("-") and len(term) > 1:
            exclude.append(term[1:].strip())
        else:
            include.append(term)
    return include, exclude


def text_matches(value, terms):
    include, exclude = terms
    value = (value or "").lower()
    if include and not any(t in value for t in include):
        return False
    return not any(t in value for t in exclude)


def family_type_names(el, d):
    # ("family name", "type name"). Works for loadable families and system families (walls ...).
    try:
        el_type = d.GetElement(el.GetTypeId())
    except Exception:
        el_type = None
    if el_type is None:
        return "", ""
    try:
        fam = el_type.FamilyName or ""
    except Exception:
        fam = ""
    try:
        typ = Element.Name.GetValue(el_type) or ""
    except Exception:
        typ = ""
    return fam, typ


def describe_el(el, d):
    fam, typ = family_type_names(el, d)
    if fam or typ:
        return "{}: {}".format(fam, typ)
    try:
        return el.Category.Name
    except Exception:
        return "Element"


def find_param(el, d, name):
    # The instance parameter, or else the type parameter of that name
    p = el.LookupParameter(name)
    if p is None:
        try:
            el_type = d.GetElement(el.GetTypeId())
            if el_type is not None:
                p = el_type.LookupParameter(name)
        except Exception:
            p = None
    return p


def param_text(p):
    if p is None:
        return ""
    try:
        if p.StorageType == StorageType.String:
            return p.AsString() or ""
        shown = p.AsValueString()
        if shown:
            return shown
        if p.StorageType == StorageType.Integer:
            return str(p.AsInteger())
        if p.StorageType == StorageType.Double:
            return str(p.AsDouble())
    except Exception:
        pass
    return ""


def param_number(p, d):
    # The value in the project's display units (lengths in feet in a feet-inch project)
    if p is None:
        return None
    if p.StorageType == StorageType.Integer:
        return float(p.AsInteger())
    if p.StorageType != StorageType.Double:
        try:
            return float(param_text(p))
        except Exception:
            return None
    raw = p.AsDouble()
    try:
        spec = p.Definition.GetDataType()
        return UnitUtils.ConvertFromInternalUnits(raw, d.GetUnits().GetFormatOptions(spec).GetUnitTypeId())
    except Exception:
        pass
    try:
        return UnitUtils.ConvertFromInternalUnits(raw, p.DisplayUnitType)
    except Exception:
        return raw


def to_number(text):
    try:
        return float((text or "").strip())
    except Exception:
        return None


def param_matches(el, d, name, op, value):
    p = find_param(el, d, name)
    shown = param_text(p).strip()
    want = (value or "").strip()
    if op == "has a value":
        return p is not None and shown != ""
    if op == "is empty":
        return p is None or shown == ""
    if op in ("greater than", "less than"):
        have, limit = param_number(p, d), to_number(want)
        if have is None or limit is None:
            return False
        return have > limit if op == "greater than" else have < limit
    equal = shown.lower() == want.lower()
    if not equal and p is not None:
        have, limit = param_number(p, d), to_number(want)
        if have is not None and limit is not None:
            equal = abs(have - limit) < 1e-6
    if op == "equals":
        return equal
    if op == "does not equal":
        return not equal
    if op == "contains":
        return want.lower() in shown.lower()
    if op == "does not contain":
        return want.lower() not in shown.lower()
    return True


def collect_set(rule):
    """The elements of one set. Returns a list of elements of the source document."""
    d, tf, link = source_of(rule["source"])
    if d is None:
        return []
    if rule.get("in_view") and link is None:
        col = FilteredElementCollector(doc, doc.ActiveView.Id)
    else:
        col = FilteredElementCollector(d)
    col = col.WhereElementIsNotElementType().WhereElementIsViewIndependent()

    cat_id = CATEGORIES.get(rule.get("category") or "")
    if cat_id is not None:
        col = col.OfCategoryId(cat_id)

    # View filters belong to this model, so they are only used on this model
    pfe = FILTERS.get(rule.get("view_filter") or "") if link is None else None
    if pfe is not None:
        cats = pfe.GetCategories()
        if cats.Count:
            col = col.WherePasses(ElementMulticategoryFilter(cats))
        try:
            rule_filter = pfe.GetElementFilter()
        except Exception:
            rule_filter = None      # categories only, or rules the API cannot read
        if rule_filter is not None:
            col = col.WherePasses(rule_filter)

    fam_terms = split_terms(rule.get("family"))
    typ_terms = split_terms(rule.get("type"))
    use_names = bool(fam_terms[0] or fam_terms[1] or typ_terms[0] or typ_terms[1])
    pname = (rule.get("param") or "").strip()

    out = []
    for el in col:
        try:
            cat = el.Category
            if cat is None or cat.CategoryType != CategoryType.Model or eid(cat.Id) in SKIP_IDS:
                continue
            if isinstance(el, ImportInstance):
                continue
            if not rule.get("nested") and is_nested(el):
                continue
            if use_names:
                fam, typ = family_type_names(el, d)
                if not text_matches(fam, fam_terms) or not text_matches(typ, typ_terms):
                    continue
            if pname and not param_matches(el, d, pname, rule.get("op"), rule.get("value")):
                continue
        except Exception:
            continue
        out.append(el)
    return out


def rule_text(rule):
    # One line that says what a set holds, for Run info and the export
    parts = [source_name(rule["source"]), rule.get("category") or ANY_CATEGORY.lower()]
    if (rule.get("family") or "").strip():
        parts.append("family name has '{}'".format(rule["family"].strip()))
    if (rule.get("type") or "").strip():
        parts.append("type name has '{}'".format(rule["type"].strip()))
    if (rule.get("param") or "").strip():
        line = "{} {}".format(rule["param"].strip(), rule.get("op"))
        if rule.get("op") not in NO_VALUE_OPS:
            line += " '{}'".format((rule.get("value") or "").strip())
        parts.append(line)
    linked = rule["source"] != "host"
    if rule.get("view_filter") and not linked:
        parts.append("view filter '{}'".format(rule["view_filter"]))
    if rule.get("in_view") and not linked:
        parts.append("visible in the active view")
    if rule.get("nested"):
        parts.append("nested families on their own")
    return ", ".join(parts)


# ------------------------------------------------------------------
# GEOMETRY: boxes and solids, all in the coordinates of this model
# ------------------------------------------------------------------
GEO_OPTIONS = Options()
GEO_OPTIONS.DetailLevel = ViewDetailLevel.Fine
GEO_OPTIONS.ComputeReferences = False
GEO_OPTIONS.IncludeNonVisibleObjects = False


def box_of_points(points):
    xs = [p.X for p in points]
    ys = [p.Y for p in points]
    zs = [p.Z for p in points]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def corners(lo, hi, tf):
    pts = []
    for x in (lo.X, hi.X):
        for y in (lo.Y, hi.Y):
            for z in (lo.Z, hi.Z):
                p = XYZ(x, y, z)
                pts.append(tf.OfPoint(p) if tf is not None else p)
    return pts


def join_boxes(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return (min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2]),
            max(a[3], b[3]), max(a[4], b[4]), max(a[5], b[5]))


def boxes_overlap(a, b, shrink):
    return (a[0] < b[3] - shrink and b[0] < a[3] - shrink and
            a[1] < b[4] - shrink and b[1] < a[4] - shrink and
            a[2] < b[5] - shrink and b[2] < a[5] - shrink)


def sub_elements(el, d):
    # Shared nested families inside a family instance (all levels down)
    out = []
    if not isinstance(el, FamilyInstance):
        return out
    try:
        ids = el.GetSubComponentIds()
    except Exception:
        return out
    for i in ids:
        sub = d.GetElement(i)
        if sub is not None:
            out.append(sub)
            out.extend(sub_elements(sub, d))
    return out


def element_box(el, d, tf, with_subs):
    box = None
    owners = [el] + (sub_elements(el, d) if with_subs else [])
    for owner in owners:
        try:
            bb = owner.get_BoundingBox(None)
        except Exception:
            bb = None
        if bb is None:
            continue
        box = join_boxes(box, box_of_points(corners(bb.Min, bb.Max, tf)))
    return box


def walk_solids(geo, out):
    if geo is None:
        return
    for obj in geo:
        if isinstance(obj, Solid):
            try:
                if obj.Volume > 1e-9:
                    out.append(obj)
            except Exception:
                pass
        elif isinstance(obj, GeometryInstance):
            walk_solids(obj.GetInstanceGeometry(), out)
        elif isinstance(obj, GeometryElement):
            walk_solids(obj, out)


def solid_box(solid):
    bb = solid.GetBoundingBox()
    return box_of_points(corners(bb.Min, bb.Max, bb.Transform))


def load_solids(item):
    """Fills item["solids"] once: [(solid, box, owner element)], moved into this model."""
    if item["solids"] is not None:
        return item["solids"]
    owners = [item["el"]] + (sub_elements(item["el"], item["doc"]) if item["subs"] else [])
    tf = item["tf"]
    solids = []
    for owner in owners:
        found = []
        try:
            walk_solids(owner.get_Geometry(GEO_OPTIONS), found)
        except Exception:
            continue
        for s in found:
            try:
                if tf is not None:
                    s = SolidUtils.CreateTransformed(s, tf)
                solids.append((s, solid_box(s), owner))
            except Exception:
                pass
    item["solids"] = solids
    return solids


def make_items(elements, rule):
    d, tf, link = source_of(rule["source"])
    if tf is not None and tf.IsIdentity:
        tf = None
    with_subs = not rule.get("nested")
    items = []
    for el in elements:
        items.append({"el": el, "doc": d, "tf": tf, "link": link, "subs": with_subs,
                      "box": element_box(el, d, tf, with_subs), "solids": None})
    return items


# ------------------------------------------------------------------
# SEARCH GRID: set B boxes sorted into cubes, so each A element only meets its neighbours
# ------------------------------------------------------------------
def cell_range(box, cell):
    return [(int(math.floor(box[k] / cell)), int(math.floor(box[k + 3] / cell))) for k in range(3)]


def cell_count(ranges):
    n = 1
    for lo, hi in ranges:
        n *= (hi - lo + 1)
    return n


def build_grid(items):
    sizes = sorted(max(it["box"][3] - it["box"][0], it["box"][4] - it["box"][1],
                       it["box"][5] - it["box"][2]) for it in items if it["box"] is not None)
    cell = sizes[len(sizes) // 2] if sizes else GRID_MAX_FT
    cell = max(GRID_MIN_FT, min(GRID_MAX_FT, cell))
    grid = {}
    big = []
    for index, it in enumerate(items):
        if it["box"] is None:
            continue
        ranges = cell_range(it["box"], cell)
        if cell_count(ranges) > BIG_CELLS:
            big.append(index)
            continue
        (x0, x1), (y0, y1), (z0, z1) = ranges
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    grid.setdefault((x, y, z), []).append(index)
    return cell, grid, big


def neighbours(box, cell, grid, big, count):
    ranges = cell_range(box, cell)
    if cell_count(ranges) > BIG_CELLS:
        return range(count)
    found = set(big)
    (x0, x1), (y0, y1), (z0, z1) = ranges
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            for z in range(z0, z1 + 1):
                found.update(grid.get((x, y, z), ()))
    return sorted(found)


# ------------------------------------------------------------------
# THE CHECK
# ------------------------------------------------------------------
def parent_ids(el):
    out = set()
    current = el
    for _step in range(10):
        if isinstance(current, FamilyInstance) and current.SuperComponent is not None:
            current = current.SuperComponent
            out.add(eid(current.Id))
        else:
            break
    return out


def same_or_nested(a_el, b_el):
    # The same element, or one is nested inside the other: always touching, never a clash
    ia, ib = eid(a_el.Id), eid(b_el.Id)
    return ia == ib or ia in parent_ids(b_el) or ib in parent_ids(a_el)


def overlap(a, b):
    """Overlap volume (ft3) of two items, and True if Revit could not work out a solid pair
    that does touch (the volume of that pair is then unknown)."""
    total = 0.0
    failed = False
    for sa, box_a, owner_a in a["solids"]:
        for sb, box_b, owner_b in b["solids"]:
            if not boxes_overlap(box_a, box_b, 0.0):
                continue
            try:
                result = BooleanOperationsUtils.ExecuteBooleanOperation(
                    sa, sb, BooleanOperationsType.Intersect)
                if result is not None:
                    total += result.Volume
            except Exception:
                # Boolean failed (thin or complex shapes). Ask Revit's own clash filter instead.
                try:
                    if ElementIntersectsSolidFilter(sb).PassesFilter(owner_a):
                        failed = True
                except Exception:
                    failed = True
    return total, failed


def run_check(rules, settings):
    started = time.time()
    rule_a, rule_b = rules["a"], rules["b"]
    items_a = make_items(collect_set(rule_a), rule_a)
    items_b = make_items(collect_set(rule_b), rule_b)
    both_here = rule_b["source"] == "host"
    min_ft3 = settings["min_overlap"] / VOL_FACTOR
    same_name = (settings.get("same_param") or "").strip()

    cell, grid, big = build_grid(items_b)
    clashes = []
    unknown = []
    small = 0
    same_skipped = 0
    tested = 0
    seen = set()
    cancelled = False

    with forms.ProgressBar(title="Clash Check... ({value} of {max_value} set A elements)",
                           cancellable=True) as pb:
        for ia, a in enumerate(items_a):
            if pb.cancelled:
                cancelled = True
                break
            if ia % PROGRESS_STEP == 0:
                pb.update_progress(ia, len(items_a))
            if a["box"] is None:
                continue
            for jb in neighbours(a["box"], cell, grid, big, len(items_b)):
                b = items_b[jb]
                if b["box"] is None or not boxes_overlap(a["box"], b["box"], BOX_SHRINK_FT):
                    continue
                if both_here:
                    pair = (min(eid(a["el"].Id), eid(b["el"].Id)), max(eid(a["el"].Id), eid(b["el"].Id)))
                    if pair in seen:
                        continue
                    seen.add(pair)
                    if same_or_nested(a["el"], b["el"]):
                        continue
                if same_name:
                    va = param_text(find_param(a["el"], a["doc"], same_name)).strip()
                    vb = param_text(find_param(b["el"], b["doc"], same_name)).strip()
                    if va and va == vb:
                        same_skipped += 1
                        continue
                if not load_solids(a):
                    break           # nothing solid in this A element: go to the next one
                if not load_solids(b):
                    continue
                tested += 1
                volume, failed = overlap(a, b)
                if volume >= min_ft3:
                    clashes.append({"a": a, "b": b, "vol": volume, "unknown": False})
                elif failed:
                    unknown.append({"a": a, "b": b, "vol": volume, "unknown": True})
                elif volume > 0:
                    small += 1
        else:
            pb.update_progress(len(items_a), len(items_a))

    # Elements without any solid (no box at all, or solids looked at and none found)
    no_solid_a = [it for it in items_a if it["box"] is None or it["solids"] == []]
    no_solid_b = [it for it in items_b if it["box"] is None or it["solids"] == []]
    return {"rules": rules, "settings": settings, "items_a": items_a, "items_b": items_b,
            "clashes": clashes, "unknown": unknown, "small": small, "same_skipped": same_skipped,
            "tested": tested, "cancelled": cancelled, "seconds": time.time() - started,
            "no_solid_a": no_solid_a, "no_solid_b": no_solid_b, "cell": cell}


# ------------------------------------------------------------------
# REPORT DATA for the shared report window
# ------------------------------------------------------------------
def item_label(item):
    text = "Id {}  {}".format(eid(item["el"].Id), describe_el(item["el"], item["doc"]))
    if item["link"] is not None:
        text += "  [link]"
    return text


def pair_label(p):
    volume = "volume unknown" if p["unknown"] else vol_text(p["vol"])
    return u"{}   vs   {}   ({})".format(item_label(p["a"]), item_label(p["b"]), volume)


def group_name(item):
    fam, typ = family_type_names(item["el"], item["doc"])
    if fam:
        return fam
    try:
        return item["el"].Category.Name
    except Exception:
        return "Element"


def build_report(result):
    rules, settings = result["rules"], result["settings"]
    clashes, unknown = result["clashes"], result["unknown"]

    # Clashes grouped by "family A vs family B", biggest group first, biggest overlap first
    by_pair = {}
    for p in clashes:
        by_pair.setdefault("{}   vs   {}".format(group_name(p["a"]), group_name(p["b"])), []).append(p)
    ordered = sorted(by_pair.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))

    groups = []
    group_pairs = []        # the clash pairs behind each group row, None for plain element groups
    for title, pairs in ordered:
        pairs.sort(key=lambda p: -p["vol"])
        groups.append((title, [p["a"]["el"] for p in pairs], [pair_label(p) for p in pairs]))
        group_pairs.append(pairs)
    if unknown:
        groups.append(("Overlap volume unknown: Revit could not intersect the solids, please review",
                       [p["a"]["el"] for p in unknown], [pair_label(p) for p in unknown]))
        group_pairs.append(unknown)
    # Only elements of this model can be listed (a link element id means nothing here)
    for title, items in (("Set A: no solid geometry, not checked", result["no_solid_a"]),
                         ("Set B: no solid geometry, not checked", result["no_solid_b"])):
        items = [it for it in items if it["link"] is None]
        if items:
            groups.append((title, [it["el"] for it in items], [item_label(it) for it in items]))
            group_pairs.append(None)

    n_found = len(clashes) + len(unknown)
    if n_found:
        clash_note = "See list" if not unknown else "See list, {} with unknown volume".format(fmt(len(unknown)))
    else:
        clash_note = "None"

    def set_note(items, no_solid, rule):
        if not items:
            return "Nothing matches the rules", True
        linked_missing = len([it for it in no_solid if it["link"] is not None])
        if linked_missing:
            return "{} in the link have no solids".format(fmt(linked_missing)), False
        return source_name(rule["source"]), False

    note_a, bad_a = set_note(result["items_a"], result["no_solid_a"], rules["a"])
    note_b, bad_b = set_note(result["items_b"], result["no_solid_b"], rules["b"])
    kpis = [
        ("Clashes", n_found, clash_note, n_found > 0),
        ("Set A elements", len(result["items_a"]), note_a, bad_a),
        ("Set B elements", len(result["items_b"]), note_b, bad_b),
        ("Small overlaps ignored", result["small"],
         u"Under {}".format(vol_text(settings["min_overlap"] / VOL_FACTOR)) if result["small"] else "None",
         False),
    ]
    same_name = (settings.get("same_param") or "").strip()
    if same_name:
        kpis.append(("Same {} ignored".format(same_name), result["same_skipped"],
                     "Pairs not checked" if result["same_skipped"] else "None", False))
    if result["cancelled"]:
        kpis.append(("Run time", "{:,.1f} s".format(result["seconds"]),
                     "Stopped early, results so far only", True))
    else:
        kpis.append(("Run time", "{:,.1f} s".format(result["seconds"]),
                     "{} pairs tested".format(fmt(result["tested"])), False))

    info = [
        ("Scope", "{} vs {}".format(THIS_MODEL, source_name(rules["b"]["source"]))),
        ("Set A", rule_text(rules["a"])),
        ("Set B", rule_text(rules["b"])),
        ("Minimum overlap", vol_text(settings["min_overlap"] / VOL_FACTOR)),
        ("Same value", ("Pairs with the same {} are not checked".format(same_name)
                        if same_name else "Off")),
        ("Method", "Bounding boxes first, then the overlap volume of the solids "
                   "(Revit Boolean intersect). Touching faces are not clashes."),
        ("Nested families", "Checked as part of their parent, unless a set has "
                            "'Nested families as their own elements' ticked."),
        ("Last Run", datetime.now().strftime("%Y/%m/%d %H:%M")),
    ]
    data = {"info": info, "kpis": kpis, "groups": groups,
            "empty_text": "No clashes found."}
    return data, group_pairs


# ------------------------------------------------------------------
# SETUP WINDOW: set A, set B and the settings
# ------------------------------------------------------------------
def set_box_xaml(s):
    return """
                        <Border Background="#FFFFFF" BorderBrush="#ABADB3" BorderThickness="1" Padding="10">
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <Grid.RowDefinitions>
                                    <RowDefinition Height="Auto"/><RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/><RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/><RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/><RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                </Grid.RowDefinitions>
                                <TextBlock Grid.Row="0" Text="Source" Foreground="#606060" VerticalAlignment="Center"/>
                                <ComboBox Grid.Row="0" Grid.Column="1" x:Name="CmbSource@" Margin="0,3,0,3"/>
                                <TextBlock Grid.Row="1" Text="Category" Foreground="#606060" VerticalAlignment="Center"/>
                                <ComboBox Grid.Row="1" Grid.Column="1" x:Name="CmbCat@" Margin="0,3,0,3"/>
                                <TextBlock Grid.Row="2" Text="Family name has" Foreground="#606060" VerticalAlignment="Center"/>
                                <TextBox Grid.Row="2" Grid.Column="1" x:Name="TxtFam@" Margin="0,3,0,3" Padding="3,2,3,2"/>
                                <TextBlock Grid.Row="3" Text="Type name has" Foreground="#606060" VerticalAlignment="Center"/>
                                <TextBox Grid.Row="3" Grid.Column="1" x:Name="TxtType@" Margin="0,3,0,3" Padding="3,2,3,2"/>
                                <TextBlock Grid.Row="4" Text="Parameter" Foreground="#606060" VerticalAlignment="Center"/>
                                <TextBox Grid.Row="4" Grid.Column="1" x:Name="TxtParam@" Margin="0,3,0,3" Padding="3,2,3,2"/>
                                <TextBlock Grid.Row="5" Text="Parameter rule" Foreground="#606060" VerticalAlignment="Center"/>
                                <Grid Grid.Row="5" Grid.Column="1" Margin="0,3,0,3">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="140"/>
                                        <ColumnDefinition Width="6"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <ComboBox Grid.Column="0" x:Name="CmbOp@"/>
                                    <TextBox Grid.Column="2" x:Name="TxtValue@" Padding="3,2,3,2"/>
                                </Grid>
                                <TextBlock Grid.Row="6" Text="View filter" Foreground="#606060" VerticalAlignment="Center"/>
                                <ComboBox Grid.Row="6" Grid.Column="1" x:Name="CmbFilter@" Margin="0,3,0,3"/>
                                <CheckBox Grid.Row="7" Grid.ColumnSpan="2" x:Name="ChkView@" Margin="0,8,0,3"
                                          Content="Only elements visible in the active view"/>
                                <CheckBox Grid.Row="8" Grid.ColumnSpan="2" x:Name="ChkNested@" Margin="0,3,0,0"
                                          Content="Nested families as their own elements"/>
                            </Grid>
                        </Border>""".replace("@", s)


SETUP_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Clash Check" Width="1000" Height="760"
        MinWidth="820" MinHeight="560"
        WindowStartupLocation="CenterScreen" Background="#F0F0F0"
        FontFamily="Segoe UI" FontSize="12" ShowInTaskbar="False"
        ResizeMode="CanResize">
    <Window.Resources>
        <Style TargetType="Button">
            <Setter Property="Background" Value="#F0F0F0"/>
            <Setter Property="BorderBrush" Value="#ADADAD"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="16,4,16,4"/>
            <Setter Property="Margin" Value="6,0,0,0"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border x:Name="bd" Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="{TemplateBinding BorderThickness}">
                            <ContentPresenter HorizontalAlignment="Center"
                                              VerticalAlignment="Center"
                                              Margin="{TemplateBinding Padding}"/>
                        </Border>
                        <ControlTemplate.Triggers>
                            <Trigger Property="IsMouseOver" Value="True">
                                <Setter TargetName="bd" Property="Background" Value="#E5F1FB"/>
                                <Setter TargetName="bd" Property="BorderBrush" Value="#0078D7"/>
                            </Trigger>
                        </ControlTemplate.Triggers>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
    </Window.Resources>
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <ScrollViewer Grid.Row="0" VerticalScrollBarVisibility="Auto">
            <StackPanel Margin="0,0,6,0">
                <!-- Title line -->
                <DockPanel Margin="3,0,3,8">
                    <TextBlock x:Name="RunText" DockPanel.Dock="Right" Foreground="#606060"
                               VerticalAlignment="Bottom" Margin="12,0,0,0" Text="Not run yet"/>
                    <StackPanel>
                        <TextBlock Text="Clash Check" FontSize="18" FontWeight="SemiBold"/>
                        <TextBlock Foreground="#606060" Margin="0,2,0,0" TextWrapping="Wrap"
                                   Text="Pick the elements of set A and set B. Every element of set A is checked against every element of set B."/>
                    </StackPanel>
                </DockPanel>

                <!-- Live tiles: how many elements each set holds now -->
                <UniformGrid x:Name="KpiGrid" Rows="1" Margin="0,0,0,6"/>

                <Grid>
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="10"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>
                    <StackPanel Grid.Column="0" Margin="3,0,0,0">
                        <TextBlock Text="Set A" FontWeight="Bold" FontSize="13" Margin="0,8,0,2"/>
                        <TextBlock FontSize="11" Foreground="#606060" Margin="0,0,0,4" TextWrapping="Wrap"
                                   Text="Elements of this model. Empty boxes are not used."/>
@SETA@
                    </StackPanel>
                    <StackPanel Grid.Column="2" Margin="0,0,3,0">
                        <TextBlock Text="Set B" FontWeight="Bold" FontSize="13" Margin="0,8,0,2"/>
                        <TextBlock FontSize="11" Foreground="#606060" Margin="0,0,0,4" TextWrapping="Wrap"
                                   Text="Elements of this model or of a loaded link. View filter and active view work on this model only."/>
@SETB@
                    </StackPanel>
                </Grid>

                <TextBlock Text="Settings" FontWeight="Bold" FontSize="13" Margin="3,14,0,4"/>
                <Border Background="#FFFFFF" BorderBrush="#ABADB3" BorderThickness="1" Padding="10" Margin="3,0,3,0">
                    <Grid>
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="230"/>
                            <ColumnDefinition Width="140"/>
                            <ColumnDefinition Width="*"/>
                        </Grid.ColumnDefinitions>
                        <Grid.RowDefinitions>
                            <RowDefinition Height="Auto"/>
                            <RowDefinition Height="Auto"/>
                        </Grid.RowDefinitions>
                        <TextBlock Grid.Row="0" Text="Minimum overlap volume" Foreground="#606060" VerticalAlignment="Center"/>
                        <TextBox Grid.Row="0" Grid.Column="1" x:Name="TxtMinVol" Margin="0,3,0,3" Padding="3,2,3,2"/>
                        <TextBlock Grid.Row="0" Grid.Column="2" x:Name="TxtMinUnit" Foreground="#606060"
                                   VerticalAlignment="Center" Margin="8,0,0,0" TextWrapping="Wrap"/>
                        <TextBlock Grid.Row="1" Text="Ignore pairs with the same value of" Foreground="#606060" VerticalAlignment="Center"/>
                        <TextBox Grid.Row="1" Grid.Column="1" x:Name="TxtSame" Margin="0,3,0,3" Padding="3,2,3,2"/>
                        <TextBlock Grid.Row="1" Grid.Column="2" Foreground="#606060" VerticalAlignment="Center"
                                   Margin="8,0,0,0" TextWrapping="Wrap"
                                   Text="Parameter name, for example Mark. Leave empty to check every pair."/>
                    </Grid>
                </Border>

                <TextBlock Text="How to write the rules" FontWeight="Bold" FontSize="13" Margin="3,14,0,4"/>
                <Border Background="#FFFFFF" BorderBrush="#ABADB3" BorderThickness="1" Padding="10" Margin="3,0,3,0">
                    <StackPanel>
                        <TextBlock TextWrapping="Wrap" Margin="0,0,0,4"
                                   Text="Names: type part of the name, upper or lower case. Commas mean 'or', a minus leaves out: PANEL, SPANDREL, -CORBEL"/>
                        <TextBlock TextWrapping="Wrap" Margin="0,0,0,4"
                                   Text="Parameter: the instance parameter, or else the type parameter, of that name. Numbers are in the project units (feet for lengths in a feet and inch project). Yes/No values are Yes or No."/>
                        <TextBlock TextWrapping="Wrap"
                                   Text="Nested families: when not ticked, a family is checked with the shared families nested in it, and the nested ones are not listed on their own."/>
                    </StackPanel>
                </Border>
            </StackPanel>
        </ScrollViewer>

        <Grid Grid.Row="1" Margin="0,10,0,0">
            <StackPanel Orientation="Horizontal" HorizontalAlignment="Left">
                <Button x:Name="BtnReset" Content="Reset" Width="90" Margin="0"/>
            </StackPanel>
            <StackPanel Orientation="Horizontal" HorizontalAlignment="Right">
                <Button x:Name="BtnClose" Content="Close" Width="90"/>
                <Button x:Name="BtnRun" Content="Run Check" Width="110"/>
            </StackPanel>
        </Grid>
    </Grid>
</Window>
""".replace("@SETA@", set_box_xaml("A")).replace("@SETB@", set_box_xaml("B"))


def default_rule():
    return {"source": "host", "category": "", "family": "", "type": "", "param": "",
            "op": OPERATORS[0], "value": "", "view_filter": "", "in_view": False, "nested": False}


def default_rules():
    return {"a": default_rule(), "b": default_rule(),
            "settings": {"min_overlap": DEFAULT_MIN_OVERLAP, "same_param": ""}}


def load_saved():
    # The sets of the last run, saved in the pyRevit config of this button
    try:
        saved = json.loads(script.get_config().get_option("last_sets", "") or "{}")
    except Exception:
        saved = {}
    rules = default_rules()
    for key in ("a", "b", "settings"):
        if isinstance(saved.get(key), dict):
            rules[key].update(saved[key])
    rules["a"]["source"] = "host"
    if rules["b"]["source"] not in [k for k, n, l in LINKS]:
        rules["b"]["source"] = "host"
    return rules


def save_rules(rules):
    try:
        cfg = script.get_config()
        cfg.last_sets = json.dumps(rules)
        script.save_config()
    except Exception:
        pass


class SetupWindow(object):
    """The input window. show() returns the rules, or None when closed."""

    def __init__(self, rules):
        self.win = XamlReader.Parse(dark_xaml(SETUP_XAML))
        self.result = None
        self.loading = True
        self.ctl = {}
        for s in ("A", "B"):
            for name in ("CmbSource", "CmbCat", "TxtFam", "TxtType", "TxtParam", "CmbOp",
                         "TxtValue", "CmbFilter", "ChkView", "ChkNested"):
                self.ctl[name + s] = self.win.FindName(name + s)
        self.txt_min = self.win.FindName("TxtMinVol")
        self.txt_same = self.win.FindName("TxtSame")
        self.win.FindName("TxtMinUnit").Text = (
            u"{}  (smaller overlaps count as touching and are not listed)".format(VOL_UNIT))

        cat_names = [ANY_CATEGORY] + sorted(CATEGORIES.keys(), key=lambda n: n.lower())
        filter_names = [NO_FILTER] + sorted(FILTERS.keys(), key=lambda n: n.lower())
        for s in ("A", "B"):
            src = self.ctl["CmbSource" + s]
            src.Items.Add(THIS_MODEL)
            if s == "B":
                for key, name, link in LINKS:
                    src.Items.Add(name)
            for n in cat_names:
                self.ctl["CmbCat" + s].Items.Add(n)
            for op in OPERATORS:
                self.ctl["CmbOp" + s].Items.Add(op)
            for n in filter_names:
                self.ctl["CmbFilter" + s].Items.Add(n)
        self.ctl["CmbSourceA"].IsEnabled = False

        self.fill(rules)
        self.loading = False

        # Recount the sets whenever a rule changes
        for s in ("A", "B"):
            for name in ("CmbSource", "CmbCat", "CmbOp", "CmbFilter"):
                self.ctl[name + s].SelectionChanged += self.changed
            for name in ("TxtFam", "TxtType", "TxtParam", "TxtValue"):
                self.ctl[name + s].LostFocus += self.changed
                self.ctl[name + s].KeyDown += self.key_down
            for name in ("ChkView", "ChkNested"):
                self.ctl[name + s].Click += self.changed
        self.win.FindName("BtnRun").Click += self.run_click
        self.win.FindName("BtnClose").Click += self.close_click
        self.win.FindName("BtnReset").Click += self.reset_click
        self.update()

    # --- reading and writing the controls
    def fill(self, rules):
        self.loading = True
        for s, key in (("A", "a"), ("B", "b")):
            rule = rules[key]
            src_index = 0
            for index, (k, name, link) in enumerate(LINKS):
                if k == rule["source"]:
                    src_index = index + 1
            self.ctl["CmbSource" + s].SelectedIndex = src_index if s == "B" else 0
            cat = rule.get("category") or ANY_CATEGORY
            self.ctl["CmbCat" + s].SelectedItem = cat if cat in CATEGORIES else ANY_CATEGORY
            self.ctl["TxtFam" + s].Text = rule.get("family") or ""
            self.ctl["TxtType" + s].Text = rule.get("type") or ""
            self.ctl["TxtParam" + s].Text = rule.get("param") or ""
            op = rule.get("op") if rule.get("op") in OPERATORS else OPERATORS[0]
            self.ctl["CmbOp" + s].SelectedItem = op
            self.ctl["TxtValue" + s].Text = rule.get("value") or ""
            vf = rule.get("view_filter") or NO_FILTER
            self.ctl["CmbFilter" + s].SelectedItem = vf if vf in FILTERS else NO_FILTER
            self.ctl["ChkView" + s].IsChecked = bool(rule.get("in_view"))
            self.ctl["ChkNested" + s].IsChecked = bool(rule.get("nested"))
        settings = rules["settings"]
        self.txt_min.Text = "{:g}".format(float(settings.get("min_overlap", DEFAULT_MIN_OVERLAP)))
        self.txt_same.Text = settings.get("same_param") or ""
        self.loading = False

    def read_rule(self, s):
        index = self.ctl["CmbSource" + s].SelectedIndex
        source = LINKS[index - 1][0] if (s == "B" and index > 0) else "host"
        cat = self.ctl["CmbCat" + s].SelectedItem or ANY_CATEGORY
        vf = self.ctl["CmbFilter" + s].SelectedItem or NO_FILTER
        return {"source": source,
                "category": "" if cat == ANY_CATEGORY else cat,
                "family": self.ctl["TxtFam" + s].Text.strip(),
                "type": self.ctl["TxtType" + s].Text.strip(),
                "param": self.ctl["TxtParam" + s].Text.strip(),
                "op": self.ctl["CmbOp" + s].SelectedItem or OPERATORS[0],
                "value": self.ctl["TxtValue" + s].Text.strip(),
                "view_filter": "" if vf == NO_FILTER else vf,
                "in_view": bool(self.ctl["ChkView" + s].IsChecked),
                "nested": bool(self.ctl["ChkNested" + s].IsChecked)}

    def read_rules(self):
        return {"a": self.read_rule("A"), "b": self.read_rule("B"),
                "settings": {"min_overlap": to_number(self.txt_min.Text),
                             "same_param": self.txt_same.Text.strip()}}

    # --- live counts
    def update(self):
        for s in ("A", "B"):
            linked = s == "B" and self.ctl["CmbSourceB"].SelectedIndex > 0
            self.ctl["CmbFilter" + s].IsEnabled = not linked
            self.ctl["ChkView" + s].IsEnabled = not linked
            op = self.ctl["CmbOp" + s].SelectedItem
            self.ctl["TxtValue" + s].IsEnabled = op not in NO_VALUE_OPS
        rules = self.read_rules()
        kpis = []
        self.counts = {}
        for key, label in (("a", "Set A elements"), ("b", "Set B elements")):
            try:
                n = len(collect_set(rules[key]))
                note = source_name(rules[key]["source"])
                if n == 0:
                    note = "Nothing matches, change the rules"
            except Exception as err:
                n = 0
                note = "Rule error: " + str(err)
            self.counts[key] = n
            kpis.append((label, n, note, n == 0))
        fill_kpis(self.win, kpis)

    def changed(self, sender, args):
        if not self.loading:
            self.update()

    def key_down(self, sender, args):
        if args.Key == Key.Enter:
            self.update()

    # --- buttons
    def run_click(self, sender, args):
        self.update()
        rules = self.read_rules()
        if rules["settings"]["min_overlap"] is None or rules["settings"]["min_overlap"] < 0:
            MessageBox.Show(self.win, "Minimum overlap volume must be a number of 0 or more.", TOOL)
            return
        if not self.counts.get("a") or not self.counts.get("b"):
            MessageBox.Show(self.win, "Set A and set B both need at least one element.", TOOL)
            return
        for key in ("a", "b"):
            rule = rules[key]
            if (rule["param"] and rule["op"] in ("greater than", "less than")
                    and to_number(rule["value"]) is None):
                MessageBox.Show(self.win, "Set {}: 'greater than' and 'less than' need a number.".format(
                    key.upper()), TOOL)
                return
        self.result = rules
        self.win.Close()

    def close_click(self, sender, args):
        self.win.Close()

    def reset_click(self, sender, args):
        self.fill(default_rules())
        self.update()

    def show(self):
        if globals().get("PLAB_PREVIEW"):
            return None
        self.win.ShowDialog()
        return self.result


# ------------------------------------------------------------------
# REPORT WINDOW: the shared PrecastLab report, with Section Box and Edit Sets
# ------------------------------------------------------------------
REPORT_HINT = ("Each row is one clash: set A element vs set B element (overlap). Tick rows or a "
               "whole group, then Select in Revit or Section Box. 3D CLASH View makes a new 3D "
               "view with every clash, no ticks needed.")


def ticked(state):
    """(pairs, plain element ids) of the ticked rows."""
    pairs = []
    plain = []
    for index, ui in enumerate(state["groups_ui"]):
        group = state["group_pairs"][index]
        if group is None:
            plain.extend(collect_selected_ids([ui]))
            continue
        if ui["header_cb"].IsChecked:
            pairs.extend(group)
        else:
            for row, (cb, _id) in enumerate(ui["rows"]):
                if cb.IsChecked:
                    pairs.append(group[row])
    return pairs, plain


def show_report(state):
    """Shows the results. Returns 'edit', 'select', 'box', 'clash3d' or None."""
    win = XamlReader.Parse(report_xaml(TOOL, REPORT_HINT,
                                       extra_buttons=[("BtnBox", "Section Box", 110),
                                                      ("BtnClash3D", "3D CLASH View", 120),
                                                      ("BtnEdit", "Edit Sets", 90)]))
    state["action"] = None

    def fill():
        data, group_pairs = build_report(state["result"])
        state["data"] = data
        state["group_pairs"] = group_pairs
        state["groups_ui"] = fill_report(win, data, MAX_ROWS)

    fill()

    def on_close(sender, args):
        win.Close()

    def on_export(sender, args):
        export_report(win, state["data"], TOOL, "ClashCheck")

    def on_refresh(sender, args):
        state["result"] = run_check(state["rules"], state["rules"]["settings"])
        fill()

    def take(action):
        pairs, plain = ticked(state)
        if not pairs and not plain:
            MessageBox.Show(win, "Tick a group or at least one row first.", TOOL)
            return
        if action == "box" and not pairs:
            MessageBox.Show(win, "Section Box works on clash rows. Tick at least one clash.", TOOL)
            return
        state["pairs"] = pairs
        state["plain"] = plain
        state["action"] = action
        win.Close()

    def on_select(sender, args):
        take("select")

    def on_box(sender, args):
        take("box")

    def on_clash3d(sender, args):
        # Every clash of the report, ticked or not
        pairs = state["result"]["clashes"] + state["result"]["unknown"]
        if not pairs:
            MessageBox.Show(win, "There are no clashes to show.", TOOL)
            return
        state["pairs"] = pairs
        state["action"] = "clash3d"
        win.Close()

    def on_edit(sender, args):
        state["action"] = "edit"
        win.Close()

    win.FindName("BtnClash3D").Click += on_clash3d
    win.FindName("BtnClose").Click += on_close
    win.FindName("BtnExport").Click += on_export
    win.FindName("BtnRefresh").Click += on_refresh
    win.FindName("BtnSelect").Click += on_select
    win.FindName("BtnBox").Click += on_box
    win.FindName("BtnEdit").Click += on_edit
    if globals().get("PLAB_PREVIEW"):
        state["win"] = win
        return None
    win.ShowDialog()
    return state["action"]


# ------------------------------------------------------------------
# AFTER THE WINDOW CLOSES: select, or a 3D view boxed around the clashes
# ------------------------------------------------------------------
def select_pairs(pairs, plain):
    host_ids = {}
    link_refs = []
    for i in plain:
        host_ids[eid(i)] = i
    for p in pairs:
        for item in (p["a"], p["b"]):
            if item["link"] is None:
                host_ids[eid(item["el"].Id)] = item["el"].Id
            else:
                link_refs.append((item["el"], item["link"]))
    if link_refs:
        # Revit 2023 and newer can select elements inside a link
        try:
            refs = List[Reference]()
            for i in host_ids.values():
                refs.append(Reference(doc.GetElement(i)))
            for el, link in link_refs:
                refs.append(Reference(el).CreateLinkReference(link))
            uidoc.Selection.SetReferences(refs)
            return
        except Exception:
            pass
    uidoc.Selection.SetElementIds(List[ElementId](list(host_ids.values())))


def pairs_box(pairs):
    # One box around every element of the pairs, in this model's coordinates
    box = None
    for p in pairs:
        box = join_boxes(box, p["a"]["box"])
        box = join_boxes(box, p["b"]["box"])
    return box


def three_d_type():
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if t.ViewFamily == ViewFamily.ThreeDimensional:
            return t
    return None


def set_section_box(view, box):
    bb = BoundingBoxXYZ()
    m = SECTION_MARGIN_FT
    bb.Min = XYZ(box[0] - m, box[1] - m, box[2] - m)
    bb.Max = XYZ(box[3] + m, box[4] + m, box[5] + m)
    view.IsSectionBoxActive = True
    view.SetSectionBox(bb)


def free_view_name(base):
    # "3D CLASH" if no view has that name yet, else "3D CLASH 2", "3D CLASH 3" ...
    names = set()
    for v in FilteredElementCollector(doc).OfClass(View):
        try:
            names.add(Element.Name.GetValue(v))
        except Exception:
            pass
    if base not in names:
        return base
    n = 2
    while "{} {}".format(base, n) in names:
        n += 1
    return "{} {}".format(base, n)


def keep_visible(pairs):
    """Ids that must stay visible in the 3D CLASH view: the clash elements, the shared
    families nested in them (their geometry), the families, groups and assemblies they sit
    in (hiding those would hide the clash element too) and the links of set B."""
    keep = set()
    for p in pairs:
        for item in (p["a"], p["b"]):
            if item["link"] is not None:
                keep.add(eid(item["link"].Id))
                continue
            el = item["el"]
            for sub in sub_elements(el, doc):
                keep.add(eid(sub.Id))
            # The element itself and every family it is nested in
            owners = [el]
            while (isinstance(owners[-1], FamilyInstance) and owners[-1].SuperComponent is not None
                   and len(owners) < 10):
                owners.append(owners[-1].SuperComponent)
            for owner in owners:
                keep.add(eid(owner.Id))
                for attr in ("GroupId", "AssemblyInstanceId"):
                    try:
                        keep.add(eid(getattr(owner, attr)))
                    except Exception:
                        pass
    return keep


def clash_view(pairs):
    """Makes a new 3D view (3D CLASH, 3D CLASH 2 ...) that shows only the clash elements,
    with a section box around them. Everything else is hidden in that view only."""
    name = free_view_name(CLASH_VIEW_NAME)
    keep = keep_visible(pairs)
    box = pairs_box(pairs)
    vft = three_d_type()
    if vft is None:
        forms.alert("This project has no 3D view type.", title=TOOL)
        return None
    try:
        with revit.Transaction("Clash Check 3D CLASH view"):
            view = View3D.CreateIsometric(doc, vft.Id)
            Element.Name.SetValue(view, name)
            if box is not None:
                set_section_box(view, box)
            doc.Regenerate()
            # Hide every other element in this view (the section box frame stays)
            hide = List[ElementId]()
            for el in FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType():
                try:
                    if eid(el.Id) in keep:
                        continue
                    if el.Category is not None and eid(el.Category.Id) == int(BuiltInCategory.OST_SectionBox):
                        continue
                    if el.CanBeHidden(view):
                        hide.Add(el.Id)
                except Exception:
                    pass
            if hide.Count:
                view.HideElements(hide)
    except Exception as err:
        forms.alert("Could not make the 3D CLASH view:\n" + str(err), title=TOOL)
        return None
    return view


def section_box_view(pairs):
    box = pairs_box(pairs)
    if box is None:
        forms.alert("The ticked clashes have no size to box.", title=TOOL)
        return None
    view = None
    for v in FilteredElementCollector(doc).OfClass(View3D):
        try:
            if not v.IsTemplate and Element.Name.GetValue(v) == SECTION_VIEW_NAME:
                view = v
                break
        except Exception:
            pass
    try:
        with revit.Transaction("Clash Check section box"):
            if view is None:
                view = View3D.CreateIsometric(doc, three_d_type().Id)
                Element.Name.SetValue(view, SECTION_VIEW_NAME)
            set_section_box(view, box)
    except Exception as err:
        forms.alert("Could not make the section box view:\n" + str(err), title=TOOL)
        return None
    return view


# ------------------------------------------------------------------
# MAIN: setup window, check, report. Edit Sets goes back to the setup window.
# ------------------------------------------------------------------
if __name__ == "__main__" and not globals().get("PLAB_PREVIEW"):
    rules = load_saved()
    state = {"action": None}
    while True:
        rules = SetupWindow(rules).show()
        if rules is None:
            break
        save_rules(rules)
        state["rules"] = rules
        state["result"] = run_check(rules, rules["settings"])
        action = show_report(state)
        if action != "edit":
            break

    if state.get("action") == "select":
        select_pairs(state["pairs"], state["plain"])
    elif state.get("action") == "box":
        box_view = section_box_view(state["pairs"])
        if box_view is not None:
            uidoc.ActiveView = box_view
            select_pairs(state["pairs"], [])
    elif state.get("action") == "clash3d":
        new_view = clash_view(state["pairs"])
        if new_view is not None:
            uidoc.ActiveView = new_view
