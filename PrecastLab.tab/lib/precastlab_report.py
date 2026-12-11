# -*- coding: utf-8 -*-
"""Shared code for the PrecastLab report windows.

Used by the Take Off tools (Weight Updater, Volume Updater, Host Updater,
Host BOM), Size Check, Find Duplicate, Warped Copy, Warp Offset, Model Health
and Warp by Bay. It holds the window layout (XAML), the small text helpers and
the builders for summary tiles, tables, info rows and the "Elements to check" groups.

Report layout (top to bottom): title line (tool, scope, last run), one row of
summary tiles, optional full width tables, then two columns: the "Elements to
check" groups on the left and the "Run info" box on the right.

The data a script hands to fill_report():
    info    [(label, value)]   "Scope" and "Last Run" go to the title line, the rest to Run info
    kpis    [(label, value, note, needs attention)]   the summary tiles, 6 at most
    tables  [(title, hint, columns, rows)]   optional, see make_table()
    groups  [(title, elements)] or [(title, elements, row texts)]
Old scripts may still hand "cards" [(label, value, subs, red)] instead of "kpis".

A script makes this folder importable with the few lines under
"Shared PrecastLab helpers" at its top, then imports what it needs:

    from precastlab_report import report_xaml, fill_report, export_report

Runs under IronPython 2.7: no f-strings, no Python 3 syntax.
"""
import clr
from datetime import datetime

clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System.IO import File, Directory
from System.Text import UTF8Encoding
from System.Diagnostics import Process
from System.Windows.Markup import XamlReader
from System.Windows import (Thickness, FontWeights, VerticalAlignment, HorizontalAlignment,
                            TextWrapping, TextAlignment, MessageBox, GridLength, GridUnitType,
                            UIElement, Visibility)
from System.Windows.Controls import (Grid, ColumnDefinition, RowDefinition, TextBlock, Border,
                                     DockPanel, Dock, StackPanel, CheckBox, Expander,
                                     Orientation, Button)
from System.Windows.Media import BrushConverter
from Microsoft.Win32 import SaveFileDialog

from Autodesk.Revit.DB import Element, FamilyInstance

from precastlab_theme import dark_xaml, dark_hex

# ------------------------------------------------------------------
# XAML: the empty report window. The numbers and lists are filled in by Python.
# The @...@ markers are replaced by report_xaml().
# ------------------------------------------------------------------
DEFAULT_HINT = ("Open a group with the arrow. Tick the group box for the whole group, "
                "or tick single elements, then press Select in Revit.")

_XAML_TEMPLATE = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="@TITLE@" Width="1100" Height="820"
        MinWidth="800" MinHeight="560"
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
                <!-- Title line: tool name, scope, time of the run -->
                <DockPanel Margin="3,0,3,8">
                    <TextBlock x:Name="RunText" DockPanel.Dock="Right" Foreground="#606060"
                               VerticalAlignment="Bottom" Margin="12,0,0,0"/>
                    <StackPanel>
                        <TextBlock Text="@TITLE@" FontSize="18" FontWeight="SemiBold"/>
                        <TextBlock x:Name="ScopeText" Foreground="#606060" Margin="0,2,0,0"
                                   TextWrapping="Wrap"/>
                    </StackPanel>
                </DockPanel>

                <!-- Summary tiles: the few numbers to look at first -->
                <UniformGrid x:Name="KpiGrid" Rows="1" Margin="0,0,0,6"/>

                <!-- Optional full width tables (one row per type, for example) -->
                <StackPanel x:Name="TablePanel" Margin="3,0,3,0"/>

                <Grid>
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="2*"/>
                        <ColumnDefinition Width="10"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>

                    <!-- Left: the lists of elements to look at -->
                    <StackPanel Grid.Column="0" Margin="3,0,0,0">
                        <TextBlock x:Name="ListHead" Text="Elements to check" FontWeight="Bold" FontSize="13" Margin="0,8,0,2"/>
                        <TextBlock Text="@HINT@" FontSize="11"
                                   Foreground="#606060" Margin="0,0,0,4" TextWrapping="Wrap"/>
                        <Border Background="#FFFFFF" BorderBrush="#ABADB3" BorderThickness="1">
                            <StackPanel x:Name="ListPanel"/>
                        </Border>
                        <!-- Optional: what was done (not problems), also selectable -->
                        <TextBlock x:Name="ResultHead" Text="Results" FontWeight="Bold" FontSize="13"
                                   Margin="0,14,0,4" Visibility="Collapsed"/>
                        <Border x:Name="ResultBox" Background="#FFFFFF" BorderBrush="#ABADB3"
                                BorderThickness="1" Visibility="Collapsed">
                            <StackPanel x:Name="ResultPanel"/>
                        </Border>
                    </StackPanel>

                    <!-- Right: how the tool works (settings, formula, rules) -->
                    <StackPanel Grid.Column="2" Margin="0,0,3,0">
                        <TextBlock Text="Run info" FontWeight="Bold" FontSize="13" Margin="0,8,0,4"/>
                        <Border Background="#FFFFFF" BorderBrush="#ABADB3" BorderThickness="1" Padding="10">
                            <Border x:Name="InfoBox"/>
                        </Border>
                    </StackPanel>
                </Grid>
            </StackPanel>
        </ScrollViewer>

        <Grid Grid.Row="1" Margin="0,10,0,0">
            <StackPanel Orientation="Horizontal" HorizontalAlignment="Left">
                <Button x:Name="BtnSelect" Content="Select in Revit" Width="120" Margin="0"/>
@EXTRA@            </StackPanel>
            <StackPanel Orientation="Horizontal" HorizontalAlignment="Right">
                <Button x:Name="BtnClose" Content="Close" Width="90"/>
                <Button x:Name="BtnExport" Content="Export" Width="90"/>
                <Button x:Name="BtnRefresh" Content="Refresh" Width="90"/>
            </StackPanel>
        </Grid>
    </Grid>
</Window>
"""


def report_xaml(title, hint=DEFAULT_HINT, extra_buttons=()):
    """The report window layout as a XAML string.

    title          the window title
    hint           the grey line under "Elements to check"
    extra_buttons  more buttons next to "Select in Revit", as (name, text, width)
    """
    extra = ""
    for name, text, width in extra_buttons:
        extra += '                <Button x:Name="{}" Content="{}" Width="{}"/>\n'.format(
            name, text, width)
    return dark_xaml(_XAML_TEMPLATE
                     .replace("@TITLE@", title)
                     .replace("@HINT@", hint)
                     .replace("@EXTRA@", extra))


# ------------------------------------------------------------------
# SMALL HELPERS
# ------------------------------------------------------------------
CONVERTER = BrushConverter()


def brush(hex_color):
    # Colours are written light in the code; the theme file turns them dark
    return CONVERTER.ConvertFromString(dark_hex(hex_color))


def fmt(n):
    return "{:,}".format(n)


def txt(x):
    # Strings stay as they are, numbers get thousand separators
    return x if hasattr(x, "upper") else fmt(x)


def eid(x):
    # Works in Revit 2022 (IntegerValue) and Revit 2024 or newer (Value)
    try:
        return x.Value
    except AttributeError:
        return x.IntegerValue


def is_nested(element):
    return isinstance(element, FamilyInstance) and element.SuperComponent is not None


def describe(el):
    # Symbol.Name does not work in IronPython, so the type name is read through Element.Name
    try:
        return "{}: {}".format(el.Symbol.Family.Name, Element.Name.GetValue(el.Symbol))
    except Exception:
        try:
            return el.Name
        except Exception:
            return "Element"


def num(value, unit):
    # A number with thousand separators, 2 decimal places and the unit at the back: "1,234.50 CY"
    return "{:,.2f} {}".format(value, unit)


# ------------------------------------------------------------------
# SCOPE: which elements an updater works on. Asked once, before the update starts.
# ------------------------------------------------------------------
SCOPE_PROJECT = "All in project"
SCOPE_VIEW = "All visible in view"
SCOPE_SELECTION = "Active selection"


def ask_scope(title, verb="update"):
    """Asks which elements to update (or check: verb="check").
    Returns a scope dictionary, or None if the user cancels.

    The dictionary holds:
        kind   one of SCOPE_PROJECT, SCOPE_VIEW, SCOPE_SELECTION
        ids    list of ElementId, or None for the whole project
        keys   the same ids as a set of numbers for fast lookups, or None for the whole project
        text   one line for the "Scope" row of the report
    """
    from pyrevit import revit, forms
    from Autodesk.Revit.DB import FilteredElementCollector

    choice = forms.alert("Which elements should {} {}?".format(title, verb),
                         title=title,
                         options=[SCOPE_PROJECT, SCOPE_VIEW, SCOPE_SELECTION])
    if choice is None:
        return None

    if choice == SCOPE_PROJECT:
        return {"kind": choice, "ids": None, "keys": None, "text": "All in project"}

    doc = revit.doc
    if choice == SCOPE_VIEW:
        view = doc.ActiveView
        try:
            ids = list(FilteredElementCollector(doc, view.Id)
                       .WhereElementIsNotElementType()
                       .ToElementIds())
        except Exception:
            ids = []
        try:
            view_name = Element.Name.GetValue(view)
        except Exception:
            view_name = "active view"
        if not ids:
            forms.alert("No elements are visible in the active view.", title=title)
            return None
        text = "All visible in view: {} ({} elements)".format(view_name, fmt(len(ids)))
    else:
        ids = list(revit.uidoc.Selection.GetElementIds())
        if not ids:
            forms.alert("Nothing is selected. Select elements first, then run {} again.".format(title),
                        title=title)
            return None
        text = "Active selection ({} elements, nested parts included)".format(fmt(len(ids)))

    return {"kind": choice, "ids": ids, "keys": set(eid(i) for i in ids), "text": text}


def in_scope(element, scope):
    # True if the element, or a family it is nested in, belongs to the chosen scope.
    keys = scope["keys"]
    if keys is None:
        return True     # whole project
    current = element
    for _step in range(8):
        if eid(current.Id) in keys:
            return True
        if isinstance(current, FamilyInstance) and current.SuperComponent is not None:
            current = current.SuperComponent
        else:
            break
    return False


# ------------------------------------------------------------------
# UI BUILDERS: white cards, info rows and the collapsible lists.
# ------------------------------------------------------------------
def make_cell(label, value, subs, red):
    box = Border()
    box.Background = brush("#FFFFFF")
    box.BorderBrush = brush("#ABADB3")
    box.BorderThickness = Thickness(1)
    box.Margin = Thickness(3)
    box.Padding = Thickness(10, 10, 10, 10)
    box.MinHeight = 120

    stack = StackPanel()

    header = DockPanel()
    val = TextBlock()
    val.Text = txt(value)
    val.FontSize = 22
    val.FontWeight = FontWeights.SemiBold
    val.VerticalAlignment = VerticalAlignment.Center
    if red:
        val.Foreground = brush("#FF0000")
    DockPanel.SetDock(val, Dock.Right)
    lab = TextBlock()
    lab.Text = label
    lab.FontWeight = FontWeights.SemiBold
    lab.FontSize = 13
    lab.VerticalAlignment = VerticalAlignment.Center
    header.Children.Add(val)
    header.Children.Add(lab)
    stack.Children.Add(header)

    if subs:
        line = Border()
        line.Height = 1
        line.Background = brush("#DCDCDC")
        line.Margin = Thickness(0, 8, 0, 6)
        stack.Children.Add(line)

        for sub_label, sub_value in subs:
            row = DockPanel()
            row.Margin = Thickness(0, 2, 0, 2)
            sv = TextBlock()
            sv.Text = txt(sub_value)
            sv.FontSize = 11
            DockPanel.SetDock(sv, Dock.Right)
            sl = TextBlock()
            sl.Text = sub_label
            sl.FontSize = 11
            sl.Foreground = brush("#606060")
            sl.TextWrapping = TextWrapping.Wrap
            row.Children.Add(sv)
            row.Children.Add(sl)
            stack.Children.Add(row)

    box.Child = stack
    return box


def make_info_grid(rows, label_width=130):
    grid = Grid()
    c1 = ColumnDefinition()
    c1.Width = GridLength(label_width)
    c2 = ColumnDefinition()
    c2.Width = GridLength(1, GridUnitType.Star)
    grid.ColumnDefinitions.Add(c1)
    grid.ColumnDefinitions.Add(c2)

    for i, (label, value) in enumerate(rows):
        rd = RowDefinition()
        rd.Height = GridLength.Auto
        grid.RowDefinitions.Add(rd)

        lab = TextBlock()
        lab.Text = label
        lab.Foreground = brush("#606060")
        lab.Margin = Thickness(0, 2, 0, 2)
        Grid.SetRow(lab, i)
        Grid.SetColumn(lab, 0)

        val = TextBlock()
        val.Text = value if value else ""
        val.TextWrapping = TextWrapping.Wrap
        val.Margin = Thickness(0, 2, 0, 2)
        Grid.SetRow(val, i)
        Grid.SetColumn(val, 1)

        grid.Children.Add(lab)
        grid.Children.Add(val)
    return grid


def text_block(text, size=12, bold=False, color=None, right=False, wrap=False):
    # A TextBlock with the usual settings. color is a light colour (brush() makes it dark).
    tb = TextBlock()
    tb.Text = text
    tb.FontSize = size
    tb.VerticalAlignment = VerticalAlignment.Center
    if bold:
        tb.FontWeight = FontWeights.SemiBold
    if color:
        tb.Foreground = brush(color)
    if right:
        tb.TextAlignment = TextAlignment.Right
        tb.HorizontalAlignment = HorizontalAlignment.Right
    if wrap:
        tb.TextWrapping = TextWrapping.Wrap
    return tb


def make_kpi(label, value, note, bad):
    # One summary tile: small grey label, big number, one short note.
    # Something that needs attention gets red text AND words in the note, never colour alone.
    box = Border()
    box.Background = brush("#FFFFFF")
    box.BorderBrush = brush("#ABADB3")
    box.BorderThickness = Thickness(1)
    box.Margin = Thickness(3)
    box.Padding = Thickness(12, 8, 12, 10)
    stack = StackPanel()
    stack.Children.Add(text_block(label, 11, color="#606060", wrap=True))
    value_text = txt(value)
    # Long values ("1,234.56 CF") get a smaller font so they fit a narrow tile
    size = 26 if len(value_text) <= 8 else (20 if len(value_text) <= 12 else 16)
    big = text_block(value_text, size, bold=True, color="#FF0000" if bad else None)
    big.Margin = Thickness(0, 2, 0, 0)
    stack.Children.Add(big)
    if note:
        stack.Children.Add(text_block(note, 11, bold=bad, color="#FF0000" if bad else "#606060",
                                      wrap=True))
    box.Child = stack
    return box


def share_bar(pct, review):
    # A 100% bar: the filled part is the share (pct, 0 to 100). The number is printed next to it.
    pct = max(0, min(100, int(pct)))
    dock = DockPanel()
    number = text_block("{}%".format(pct), 11, color="#FF0000" if review else "#606060", right=True)
    number.Width = 44
    number.Margin = Thickness(6, 0, 0, 0)
    DockPanel.SetDock(number, Dock.Right)
    dock.Children.Add(number)

    track = Grid()
    track.Height = 8
    track.Background = brush("#E6E6E6")
    track.VerticalAlignment = VerticalAlignment.Center
    c1 = ColumnDefinition()
    c1.Width = GridLength(pct, GridUnitType.Star)
    c2 = ColumnDefinition()
    c2.Width = GridLength(100 - pct, GridUnitType.Star)
    track.ColumnDefinitions.Add(c1)
    track.ColumnDefinitions.Add(c2)
    fill = Border()
    fill.Background = brush("#FF0000" if review else "#8A8A8A")
    Grid.SetColumn(fill, 0)
    track.Children.Add(fill)
    dock.Children.Add(track)
    return dock


# Cell styles for make_table: a cell is a text or number, a (text, style) pair,
# bar(pct, review) for a share bar, or a ready WPF element.
CELL_STYLES = {
    "bad": ("#FF0000", True),       # needs attention: red and bold (always with a word or number)
    "bold": (None, True),
    "muted": ("#8A8A8A", False),    # nothing there, or not checked
    "grey": ("#606060", False),
}


def bar(pct, review=False):
    # A table cell drawn as a share bar (see share_bar). The export prints "42%".
    return {"bar": pct, "review": review}


def make_cell_element(cell, right):
    if isinstance(cell, UIElement):
        return cell
    if isinstance(cell, dict):
        return share_bar(cell["bar"], cell["review"])
    style = None
    if isinstance(cell, tuple):
        cell, style = cell
    color, bold = CELL_STYLES.get(style, (None, False))
    return text_block(txt(cell) if cell is not None else "", bold=bold, color=color, right=right)


def make_table(columns, rows):
    """A white bordered table with aligned columns.

    columns  [(header, width, align)]: width in pixels (number) or a share like "2*",
             align "left" or "right" (numbers go right)
    rows     a list of cells per row, or {"cells": [...], "muted": True} for a greyed out row
    """
    box = Border()
    box.Background = brush("#FFFFFF")
    box.BorderBrush = brush("#ABADB3")
    box.BorderThickness = Thickness(1)
    stack = StackPanel()
    box.Child = stack

    def add_row(cells, header=False, last=False, muted=False):
        row = Border()
        row.BorderBrush = brush("#DCDCDC")
        row.BorderThickness = Thickness(0, 0, 0, 0 if last else 1)
        row.Padding = Thickness(10, 5 if header else 6, 10, 5 if header else 6)
        grid = Grid()
        for i, (_name, width, align) in enumerate(columns):
            cd = ColumnDefinition()
            if hasattr(width, "upper"):
                cd.Width = GridLength(float(width[:-1] or 1), GridUnitType.Star)
            else:
                cd.Width = GridLength(width)
            grid.ColumnDefinitions.Add(cd)
            right = (align == "right")
            cell = cells[i] if i < len(cells) else ""
            if header:
                el = text_block(cell, 11, bold=True, color="#606060", right=right)
            else:
                if muted and not isinstance(cell, (tuple, dict, UIElement)):
                    cell = (cell, "muted")
                el = make_cell_element(cell, right)
            el.Margin = Thickness(0, 0, 14 if right else 10, 0)
            Grid.SetColumn(el, i)
            grid.Children.Add(el)
        row.Child = grid
        stack.Children.Add(row)

    add_row([c[0] for c in columns], header=True, last=not rows)
    for n, r in enumerate(rows):
        if isinstance(r, dict):
            add_row(r["cells"], last=(n == len(rows) - 1), muted=r.get("muted", False))
        else:
            add_row(r, last=(n == len(rows) - 1))
    return box


def cell_text(cell):
    # The plain text of a table cell, for the txt export
    if isinstance(cell, dict):
        return "{}%".format(int(cell["bar"]))
    if isinstance(cell, tuple):
        cell = cell[0]
    if isinstance(cell, UIElement):
        return ""
    return txt(cell) if cell is not None else ""


def group_parts(group):
    # A group is (title, elements) or (title, elements, labels).
    # labels is an optional list of row texts, one per element, used instead of describe().
    if len(group) > 2:
        return group[0], group[1], group[2]
    return group[0], group[1], None


def make_text_group(title, items, max_rows=200, labels=None, last=False):
    # A group of plain text rows, for tools that list files instead of Revit elements
    # (Family panel). Same look as make_group, without tick boxes: an arrow, the count
    # and the title. items are the things counted; labels (optional) are the row texts.
    box = Border()
    box.BorderBrush = brush("#DCDCDC")
    box.BorderThickness = Thickness(0, 0, 0, 0 if last else 1)
    box.Padding = Thickness(8, 6, 8, 6)

    exp = Expander()
    exp.IsExpanded = False
    header = StackPanel()
    header.Orientation = Orientation.Horizontal
    count = text_block(fmt(len(items)), bold=True, right=True)
    count.Width = 48
    count.Margin = Thickness(0, 0, 12, 0)
    header.Children.Add(count)
    header.Children.Add(text_block(title, wrap=True))

    body = StackPanel()
    body.Margin = Thickness(24, 6, 0, 2)
    for index, item in enumerate(items[:max_rows]):
        row = text_block(labels[index] if labels else str(item), wrap=True)
        row.Margin = Thickness(0, 2, 0, 4)
        body.Children.Add(row)
    if len(items) > max_rows:
        more = text_block("and {} more, use Save Report for the full list".format(
            fmt(len(items) - max_rows)), color="#606060")
        more.Margin = Thickness(0, 4, 0, 2)
        body.Children.Add(more)

    exp.Header = header
    exp.Content = body
    box.Child = exp
    return box


def make_group(title, elements, max_rows=200, labels=None, last=False):
    # One row of the "Elements to check" box: an arrow to open it, a group tick box,
    # the count in its own column (so the counts line up) and the title.
    # labels: optional row texts, one per element (default "Family: Type   Id 123")
    box = Border()
    box.BorderBrush = brush("#DCDCDC")
    box.BorderThickness = Thickness(0, 0, 0, 0 if last else 1)
    box.Padding = Thickness(8, 6, 8, 6)

    exp = Expander()
    exp.IsExpanded = False

    header = StackPanel()
    header.Orientation = Orientation.Horizontal
    header_cb = CheckBox()
    header_cb.VerticalAlignment = VerticalAlignment.Center
    header_cb.Margin = Thickness(0, 0, 4, 0)
    count = TextBlock()
    count.Text = fmt(len(elements))
    count.Width = 48
    count.FontWeight = FontWeights.SemiBold
    count.TextAlignment = TextAlignment.Right
    count.Margin = Thickness(0, 0, 12, 0)
    count.VerticalAlignment = VerticalAlignment.Center
    label = TextBlock()
    label.Text = title
    label.VerticalAlignment = VerticalAlignment.Center
    label.TextWrapping = TextWrapping.Wrap
    header.Children.Add(header_cb)
    header.Children.Add(count)
    header.Children.Add(label)

    body = StackPanel()
    body.Margin = Thickness(24, 6, 0, 2)
    row_boxes = []
    body.Children.Add(make_select_bar(header_cb, row_boxes))
    rows = []
    for index, el in enumerate(elements[:max_rows]):
        cb = CheckBox()
        if labels:
            cb.Content = labels[index]
        else:
            cb.Content = "{}   Id {}".format(describe(el), eid(el.Id))
        cb.Margin = Thickness(0, 2, 0, 2)
        body.Children.Add(cb)
        rows.append((cb, el.Id))
        row_boxes.append(cb)
    if len(elements) > max_rows:
        more = TextBlock()
        more.Text = "and {} more, tick the group box to include them".format(
            len(elements) - max_rows)
        more.Foreground = brush("#606060")
        more.Margin = Thickness(0, 4, 0, 2)
        body.Children.Add(more)

    exp.Header = header
    exp.Content = body
    box.Child = exp
    return box, {"header_cb": header_cb, "rows": rows, "all_ids": [e.Id for e in elements]}


def split_info(info):
    """Splits the info rows: "Scope" and "Last Run" go to the title line, the rest stays.
    Returns (scope text, last run text, other rows)."""
    scope = ""
    last_run = ""
    rest = []
    for label, value in info:
        if label == "Scope":
            scope = value or ""
        elif label == "Last Run":
            last_run = value or ""
        else:
            rest.append((label, value))
    return scope, last_run, rest


def report_kpis(data):
    """The summary tiles of a report. Old scripts give "cards": each card becomes a tile
    with its sub rows dropped (the groups list holds the details)."""
    if "kpis" in data:
        return data["kpis"]
    return [(label, value, "", red) for label, value, subs, red in data.get("cards", [])]


def fill_title(win, info, label_width=120):
    # Title line and Run info box. label_width: wider for long Run info labels.
    scope, last_run, rest = split_info(info)
    win.FindName("ScopeText").Text = ("Scope: " + scope) if scope else ""
    win.FindName("RunText").Text = ("Last run " + last_run) if last_run else ""
    win.FindName("InfoBox").Child = make_info_grid(rest, label_width)


def fill_kpis(win, kpis):
    grid = win.FindName("KpiGrid")
    grid.Children.Clear()
    # At least 3 columns, so one or two tiles do not stretch over the whole window
    grid.Columns = max(3, len(kpis))
    for label, value, note, bad in kpis:
        grid.Children.Add(make_kpi(label, value, note, bad))


def fill_tables(win, tables):
    # Optional full width tables under the tiles: (title, hint, columns, rows)
    panel = win.FindName("TablePanel")
    panel.Children.Clear()
    for title, hint, columns, rows in tables:
        head = TextBlock()
        head.Text = title
        head.FontWeight = FontWeights.Bold
        head.FontSize = 13
        head.Margin = Thickness(0, 8, 0, 2 if hint else 4)
        panel.Children.Add(head)
        if hint:
            h = TextBlock()
            h.Text = hint
            h.FontSize = 11
            h.Foreground = brush("#606060")
            h.TextWrapping = TextWrapping.Wrap
            h.Margin = Thickness(0, 0, 0, 4)
            panel.Children.Add(h)
        panel.Children.Add(make_table(columns, rows))


def fill_groups(panel, groups, max_rows=200, empty_text="Nothing to check.", text_rows=False):
    # The rows of the "Elements to check" box. Returns the group tick boxes.
    # text_rows=True: the groups hold plain text rows (files), see make_text_group.
    panel.Children.Clear()
    groups_ui = []
    if not groups:
        none_tb = TextBlock()
        none_tb.Text = empty_text
        none_tb.Foreground = brush("#606060")
        none_tb.Margin = Thickness(10, 8, 10, 8)
        panel.Children.Add(none_tb)
    for index, group in enumerate(groups):
        title, elements, labels = group_parts(group)
        last = (index == len(groups) - 1)
        if text_rows:
            panel.Children.Add(make_text_group(title, elements, max_rows, labels, last))
            continue
        box, ui = make_group(title, elements, max_rows, labels, last=last)
        panel.Children.Add(box)
        groups_ui.append(ui)
    return groups_ui


def fill_report(win, data, max_rows=200):
    """Fills the report window from data. Returns the list of group tick boxes,
    which collect_selected_ids() needs later.

    data["result_groups"] (optional) are lists of what was done, for example the copies
    made per family. They are shown under "Results", apart from the problems.

    Tools that list files instead of elements (Family panel) also set:
    data["list_title"]  heading instead of "Elements to check", for example "Files to check"
    data["text_rows"]   True: groups hold plain text rows, without tick boxes
    data["empty_text"]  shown when there is nothing to check"""
    fill_title(win, data["info"])
    fill_kpis(win, report_kpis(data))
    fill_tables(win, data.get("tables", []))
    head = win.FindName("ListHead")
    if head is not None:
        head.Text = data.get("list_title", "Elements to check")
    text_rows = data.get("text_rows", False)
    groups_ui = fill_groups(win.FindName("ListPanel"), data["groups"], max_rows,
                            data.get("empty_text", "Nothing to check."), text_rows)

    results = data.get("result_groups", [])
    shown = Visibility.Visible if results else Visibility.Collapsed
    win.FindName("ResultHead").Text = data.get("result_title", "Results")
    win.FindName("ResultHead").Visibility = shown
    win.FindName("ResultBox").Visibility = shown
    groups_ui += fill_groups(win.FindName("ResultPanel"), results, max_rows, text_rows=text_rows)
    return groups_ui


def make_select_bar(header_cb, row_boxes):
    """The "Select All" and "Select None" buttons at the top of one group.

    header_cb   the group tick box
    row_boxes   the list of element tick boxes, it can still be filled after this call
    """
    bar = StackPanel()
    bar.Orientation = Orientation.Horizontal
    bar.Margin = Thickness(0, 0, 0, 6)

    btn_all = Button()
    btn_all.Content = "Select All"
    btn_all.Padding = Thickness(10, 2, 10, 2)
    btn_all.Margin = Thickness(0)
    btn_none = Button()
    btn_none.Content = "Select None"
    btn_none.Padding = Thickness(10, 2, 10, 2)

    def set_all(checked):
        # Ticks or clears the group box and every element box of this group
        header_cb.IsChecked = checked
        for cb in row_boxes:
            cb.IsChecked = checked

    def on_all(sender, args):
        set_all(True)

    def on_none(sender, args):
        set_all(False)

    btn_all.Click += on_all
    btn_none.Click += on_none
    bar.Children.Add(btn_all)
    bar.Children.Add(btn_none)
    return bar


def collect_selected_ids(groups_ui):
    unique = {}
    for g in groups_ui:
        if g["header_cb"].IsChecked:
            for i in g["all_ids"]:
                unique[eid(i)] = i
        else:
            for cb, i in g["rows"]:
                if cb.IsChecked:
                    unique[eid(i)] = i
    return list(unique.values())


# ------------------------------------------------------------------
# EXPORT: writes everything to a txt file.
# ------------------------------------------------------------------
def report_lines(data, title):
    """The export text, one list item per line."""
    lines = [title,
             "Created: " + datetime.now().strftime("%Y/%m/%d %H:%M"),
             ""]

    lines.append("RUN INFO")
    for label, value in data["info"]:
        lines.append("{}: {}".format(label, value if value else ""))

    lines.append("")
    lines.append("SUMMARY")
    if "kpis" in data:
        for label, value, note, bad in data["kpis"]:
            line = "{}: {}".format(label, txt(value))
            if note:
                line += "   ({})".format(note)
            lines.append(line)
    else:
        for label, value, subs, red in data["cards"]:
            lines.append("{}: {}".format(label, txt(value)))
            for sub_label, sub_value in subs:
                lines.append("    {}: {}".format(sub_label, txt(sub_value)))

    for title, hint, columns, rows in data.get("tables", []):
        lines.append("")
        lines.append(title.upper())
        lines.append("    " + " | ".join(c[0] for c in columns))
        for r in rows:
            cells = r["cells"] if isinstance(r, dict) else r
            lines.append("    " + " | ".join(cell_text(c) for c in cells))

    sections = [(data.get("list_title", "Elements to check").upper(), data["groups"])]
    if data.get("result_groups"):
        sections.append((data.get("result_title", "Results").upper(), data["result_groups"]))
    for heading, groups in sections:
        lines.append("")
        lines.append(heading)
        if not groups:
            lines.append(data.get("empty_text", "Nothing to check."))
        for group in groups:
            group_title, elements, labels = group_parts(group)
            lines.append("")
            lines.append("{} ({})".format(group_title, fmt(len(elements))))
            for index, el in enumerate(elements):
                if labels:
                    # A label can hold several lines (a file and its log): indent each one
                    for part in labels[index].splitlines():
                        lines.append("    " + part)
                elif hasattr(el, "upper"):
                    lines.append("    " + el)
                else:
                    lines.append("    Id {}   {}".format(eid(el.Id), describe(el)))
    return lines


def export_report(win, data, title, file_prefix):
    """Asks where to save, then writes the report as UTF-8 text."""
    dlg = SaveFileDialog()
    dlg.Filter = "Text file (*.txt)|*.txt"
    dlg.FileName = file_prefix + "_" + datetime.now().strftime("%Y%m%d_%H%M")
    if not dlg.ShowDialog(win):
        return
    path = dlg.FileName

    File.WriteAllText(path, "\r\n".join(report_lines(data, title)), UTF8Encoding(False))
    MessageBox.Show(win, "Saved to:\n" + path, title)


# ------------------------------------------------------------------
# FILE TOOLS: the same report window for tools that work on files, not elements
# (Family Exporter, Batch Upgrader). "Select in Revit" becomes "Open Folder",
# "Export" becomes "Save Report" and there is no Refresh (it would run the batch again).
# ------------------------------------------------------------------
FILE_HINT = "Open a group with the arrow to see the files and what Revit said."


def open_folder(folder):
    """Shows a folder in Windows Explorer."""
    if folder and Directory.Exists(folder):
        Process.Start("explorer.exe", '"' + folder + '"')


def show_file_report(owner, title, data, folder, file_prefix, hint=FILE_HINT, show=True):
    """Builds and shows the results window of a file tool.

    data      as for fill_report, usually with list_title "Files to check" and text_rows True
    folder    the folder Open Folder shows
    show      False only builds the window (for a preview picture)
    """
    data.setdefault("list_title", "Files to check")
    data.setdefault("text_rows", True)
    win = XamlReader.Parse(report_xaml(title, hint))
    if owner is not None:
        win.Owner = owner
    fill_report(win, data)

    btn_open = win.FindName("BtnSelect")
    btn_open.Content = "Open Folder"
    btn_save = win.FindName("BtnExport")
    btn_save.Content = "Save Report"
    btn_save.Width = 110
    win.FindName("BtnRefresh").Visibility = Visibility.Collapsed

    def on_open(sender, args):
        open_folder(folder)

    def on_save(sender, args):
        export_report(win, data, title, file_prefix)

    def on_close(sender, args):
        win.Close()

    btn_open.Click += on_open
    btn_save.Click += on_save
    win.FindName("BtnClose").Click += on_close
    if show:
        win.ShowDialog()
    return win
