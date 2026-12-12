"""Flet 1.1.4 API compatibility helpers."""

import flet as ft

# Button aliases
ElevatedButton = ft.FilledButton

# Border helper
def border_all(width: int, color: str):
    """Create border on all sides."""
    return ft.border.Border(
        ft.border.BorderSide(width, color),
        ft.border.BorderSide(width, color),
        ft.border.BorderSide(width, color),
        ft.border.BorderSide(width, color),
    )

# Re-export commonly used types
Page = ft.Page
Container = ft.Container
Column = ft.Column
Row = ft.Row
Text = ft.Text
TextField = ft.TextField
Checkbox = ft.Checkbox
Dropdown = ft.Dropdown
DataTable = ft.DataTable
DataColumn = ft.DataColumn
DataRow = ft.DataRow
DataCell = ft.DataCell
IconButton = ft.IconButton
Tabs = ft.Tabs
Tab = ft.Tab
Image = ft.Image
AlertDialog = ft.AlertDialog
TextButton = ft.TextButton
FilledButton = ft.FilledButton
ScrollMode = ft.ScrollMode
FontWeight = ft.FontWeight
ThemeMode = ft.ThemeMode
Theme = ft.Theme
KeyboardType = ft.KeyboardType
icons = ft.icons
alignment = ft.alignment
dropdown = ft.dropdown

# Check for ImageFit availability
try:
    ImageFit = ft.ImageFit
except AttributeError:
    # Flet 1.1.4 may not have ImageFit, use string literals instead
    class ImageFit:
        CONTAIN = "contain"
        COVER = "cover"
        FILL = "fill"
        FIT_HEIGHT = "fitHeight"
        FIT_WIDTH = "fitWidth"
        NONE = "none"
        SCALE_DOWN = "scaleDown"

# Check for ControlEvent
try:
    ControlEvent = ft.ControlEvent
except AttributeError:
    ControlEvent = None
