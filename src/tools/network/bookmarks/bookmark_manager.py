#!/usr/bin/env python3
"""
Bookmark Manager - Cross-platform bookmark keeper/editor/importer

A comprehensive bookmark management tool that supports:
- Add, edit, delete bookmarks
- Search and filter functionality
- Import/export from browsers (HTML, JSON)
- Tag-based organization
- Cross-platform storage with SQLite
"""
import csv
import html
import json
import logging
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from src.core.clock import local_now
from src.gui.scroll_layout import make_central_widget_scrollable
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget

# Import centralized logging manager
try:
    from src.log_manager import LogManager

    LOGGING_AVAILABLE = True
except ImportError:
    LOGGING_AVAILABLE = False

try:
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import (
        QApplication,
        QComboBox,
        QDialog,
        QDialogButtonBox,
        QFileDialog,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QListWidget,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QSplitter,
        QStatusBar,
        QTableWidget,
        QTableWidgetItem,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )
except ImportError as e:
    print(f"PyQt5 import error: {e}")
    sys.exit(1)

logger = logging.getLogger(__name__)

# Shared GUI components (fall back to plain Qt widgets for standalone execution)
try:
    from src.gui.components.buttons import PrimaryButton, SecondaryButton
    from src.gui.components.inputs import TextInput

    COMPONENTS_AVAILABLE = True
except ImportError:
    COMPONENTS_AVAILABLE = False


class BookmarkModel:
    """Data model for bookmark storage and management"""

    def __init__(self, db_path: str | None = None):
        """Initialize bookmark model with SQLite database"""
        # Initialize logging
        if LOGGING_AVAILABLE:
            log_manager = LogManager()
            self.logger = log_manager.get_logger(self.__class__.__name__)
        else:
            # Fallback to standard logging
            self.logger = logging.getLogger(self.__class__.__name__)
            if not self.logger.handlers:
                handler = logging.StreamHandler()
                formatter = logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )
                handler.setFormatter(formatter)
                self.logger.addHandler(handler)
                self.logger.setLevel(logging.INFO)

        if db_path is None:
            # Use application data directory
            app_data = Path.home() / ".rfu_bookmarks"
            app_data.mkdir(exist_ok=True)
            db_path = str(app_data / "bookmarks.db")

        self.db_path = str(db_path)
        self.logger.info(f"Initializing bookmark database at: {self.db_path}")
        self.init_database()

    def init_database(self):
        """Initialize SQLite database with bookmark tables"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create bookmarks table
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS bookmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    description TEXT,
                    tags TEXT,
                    folder TEXT,
                    created_date TEXT,
                    modified_date TEXT,
                    visit_count INTEGER DEFAULT 0,
                    favorite INTEGER DEFAULT 0
                )
            """
            )

            # Create tags table for better organization
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS tags (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    color TEXT,
                    created_date TEXT
                )
            """
            )

            # Create folders table
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS folders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    parent_id INTEGER,
                    created_date TEXT,
                    FOREIGN KEY (parent_id) REFERENCES folders (id)
                )
            """
            )

            conn.commit()
            conn.close()
            self.logger.info("Database initialization completed successfully")
        except sqlite3.Error as e:
            error_msg = f"Database initialization error: {e}"
            self.logger.error(error_msg)
            self.logger.error(f"Database path: {self.db_path}")
            raise sqlite3.Error(error_msg) from e
        except Exception as e:
            error_msg = f"Unexpected error during database initialization: {e}"
            self.logger.critical(error_msg)
            self.logger.critical(f"Database path: {self.db_path}")
            raise RuntimeError(error_msg) from e

    def _validate_url(self, url: str) -> tuple[bool, str]:
        """
        Validate URL format and basic structure.

        Returns:
            tuple: (is_valid, processed_url_or_error_message)
        """
        try:
            # Strip whitespace
            original_url = url
            url = url.strip()

            # Check for empty URL
            if not url:
                error_msg = "URL cannot be empty"
                self.logger.warning(f"URL validation failed: {error_msg}")
                return False, error_msg

            # Add protocol if missing
            protocols = ("http://", "https://", "ftp://", "file://")
            if not url.startswith(protocols):
                url = "https://" + url
                self.logger.debug(
                    f"Added https:// protocol to URL: {original_url} -> {url}"
                )

            # Parse URL
            parsed = urlparse(url)

            # Validate required components
            if not parsed.scheme:
                error_msg = f"Invalid URL scheme in: {url}"
                self.logger.warning(f"URL validation failed: {error_msg}")
                return False, error_msg

            if not parsed.netloc:
                error_msg = f"Invalid URL network location in: {url}"
                self.logger.warning(f"URL validation failed: {error_msg}")
                return False, error_msg

            # Check for valid characters in netloc
            invalid_chars = ["<", ">", '"', " ", "\t", "\n", "\r"]
            if any(char in parsed.netloc for char in invalid_chars):
                error_msg = f"Invalid characters in URL: {url}"
                self.logger.warning(f"URL validation failed: {error_msg}")
                return False, error_msg

            # Additional validation for common URL patterns
            if parsed.netloc == "localhost" and not parsed.port:
                self.logger.info(f"Localhost URL without port detected: {url}")

            self.logger.debug(f"URL validation successful: {url}")
            return True, url

        except Exception as e:
            error_msg = f"URL validation error for '{original_url}': {e}"
            self.logger.exception(error_msg)
            return False, error_msg

    def add_bookmark(
        self,
        title: str,
        url: str,
        description: str = "",
        tags: str = "",
        folder: str = "Default",
    ) -> tuple[bool, str]:
        """
        Add a new bookmark with enhanced URL validation

        Returns:
            tuple: (success, message)
        """
        try:
            # Validate URL format
            is_valid, processed_url_or_error = self._validate_url(url)
            if not is_valid:
                error_msg = f"URL validation failed: {processed_url_or_error}"
                self.logger.warning(error_msg)
                return False, error_msg

            # Use the processed URL
            validated_url = processed_url_or_error

            # Validate required fields
            if not title.strip():
                error_msg = "Title cannot be empty"
                self.logger.warning(error_msg)
                return False, error_msg

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            current_time = local_now().isoformat()
            cursor.execute(
                """
                INSERT INTO bookmarks (title, url, description, tags,
                                     folder, created_date, modified_date)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    title.strip(),
                    validated_url,
                    description,
                    tags,
                    folder,
                    current_time,
                    current_time,
                ),
            )

            conn.commit()
            conn.close()
            success_msg = f"Successfully added bookmark: {title}"
            self.logger.info(success_msg)
            return True, success_msg
        except ValueError as e:
            error_msg = f"Validation error adding bookmark: {e}"
            self.logger.error(error_msg)
            return False, error_msg
        except sqlite3.Error as e:
            error_msg = f"Database error adding bookmark: {e}"
            self.logger.error(error_msg)
            self.logger.error(f"Bookmark details: title='{title}', url='{url}'")
            return False, error_msg
        except Exception as e:
            error_msg = f"Unexpected error adding bookmark: {e}"
            self.logger.critical(error_msg, exc_info=True)
            self.logger.critical(f"Bookmark details: title='{title}', url='{url}'")
            return False, error_msg

    def update_bookmark(
        self,
        bookmark_id: int,
        title: str,
        url: str,
        description: str = "",
        tags: str = "",
        folder: str = "Default",
    ) -> bool:
        """Update an existing bookmark"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            current_time = local_now().isoformat()
            cursor.execute(
                """
                UPDATE bookmarks
                SET title=?, url=?, description=?, tags=?, folder=?, modified_date=?
                WHERE id=?
            """,
                (
                    title,
                    url,
                    description,
                    tags,
                    folder,
                    current_time,
                    bookmark_id,
                ),
            )

            conn.commit()
            conn.close()
            self.logger.info(f"Successfully updated bookmark ID {bookmark_id}")
            return True
        except sqlite3.Error as e:
            error_msg = f"Database error updating bookmark ID {bookmark_id}: {e}"
            self.logger.error(error_msg)
            return False
        except Exception as e:
            error_msg = f"Unexpected error updating bookmark ID {bookmark_id}: {e}"
            self.logger.critical(error_msg, exc_info=True)
            return False

    def delete_bookmark(self, bookmark_id: int) -> bool:
        """Delete a bookmark"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("DELETE FROM bookmarks WHERE id=?", (bookmark_id,))

            conn.commit()
            conn.close()
            self.logger.info(f"Successfully deleted bookmark ID {bookmark_id}")
            return True
        except sqlite3.Error as e:
            error_msg = f"Database error deleting bookmark ID {bookmark_id}: {e}"
            self.logger.error(error_msg)
            return False
        except Exception as e:
            error_msg = f"Unexpected error deleting bookmark ID {bookmark_id}: {e}"
            self.logger.critical(error_msg, exc_info=True)
            return False

    def get_all_bookmarks(self) -> list[dict]:
        """Get all bookmarks"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT id, title, url, description, tags, folder, created_date, modified_date, visit_count, favorite
                FROM bookmarks ORDER BY created_date DESC
            """
            )

            bookmarks = []
            for row in cursor.fetchall():
                bookmarks.append(
                    {
                        "id": row[0],
                        "title": row[1],
                        "url": row[2],
                        "description": row[3],
                        "tags": row[4],
                        "folder": row[5],
                        "created_date": row[6],
                        "modified_date": row[7],
                        "visit_count": row[8],
                        "favorite": row[9],
                    }
                )

            conn.close()
            self.logger.debug(f"Retrieved {len(bookmarks)} bookmarks")
            return bookmarks
        except sqlite3.Error as e:
            error_msg = f"Database error getting bookmarks: {e}"
            self.logger.error(error_msg)
            return []
        except Exception as e:
            error_msg = f"Unexpected error getting bookmarks: {e}"
            self.logger.critical(error_msg, exc_info=True)
            return []

    def search_bookmarks(self, query: str, field: str = "all") -> list[dict]:
        """Search bookmarks by various criteria"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            query = f"%{query}%"

            if field == "title":
                cursor.execute("SELECT * FROM bookmarks WHERE title LIKE ?", (query,))
            elif field == "url":
                cursor.execute("SELECT * FROM bookmarks WHERE url LIKE ?", (query,))
            elif field == "tags":
                cursor.execute("SELECT * FROM bookmarks WHERE tags LIKE ?", (query,))
            elif field == "description":
                cursor.execute(
                    "SELECT * FROM bookmarks WHERE description LIKE ?",
                    (query,),
                )
            else:  # search all fields
                cursor.execute(
                    """
                    SELECT * FROM bookmarks
                    WHERE title LIKE ? OR url LIKE ? OR tags LIKE ? OR description LIKE ?
                """,
                    (query, query, query, query),
                )

            bookmarks = []
            for row in cursor.fetchall():
                bookmarks.append(
                    {
                        "id": row[0],
                        "title": row[1],
                        "url": row[2],
                        "description": row[3],
                        "tags": row[4],
                        "folder": row[5],
                        "created_date": row[6],
                        "modified_date": row[7],
                        "visit_count": row[8],
                        "favorite": row[9],
                    }
                )

            conn.close()
            self.logger.debug(
                f"Search returned {len(bookmarks)} bookmarks for query: {query}"
            )
            return bookmarks
        except sqlite3.Error as e:
            error_msg = f"Database error searching bookmarks for '{query}': {e}"
            self.logger.error(error_msg)
            return []
        except Exception as e:
            error_msg = f"Unexpected error searching bookmarks for '{query}': {e}"
            self.logger.critical(error_msg, exc_info=True)
            return []

    def get_all_tags(self) -> list[str]:
        """Get all unique tags"""
        try:
            bookmarks = self.get_all_bookmarks()
            all_tags = set()
            for bookmark in bookmarks:
                if bookmark["tags"]:
                    tags = [tag.strip() for tag in bookmark["tags"].split(",")]
                    all_tags.update(tags)
            return sorted(all_tags)
        except Exception:
            # Get logger from static context - using module-level logger
            logger = logging.getLogger("BookmarkModel")
            logger.exception('Error getting tags')
            return []

    def get_all_folders(self) -> list[str]:
        """Get all unique folders"""
        try:
            bookmarks = self.get_all_bookmarks()
            folders = set()
            for bookmark in bookmarks:
                if bookmark["folder"]:
                    folders.add(bookmark["folder"])
            return sorted(folders)
        except Exception:
            self.logger.exception('Error getting folders')
            return []

    def get_tags_and_folders(self) -> tuple[list[str], list[str]]:
        """Get all unique tags and folders in a single database call"""
        try:
            bookmarks = self.get_all_bookmarks()
            all_tags = set()
            folders = set()

            for bookmark in bookmarks:
                if bookmark["tags"]:
                    tags = [tag.strip() for tag in bookmark["tags"].split(",")]
                    all_tags.update(tags)
                if bookmark["folder"]:
                    folders.add(bookmark["folder"])

            return sorted(all_tags), sorted(folders)
        except Exception:
            self.logger.exception('Error getting tags and folders')
            return [], []


class BookmarkImporter:
    """Handle bookmark import from various formats"""

    @staticmethod
    def import_from_html(file_path: str) -> list[dict]:
        """Import bookmarks from HTML file (browser export)"""
        bookmarks = []
        try:
            with open(file_path, "r", encoding="utf-8") as file:
                content = file.read()

            # Parse HTML bookmark structure
            link_pattern = r'<A HREF="([^"]*)"[^>]*>([^<]*)</A>'
            folder_pattern = r"<H3[^>]*>([^<]*)</H3>"

            current_folder = "Imported"
            lines = content.split("\n")

            for line in lines:
                # Check for folder
                folder_match = re.search(folder_pattern, line, re.IGNORECASE)
                if folder_match:
                    current_folder = folder_match.group(1).strip()
                    continue

                # Check for bookmark
                link_match = re.search(link_pattern, line, re.IGNORECASE)
                if link_match:
                    url = link_match.group(1)
                    title = html.unescape(link_match.group(2))

                    bookmarks.append(
                        {
                            "title": title,
                            "url": url,
                            "description": "",
                            "tags": "",
                            "folder": current_folder,
                        }
                    )

        except (OSError, UnicodeError) as e:
            print(f"Error importing HTML bookmarks: {e}")

        return bookmarks

    @staticmethod
    def import_from_json(file_path: str) -> list[dict]:
        """Import bookmarks from JSON file"""
        bookmarks: list[dict] = []
        try:
            with open(file_path, "r", encoding="utf-8") as file:
                data = json.load(file)

            BookmarkImporter._process_json_data(data, bookmarks)

        except Exception as e:
            # Arbitrary JSON structures can fail in many ways; report and keep partial results
            logger.debug("JSON bookmark import failed", exc_info=True)
            print(f"Error importing JSON bookmarks: {e}")

        return bookmarks

    @staticmethod
    def _process_json_data(data: Any, bookmarks: list[dict]) -> None:
        """Process JSON data and extract bookmarks"""
        if isinstance(data, list):
            BookmarkImporter._process_json_list(data, bookmarks)
        elif isinstance(data, dict):
            BookmarkImporter._extract_bookmarks_recursive(data, bookmarks)

    @staticmethod
    def _process_json_list(data: list[dict], bookmarks: list[dict]) -> None:
        """Process JSON list format bookmarks"""
        for item in data:
            if BookmarkImporter._is_valid_bookmark_item(item):
                bookmark = BookmarkImporter._create_bookmark_from_item(item, "Imported")
                bookmarks.append(bookmark)

    @staticmethod
    def _extract_bookmarks_recursive(
        obj: Any, bookmarks: list[dict], folder: str = "Imported"
    ) -> None:
        """Recursively extract bookmarks from nested JSON structure"""
        if isinstance(obj, dict):
            if BookmarkImporter._is_valid_bookmark_item(obj):
                bookmark = BookmarkImporter._create_bookmark_from_item(obj, folder)
                bookmarks.append(bookmark)
            else:
                for key, value in obj.items():
                    if isinstance(value, (dict, list)):
                        BookmarkImporter._extract_bookmarks_recursive(
                            value, bookmarks, key
                        )
        elif isinstance(obj, list):
            for item in obj:
                BookmarkImporter._extract_bookmarks_recursive(item, bookmarks, folder)

    @staticmethod
    def _is_valid_bookmark_item(item: dict) -> bool:
        """Check if item contains required bookmark fields"""
        return "url" in item and "title" in item

    @staticmethod
    def _create_bookmark_from_item(item: dict, default_folder: str) -> dict:
        """Create standardized bookmark dictionary from item"""
        return {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "description": item.get("description", ""),
            "tags": item.get("tags", ""),
            "folder": item.get("folder", default_folder),
        }

    @staticmethod
    def import_from_csv(file_path: str) -> list[dict]:
        """Import bookmarks from CSV file"""
        bookmarks = []
        try:
            with open(file_path, "r", encoding="utf-8") as file:
                reader = csv.DictReader(file)
                for row in reader:
                    bookmarks.append(
                        {
                            "title": row.get("title", row.get("Title", "")),
                            "url": row.get("url", row.get("URL", "")),
                            "description": row.get(
                                "description", row.get("Description", "")
                            ),
                            "tags": row.get("tags", row.get("Tags", "")),
                            "folder": row.get("folder", row.get("Folder", "Imported")),
                        }
                    )
        except (OSError, UnicodeError, csv.Error) as e:
            print(f"Error importing CSV bookmarks: {e}")

        return bookmarks


class BookmarkExporter:
    """Handle bookmark export to various formats"""

    @staticmethod
    def export_to_html(bookmarks: list[dict], file_path: str) -> bool:
        """Export bookmarks to HTML format"""
        try:
            with open(file_path, "w", encoding="utf-8") as file:
                file.write("<!DOCTYPE NETSCAPE-Bookmark-file-1>\n")
                file.write(
                    '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">\n'
                )
                file.write("<TITLE>Bookmarks</TITLE>\n")
                file.write("<H1>Bookmarks Menu</H1>\n\n")
                file.write("<DL><p>\n")

                # Group by folder
                folders: dict[str, list[dict]] = {}
                for bookmark in bookmarks:
                    folder = bookmark.get("folder", "Default")
                    if folder not in folders:
                        folders[folder] = []
                    folders[folder].append(bookmark)

                for folder, folder_bookmarks in folders.items():
                    if folder != "Default":
                        file.write(f"    <DT><H3>{html.escape(folder)}</H3>\n")
                        file.write("    <DL><p>\n")

                    for bookmark in folder_bookmarks:
                        title = html.escape(bookmark["title"])
                        url = html.escape(bookmark["url"])
                        file.write(f'        <DT><A HREF="{url}">{title}</A>\n')

                    if folder != "Default":
                        file.write("    </DL><p>\n")

                file.write("</DL><p>\n")

            return True
        except OSError as e:
            print(f"File operation error exporting to HTML: {e}")
            return False
        except UnicodeError as e:
            print(f"Encoding error exporting to HTML: {e}")
            return False
        except (KeyError, TypeError, AttributeError) as e:
            print(f"Unexpected error exporting to HTML: {e}")
            return False

    @staticmethod
    def export_to_json(bookmarks: list[dict], file_path: str) -> bool:
        """Export bookmarks to JSON format"""
        try:
            with open(file_path, "w", encoding="utf-8") as file:
                json.dump(bookmarks, file, indent=2, ensure_ascii=False)
            return True
        except OSError as e:
            print(f"File operation error exporting to JSON: {e}")
            return False
        except (TypeError, ValueError) as e:
            print(f"JSON serialization error: {e}")
            return False
        except RecursionError as e:
            print(f"Unexpected error exporting to JSON: {e}")
            return False

    @staticmethod
    def export_to_csv(bookmarks: list[dict], file_path: str) -> bool:
        """Export bookmarks to CSV format"""
        try:
            with open(file_path, "w", newline="", encoding="utf-8") as file:
                fieldnames = [
                    "title",
                    "url",
                    "description",
                    "tags",
                    "folder",
                    "created_date",
                ]
                writer = csv.DictWriter(file, fieldnames=fieldnames)
                writer.writeheader()
                for bookmark in bookmarks:
                    writer.writerow(bookmark)
            return True
        except (OSError, UnicodeError, ValueError, csv.Error) as e:
            print(f"Error exporting to CSV: {e}")
            return False


class BookmarkDialog(QDialog):
    """Dialog for adding/editing bookmarks"""

    def __init__(self, parent=None, bookmark=None):
        super().__init__(parent)
        self.bookmark = bookmark
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Add Bookmark" if not self.bookmark else "Edit Bookmark")
        self.setModal(True)
        self.resize(500, 400)

        layout = QVBoxLayout(self)

        # Form fields
        form_layout = QGridLayout()

        # Title
        form_layout.addWidget(_ui_widget(QLabel, 'Legacy.secd11fd9f6ba3ceb', 'setText'), 0, 0)
        self.title_edit = TextInput("Title") if COMPONENTS_AVAILABLE else QLineEdit()
        _ui_bind(self.title_edit, 'setAccessibleName', 'Legacy.s717ab8ff450d4135')
        form_layout.addWidget(self.title_edit, 0, 1)

        # URL
        form_layout.addWidget(_ui_widget(QLabel, 'Legacy.s734fd77b36107c77', 'setText'), 1, 0)
        self.url_edit = TextInput("URL") if COMPONENTS_AVAILABLE else QLineEdit()
        _ui_bind(self.url_edit, 'setAccessibleName', 'Legacy.s28bff7410f8cb75c')
        form_layout.addWidget(self.url_edit, 1, 1)

        # Description
        form_layout.addWidget(_ui_widget(QLabel, 'Legacy.s0cf2814604b4c9ad', 'setText'), 2, 0)
        self.description_edit = QTextEdit()
        _ui_bind(self.description_edit, 'setAccessibleName', 'Legacy.s6b62ff5df49f466d')
        self.description_edit.setMaximumHeight(100)
        form_layout.addWidget(self.description_edit, 2, 1)

        # Tags
        form_layout.addWidget(_ui_widget(QLabel, 'Legacy.s865658f888f2c502', 'setText'), 3, 0)
        self.tags_edit = TextInput("Tags", "Enter tags separated by commas") if COMPONENTS_AVAILABLE else QLineEdit()
        _ui_bind(self.tags_edit, 'setAccessibleName', 'Legacy.s38f36620e7357493')
        form_layout.addWidget(self.tags_edit, 3, 1)

        # Folder
        form_layout.addWidget(_ui_widget(QLabel, 'Legacy.sa6b3283eb666a921', 'setText'), 4, 0)
        self.folder_edit = TextInput("Folder") if COMPONENTS_AVAILABLE else QLineEdit()
        _ui_bind(self.folder_edit, 'setAccessibleName', 'Legacy.s582666f3e774b171')
        self.folder_edit.setText("Default")
        form_layout.addWidget(self.folder_edit, 4, 1)

        layout.addLayout(form_layout)

        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # Populate fields if editing
        if self.bookmark:
            self.title_edit.setText(self.bookmark.get("title", ""))
            self.url_edit.setText(self.bookmark.get("url", ""))
            self.description_edit.setPlainText(self.bookmark.get("description", ""))
            self.tags_edit.setText(self.bookmark.get("tags", ""))
            self.folder_edit.setText(self.bookmark.get("folder", "Default"))

    def get_bookmark_data(self):
        """Get bookmark data from form"""
        return {
            "title": self.title_edit.text().strip(),
            "url": self.url_edit.text().strip(),
            "description": self.description_edit.toPlainText().strip(),
            "tags": self.tags_edit.text().strip(),
            "folder": self.folder_edit.text().strip() or "Default",
        }


class BookmarkManagerGUI(QMainWindow):
    """Main Bookmark Manager GUI"""

    def __init__(self):
        super().__init__()
        _ui_bind(self, 'setWindowTitle', 'Legacy.s2f2e51e1a4ebbaf6')
        self.setGeometry(200, 200, 1000, 700)

        # Create central widget and main layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)

        # Initialize logging
        if LOGGING_AVAILABLE:
            log_manager = LogManager()
            self.logger = log_manager.get_logger(self.__class__.__name__)
        else:
            # Fallback to standard logging
            self.logger = logging.getLogger(self.__class__.__name__)
            if not self.logger.handlers:
                handler = logging.StreamHandler()
                formatter = logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )
                handler.setFormatter(formatter)
                self.logger.addHandler(handler)
                self.logger.setLevel(logging.INFO)

        self.model = BookmarkModel()
        self.current_bookmarks = []
        self.logger.info("BookmarkManagerGUI initialized successfully")
        self.init_ui()
        make_central_widget_scrollable(self)
        self.load_bookmarks()
        self._setup_menu_callbacks()

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        if hasattr(self, "menu_manager"):
            # Register tool-specific callbacks
            self.menu_manager.register_callback(
                "show_preferences", self.show_preferences
            )
            self.menu_manager.register_callback("refresh", self.refresh_view)
            self.menu_manager.register_callback("export_data", self.export_bookmarks)
            self.menu_manager.register_callback("import_data", self.import_bookmarks)

    def show_preferences(self):
        """Show Bookmark Manager preferences."""
        QMessageBox.information(
            self,
            "Bookmark Manager Preferences",
            "Bookmark Manager preferences:\n\n"
            "• Default bookmark folders\n"
            "• Import/export formats\n"
            "• Search and filter options\n"
            "• Database backup settings\n\n"
            "Advanced preferences coming soon!",
        )

    def refresh_view(self):
        """Refresh the bookmark manager interface."""
        self.load_bookmarks()
        if hasattr(self, "status_bar"):
            self.status_bar.showMessage("Interface refreshed", 3000)
        QMessageBox.information(
            self, "Refresh", "Bookmark interface refreshed successfully."
        )

    def init_ui(self):
        """Initialize the user interface"""
        # Use the existing main layout from StandardWindow
        layout = self.main_layout

        # Create toolbar
        toolbar = self.create_toolbar()
        layout.addWidget(toolbar)

        # Create main content area
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(content_splitter)

        # Left panel - Filters and Categories
        left_panel = self.create_left_panel()
        content_splitter.addWidget(left_panel)

        # Right panel - Bookmark list and details
        right_panel = self.create_right_panel()
        content_splitter.addWidget(right_panel)

        # Set splitter proportions
        content_splitter.setSizes([250, 750])

        # Create status bar
        if not hasattr(self, "status_bar"):
            status_bar = self.statusBar()
            if status_bar is None:
                status_bar = QStatusBar(self)
                self.setStatusBar(status_bar)
            self.status_bar: QStatusBar = status_bar
        self.status_bar.showMessage("Ready")

    def create_toolbar(self):
        """Create toolbar with main actions"""
        toolbar_widget = QWidget()
        # Actions on one row, search on the next: together they do not fit
        # the 800px default window width.
        toolbar_rows = QVBoxLayout(toolbar_widget)
        toolbar_rows.setContentsMargins(0, 0, 0, 0)
        toolbar_layout = QHBoxLayout()
        search_layout = QHBoxLayout()
        toolbar_rows.addLayout(toolbar_layout)
        toolbar_rows.addLayout(search_layout)

        # Add bookmark button
        add_btn = _ui_widget(PrimaryButton, 'Legacy.s7d02d990babdf216', 'setText') if COMPONENTS_AVAILABLE else _ui_widget(QPushButton, 'Legacy.s7d02d990babdf216', 'setText')
        _ui_bind(add_btn, 'setAccessibleName', 'Legacy.sb5255f4dadf0e816')
        add_btn.clicked.connect(self.add_bookmark)
        toolbar_layout.addWidget(add_btn)

        # Edit bookmark button
        edit_btn = _ui_widget(SecondaryButton, 'Legacy.s464c4ffd019e1e96', 'setText') if COMPONENTS_AVAILABLE else _ui_widget(QPushButton, 'Legacy.s464c4ffd019e1e96', 'setText')
        _ui_bind(edit_btn, 'setAccessibleName', 'Legacy.s0fbc7a7f4685d957')
        edit_btn.clicked.connect(self.edit_bookmark)
        toolbar_layout.addWidget(edit_btn)

        # Delete bookmark button
        delete_btn = _ui_widget(SecondaryButton, 'Legacy.se2d0a54968ead24e', 'setText') if COMPONENTS_AVAILABLE else _ui_widget(QPushButton, 'Legacy.se2d0a54968ead24e', 'setText')
        _ui_bind(delete_btn, 'setAccessibleName', 'Legacy.sc49d1ca1d9a41b0d')
        delete_btn.clicked.connect(self.delete_bookmark)
        toolbar_layout.addWidget(delete_btn)

        toolbar_layout.addWidget(QFrame())  # Separator

        # Import button
        import_btn = _ui_widget(SecondaryButton, 'Legacy.s2cff9baabf56ca00', 'setText') if COMPONENTS_AVAILABLE else _ui_widget(QPushButton, 'Legacy.s2cff9baabf56ca00', 'setText')
        _ui_bind(import_btn, 'setAccessibleName', 'Legacy.se39ba79b8f3f9001')
        import_btn.clicked.connect(self.import_bookmarks)
        toolbar_layout.addWidget(import_btn)

        # Export button
        export_btn = _ui_widget(SecondaryButton, 'Legacy.s3664895579f0a7e6', 'setText') if COMPONENTS_AVAILABLE else _ui_widget(QPushButton, 'Legacy.s3664895579f0a7e6', 'setText')
        _ui_bind(export_btn, 'setAccessibleName', 'Legacy.sc4e230961250a02f')
        export_btn.clicked.connect(self.export_bookmarks)
        toolbar_layout.addWidget(export_btn)

        toolbar_layout.addStretch()

        # Search box
        search_label = _ui_widget(QLabel, 'Legacy.sbd689c15b2ca8b8c', 'setText')
        search_layout.addWidget(search_label)

        self.search_box = TextInput("Search", "Search bookmarks...") if COMPONENTS_AVAILABLE else QLineEdit()
        _ui_bind(self.search_box, 'setAccessibleName', 'Legacy.sf7e62e8448fcc316')
        self.search_box.textChanged.connect(self.search_bookmarks)
        search_layout.addWidget(self.search_box, 1)

        return toolbar_widget

    def create_left_panel(self):
        """Create left panel with filters and categories"""
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # Search filters
        filter_group = _ui_widget(QGroupBox, 'Legacy.s9fc1b712bbe275f1', 'setTitle')
        filter_layout = QVBoxLayout(filter_group)

        self.search_field_combo = QComboBox()
        _ui_bind(self.search_field_combo, 'setAccessibleName', 'Legacy.s7c15a696cd28d06d')
        self.search_field_combo.addItems(
            ["All Fields", "Title", "URL", "Tags", "Description"]
        )
        filter_layout.addWidget(_ui_widget(QLabel, 'Legacy.s2e2af39e4acaf21a', 'setText'))
        filter_layout.addWidget(self.search_field_combo)

        layout.addWidget(filter_group)

        # Folders
        folders_group = _ui_widget(QGroupBox, 'Legacy.sc4d6bb200f4c058a', 'setTitle')
        folders_layout = QVBoxLayout(folders_group)

        self.folders_list = QListWidget()
        _ui_bind(self.folders_list, 'setAccessibleName', 'Legacy.s9a33cd7d64ec1c68')
        self.folders_list.itemClicked.connect(self.filter_by_folder)
        folders_layout.addWidget(self.folders_list)

        layout.addWidget(folders_group)

        # Tags
        tags_group = _ui_widget(QGroupBox, 'Legacy.s1331275bc537b4c2', 'setTitle')
        tags_layout = QVBoxLayout(tags_group)

        self.tags_list = QListWidget()
        _ui_bind(self.tags_list, 'setAccessibleName', 'Legacy.sc27756cf08c89d1d')
        self.tags_list.itemClicked.connect(self.filter_by_tag)
        tags_layout.addWidget(self.tags_list)

        layout.addWidget(tags_group)

        layout.addStretch()

        return panel

    def create_right_panel(self):
        """Create right panel with bookmark list and details"""
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # Bookmark table
        self.bookmark_table = QTableWidget()
        _ui_bind(self.bookmark_table, 'setAccessibleName', 'Legacy.s76f2550bbb01abeb')
        self.bookmark_table.setColumnCount(6)
        self.bookmark_table.setHorizontalHeaderLabels(
            ["Title", "URL", "Tags", "Folder", "Created", "Actions"]
        )

        # Configure table
        header = self.bookmark_table.horizontalHeader()
        if header is not None:
            header.setStretchLastSection(True)
            header.setSectionResizeMode(0, QHeaderView.Stretch)  # Title column
            header.setSectionResizeMode(1, QHeaderView.Stretch)  # URL column

        self.bookmark_table.itemDoubleClicked.connect(self.edit_bookmark)
        layout.addWidget(self.bookmark_table)

        return panel

    def load_bookmarks(self):
        """Load all bookmarks into the table"""
        self.current_bookmarks = self.model.get_all_bookmarks()
        self.populate_table(self.current_bookmarks)
        self.update_filters()
        self.status_bar.showMessage(f"Loaded {len(self.current_bookmarks)} bookmarks")

    def populate_table(self, bookmarks):
        """Populate the bookmark table with data"""
        self.bookmark_table.setRowCount(len(bookmarks))

        for row, bookmark in enumerate(bookmarks):
            # Title
            title_item = QTableWidgetItem(bookmark["title"])
            title_item.setData(Qt.ItemDataRole.UserRole, bookmark["id"])
            self.bookmark_table.setItem(row, 0, title_item)

            # URL
            self.bookmark_table.setItem(row, 1, QTableWidgetItem(bookmark["url"]))

            # Tags
            self.bookmark_table.setItem(row, 2, QTableWidgetItem(bookmark["tags"]))

            # Folder
            self.bookmark_table.setItem(row, 3, QTableWidgetItem(bookmark["folder"]))

            # Created date
            created_date = (
                bookmark["created_date"][:10] if bookmark["created_date"] else ""
            )
            self.bookmark_table.setItem(row, 4, QTableWidgetItem(created_date))

            # Actions (placeholder)
            self.bookmark_table.setItem(row, 5, QTableWidgetItem(""))

    def update_filters(self):
        """Update filter lists with current data"""
        # Update folders list
        self.folders_list.clear()
        folders = self.model.get_all_folders()
        self.folders_list.addItem("All Folders")
        for folder in folders:
            self.folders_list.addItem(folder)

        # Update tags list
        self.tags_list.clear()
        tags = self.model.get_all_tags()
        self.tags_list.addItem("All Tags")
        for tag in tags:
            self.tags_list.addItem(tag)

    def add_bookmark(self):
        """Add a new bookmark"""
        dialog = BookmarkDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_bookmark_data()
            if data["title"] and data["url"]:
                added, _message = self.model.add_bookmark(**data)
                if added:
                    self.load_bookmarks()
                    self.status_bar.showMessage("Bookmark added successfully")
                else:
                    QMessageBox.warning(self, "Error", "Failed to add bookmark")
            else:
                QMessageBox.warning(self, "Error", "Title and URL are required")

    def edit_bookmark(self):
        """Edit selected bookmark"""
        current_row = self.bookmark_table.currentRow()
        if current_row < 0:
            return

        id_item = self.bookmark_table.item(current_row, 0)
        if id_item is None:
            return
        bookmark_id = id_item.data(Qt.ItemDataRole.UserRole)
        bookmark = self._find_bookmark_by_id(bookmark_id)

        if bookmark:
            self._show_edit_dialog(bookmark, bookmark_id)

    def _find_bookmark_by_id(self, bookmark_id: int) -> dict | None:
        """Find bookmark in current list by ID"""
        return next((b for b in self.current_bookmarks if b["id"] == bookmark_id), None)

    def _show_edit_dialog(self, bookmark: dict, bookmark_id: int) -> None:
        """Show edit dialog and handle bookmark update"""
        dialog = BookmarkDialog(self, bookmark)
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_bookmark_data()
            self._process_bookmark_update(bookmark_id, data)

    def _process_bookmark_update(self, bookmark_id: int, data: dict) -> None:
        """Process bookmark update with validation"""
        if not self._validate_bookmark_data(data):
            QMessageBox.warning(self, "Error", "Title and URL are required")
            return

        if self.model.update_bookmark(bookmark_id, **data):
            self.load_bookmarks()
            self.status_bar.showMessage("Bookmark updated successfully")
        else:
            QMessageBox.warning(self, "Error", "Failed to update bookmark")

    def _validate_bookmark_data(self, data: dict) -> bool:
        """Validate bookmark data has required fields"""
        return bool(data.get("title") and data.get("url"))

    def delete_bookmark(self):
        """Delete selected bookmark"""
        current_row = self.bookmark_table.currentRow()
        id_item = self.bookmark_table.item(current_row, 0) if current_row >= 0 else None
        if id_item is not None:
            bookmark_id = id_item.data(Qt.ItemDataRole.UserRole)
            bookmark_title = id_item.text()

            reply = QMessageBox.question(
                self,
                "Confirm Delete",
                f"Are you sure you want to delete the bookmark '{bookmark_title}'?",
                QMessageBox.Yes | QMessageBox.No,
            )

            if reply == QMessageBox.Yes:
                if self.model.delete_bookmark(bookmark_id):
                    self.load_bookmarks()
                    self.status_bar.showMessage("Bookmark deleted successfully")
                else:
                    QMessageBox.warning(self, "Error", "Failed to delete bookmark")

    def search_bookmarks(self):
        """Search bookmarks based on search box input"""
        query = self.search_box.text().strip()
        if query:
            field_map = {
                "All Fields": "all",
                "Title": "title",
                "URL": "url",
                "Tags": "tags",
                "Description": "description",
            }
            field = field_map.get(self.search_field_combo.currentText(), "all")
            bookmarks = self.model.search_bookmarks(query, field)
            self.populate_table(bookmarks)
            self.status_bar.showMessage(f"Found {len(bookmarks)} matching bookmarks")
        else:
            self.load_bookmarks()

    def filter_by_folder(self, item):
        """Filter bookmarks by selected folder"""
        folder = item.text()
        if folder == "All Folders":
            self.load_bookmarks()
        else:
            bookmarks = [b for b in self.current_bookmarks if b["folder"] == folder]
            self.populate_table(bookmarks)
            self.status_bar.showMessage(
                f"Showing {len(bookmarks)} bookmarks in '{folder}'"
            )

    def filter_by_tag(self, item):
        """Filter bookmarks by selected tag"""
        tag = item.text()
        if tag == "All Tags":
            self.load_bookmarks()
        else:
            bookmarks = [
                b for b in self.current_bookmarks if tag in (b["tags"] or "").split(",")
            ]
            self.populate_table(bookmarks)
            self.status_bar.showMessage(
                f"Showing {len(bookmarks)} bookmarks with tag '{tag}'"
            )

    def import_bookmarks(self):
        """Import bookmarks from file"""
        file_path = self._get_import_file_path()
        if not file_path:
            return

        try:
            bookmarks = self._load_bookmarks_from_file(file_path)
            if bookmarks is None:
                return

            imported_count = self._add_imported_bookmarks(bookmarks)
            self._show_import_success(imported_count)

        except Exception as e:
            logger.exception("Bookmark import failed")
            self._show_import_error(e)

    def _get_import_file_path(self) -> str | None:
        """Get file path for bookmark import"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Bookmarks",
            "",
            "HTML Files (*.html);;JSON Files (*.json);;CSV Files (*.csv)",
        )
        return file_path if file_path else None

    def _load_bookmarks_from_file(self, file_path: str) -> list[dict] | None:
        """Load bookmarks from file based on extension"""
        if file_path.endswith(".html"):
            return BookmarkImporter.import_from_html(file_path)
        elif file_path.endswith(".json"):
            return BookmarkImporter.import_from_json(file_path)
        elif file_path.endswith(".csv"):
            return BookmarkImporter.import_from_csv(file_path)
        else:
            QMessageBox.warning(self, "Error", "Unsupported file format")
            return None

    def _add_imported_bookmarks(self, bookmarks: list[dict]) -> int:
        """Add imported bookmarks to database and return count"""
        imported_count = 0
        for bookmark in bookmarks:
            if bookmark["title"] and bookmark["url"]:
                added, _message = self.model.add_bookmark(**bookmark)
                if added:
                    imported_count += 1
        return imported_count

    def _show_import_success(self, imported_count: int) -> None:
        """Show import success message and refresh view"""
        self.load_bookmarks()
        self.status_bar.showMessage(f"Imported {imported_count} bookmarks")
        QMessageBox.information(
            self,
            "Import Complete",
            f"Successfully imported {imported_count} bookmarks",
        )

    def _show_import_error(self, error: Exception) -> None:
        """Show import error message"""
        QMessageBox.critical(
            self, "Import Error", f"Failed to import bookmarks: {error!s}"
        )

    def export_bookmarks(self):
        """Export bookmarks to file"""
        file_path, file_type = QFileDialog.getSaveFileName(
            self,
            "Export Bookmarks",
            "",
            "HTML Files (*.html);;JSON Files (*.json);;CSV Files (*.csv)",
        )

        if file_path:
            try:
                bookmarks = self.model.get_all_bookmarks()

                success = False
                if file_type.startswith("HTML"):
                    success = BookmarkExporter.export_to_html(bookmarks, file_path)
                elif file_type.startswith("JSON"):
                    success = BookmarkExporter.export_to_json(bookmarks, file_path)
                elif file_type.startswith("CSV"):
                    success = BookmarkExporter.export_to_csv(bookmarks, file_path)

                if success:
                    self.status_bar.showMessage(f"Exported {len(bookmarks)} bookmarks")
                    QMessageBox.information(
                        self,
                        "Export Complete",
                        f"Successfully exported {len(bookmarks)} bookmarks",
                    )
                else:
                    QMessageBox.warning(
                        self, "Export Error", "Failed to export bookmarks"
                    )

            except Exception as e:
                logger.exception("Bookmark export failed")
                QMessageBox.critical(
                    self,
                    "Export Error",
                    f"Failed to export bookmarks: {e!s}",
                )


def main():
    """Main entry point for testing"""
    app = QApplication(sys.argv)
    window = BookmarkManagerGUI()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
