"""The looks of the pages, as far as they can be read from their source."""
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui" / "src"


class Shared(unittest.TestCase):
    def test_a_shared_style_sheet_reaches_only_who_asked_for_it(self):
        """Rules in a .css file count on every page once it was loaded. Their outermost name must be used nowhere else:
        the Settings page once had "rows" in common with the lists, and the covers in the Queue became giants."""
        sheets = [sheet for sheet in UI.rglob("*.css") if sheet.name != "app.css"]
        self.assertGreaterEqual(len(sheets), 2)
        pages = {page: page.read_text("utf-8") for page in UI.rglob("*.svelte")}
        for sheet in sheets:
            plain = re.sub(r"/\*.*?\*/|@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", sheet.read_text("utf-8"), flags=re.S)
            selectors = [part.strip() for block in re.findall(r"([^{}]+)\{", plain) if not block.strip().startswith("@") for part in block.split(",")]
            roots = {re.match(r"\.([\w-]+)|(.*)", selector.removeprefix(".calm "))[1] for selector in selectors}
            self.assertEqual(len(roots), 1, f"{sheet.name} has rules without its own name: {roots}")
            root = roots.pop()
            asked = {page for page, text in pages.items() if f"{sheet.name}\"" in text}
            inside = {page for page in pages if page.parent == sheet.parent and sheet.parent.name == "settings"}
            for page, text in pages.items():
                for classes in re.findall(r'class="([^"]*)"', text):
                    if root in classes.split():
                        self.assertIn(page, asked | inside, f"{page.name} uses the name {root} of {sheet.name}")


if __name__ == "__main__":
    unittest.main()
