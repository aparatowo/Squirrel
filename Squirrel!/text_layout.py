# text_layout.py - lay a multi-line text out in rows of a fixed width, and move a cursor through them
#
# Pure functions, no display: the note editor uses them to wrap long lines at spaces, to find the row the
# cursor is on, and to move it up and down by SCREEN rows (not by lines of text).
#
# A text is a list of lines.  A row is (line index, start, end): the characters line[start:end].
# The cursor is (line, col) with 0 <= col <= len(line); col == len(line) is "after the last character".


def wrap_line(text, width, charw=None):
    """[(start, end)] pieces of one line, each at most `width` long, broken after a space where there is one.
    width counts characters; with `charw` (a function: character -> its width in pixels) width is in pixels."""
    n = len(text)
    if charw is None:
        if n <= width:
            return [(0, n)]
        rows, start = [], 0
        while n - start > width:
            end = start + width
            cut = text.rfind(" ", start + 1, end)          # a space inside the row, but not its first character
            if cut > start:
                end = cut + 1
            rows.append((start, end))
            start = end
        rows.append((start, n))
        return rows
    rows, start = [], 0
    while start < n:
        end, used = start, 0
        while end < n:
            w = charw(text[end])
            if used + w > width and end > start:
                break
            used += w
            end += 1
        if end < n:
            cut = text.rfind(" ", start + 1, end)
            if cut > start:
                end = cut + 1
        rows.append((start, end))
        start = end
    return rows or [(0, 0)]


def layout(lines, width, charw=None):
    rows = []
    for index, text in enumerate(lines):
        for start, end in wrap_line(text, width, charw):
            rows.append((index, start, end))
    return rows


class TextBox:
    """The geometry of a box of text: how the lines wrap, how many rows show, how tall a row is, where a character is.
    Normal text wraps at `cols` characters; large text (`px` = the width in pixels) by the real width of the characters."""

    def __init__(self, size, cols, rows, row_h, charw, px=None, underline=None):
        self.size, self.cols, self.rows, self.row_h, self.charw, self.px = size, cols, rows, row_h, charw, px
        self.underline = underline if underline is not None else int(size * 8 + 2)

    def layout(self, lines):
        return layout(lines, self.px, self.charw) if self.px else layout(lines, self.cols)

    def x_of(self, text):
        """Pixels from the start of a row to the end of `text` (where the cursor stands after it)."""
        return sum(self.charw(c) for c in text)

    def underline_dy(self):
        """Where the cursor bar goes, below the top of a row: under the character."""
        return self.underline


def locate(rows, line, col):
    """(row index, column within the row) of the cursor.

    A cursor at the join of two wrapped rows belongs to the second one; at the end of a line, to its last row."""
    last = 0
    for i, (index, start, end) in enumerate(rows):
        if index != line:
            continue
        last = i
        if start <= col < end:
            return i, col - start
    return last, col - rows[last][1]


def move_vertical(rows, line, col, delta, want):
    """The cursor `delta` rows up (-1) or down (+1), aiming for column offset `want`.  Stays put at the edges."""
    row, _offset = locate(rows, line, col)
    target = row + delta
    if target < 0 or target >= len(rows):
        return line, col
    index, start, end = rows[target]
    ends_line = target + 1 >= len(rows) or rows[target + 1][0] != index
    limit = end - start if ends_line else max(0, end - start - 1)    # on a wrapped row the join belongs to the next row
    return index, start + min(want, limit)


def scroll_to(top, row, visible, total):
    """New first visible row so that `row` is on screen (and no blank space is left at the bottom)."""
    if row < top:
        top = row
    elif row >= top + visible:
        top = row - visible + 1
    return max(0, min(top, max(0, total - visible)))
