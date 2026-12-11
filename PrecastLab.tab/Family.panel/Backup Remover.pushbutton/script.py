__title__ = "Backup\nRemover"
__doc__ = "Batch delete backup .rfa files"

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

import re
import threading
from datetime import datetime

import clr
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')
clr.AddReference('WindowsBase')

from System import Action
from System.Windows import Thickness, GridLength, GridUnitType, TextAlignment, HorizontalAlignment, \
    VerticalAlignment, TextTrimming
from System.Windows.Controls import CheckBox, Grid, ColumnDefinition, TextBlock
from pyrevit import forms, script

# ------------------------------------------------------------------
# SETTINGS
# ------------------------------------------------------------------
# Default folder, used only the very first time. Set it to your family library.
DEFAULT_FOLDER = os.path.join(os.path.expanduser("~"), "Documents")

# A Revit family backup ends with a dot, 4 digits, then .rfa
# Example: Door.0001.rfa
BACKUP_PATTERN = re.compile(r"\.\d{4}\.rfa$", re.IGNORECASE)

# List columns: (width, right aligned). Width is px or a star share ("2*").
# Tick box, Backup file, Folder, Size, Saved. The header row in the XAML uses the same widths.
COLUMNS = [(26, False), ("2*", False), ("2*", False), (80, True), (130, False)]

config = script.get_config()

XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Backup Remover" Width="1100" Height="700" MinWidth="760" MinHeight="420"
        WindowStartupLocation="CenterScreen" ShowInTaskbar="False"
        FontFamily="Segoe UI" FontSize="12" Background="#F0F0F0">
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
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"
                                              Margin="{TemplateBinding Padding}"/>
                        </Border>
                        <ControlTemplate.Triggers>
                            <Trigger Property="IsMouseOver" Value="True">
                                <Setter TargetName="bd" Property="Background" Value="#E5F1FB"/>
                                <Setter TargetName="bd" Property="BorderBrush" Value="#0078D7"/>
                            </Trigger>
                            <Trigger Property="IsEnabled" Value="False">
                                <Setter Property="Foreground" Value="#8A8A8A"/>
                            </Trigger>
                        </ControlTemplate.Triggers>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <!-- One list row: a thin divider under it, like the report tables -->
        <Style x:Key="Row" TargetType="ListBoxItem">
            <Setter Property="HorizontalContentAlignment" Value="Stretch"/>
            <Setter Property="Padding" Value="10,6,10,6"/>
            <Setter Property="BorderBrush" Value="#DCDCDC"/>
            <Setter Property="BorderThickness" Value="0,0,0,1"/>
        </Style>
    </Window.Resources>
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <!-- Title line -->
        <DockPanel Grid.Row="0" Margin="3,0,3,8">
            <TextBlock x:Name="txt_scanned" DockPanel.Dock="Right" Foreground="#606060"
                       VerticalAlignment="Bottom" Margin="12,0,0,0" Text="Not scanned yet"/>
            <StackPanel>
                <TextBlock Text="Backup Remover" FontSize="18" FontWeight="SemiBold"/>
                <TextBlock Text="Delete Revit backup copies of families" Foreground="#606060" Margin="0,2,0,0"/>
            </StackPanel>
        </DockPanel>

        <!-- Folder -->
        <Grid Grid.Row="1" Margin="3,0,3,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="Auto"/>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="Auto"/>
                <ColumnDefinition Width="Auto"/>
                <ColumnDefinition Width="Auto"/>
            </Grid.ColumnDefinitions>
            <TextBlock Text="Folder" Foreground="#606060" VerticalAlignment="Center" Margin="0,0,10,0"/>
            <TextBox Grid.Column="1" x:Name="txt_folder" Height="24" VerticalContentAlignment="Center"
                     KeyDown="folder_keydown" ToolTip="Folder with family files. Press Enter to scan."/>
            <Button Grid.Column="2" Content="Browse..." Padding="12,2,12,2" Click="browse_click"/>
            <CheckBox Grid.Column="3" x:Name="chk_subfolders" Content="Include subfolders" IsChecked="True"
                      VerticalAlignment="Center" Margin="14,0,8,0"/>
            <Button Grid.Column="4" x:Name="btn_refresh" Content="Scan" Padding="16,2,16,2"
                    FontWeight="SemiBold" Click="refresh_click"/>
        </Grid>

        <!-- List heading with the tick buttons on the right -->
        <DockPanel Grid.Row="2" Margin="3,0,3,4">
            <StackPanel DockPanel.Dock="Right" Orientation="Horizontal" VerticalAlignment="Bottom">
                <Button Content="Tick All" Padding="10,2,10,2" Click="select_all_click"/>
                <Button Content="Untick All" Padding="10,2,10,2" Click="deselect_all_click"/>
                <Button Content="Invert" Padding="10,2,10,2" Click="invert_click"/>
            </StackPanel>
            <StackPanel>
                <TextBlock Text="Backups found" FontWeight="Bold" FontSize="13"/>
                <TextBlock Foreground="#606060" FontSize="11" Margin="0,2,0,0" TextWrapping="Wrap"
                           Text="Revit saves a numbered copy (Name.0001.rfa) each time a family is saved. The family itself is never listed."/>
            </StackPanel>
        </DockPanel>

        <!-- The list: a header row, then one row per backup file -->
        <Border Grid.Row="3" Margin="3,0,3,0" Background="#FFFFFF" BorderBrush="#ABADB3" BorderThickness="1">
            <DockPanel>
                <Border DockPanel.Dock="Top" BorderBrush="#DCDCDC" BorderThickness="0,0,0,1" Padding="12,5,21,5">
                    <Grid>
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="26"/>
                            <ColumnDefinition Width="2*"/>
                            <ColumnDefinition Width="2*"/>
                            <ColumnDefinition Width="80"/>
                            <ColumnDefinition Width="130"/>
                        </Grid.ColumnDefinitions>
                        <TextBlock Grid.Column="1" Text="Backup file" FontSize="11" FontWeight="SemiBold" Foreground="#606060"/>
                        <TextBlock Grid.Column="2" Text="Folder" FontSize="11" FontWeight="SemiBold" Foreground="#606060"/>
                        <TextBlock Grid.Column="3" Text="Size" FontSize="11" FontWeight="SemiBold" Foreground="#606060"
                                   HorizontalAlignment="Right" Margin="0,0,14,0"/>
                        <TextBlock Grid.Column="4" Text="Saved" FontSize="11" FontWeight="SemiBold" Foreground="#606060"/>
                    </Grid>
                </Border>
                <ListBox x:Name="file_list" BorderThickness="0" Background="#FFFFFF"
                         ItemContainerStyle="{StaticResource Row}"
                         ScrollViewer.VerticalScrollBarVisibility="Visible"
                         ScrollViewer.HorizontalScrollBarVisibility="Disabled"/>
            </DockPanel>
        </Border>

        <!-- Button bar: totals on the left, actions on the right -->
        <Grid Grid.Row="4" Margin="0,10,0,0">
            <TextBlock x:Name="txt_status" Foreground="#606060" VerticalAlignment="Center" Margin="3,0,0,0"/>
            <StackPanel Orientation="Horizontal" HorizontalAlignment="Right">
                <Button Content="Close" MinWidth="90" Click="close_click"/>
                <Button x:Name="btn_delete" Content="Delete Ticked" MinWidth="120" FontWeight="SemiBold"
                        Click="delete_click"/>
            </StackPanel>
        </Grid>
    </Grid>
</Window>
"""


# ------------------------------------------------------------------
# Small helpers
# ------------------------------------------------------------------

def size_text(size):
    """Bytes as "820 KB" or "1.8 MB"."""
    if size < 1024 * 1024:
        return "{:,.0f} KB".format(size / 1024.0)
    return "{:,.1f} MB".format(size / (1024.0 * 1024.0))


def total_text(size):
    """A total in MB, or GB once it is big."""
    if size >= 1024 ** 3:
        return "{:,.2f} GB".format(size / float(1024 ** 3))
    return "{:,.1f} MB".format(size / (1024.0 * 1024.0))


def cell(text, column, right=False, grey=False):
    block = TextBlock()
    block.Text = text
    block.TextTrimming = TextTrimming.CharacterEllipsis
    block.VerticalAlignment = VerticalAlignment.Center
    if right:
        block.HorizontalAlignment = HorizontalAlignment.Right
        block.Margin = Thickness(0, 0, 14, 0)
    else:
        block.Margin = Thickness(0, 0, 10, 0)
    if grey:
        block.Foreground = dark_brush("#606060")
    Grid.SetColumn(block, column)
    return block


class BackupRemoverWindow(forms.WPFWindow):
    def __init__(self):
        forms.WPFWindow.__init__(self, dark_xaml(XAML), literal_string=True)
        self.rows = []      # (CheckBox, path, size) of every file in the list
        self.closed = False # True once the window is closed, so a running scan stops
        self.scan_id = 0    # Goes up with every scan, so only the newest scan fills the list
        self.Closed += self.window_closed
        last_folder = config.get_option("last_folder", DEFAULT_FOLDER)
        self.txt_folder.Text = last_folder
        self.show_message("Press Scan to look for backup files in this folder.")

    # Helpers

    def show_message(self, text):
        """One grey line in the list instead of files (empty list, scanning ...)."""
        self.file_list.Items.Clear()
        self.rows = []
        block = TextBlock()
        block.Text = text
        block.Foreground = dark_brush("#606060")
        block.Margin = Thickness(0, 4, 0, 4)
        self.file_list.Items.Add(block)
        self.update_status()

    def scan_worker(self, folder, include_subfolders, scan_id,
                    os=os, pattern=BACKUP_PATTERN, Action=Action):
        """Runs in the background so the window does not freeze.

        os, pattern and Action are passed in as defaults on purpose. When the
        window is closed, the script ends and pyRevit clears the script's names,
        but this thread may still be scanning (a big network folder takes time).
        Names held here stay usable, and the bare "except:" below needs no names,
        so a scan that outlives the window just stops quietly.
        """
        try:
            # Step 1: find the backup files. Stop early if the window is closed.
            found = []
            try:
                if include_subfolders:
                    for root, dirs, files in os.walk(folder):
                        if self.closed:
                            return
                        for name in files:
                            if pattern.search(name):
                                found.append(os.path.join(root, name))
                else:
                    for name in os.listdir(folder):
                        full = os.path.join(folder, name)
                        if os.path.isfile(full) and pattern.search(name):
                            found.append(full)
            except:
                pass
            if self.closed:
                return
            found.sort(key=lambda p: p.lower())

            # Step 2: read size and date here too, so the window stays quick
            details = []
            for path in found:
                if self.closed:
                    return
                try:
                    details.append((path, os.path.getsize(path), os.path.getmtime(path)))
                except:
                    details.append((path, 0, None))

            # Step 3: hand the result back to the window, which must update itself.
            # BeginInvoke does not wait, so this thread never hangs on the window.
            if not self.closed:
                self.Dispatcher.BeginInvoke(
                    Action(lambda: self.show_results(folder, details, scan_id)))
        except:
            # The window was closed and the script has ended: nothing to show
            pass

    def make_row(self, folder, path, size, saved):
        """One list row: tick box, file name, folder (relative), size, date saved."""
        grid = Grid()
        for width, right in COLUMNS:
            col = ColumnDefinition()
            if hasattr(width, "upper"):
                col.Width = GridLength(float(width[:-1] or 1), GridUnitType.Star)
            else:
                col.Width = GridLength(width)
            grid.ColumnDefinitions.Add(col)

        box = CheckBox()
        box.IsChecked = False
        box.VerticalAlignment = VerticalAlignment.Center
        box.Click += self.box_click
        grid.Children.Add(box)

        rel = os.path.relpath(os.path.dirname(path), folder)
        grid.Children.Add(cell(os.path.basename(path), 1))
        grid.Children.Add(cell("(this folder)" if rel == "." else rel, 2, grey=(rel == ".")))
        grid.Children.Add(cell(size_text(size), 3, right=True))
        when = datetime.fromtimestamp(saved).strftime("%Y/%m/%d %H:%M") if saved else ""
        grid.Children.Add(cell(when, 4))
        grid.ToolTip = path
        return grid, box

    def show_results(self, folder, details, scan_id):
        # Skip if the window is gone, or a newer scan was started meanwhile
        if self.closed or scan_id != self.scan_id:
            return
        self.btn_refresh.IsEnabled = True
        self.btn_delete.IsEnabled = True
        self.txt_scanned.Text = "Scanned " + datetime.now().strftime("%Y/%m/%d %H:%M")
        if not details:
            self.show_message("No backup files in this folder. Nothing to delete.")
            return
        self.file_list.Items.Clear()
        self.rows = []
        for path, size, saved in details:
            grid, box = self.make_row(folder, path, size, saved)
            self.file_list.Items.Add(grid)
            self.rows.append((box, path, size))
        self.update_status()

    def update_status(self):
        """The line at the bottom: how many files, how big, how many ticked."""
        if not self.rows:
            self.txt_status.Text = ""
            return
        total = sum(size for box, path, size in self.rows)
        ticked = [(box, size) for box, path, size in self.rows if box.IsChecked]
        self.txt_status.Text = "{0:,} backups, {1}.  {2:,} ticked ({3}).".format(
            len(self.rows), total_text(total), len(ticked), total_text(sum(s for b, s in ticked)))

    # Button events

    def browse_click(self, sender, args):
        picked = forms.pick_folder()
        if picked:
            self.txt_folder.Text = picked
            self.refresh_click(None, None)

    def folder_keydown(self, sender, args):
        if str(args.Key) == "Return":
            self.refresh_click(None, None)

    def refresh_click(self, sender, args):
        folder = self.txt_folder.Text.strip()
        if not os.path.isdir(folder):
            forms.alert("That folder does not exist or cannot be reached.")
            return

        config.set_option("last_folder", folder)
        script.save_config()

        include_subfolders = bool(self.chk_subfolders.IsChecked)

        self.show_message("Scanning, please wait...")
        self.btn_refresh.IsEnabled = False
        self.btn_delete.IsEnabled = False

        self.scan_id += 1
        worker = threading.Thread(target=self.scan_worker,
                                  args=(folder, include_subfolders, self.scan_id))
        worker.daemon = True
        worker.start()

    def box_click(self, sender, args):
        self.update_status()

    def select_all_click(self, sender, args):
        for box, path, size in self.rows:
            box.IsChecked = True
        self.update_status()

    def deselect_all_click(self, sender, args):
        for box, path, size in self.rows:
            box.IsChecked = False
        self.update_status()

    def invert_click(self, sender, args):
        for box, path, size in self.rows:
            box.IsChecked = not box.IsChecked
        self.update_status()

    def close_click(self, sender, args):
        self.Close()

    def window_closed(self, sender, args):
        """Close button or the X: tell a running scan to stop."""
        self.closed = True

    def delete_click(self, sender, args):
        to_delete = [path for box, path, size in self.rows if box.IsChecked]
        if not to_delete:
            forms.alert("No files are ticked.")
            return

        deleted = 0
        failed = []
        for path in to_delete:
            try:
                os.remove(path)
                deleted += 1
            except Exception as err:
                failed.append("{0} ({1})".format(path, err))

        message = "Deleted {0:,} file(s).".format(deleted)
        if failed:
            message += "\n\nCould not delete {0:,} file(s):\n".format(len(failed))
            message += "\n".join(failed[:10])
        forms.alert(message)

        # Rescan so the list shows what is left
        self.refresh_click(None, None)


if not globals().get("PLAB_PREVIEW"):
    BackupRemoverWindow().ShowDialog()
