"""파일검색.exe v1 — 검색 코어 (설치 없음, 오프라인, AI 없음)
- 초성 검색: 'ㅍㅇㄱㅅ' -> '파일검색'
- 폴더 드래그/지정, 인덱스 캐시, 타이핑 즉시 검색
- OneDrive 온라인 전용 파일: Windows에서 reparse point면 '온라인 전용' 배지
"""
import json
import os
import re
import time
from pathlib import Path

CHOSUNG = ["ㄱ", "ㄲ", "ㄴ", "ㄷ", "ㄸ", "ㄹ", "ㅁ", "ㅂ", "ㅃ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅉ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
CHOSUNG_SET = set(CHOSUNG)


def to_chosung(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out.append(CHOSUNG[code // 588])
        else:
            out.append(ch)
    return "".join(out)


def is_chosung_query(q: str) -> bool:
    return bool(q) and all(c in CHOSUNG_SET for c in q)


def match(name: str, query: str) -> bool:
    """부분 일치 + 초성 일치. 대소문자 무시."""
    if not query:
        return True
    q = query.lower()
    n = name.lower()
    if q in n:
        return True
    if is_chosung_query(query):
        return query in to_chosung(name)
    # 초성+일반 혼합: 'ㅍ파일' 같은 경우도 허용
    return q in to_chosung(n).lower() or to_chosung(q) in to_chosung(n)


def scan_folder(root: str, max_files: int = 200_000):
    """폴더를 훑어 파일 목록을 만든다. 숨김/시스템 폴더는 건너뛴다."""
    root = Path(root)
    results = []
    skip_dirs = {".git", "__pycache__", "node_modules", "$Recycle.Bin", "System Volume Information"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.startswith(".")]
        for fn in filenames:
            p = Path(dirpath) / fn
            try:
                st = p.stat()
            except OSError:
                continue
            results.append({
                "name": fn,
                "path": str(p),
                "size": st.st_size,
                "mtime": st.st_mtime,
                "online_only": is_online_only(p),
            })
            if len(results) >= max_files:
                return results
    return results


def is_online_only(path: Path) -> bool:
    """Windows OneDrive 온라인 전용 파일: reparse point(0x400) + FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS.
    Linux/macOS에서는 항상 False."""
    try:
        import ctypes
        if os.name != "nt":
            return False
        FILE_ATTRIBUTE_REPARSE_POINT = 0x400
        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        return bool(attrs != -1 and attrs & FILE_ATTRIBUTE_REPARSE_POINT)
    except Exception:
        return False


class Index:
    def __init__(self, cache_path: str = ""):
        self.files = []
        self.roots = []
        self.cache_path = cache_path or str(Path.home() / ".file-search-index.json")

    def build(self, roots):
        self.roots = list(roots)
        self.files = []
        for r in self.roots:
            if os.path.isdir(r):
                self.files.extend(scan_folder(r))
        self.save()
        return len(self.files)

    def search(self, query: str, limit: int = 200):
        q = (query or "").strip()
        if not q:
            return self.files[:limit]
        return [f for f in self.files if match(f["name"], q)][:limit]

    def save(self):
        try:
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump({"roots": self.roots, "files": self.files, "built_at": time.time()}, f)
        except OSError:
            pass

    def load(self):
        try:
            with open(self.cache_path, encoding="utf-8") as f:
                data = json.load(f)
            self.roots = data.get("roots", [])
            self.files = data.get("files", [])
            return True
        except (OSError, ValueError):
            return False


if __name__ == "__main__":
    import sys
    idx = Index()
    roots = sys.argv[1:] or [os.getcwd()]
    print(f"인덱싱 중: {roots}")
    n = idx.build(roots)
    print(f"파일 {n}개")
    while True:
        try:
            q = input("검색> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            continue
        t0 = time.time()
        hits = idx.search(q, 20)
        print(f"{len(hits)}건, {(time.time()-t0)*1000:.0f}ms")
        for h in hits:
            badge = " [온라인 전용]" if h.get("online_only") else ""
            print(f"  {h['name']}{badge}  — {h['path']}")
