# screens/mind_dump_screen.py - quick capture of a thought
#
# Simpler than a note: a few lines of text (MIND_DUMP_MAX_CHARS, 200), ENTER saves.  The thought goes to the
# Mind dump list (Notes -> Mind dump).  Editing it there turns it into a proper note: it moves to Notes
# (see NoteEditorScreen) and the user is told so.
# It opens from the clock (Aa) and from Notes -> Mind dump -> + [New item], and returns to where it came from.
# ESC on a screen with text asks for a second ESC, so a thought is not lost to a slip of the finger.

import time
from gfx import Lcd
from appconfig import cfg
from line_editor import LineEditor
from text_layout import layout, locate, scroll_to
from screens.base_screen import BaseScreen
from i18n import _

_FROM_MENU = ("MENU", {"menu_name": "NOTES_ROOT"})
COLS, ROWS, ROW_H = 36, 6, 13


class MindDumpScreen(BaseScreen):
    def __init__(self, app):
        super().__init__(app)
        self._return_to = _FROM_MENU
        self._armed = False
        self._top = 0
        self.edit = LineEditor("", 200)

    def on_enter(self, return_to=None, **kwargs):
        self.edit = LineEditor("", cfg.get("MIND_DUMP_MAX_CHARS"))
        self._return_to = return_to or _FROM_MENU
        self._armed = False
        self._top = 0
        self.app.keypad.set_text_mode(True)

    def on_exit(self):
        self.app.keypad.set_text_mode(False)

    def _leave(self):
        self.app.keypad.set_text_mode(False)
        name, kwargs = self._return_to
        self.app.set_screen(name, **kwargs)

    def _save(self):
        text = self.edit.buf.strip()
        if not text:
            self.app.renderer.render_alert(_("Write something first!"))
            time.sleep(0.6)
            return
        limit = cfg.get("NOTE_TITLE_MAX_LEN")
        title = self.app.storage.unique_title("MIND", text.split("\n")[0][:limit].rstrip(), limit)
        if self.app.storage.save_item("MIND", title, text):
            self.app.renderer.render_options(_("Saved to Mind dump!"))
        else:
            self.app.renderer.render_alert(_("Save failed!"))
        time.sleep(0.6)
        self._leave()

    def handle_input(self, action):
        if action == 'ESC':
            if self.edit.buf.strip() and not self._armed:
                self._armed = True
                return
            self._leave()
            return
        self._armed = False
        if action == 'ENTER':
            self._save()
        else:
            self.edit.handle(action)

    def render(self, renderer):
        renderer.clear()
        theme = renderer.theme
        Lcd.setTextSize(renderer.fonts["MENU_ITEM"])
        Lcd.setTextColor(theme["FG"], theme["BG"])
        renderer.draw_header(_("Mind dump"), 5, 5, 2, 205)
        renderer.render_keypad_mode_indicator(getattr(self.app, 'keypad', None))
        Lcd.drawRect(5, 22, 230, 88, theme["ACCENT"])
        box = renderer.text_box("editor")
        rows = box.layout([self.edit.buf])
        row, offset = locate(rows, 0, self.edit.cur)
        self._top = scroll_to(self._top, row, box.rows, len(rows))
        Lcd.setTextSize(box.size)
        for i in range(box.rows):
            n = self._top + i
            if n >= len(rows):
                break
            Lcd.drawString(self.edit.buf[rows[n][1]:rows[n][2]], 10, 26 + i * box.row_h)
        if self._top <= row < self._top + box.rows:
            buf, start = self.edit.buf, rows[row][1]
            x = 10 + box.x_of(buf[start:start + offset])          # where the letters before the cursor really end (not 6 px each)
            width = box.charw(buf[start + offset]) if start + offset < len(buf) else box.charw(" ")
            Lcd.fillRect(x, 26 + (row - self._top) * box.row_h + box.underline_dy(), width, 2, theme["ACCENT"])
        Lcd.setTextSize(renderer.fonts["MENU_ITEM"])
        counter = "%d/%d" % (len(self.edit.buf), self.edit.max_len)
        if self._armed:
            Lcd.setTextColor(theme["ERROR"], theme["BG"])
            Lcd.drawString(_("ESC again = discard the text"), 5, 115)
        else:
            Lcd.drawString(_("[ENTER] Save | [ESC] Discard"), 5, 115)
        Lcd.setTextColor(theme["FG"], theme["BG"])
        Lcd.drawString(counter, 235 - 6 * len(counter), 115)
