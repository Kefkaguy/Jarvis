"""The few native dialogs that remain, in the same colours as the page."""
STYLE = """
QDialog,QMessageBox{background:#111316;color:#eceef0}
QDialog QWidget,QMessageBox QWidget{color:#eceef0;font:14px 'Segoe UI Variable Text','Segoe UI'}
QDialog QPushButton,QMessageBox QPushButton,QDialog QLineEdit,QDialog QPlainTextEdit,QDialog QListView,QDialog QComboBox{
 background:#1b1f24;border:1px solid #2b3037;border-radius:8px;padding:8px 12px}
QDialog QPushButton:hover,QMessageBox QPushButton:hover{background:#262b32}
QDialog QLineEdit:focus{border-color:#58c0ff}
"""
