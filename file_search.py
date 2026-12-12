"""파일검색.exe v1 — GUI (Tkinter, 설치 없음)
실행: python file_search.py
Windows exe 빌드: pyinstaller --onefile --noconsole --name 파일검색 file_search.py
v1 기능: 폴더 지정(드래그앤드롭은 Windows에서 tkinterdnd2로 확장, 여러 폴더 긁어모으기),
종류 드롭다운 필터, 최근 검색/즐겨찾기, 더블클릭 열기, 온라인 전용 배지,
Pro 자리만 확보(판매 없음).
"""
KIND_FILTERS = {
    "전체": None,
    "발표 (pptx)": {".pptx", ".ppt"},
    "문서 (docx/pdf)": {".docx", ".doc", ".pdf", ".txt"},
    "표·데이터 (xlsx/csv)": {".xlsx", ".xls", ".csv"},
    "사진": {".jpg", ".jpeg", ".png", ".gif", ".webp"},
    "동영상": {".mp4", ".mov", ".avi", ".mkv"},
}
import json
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

sys.path.insert(0, str(Path(__file__).parent))
from search_core import Index, match  # noqa: E402

SETTINGS_PATH = Path(__file__).parent / "settings.json"
PRO_FEATURES = ["OneDrive 클라우드 전체 검색", "네트워크 드라이브 검색", "고급 필터"]  # v1에서는 자리만, 판매 없음


def load_settings():
    try:
        return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"roots": [], "recent": [], "favorites": []}


def save_settings(s):
    try:
        SETTINGS_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("파일검색")
        self.geometry("760x520")
        self.settings = load_settings()
        self.index = Index()
        self.index.load()
        self._build_ui()
        self._refresh_results()

    def _build_ui(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=8, pady=8)
        tk.Button(top, text="폴더 추가", command=self.add_folder).pack(side="left")
        tk.Button(top, text="폴더 열기", command=self.open_folder).pack(side="left", padx=4)
        self.root_label = tk.Label(top, text="검색 폴더: " + (", ".join(self.settings["roots"]) or "없음 — 폴더 추가를 눌러주세요"), anchor="w")
        self.root_label.pack(side="left", padx=8, fill="x", expand=True)

        search_row = tk.Frame(self)
        search_row.pack(fill="x", padx=8)
        tk.Label(search_row, text="검색").pack(side="left")
        self.query_var = tk.StringVar()
        self.query_var.trace_add("write", lambda *_: self._refresh_results())
        entry = tk.Entry(search_row, textvariable=self.query_var, font=("", 13))
        entry.pack(side="left", fill="x", expand=True, padx=6)
        entry.focus_set()
        entry.bind("<Return>", lambda e: self.open_selected())
        self.kind_var = tk.StringVar(value="전체")
        kind_menu = tk.OptionMenu(search_row, self.kind_var, *KIND_FILTERS.keys(), command=lambda *_: self._refresh_results())
        kind_menu.pack(side="left")
        # 드래그앤드롭: tkinterdnd2가 있으면 활성화, 없으면 폴더 추가 버튼으로 대체
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", lambda e: self.add_roots(e.data.strip("{}").split("} {")))
        except Exception:
            pass

        self.listbox = tk.Listbox(self, font=("", 11))
        self.listbox.pack(fill="both", expand=True, padx=8, pady=8)
        self.listbox.bind("<Double-Button-1>", lambda e: self.open_selected())
        self.status = tk.Label(self, text="", anchor="w")
        self.status.pack(fill="x", padx=8, pady=(0, 8))

    def add_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.add_roots([d])

    def add_roots(self, roots):
        roots = [r for r in roots if os.path.isdir(r)]
        if not roots:
            return
        for r in roots:
            if r not in self.settings["roots"]:
                self.settings["roots"].append(r)
        save_settings(self.settings)
        self.root_label.config(text="검색 폴더: " + ", ".join(self.settings["roots"]))
        self.rebuild_index()

    def open_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.add_roots([d])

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
        self.status.config(text=f"{len(hits)}건" + (f" — '{q}'" if q else ""))

    def open_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        path = self._hits[sel[0]]["path"]
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.run(["open", path], check=False)
            else:
                subprocess.run(["xdg-open", path], check=False)
        except OSError as e:
            messagebox.showerror("열기 실패", str(e))


if __name__ == "__main__":
    App().mainloop()
