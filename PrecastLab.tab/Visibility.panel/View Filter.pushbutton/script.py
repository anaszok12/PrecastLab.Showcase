# -*- coding: utf-8 -*-
__title__ = "Copy\nFilters"
__doc__ = "Copy view filters (with overrides) from the active view to other views."

# Dark theme lives in PrecastLab.tab/lib. These lines find that folder,
# so the script also works before pyRevit is reloaded.
import os
import sys
_folder = os.path.dirname(os.path.abspath(__file__))
for _step in range(6):
    if os.path.isdir(os.path.join(_folder, "lib")):
        break
    _folder = os.path.dirname(_folder)
if os.path.join(_folder, "lib") not in sys.path:
    sys.path.append(os.path.join(_folder, "lib"))
from precastlab_theme import dark_xaml, dark_hex, dark_brush

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System.Windows import Thickness, Visibility
from System.Windows.Controls import CheckBox
from System.Windows.Media import BrushConverter

from Autodesk.Revit.DB import (
    FilteredElementCollector, View, ViewType, ElementId, BuiltInParameter,
    Transaction, SubTransaction
)
from pyrevit import revit, forms

doc = revit.doc
src_view = doc.ActiveView

ORANGE = BrushConverter().ConvertFromString(dark_hex("#C25E00"))
DARK = BrushConverter().ConvertFromString(dark_hex("#333333"))


# ---------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------
def id_val(eid):
    """Revit 2024 and later use .Value, older versions use .IntegerValue."""
    try:
        return eid.Value
    except AttributeError:
        return eid.IntegerValue


_FILTERS_PARAM_ID = []


def get_filters_param_id():
    """Finds the id of the V/G Filters template parameter. Returns None if not found."""
    if _FILTERS_PARAM_ID:
        return _FILTERS_PARAM_ID[0]

    found = None

    # Try the known spellings first
    for name in ("VIS_GRAPHICS_FILTERS", "VIS_GRAPHIC_FILTERS"):
        if hasattr(BuiltInParameter, name):
            found = id_val(ElementId(getattr(BuiltInParameter, name)))
            break

    # Fallback: search all parameter names that look like the Filters tab
    if found is None:
        for name in dir(BuiltInParameter):
            if name.startswith("VIS_GRAPHIC") and name.endswith("FILTERS"):
                found = id_val(ElementId(getattr(BuiltInParameter, name)))
                break

    _FILTERS_PARAM_ID.append(found)
    return found


def template_controls_filters(view):
    """Returns the template name if a view template controls the Filters tab, else None."""
    tid = view.ViewTemplateId
    if tid is None or tid == ElementId.InvalidElementId:
        return None
    tmpl = doc.GetElement(tid)
    if tmpl is None:
        return None
    filters_param = get_filters_param_id()
    if filters_param is None:
        return None
    for pid in tmpl.GetNonControlledTemplateParameterIds():
        if id_val(pid) == filters_param:
            return None
    return tmpl.Name


def get_source_filters(view):
    try:
        ids = view.GetOrderedFilters()
    except Exception:
        ids = view.GetFilters()
    result = []
    for fid in ids:
        el = doc.GetElement(fid)
        if el is not None:
            result.append((fid, el.Name))
    return result


def get_target_views():
    skip_names = ["Schedule", "DrawingSheet", "ProjectBrowser", "SystemBrowser",
                  "Internal", "Legend", "Report", "PanelSchedule", "ColumnSchedule",
                  "CostReport", "LoadsReport", "PresureLossReport", "Undefined"]
    skip_types = []
    for n in skip_names:
        if hasattr(ViewType, n):
            skip_types.append(getattr(ViewType, n))

    items = []
    for v in FilteredElementCollector(doc).OfClass(View):
        if v.Id == src_view.Id:
            continue
        if v.ViewType in skip_types:
            continue
        try:
            if not v.AreGraphicsOverridesAllowed():
                continue
        except Exception:
            continue
        if v.IsTemplate:
            label = "[Template]  {}".format(v.Name)
            locked = None
            sort_key = (1, "", v.Name.lower())
        else:
            label = "{}   ({})".format(v.Name, v.ViewType)
            locked = template_controls_filters(v)
            if locked:
                label += "   [template controls filters]"
            sort_key = (0, str(v.ViewType), v.Name.lower())
        items.append((sort_key, v, label, locked))
    items.sort(key=lambda x: x[0])
    return [(i[1], i[2], i[3]) for i in items]


# ---------------------------------------------------------------
# Dialog layout (flat and white)
# ---------------------------------------------------------------
XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Copy View Filters" Width="960" Height="740"
        MinWidth="760" MinHeight="560" ResizeMode="CanResize"
        WindowStartupLocation="CenterScreen" Background="White"
        FontFamily="Segoe UI" FontSize="12" Foreground="#333333">
    <Window.Resources>
        <Style x:Key="FlatBtn" TargetType="Button">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="Foreground" Value="#333333"/>
            <Setter Property="BorderBrush" Value="#BDBDBD"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="16,6"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border x:Name="bd" Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="{TemplateBinding BorderThickness}"
                                Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                        <ControlTemplate.Triggers>
                            <Trigger Property="IsMouseOver" Value="True">
                                <Setter TargetName="bd" Property="Opacity" Value="0.8"/>
                            </Trigger>
                            <Trigger Property="IsEnabled" Value="False">
                                <Setter TargetName="bd" Property="Opacity" Value="0.4"/>
                            </Trigger>
                        </ControlTemplate.Triggers>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <Style x:Key="PrimaryBtn" TargetType="Button" BasedOn="{StaticResource FlatBtn}">
            <Setter Property="Background" Value="#2B579A"/>
            <Setter Property="BorderBrush" Value="#2B579A"/>
            <Setter Property="Foreground" Value="White"/>
        </Style>
        <Style x:Key="SmallBtn" TargetType="Button" BasedOn="{StaticResource FlatBtn}">
            <Setter Property="Padding" Value="10,3"/>
            <Setter Property="Margin" Value="0,0,6,0"/>
        </Style>
    </Window.Resources>

    <Grid Margin="20">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <TextBlock Grid.Row="0" Text="Copy View Filters" FontSize="22" FontWeight="SemiBold"/>
        <TextBlock Grid.Row="1" x:Name="txt_source" Margin="0,6,0,14" Foreground="#666666"/>

        <Grid Grid.Row="2">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="16"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>

            <Border Grid.Column="0" BorderBrush="#D9D9D9" BorderThickness="1" Padding="12">
                <Grid>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="1. Filters in the source view" FontWeight="SemiBold" FontSize="14"/>
                    <TextBox Grid.Row="1" x:Name="txt_f_search" Margin="0,8,0,8" Padding="4"
                             BorderBrush="#BDBDBD" ToolTip="Type to search filters"/>
                    <StackPanel Grid.Row="2" Orientation="Horizontal" Margin="0,0,0,8">
                        <Button x:Name="btn_f_all" Content="Select all" Style="{StaticResource SmallBtn}"/>
                        <Button x:Name="btn_f_none" Content="Select none" Style="{StaticResource SmallBtn}"/>
                    </StackPanel>
                    <ScrollViewer Grid.Row="3" VerticalScrollBarVisibility="Auto">
                        <StackPanel x:Name="pnl_filters"/>
                    </ScrollViewer>
                </Grid>
            </Border>

            <Border Grid.Column="2" BorderBrush="#D9D9D9" BorderThickness="1" Padding="12">
                <Grid>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="2. Target views" FontWeight="SemiBold" FontSize="14"/>
                    <TextBox Grid.Row="1" x:Name="txt_v_search" Margin="0,8,0,8" Padding="4"
                             BorderBrush="#BDBDBD" ToolTip="Type to search views"/>
                    <StackPanel Grid.Row="2" Orientation="Horizontal" Margin="0,0,0,8">
                        <Button x:Name="btn_v_all" Content="Select all" Style="{StaticResource SmallBtn}"/>
                        <Button x:Name="btn_v_none" Content="Select none" Style="{StaticResource SmallBtn}"/>
                    </StackPanel>
                    <ScrollViewer Grid.Row="3" VerticalScrollBarVisibility="Auto">
                        <StackPanel x:Name="pnl_views"/>
                    </ScrollViewer>
                </Grid>
            </Border>
        </Grid>

        <Grid Grid.Row="3" Margin="0,14,0,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="Auto"/>
            </Grid.ColumnDefinitions>
            <TextBlock Grid.Column="0" x:Name="txt_status" VerticalAlignment="Center" Foreground="#666666"/>
            <StackPanel Grid.Column="1" Orientation="Horizontal">
                <Button x:Name="btn_close" Content="Close" Style="{StaticResource FlatBtn}" Margin="0,0,8,0"/>
                <Button x:Name="btn_copy" Content="Copy filters" Style="{StaticResource PrimaryBtn}"/>
            </StackPanel>
        </Grid>

        <TextBox Grid.Row="4" x:Name="txt_log" Height="140" IsReadOnly="True" TextWrapping="NoWrap"
                 VerticalScrollBarVisibility="Auto" HorizontalScrollBarVisibility="Auto"
                 FontFamily="Consolas" FontSize="11" Background="#FAFAFA"
                 BorderBrush="#D9D9D9" Padding="6"/>
    </Grid>
</Window>
"""


class CopyFiltersWindow(forms.WPFWindow):
    def __init__(self, filter_items, view_items):
        forms.WPFWindow.__init__(self, dark_xaml(XAML), literal_string=True)
        self.filter_boxes = []
        self.view_boxes = []

        self.txt_source.Text = "Source view: {}   (filters are copied from the active view)".format(src_view.Name)

        for fid, name in filter_items:
            self.add_box(self.pnl_filters, self.filter_boxes, name, fid, None)
        for v, label, locked in view_items:
            self.add_box(self.pnl_views, self.view_boxes, label, v, locked)

        self.txt_f_search.TextChanged += self.on_f_search
        self.txt_v_search.TextChanged += self.on_v_search
        self.btn_f_all.Click += lambda s, e: self.set_visible(self.filter_boxes, True)
        self.btn_f_none.Click += lambda s, e: self.set_visible(self.filter_boxes, False)
        self.btn_v_all.Click += lambda s, e: self.set_visible(self.view_boxes, True)
        self.btn_v_none.Click += lambda s, e: self.set_visible(self.view_boxes, False)
        self.btn_close.Click += lambda s, e: self.Close()
        self.btn_copy.Click += self.on_copy
        self.update_status()

    # ---- building the lists ----
    def add_box(self, panel, boxes, text, tag, locked):
        cb = CheckBox()
        cb.Content = text
        cb.Tag = tag
        cb.Margin = Thickness(2, 3, 2, 3)
        cb.Foreground = ORANGE if locked else DARK
        cb.Checked += self.on_change
        cb.Unchecked += self.on_change
        panel.Children.Add(cb)
        boxes.append(cb)

    # ---- search and select helpers ----
    def apply_search(self, boxes, text):
        text = (text or "").lower().strip()
        for cb in boxes:
            if text in str(cb.Content).lower():
                cb.Visibility = Visibility.Visible
            else:
                cb.Visibility = Visibility.Collapsed

    def on_f_search(self, sender, args):
        self.apply_search(self.filter_boxes, self.txt_f_search.Text)

    def on_v_search(self, sender, args):
        self.apply_search(self.view_boxes, self.txt_v_search.Text)

    def set_visible(self, boxes, state):
        for cb in boxes:
            if cb.Visibility == Visibility.Visible:
                cb.IsChecked = state

    def on_change(self, sender, args):
        self.update_status()

    def update_status(self):
        nf = len([c for c in self.filter_boxes if c.IsChecked])
        nv = len([c for c in self.view_boxes if c.IsChecked])
        self.txt_status.Text = "{} filter(s) and {} view(s) selected".format(nf, nv)

    def log(self, line):
        self.txt_log.AppendText(line + "\n")
        self.txt_log.ScrollToEnd()

    # ---- the actual copy ----
    def on_copy(self, sender, args):
        # keep source order so filter priority is preserved in the targets
        chosen_filters = [(cb.Tag, str(cb.Content)) for cb in self.filter_boxes if cb.IsChecked]
        chosen_views = [cb.Tag for cb in self.view_boxes if cb.IsChecked]

        if not chosen_filters or not chosen_views:
            forms.alert("Tick at least one filter and one target view.", title="Copy View Filters")
            return

        self.txt_log.Clear()
        added_total = 0
        views_done = 0
        warnings = 0

        t = Transaction(doc, "Copy View Filters")
        t.Start()
        try:
            for tv in chosen_views:
                tv_name = tv.Name

                locked = None
                if not tv.IsTemplate:
                    locked = template_controls_filters(tv)
                if locked:
                    self.log("WARN  {}: skipped, filters are controlled by view template '{}'".format(tv_name, locked))
                    warnings += 1
                    continue

                added_here = 0
                for fid, fname in chosen_filters:
                    if tv.IsFilterApplied(fid):
                        self.log("SKIP  {}: '{}' already applied".format(tv_name, fname))
                        continue

                    st = SubTransaction(doc)
                    st.Start()
                    try:
                        tv.AddFilter(fid)
                        tv.SetFilterVisibility(fid, src_view.GetFilterVisibility(fid))
                        tv.SetFilterOverrides(fid, src_view.GetFilterOverrides(fid))
                        try:
                            tv.SetIsFilterEnabled(fid, src_view.GetIsFilterEnabled(fid))
                        except Exception:
                            pass
                        st.Commit()
                        added_here += 1
                    except Exception as ex:
                        st.RollBack()
                        # str(ex), because IronPython exceptions have no .Message
                        msg = str(ex).split("\n")[0]
                        self.log("WARN  {}: '{}' could not be added ({})".format(tv_name, fname, msg))
                        warnings += 1

                if added_here:
                    self.log("OK    {}: {} filter(s) added".format(tv_name, added_here))
                    views_done += 1
                    added_total += added_here
            t.Commit()
        except Exception as ex:
            t.RollBack()
            self.log("ERROR The whole operation was rolled back: {}".format(ex))
            return

        self.log("")
        self.log("DONE  {} filter(s) added across {} view(s), {} warning(s)".format(
            added_total, views_done, warnings))


# ---------------------------------------------------------------
# Start
# ---------------------------------------------------------------
try:
    allowed = src_view.AreGraphicsOverridesAllowed()
except Exception:
    allowed = False

if not allowed:
    forms.alert("The active view does not support view filters. Open a plan, section, elevation or 3D view first.",
                title="Copy View Filters")
else:
    f_items = get_source_filters(src_view)
    if not f_items:
        forms.alert("The active view has no filters to copy.", title="Copy View Filters")
    else:
        v_items = get_target_views()
        if not v_items:
            forms.alert("No target views found.", title="Copy View Filters")
        else:
            CopyFiltersWindow(f_items, v_items).ShowDialog()