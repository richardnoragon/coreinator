"""Canonical lazy tool catalogue shared by hub layouts."""
import inspect
import logging

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMainWindow,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.operations import operation
from src.core.tool_lifecycle import (
    ToolUnavailableError,
    describe_tool_import_failure,
    resolve_tool_class,
)
from src.core.tool_manifest import ToolManifestRegistry
from src.gui.components import PrimaryButton
from src.rfu import font_tokens
from src.rfu.localization import service, tr

_LOGGER = logging.getLogger("RFU.ToolCatalogue")


class ToolCatalogue(QWidget):
    def __init__(self, hub):
        super().__init__(hub)
        self.hub = hub
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        service.bind(self.search, 'setPlaceholderText', 'ToolCatalogue.SEARCH')
        service.bind(self.search, 'setAccessibleName', 'ToolCatalogue.SEARCH')
        font_tokens.bind(self.search)
        layout.addWidget(self.search)
        self.tree = QTreeWidget()
        service.bind(self.tree, 'setAccessibleName', 'ToolCatalogue.TITLE')
        self.tree.setHeaderLabels(tr('ToolCatalogue.HEADERS').split('|'))
        font_tokens.bind(self.tree)
        layout.addWidget(self.tree)
        self.search.textChanged.connect(self.filter)
        self.tree.itemActivated.connect(lambda *_: self.open_selected())
        row = QHBoxLayout()
        row.addStretch()
        self.open_button = PrimaryButton(tr('ToolCatalogue.OPEN'))
        service.bind(self.open_button, 'setText', 'ToolCatalogue.OPEN')
        service.bind(self.open_button, 'setAccessibleName', 'ToolCatalogue.OPEN')
        self.open_button.clicked.connect(self.open_selected)
        row.addWidget(self.open_button)
        layout.addLayout(row)
        for entry in ToolManifestRegistry.builtins():
            item = QTreeWidgetItem([entry.display_name, entry.category.replace('-', ' ').title()])
            item.setData(0, Qt.ItemDataRole.UserRole, entry.tool_id)
            self.tree.addTopLevelItem(item)
        # Size the name column to its contents whenever the font changes
        # (font profiles are applied after construction).
        header = self.tree.header()
        if header is not None:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setCurrentItem(self.tree.topLevelItem(0))
        service.subscribe(self, 'retranslate')

    def retranslate(self):
        self.tree.setHeaderLabels(tr('ToolCatalogue.HEADERS').split('|'))

    def filter(self, query):
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            if item is None:
                continue
            item.setHidden(query.casefold() not in (item.text(0) + ' ' + item.text(1)).casefold())

    def open_selected(self):
        item = self.tree.currentItem()
        if item is not None and not item.isHidden():
            self.hub.launch_tool(item.data(0, Qt.ItemDataRole.UserRole))


def launch_registered_tool(hub, tool_name):
    """Launch (or re-show) a manifest-registered tool window.

    Returns ``True`` when a window is shown and ``False`` when the tool is not
    registered or its entry point cannot be imported in this environment
    (for example an optional dependency such as PyPDF2 is missing).  The
    reason for an unavailable tool is logged and stored on
    ``hub._last_tool_unavailable`` so the hub can tell the user.  Errors
    raised while *constructing* an importable tool still propagate so real
    defects are not hidden.
    """
    entry = ToolManifestRegistry.lookup(tool_name)
    if entry is None:
        return False
    try:
        return _launch_entry(hub, entry)
    except ToolUnavailableError as exc:
        _LOGGER.warning("%s", exc)
        try:
            hub._last_tool_unavailable = {"tool_id": entry.tool_id,
                                          "display_name": entry.display_name,
                                          "reason": exc.reason}
        except (AttributeError, TypeError):  # pragma: no cover - hub without attribute support
            _LOGGER.debug("Hub cannot record unavailable-tool details", exc_info=True)
        return False


def notify_tool_unavailable(hub, tool_name):
    """Tell the user a tool could not be opened, without blocking headless runs.

    Shared by every hub layout so the unavailable-tool experience is owned in
    one place: a status-bar message always, plus a warning dialog only when
    an interactive session can answer it.
    """
    from src.core.runtime_env import interactive_dialogs_allowed

    details = getattr(hub, '_last_tool_unavailable', None) or {}
    message = tr('ToolCatalogue.UNAVAILABLE')
    reason = details.get('reason') if details.get('display_name') == tool_name or \
        details.get('tool_id') == tool_name else None
    status = f"{message} ({reason})" if reason else message
    updater = getattr(hub, '_update_status_bar', None)
    if callable(updater):
        try:
            updater(status)
        except Exception:  # pragma: no cover - status bar is best effort
            _LOGGER.debug("Status bar update failed", exc_info=True)
    if interactive_dialogs_allowed() and isinstance(hub, QWidget):
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.warning(hub, str(tool_name), status)
    return status


def _launch_entry(hub, entry):
    windows = getattr(hub, '_catalogue_windows', {})
    hub._catalogue_windows = windows
    window = windows.get(entry.tool_id)
    if window is not None:
        window.show()
        window.raise_()
        window.activateWindow()
        return True
    with operation(entry.tool_id, 'launch'):
        cls = resolve_tool_class(entry.module_path, entry.class_name)
        if cls is None:
            raise ToolUnavailableError(
                entry.tool_id,
                describe_tool_import_failure(entry.module_path, entry.class_name))
        parameters = inspect.signature(cls).parameters
        widget = cls(**({'hub_instance': hub} if 'hub_instance' in parameters else {}))
        if not isinstance(widget, QWidget):
            raise TypeError('Tool entry point must construct a QWidget')
        from src.gui.document_tool import DocumentToolWindow
        if isinstance(widget, DocumentToolWindow):
            window = widget
            window.parent_hub = hub
            from src.simple_menu_manager import SimpleMenuManager
            window.menu_manager = SimpleMenuManager(window)
            window.menu_manager.create_menubar()
            window.menu_manager.register_callback('save_as', window.save_as)
            window.menu_manager.register_callback('open_file', window.choose_file)
            if window.undo_supported:
                from src.gui.undo_history import install_undo_history
                window.undo_actions = install_undo_history(window, window.undo_stack, tool_id=entry.tool_id)
        elif isinstance(widget, QMainWindow):
            window = widget
            window.parent_hub = hub
            if not hasattr(window, 'menu_registry'):
                from src.gui.menu_registry import MenuRegistry
                window.menu_registry = MenuRegistry(window)
        else:
            from src.tabbed_hub import UtilityWindow
            window = UtilityWindow(hub, widget, entry.display_name)
        font_tokens.bind(window)
        font_tokens.bind(widget)
        font_tokens.apply_profile(window, window.font().family(), max(14, window.font().pointSizeF()))
        window.tool_id = entry.tool_id
        window.setMinimumSize(entry.min_window_width, entry.min_window_height)
        if hasattr(hub, 'register_tool'):
            hub.register_tool(entry.display_name, widget)
        from src.rfu.localization import bind_designer_strings
        bind_designer_strings(window)
        from src.gui.tool_runtime import ToolRuntime
        window.tool_runtime = ToolRuntime(window, widget, entry, hub)
        windows[entry.tool_id] = window
        window.show()
    return True
