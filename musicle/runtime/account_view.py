"""A temporary native browser for one read-only music account."""
from threading import Event
import webbrowser

from PySide6.QtCore import Qt, QStringListModel, QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListView,
                               QPushButton, QVBoxLayout)
import accounts
import library


def browse(app, provider, value):
    dialog = QDialog(app)
    dialog.setWindowTitle(provider + "  /  Musicle")
    dialog.resize(700, 540)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(22, 22, 22, 22)
    layout.setSpacing(12)
    status = QLabel("Finish signing in to " + provider + " in your browser…")
    status.setWordWrap(True)
    status.setTextFormat(Qt.PlainText)
    layout.addWidget(status)
    search = QLineEdit()
    search.setPlaceholderText("Filter by title, artist, channel or playlist")
    layout.addWidget(search)
    music = QCheckBox("Only videos in YouTube’s Music category")
    music.setChecked(provider == accounts.YOUTUBE)
    music.setVisible(provider == accounts.YOUTUBE)
    layout.addWidget(music)
    view = QListView()
    view.setEditTriggers(QListView.NoEditTriggers)
    view.setUniformItemSizes(True)
    view.setStyleSheet("QListView{background:#10151d;border:0;padding:8px} QListView::item{padding:6px}")
    model = QStringListModel(view)
    view.setModel(model)
    layout.addWidget(view)
    info = QLabel("Double-click to open in " + provider + ". Account lists stay in memory until you disconnect. "
                  "For local recommendations, import a personal listening history file separately.")
    info.setWordWrap(True)
    layout.addWidget(info)
    actions = QHBoxLayout()
    layout.addLayout(actions)
    transfer = QPushButton("Save filtered likes and owned playlist tracks")
    transfer.setEnabled(False)
    transfer.setVisible(provider == accounts.SPOTIFY)
    actions.addWidget(transfer)
    actions.addStretch()
    close = QPushButton("Disconnect")
    close.clicked.connect(dialog.reject)
    actions.addWidget(close)
    cancelled = Event()
    listing, keys = None, []

    def display():
        if not listing or cancelled.is_set():
            return
        needle = search.text().casefold()
        keys.clear()
        lines = []
        for key, row in listing.rows.items():
            if music.isChecked() and not row["music"]:
                continue
            line = row["title"] + "   ·   " + row["artist"] + "   ·   " + ", ".join(row["groups"])
            if needle in line.casefold():
                lines.append(line)
                keys.append(key)
        model.setStringList(lines)
        text = f"{provider}   /   {len(keys):,} of {len(listing.rows):,} entries"
        if listing.missed:
            text += f"   ·   {listing.missed} unavailable entries or collections"
        if listing.warning:
            text += "\n" + listing.warning
        status.setText(text)
        transfer.setEnabled(any(k in listing.transferable for k in keys))

    def save():
        rows = [listing.rows[k] for k in keys if k in listing.transferable]
        transfer.setEnabled(False)
        def saved(count):
            if not cancelled.is_set():
                status.setText(f"{count:,} new credits saved to Library. Choose a track to find a recording.")
            app.surface.refresh_catalog()
        app.job(lambda: library.save(((r["artist"], r["title"]) for r in rows), account=True), saved, failed)

    def loaded(result):
        nonlocal listing
        if not cancelled.is_set():
            listing = result
            display()

    def failed(reason):
        if not cancelled.is_set():
            status.setText(reason)
            close.setText("Close")

    def progress(count):
        app.signal.emit(lambda: None if cancelled.is_set() else status.setText(f"Reading {provider}…   {count:,} entries"))

    def open_item(index):
        if listing and index.isValid() and index.row() < len(keys):
            webbrowser.open(listing.url(keys[index.row()]))

    delay = QTimer(dialog)
    delay.setSingleShot(True)
    delay.timeout.connect(display)
    search.textChanged.connect(lambda: delay.start(180))
    music.toggled.connect(display)
    view.doubleClicked.connect(open_item)
    transfer.clicked.connect(save)
    dialog.finished.connect(lambda _: cancelled.set())
    QTimer.singleShot(3600000, dialog.reject)
    app.job(lambda: accounts.read_account(provider, value, cancelled.is_set, progress), loaded, failed)
    dialog.exec()
    cancelled.set()
    listing = None
    dialog.deleteLater()
