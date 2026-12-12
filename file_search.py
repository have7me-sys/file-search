"""파일검색.exe v1.1 — GUI (Tkinter, 설치 없음)
실행: python file_search.py
Windows exe 빌드: pyinstaller --onefile --noconsole --name 파일검색 file_search.py
v1 스펙 5개 + 편의 개선:
- 폴더 드래그앤드롭 (여러 폴더, 파일 드래그하면 그 파일이 있는 폴더 추가)
- 폴더 선택 / 즐겨찾기 폴더 목록 + 삭제, 최근 검색어 드롭다운
- 더블클릭·Enter 열기, 우클릭/버튼으로 위치 열기·경로 복사, 파일 위치 표시
- OneDrive 온라인 전용 배지, 초성 검색, 종류 드롭다운 필터
- Pro 자리만 확보(판매 없음)
"""
import json
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).parent))
from search_core import Index, match  # noqa: E402

SETTINGS_PATH = Path(__file__).parent / "settings.json"
PRO_FEATURES = ["OneDrive 클라우드 전체 검색", "네트워크 드라이브 검색", "고급 필터"]  # v1에서는 자리만, 판매 없음

KIND_FILTERS = {
    "전체": None,
    "발표 (pptx)": {".pptx", ".ppt"},
    "문서 (docx/pdf)": {".docx", ".doc", ".pdf", ".txt"},
    "표·데이터 (xlsx/csv)": {".xlsx", ".xls", ".csv"},
    "사진": {".jpg", ".jpeg", ".png", ".gif", ".webp"},
    "동영상": {".mp4", ".mov", ".avi", ".mkv"},
}

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore
    BaseTk = TkinterDnD.Tk
    HAS_DND = True
except Exception:
    BaseTk = tk.Tk
    HAS_DND = False


def load_settings():
    try:
        s = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        s.setdefault("roots", [])
        s.setdefault("recent", [])
        s.setdefault("favorites", [])
        return s
    except (OSError, ValueError):
        return {"roots": [], "recent": [], "favorites": []}


def save_settings(s):
    try:
        SETTINGS_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title("파일검색")
        self.geometry("820x560")
        self.settings = load_settings()
        # 즐겨찾기 폴더가 있으면 검색 폴더로도 쓴다
        for f in self.settings["favorites"]:
            if f not in self.settings["roots"]:
                self.settings["roots"].append(f)
        self.index = Index()
        self.index.load()
        self._hits = []
        self._build_ui()
        self._refresh_results()

    def _build_ui(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=8, pady=8)
        tk.Button(top, text="폴더 추가", command=self.add_folder).pack(side="left")
        tk.Button(top, text="폴더 삭제", command=self.remove_root).pack(side="left", padx=4)
        tk.Button(top, text="★ 즐겨찾기", command=self.toggle_favorite).pack(side="left")
        tk.Label(top, text="폴더를 여기로 드래그하세요", fg="gray").pack(side="left", padx=8)

        # 검색 폴더 목록 (즐겨찾기 ★ 표시)
        self.root_list = tk.Listbox(self, height=3, font=("", 10))
        self.root_list.pack(fill="x", padx=8)
        self._refresh_root_list()

        search_row = tk.Frame(self)
        search_row.pack(fill="x", padx=8, pady=(8, 0))
        tk.Label(search_row, text="검색").pack(side="left")
        self.query_var = tk.StringVar()
        self.query_var.trace_add("write", lambda *_: self._refresh_results())
        self.entry = ttk.Combobox(search_row, textvariable=self.query_var, font=("", 13),
                                  values=self.settings["recent"])
        self.entry.pack(side="left", fill="x", expand=True, padx=6)
        self.entry.focus_set()
        self.entry.bind("<Return>", lambda e: self.open_selected_or_first())
        self.entry.bind("<Escape>", lambda e: self.query_var.set(""))
        self.bind("<Control-f>", lambda e: self.entry.focus_set())
        self.kind_var = tk.StringVar(value="전체")
        tk.OptionMenu(search_row, self.kind_var, *KIND_FILTERS.keys(),
                      command=lambda *_: self._refresh_results()).pack(side="left")

        self.listbox = tk.Listbox(self, font=("", 11))
        self.listbox.pack(fill="both", expand=True, padx=8, pady=8)
        self.listbox.bind("<Double-Button-1>", lambda e: self.open_selected())
        self.listbox.bind("<Button-3>", self._show_menu)

        btn_row = tk.Frame(self)
        btn_row.pack(fill="x", padx=8, pady=(0, 4))
        tk.Button(btn_row, text="열기", command=self.open_selected_or_first).pack(side="left")
        tk.Button(btn_row, text="위치 열기", command=self.open_location).pack(side="left", padx=4)
        tk.Button(btn_row, text="경로 복사", command=self.copy_path).pack(side="left")

        self.status = tk.Label(self, text="", anchor="w")
        self.status.pack(fill="x", padx=8, pady=(0, 8))

        if HAS_DND:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", lambda e: self._on_drop(e.data))

    def _on_drop(self, data):
        # {C:\a} {C:\b\file.txt} 형태를 쪼갠다. 파일이면 그 파일이 있는 폴더를 추가한다.
        parts = [p.strip("{}") for p in data.replace("} {", "}\x00{").split("\x00")]
        roots = []
        for p in parts:
            if os.path.isdir(p):
                roots.append(p)
            elif os.path.isfile(p):
                roots.append(str(Path(p).parent))
        self.add_roots(roots)

    def _refresh_root_list(self):
        self.root_list.delete(0, tk.END)
        for r in self.settings["roots"]:
            star = "★ " if r in self.settings["favorites"] else ""
            self.root_list.insert(tk.END, f"{star}{r}")

    def add_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.add_roots([d])

    def remove_root(self):
        sel = self.root_list.curselection()
        if not sel:
            return
        r = self.settings["roots"].pop(sel[0])
        if r in self.settings["favorites"]:
            self.settings["favorites"].remove(r)
        save_settings(self.settings)
        self._refresh_root_list()
        self.rebuild_index()

    def toggle_favorite(self):
        sel = self.root_list.curselection()
        if not sel:
            messagebox.showinfo("즐겨찾기", "목록에서 폴더를 먼저 선택해주세요.")
            return
        r = self.settings["roots"][sel[0]]
        if r in self.settings["favorites"]:
            self.settings["favorites"].remove(r)
        else:
            self.settings["favorites"].append(r)
        save_settings(self.settings)
        self._refresh_root_list()

    def add_roots(self, roots):
        roots = [r for r in roots if os.path.isdir(r)]
        if not roots:
            return
        for r in roots:
            if r not in self.settings["roots"]:
                self.settings["roots"].append(r)
        save_settings(self.settings)
        self._refresh_root_list()
        self.rebuild_index()

    def rebuild_index(self):
        self.status.config(text="인덱싱 중…")
        self.update_idletasks()
        n = self.index.build(self.settings["roots"])
        self.status.config(text=f"파일 {n}개 인덱싱 완료")
        self._refresh_results()

    def _refresh_results(self):
        q = self.query_var.get()
        hits = self.index.search(q, 200)
        exts = KIND_FILTERS.get(self.kind_var.get())
        if exts:
            hits = [h for h in hits if Path(h["name"]).suffix.lower() in exts]
        self.listbox.delete(0, tk.END)
        self._hits = hits
        for h in hits:
            badge = " [온라인 전용]" if h.get("online_only") else ""
            self.listbox.insert(tk.END, f"{h['name']}{badge}  —  {h['path']}")
        if q and q not in self.settings["recent"]:
            self.settings["recent"] = ([q] + self.settings["recent"])[:10]
            save_settings(self.settings)
            self.entry["values"] = self.settings["recent"]
        self.status.config(text=f"{len(hits)}건" + (f" — '{q}'" if q else ""))

    def _selected_path(self):
        sel = self.listbox.curselection()
        if not sel:
            return None
        return self._hits[sel[0]]["path"]

    def open_selected_or_first(self):
        if not self._selected_path() and self._hits:
            self.listbox.selection_set(0)
        self.open_selected()

    def open_selected(self):
        path = self._selected_path()
        if not path:
            return
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.run(["open", path], check=False)
            else:
                subprocess.run(["xdg-open", path], check=False)
        except OSError as e:
            messagebox.showerror("열기 실패", str(e))

    def open_location(self):
        path = self._selected_path()
        if not path:
            return
        try:
            if os.name == "nt":
                subprocess.run(["explorer", "/select,", path], check=False)
            elif sys.platform == "darwin":
                subprocess.run(["open", "-R", path], check=False)
            else:
                subprocess.run(["xdg-open", str(Path(path).parent)], check=False)
        except OSError as e:
            messagebox.showerror("위치 열기 실패", str(e))

    def copy_path(self):
        path = self._selected_path()
        if not path:
            return
        self.clipboard_clear()
        self.clipboard_append(path)
        self.status.config(text="경로를 복사했어요: " + path)

    def _show_menu(self, event):
        idx = self.listbox.nearest(event.y)
        if idx >= 0:
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(idx)
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="열기", command=self.open_selected)
        menu.add_command(label="위치 열기", command=self.open_location)
        menu.add_command(label="경로 복사", command=self.copy_path)
        menu.tk_popup(event.x_root, event.y_root)


if __name__ == "__main__":
    App().mainloop()
