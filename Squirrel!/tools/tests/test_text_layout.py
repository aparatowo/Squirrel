# tools/tests/test_text_layout.py - wrapping by characters and by pixels (the large text), and where the cursor stands
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from text_layout import TextBox, layout, locate, wrap_line

_failed = []


def check(name, cond):
    if not cond:
        _failed.append(name)
        print("FAIL", name)


text = "hello wide world of text"
check("chars and 6 px a char wrap the same", wrap_line(text, 10) == wrap_line(text, 60, lambda c: 6))
check("12 px letters: half as many to a row", wrap_line(text, 60, lambda c: 12) == wrap_line(text, 5) or
      all(e - s <= 5 for s, e in wrap_line(text, 60, lambda c: 12)))
check("a proportional font: narrow letters pack more", len(wrap_line("iiiiiiiiiiiiiiii wwwwwwwwwwww", 60, lambda c: 3 if c == "i" else 9)) == 3)
check("a letter wider than the row is still placed", wrap_line("WWW", 5, lambda c: 12) == [(0, 1), (1, 2), (2, 3)])
check("empty line", wrap_line("", 40, lambda c: 6) == [(0, 0)] and layout(["", "a"], 40, lambda c: 6) == [(0, 0, 0), (1, 0, 1)])
rows = layout(["abc def ghi jkl"], 8)
check("cursor at the join of two rows belongs to the second", locate(rows, 0, rows[0][2])[0] == 1)

box = TextBox(2, 36, 4, 19, lambda c: 12, px=214)
check("the large box wraps at 17 letters", all(e - s <= 17 for _i, s, e in box.layout(["word " * 12])))
check("x_of sums the widths", box.x_of("abc") == 36 and box.underline_dy() == 18)
small = TextBox(1, 36, 6, 13, lambda c: 6)
check("the classic box wraps at 36 characters", all(e - s <= 36 for _i, s, e in small.layout(["word " * 20])) and small.underline_dy() == 10)
wide = TextBox(1, 36, 6, 13, lambda c: 9)
check("with a wider font the cursor is where the letters end", wide.x_of("hello") == 45)

print("FAILED: %s" % ", ".join(_failed) if _failed else "OK")
sys.exit(1 if _failed else 0)
