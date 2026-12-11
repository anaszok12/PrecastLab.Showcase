# -*- coding: utf-8 -*-
"""Dark theme (Revit dark mode look) for every PrecastLab window.

Nothing in the layout changes. The scripts keep their light colours in the XAML and in
Python. This file turns those colours into dark ones, so the colours are decided in one place.

    dark_xaml(xaml)    use on a XAML string before it is parsed
    dark_hex("#F0F0F0")  the dark colour for a light one (returns a hex string)
    dark_brush(hex)    the same, as a WPF brush

Set DARK = False to get the old light windows back everywhere.

Runs under IronPython 2.7: no f-strings, no Python 3 syntax.
"""
import re
import colorsys
import clr

clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
from System.Windows.Media import BrushConverter

DARK = True

# Colours picked by hand (light colour -> dark colour). Anything not listed here is
# converted by the rule in dark_hex().
_FIXED = {
    "#F0F0F0": "#3B4453",   # window background
    "#F3F3F3": "#3B4453",
    "#F1F4F9": "#3B4453",
    "#FFFFFF": "#2C3440",   # cards, boxes, grids
    "#FAFAFA": "#2C3440",
    "#F7F7F7": "#333B49",
    "#E6E6E6": "#222933",   # progress bar track
    "#E3E3E3": "#485263",
    "#ABADB3": "#5E6571",   # box border
    "#ADADAD": "#5E6571",   # button border
    "#C8CCD2": "#5E6571",
    "#BDBDBD": "#5E6571",
    "#D9D9D9": "#485263",
    "#D5D5D5": "#485263",
    "#CFCFCF": "#5E6571",
    "#DCDCDC": "#485263",   # divider
    "#A0A0A0": "#222933",
    "#D0D0D0": "#5E6571",
    "#E5F1FB": "#485263",   # button hover
    "#CCE4F7": "#333B49",   # button pressed
    "#0078D7": "#3BB2DB",   # hover border
    "#0078D4": "#3BB2DB",
    "#606060": "#9FA3AA",   # secondary text
    "#555555": "#9FA3AA",
    "#666666": "#9FA3AA",
    "#8A8A8A": "#7F8794",
    "#9A9A9A": "#7F8794",
    "#333333": "#F5F5F5",   # main text
    "#1F1F1F": "#F5F5F5",
    "#000000": "#F5F5F5",
    "#FF0000": "#FF6B6B",   # warning red
    "#D32F2F": "#FF6B6B",
    "#B00020": "#FF7A8A",
    "#2E7D32": "#5FC764",   # green
    "#43A047": "#5FC764",
    "#107C10": "#5FC764",
    "#1E73D2": "#5AB0FF",   # blue icons
    "#2B579A": "#1E7FA8",   # primary button
    "#F59E0B": "#FFB938",   # orange
    "#E0A800": "#FFC83D",
    "#C25E00": "#FF9A3C",
    "#9A6700": "#E8B04A",
    "#8A5A00": "#E8B04A",
    "#FFF8E1": "#4A3F22",   # warning box
    "#F5C46B": "#8A6A2A",
}

_NAMED = {"White": "#FFFFFF", "Black": "#000000", "Red": "#FF0000", "Gray": "#808080",
          "LightGray": "#D3D3D3", "WhiteSmoke": "#F5F5F5"}

_CONVERTER = BrushConverter()


def dark_hex(hex_color):
    """Dark version of a #RRGGBB colour. Other values (None, names, #AARRGGBB) pass through."""
    if not DARK or not hex_color or not hasattr(hex_color, "upper"):
        return hex_color
    h = hex_color.strip()
    if h in _NAMED:
        h = _NAMED[h]
    h = h.upper()
    if h in _FIXED:
        return _FIXED[h]
    if not re.match(r"^#[0-9A-F]{6}$", h):
        return hex_color
    r, g, b = [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    if sat < 0.15:
        light = 0.15 + (1.0 - light) * 0.77          # greys: flip dark and light
    elif light > 0.75:
        light = 0.20                                  # pale tints become dark tints
    else:
        light = min(0.75, light + 0.22)               # strong colours get lighter
    r, g, b = colorsys.hls_to_rgb(hue, light, sat)
    return "#{:02X}{:02X}{:02X}".format(int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def dark_brush(hex_color):
    return _CONVERTER.ConvertFromString(dark_hex(hex_color))


# ------------------------------------------------------------------
# Controls the scripts do not style themselves (check boxes, text boxes, scroll bars ...).
# Each block is added to the window resources only when the window has no style of its own
# for that control, so nothing in the old XAML is replaced.
# ------------------------------------------------------------------
_SYSTEM_BRUSHES = """
        <SolidColorBrush x:Key="{x:Static SystemColors.ControlBrushKey}" Color="#3B4453"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.ControlLightBrushKey}" Color="#485263"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.ControlLightLightBrushKey}" Color="#5E6571"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.ControlDarkBrushKey}" Color="#5E6571"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.ControlTextBrushKey}" Color="#F5F5F5"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.GrayTextBrushKey}" Color="#7F8794"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.HighlightBrushKey}" Color="#2F7FA0"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.HighlightTextBrushKey}" Color="#FFFFFF"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.InactiveSelectionHighlightBrushKey}" Color="#333B49"/>
        <SolidColorBrush x:Key="{x:Static SystemColors.InactiveSelectionHighlightTextBrushKey}" Color="#F5F5F5"/>
"""

_GROUPBOX_TEMPLATE = (
    '<Setter Property="Template"><Setter.Value><ControlTemplate TargetType="GroupBox">'
    '<Grid SnapsToDevicePixels="true"><Grid.ColumnDefinitions><ColumnDefinition Width="6"/>'
    '<ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/><ColumnDefinition Width="6"/>'
    '</Grid.ColumnDefinitions><Grid.RowDefinitions><RowDefinition Height="Auto"/>'
    '<RowDefinition Height="Auto"/><RowDefinition Height="*"/><RowDefinition Height="6"/>'
    '</Grid.RowDefinitions>'
    '<Border Grid.ColumnSpan="4" Grid.RowSpan="3" Grid.Row="1" Background="{TemplateBinding Background}" '
    'BorderBrush="#5E6571" BorderThickness="{TemplateBinding BorderThickness}"/>'
    '<Border Grid.Column="1" Grid.RowSpan="2" Padding="3,1,3,0" Background="#3B4453">'
    '<ContentPresenter ContentSource="Header" RecognizesAccessKey="True"/></Border>'
    '<ContentPresenter Grid.Row="2" Grid.Column="1" Grid.ColumnSpan="2" Margin="{TemplateBinding Padding}"/>'
    '</Grid></ControlTemplate></Setter.Value></Setter>')

_COMBO_TEMPLATE = (
    '<Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ComboBox"><Grid>'
    '<ToggleButton x:Name="tg" Focusable="False" ClickMode="Press" '
    'IsChecked="{Binding IsDropDownOpen, Mode=TwoWay, RelativeSource={RelativeSource TemplatedParent}}">'
    '<ToggleButton.Template><ControlTemplate TargetType="ToggleButton">'
    '<Border x:Name="bd" Background="#2C3440" BorderBrush="#5E6571" BorderThickness="1">'
    '<Path HorizontalAlignment="Right" VerticalAlignment="Center" Margin="0,0,6,0" Fill="#F5F5F5" '
    'Data="M 0 0 L 4 4 L 8 0 Z"/></Border><ControlTemplate.Triggers>'
    '<Trigger Property="IsMouseOver" Value="True"><Setter TargetName="bd" Property="BorderBrush" Value="#3BB2DB"/></Trigger>'
    '</ControlTemplate.Triggers></ControlTemplate></ToggleButton.Template></ToggleButton>'
    '<ContentPresenter x:Name="cp" IsHitTestVisible="False" Margin="6,2,24,2" VerticalAlignment="Center" '
    'HorizontalAlignment="Left" Content="{TemplateBinding SelectionBoxItem}" '
    'ContentTemplate="{TemplateBinding SelectionBoxItemTemplate}" '
    'ContentStringFormat="{TemplateBinding SelectionBoxItemStringFormat}"/>'
    '<TextBox x:Name="PART_EditableTextBox" Visibility="Hidden" Margin="1,1,22,1" VerticalAlignment="Center" '
    'Background="#2C3440" Foreground="#F5F5F5" CaretBrush="#F5F5F5" BorderThickness="0" Focusable="True" '
    'IsReadOnly="{TemplateBinding IsReadOnly}"/>'
    '<Popup x:Name="PART_Popup" Placement="Bottom" IsOpen="{TemplateBinding IsDropDownOpen}" '
    'AllowsTransparency="True" Focusable="False" PopupAnimation="None">'
    '<Border MinWidth="{Binding ActualWidth, ElementName=tg}" MaxHeight="{TemplateBinding MaxDropDownHeight}" '
    'Background="#2C3440" BorderBrush="#5E6571" BorderThickness="1">'
    '<ScrollViewer><ItemsPresenter KeyboardNavigation.DirectionalNavigation="Contained"/></ScrollViewer>'
    '</Border></Popup></Grid><ControlTemplate.Triggers>'
    '<Trigger Property="IsEditable" Value="True"><Setter TargetName="PART_EditableTextBox" Property="Visibility" Value="Visible"/>'
    '<Setter TargetName="cp" Property="Visibility" Value="Hidden"/></Trigger>'
    '<Trigger Property="IsEnabled" Value="False"><Setter Property="Foreground" Value="#7F8794"/></Trigger>'
    '</ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>')

_COMBO_ITEM = (
    '<Setter Property="Foreground" Value="#F5F5F5"/><Setter Property="Padding" Value="6,3,6,3"/>'
    '<Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ComboBoxItem">'
    '<Border x:Name="bd" Background="Transparent" Padding="{TemplateBinding Padding}">'
    '<ContentPresenter/></Border><ControlTemplate.Triggers>'
    '<Trigger Property="IsHighlighted" Value="True"><Setter TargetName="bd" Property="Background" Value="#2F7FA0"/></Trigger>'
    '<Trigger Property="IsSelected" Value="True"><Setter TargetName="bd" Property="Background" Value="#333B49"/></Trigger>'
    '</ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>')

_BUTTON = (
    '<Setter Property="Background" Value="#3B4453"/><Setter Property="Foreground" Value="#F5F5F5"/>'
    '<Setter Property="BorderBrush" Value="#5E6571"/>'
    '<Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">'
    '<Border x:Name="bd" Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" '
    'BorderThickness="{TemplateBinding BorderThickness}" Padding="{TemplateBinding Padding}">'
    '<ContentPresenter HorizontalAlignment="{TemplateBinding HorizontalContentAlignment}" '
    'VerticalAlignment="{TemplateBinding VerticalContentAlignment}" RecognizesAccessKey="True"/></Border>'
    '<ControlTemplate.Triggers>'
    '<Trigger Property="IsMouseOver" Value="True"><Setter TargetName="bd" Property="Background" Value="#485263"/>'
    '<Setter TargetName="bd" Property="BorderBrush" Value="#3BB2DB"/></Trigger>'
    '<Trigger Property="IsPressed" Value="True"><Setter TargetName="bd" Property="Background" Value="#333B49"/></Trigger>'
    '<Trigger Property="IsEnabled" Value="False"><Setter Property="Foreground" Value="#5E6571"/>'
    '<Setter TargetName="bd" Property="BorderBrush" Value="#485263"/></Trigger>'
    '</ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>')

_TOGGLE = _BUTTON.replace('TargetType="Button"', 'TargetType="ToggleButton"').replace(
    '<Trigger Property="IsPressed" Value="True">',
    '<Trigger Property="IsChecked" Value="True"><Setter TargetName="bd" Property="Background" Value="#333B49"/>'
    '<Setter TargetName="bd" Property="BorderBrush" Value="#3BB2DB"/></Trigger>'
    '<Trigger Property="IsPressed" Value="True">')

# Setters added for each control type (placed first, so the script's own setters win)
_TEXT_STYLES = {
    "Button": _BUTTON,
    "ToggleButton": _TOGGLE,
    "CheckBox": '<Setter Property="Foreground" Value="#F5F5F5"/>',
    "RadioButton": '<Setter Property="Foreground" Value="#F5F5F5"/>',
    "Expander": '<Setter Property="Foreground" Value="#F5F5F5"/>',
    "TextBox": ('<Setter Property="Background" Value="#2C3440"/><Setter Property="Foreground" Value="#F5F5F5"/>'
                '<Setter Property="BorderBrush" Value="#5E6571"/><Setter Property="CaretBrush" Value="#F5F5F5"/>'),
    "GroupBox": '<Setter Property="Foreground" Value="#F5F5F5"/>' + _GROUPBOX_TEMPLATE,
    "ListBox": ('<Setter Property="Background" Value="#2C3440"/><Setter Property="Foreground" Value="#F5F5F5"/>'
                '<Setter Property="BorderBrush" Value="#5E6571"/>'),
    "ComboBox": '<Setter Property="Foreground" Value="#F5F5F5"/>' + _COMBO_TEMPLATE,
    "ComboBoxItem": _COMBO_ITEM,
    "DataGrid": ('<Setter Property="Foreground" Value="#F5F5F5"/><Setter Property="Background" Value="#2C3440"/>'
                 '<Setter Property="HorizontalGridLinesBrush" Value="#485263"/>'
                 '<Setter Property="VerticalGridLinesBrush" Value="#485263"/>'),
    "DataGridColumnHeader": ('<Setter Property="Background" Value="#3B4453"/><Setter Property="Foreground" Value="#F5F5F5"/>'
                             '<Setter Property="BorderBrush" Value="#5E6571"/><Setter Property="BorderThickness" Value="0,0,1,1"/>'
                             '<Setter Property="Padding" Value="6,3,6,3"/>'),
    "TreeView": ('<Setter Property="Background" Value="#2C3440"/><Setter Property="Foreground" Value="#F5F5F5"/>'
                 '<Setter Property="BorderBrush" Value="#5E6571"/>'),
    "ToolBar": '<Setter Property="Foreground" Value="#F5F5F5"/>',
    "TabItem": '<Setter Property="Foreground" Value="#1F1F1F"/>',
}


def _add_setters(xaml, tag, setters):
    """Adds the setters to the window's own style for the control, or creates a style."""
    plain = re.search(r'<Style\s+TargetType="{}"\s*>'.format(tag), xaml)
    if plain:
        return xaml[:plain.end()] + setters + xaml[plain.end():], ""
    keyed = re.search(r'<Style\s+[^>]*TargetType="{}"'.format(tag), xaml)
    if keyed:
        return xaml, ""            # only keyed styles exist: leave the control alone
    return xaml, '<Style TargetType="{}">{}</Style>'.format(tag, setters) + "\n"


def dark_xaml(xaml):
    """Returns the XAML with dark colours. Layout, names and sizes stay the same."""
    if not DARK or "<!--plab-dark-->" in xaml:
        return xaml

    # Step 1: every colour written in the XAML
    out = re.sub(r"#[0-9A-Fa-f]{6}\b", lambda m: dark_hex(m.group(0)), xaml)
    out = re.sub(r'="(White|Black|Red|Gray|LightGray|WhiteSmoke)"',
                 lambda m: '="{}"'.format(dark_hex(m.group(1))), out)

    # Step 2: the window itself needs a text colour and a background if it has none
    m = re.search(r"<Window\b[^>]*>", out)
    if not m:
        return out
    tag = m.group(0)
    new_tag = tag
    if " Foreground=" not in tag:
        new_tag = new_tag.replace("<Window", '<Window Foreground="#F5F5F5"', 1)
    if " Background=" not in tag:
        new_tag = new_tag.replace("<Window", '<Window Background="#3B4453"', 1)
    out = out.replace(tag, new_tag, 1)

    # Step 3: system colours and styles for controls that have no style of their own.
    # ComboBox, TabItem keep a dark text colour because their pop-ups stay light (WPF theme).
    extra = _SYSTEM_BRUSHES
    for tag_name, setters in _TEXT_STYLES.items():
        out, style = _add_setters(out, tag_name, setters)
        extra += style
    if "<Window.Resources>" in out:
        out = out.replace("<Window.Resources>", "<Window.Resources>\n" + extra, 1)
    else:
        end = out.index(">", out.index("<Window")) + 1
        out = out[:end] + "\n<Window.Resources>\n" + extra + "</Window.Resources>\n" + out[end:]
    # Marker, so a second call does not change anything again
    end = out.index(">", out.index("<Window")) + 1
    return out[:end] + "<!--plab-dark-->" + out[end:]
