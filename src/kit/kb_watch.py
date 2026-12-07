"""Polling folder watcher that keeps the knowledge base in sync with folders on disk."""

import json
import os
import threading
import tempfile
import time
from pathlib import Path

from kit.convert import SUPPORTED


class KbWatcher:
    """Polls watched folders every *interval_s* seconds and syncs the KB store."""

    def __init__(self, kb, get_index, build, paths=None, interval_s=None, state_path=None):
        self.kb = kb
        self._get_index = get_index
        self.build = build
        self.paths = paths if paths is not None else build.get('kb.watch.paths', [])
        self.interval_s = interval_s if interval_s is not None else build.get('kb.watch.interval_s', 10)
        self.state_path = state_path if state_path is not None else kb.root / 'watch.json'

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None
        self._last_scan_ts = None
        self._last_result = None
        self._last_error = None
        self._last_change = None  # time of the last scan that changed the KB

        # state: {abs_path_str: {'name': str, 'sig': [mtime_ns, size]},
        #         'md:filename.md': {'sig': [mtime_ns, size]}}
        self.state: dict = {}

        self._load_state()

    # ------------------------------------------------------------------
    # State persistence
    # ------------------------------------------------------------------

    def _load_state(self) -> None:
        try:
            if self.state_path.exists():
                data = json.loads(self.state_path.read_text(encoding='utf-8'))
                self.state = data
        except (json.JSONDecodeError, OSError, TypeError, KeyError):
            self.state = {}

    def _save_state(self) -> None:
        tmp = self.state_path.with_suffix('.tmp')
        try:
            tmp.write_text(json.dumps(self.state), encoding='utf-8')
            os.replace(str(tmp), str(self.state_path))
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    # ------------------------------------------------------------------
    # Core scan
    # ------------------------------------------------------------------

    def scan(self) -> dict:
        with self._lock:
            return self._scan_inner()

    def _scan_inner(self) -> dict:
        added: list[str] = []
        updated: list[str] = []
        removed: list[str] = []
        reindexed_md: list[str] = []
        errors: dict[str, str] = {}

        self._last_error = None
        self._last_result = None

        try:
            # Collect watched absolute paths
            watched_paths: set[str] = set()
            for root_path in self.paths:
                p = Path(root_path).expanduser()
                if not p.exists():
                    continue
                for dirpath, dirnames, filenames in os.walk(str(p)):
                    # Prune hidden directories in-place
                    dirnames[:] = [d for d in dirnames if not d.startswith('.')]
                    for fname in filenames:
                        if fname.startswith('.') or fname.startswith('~$'):
                            continue
                        if Path(fname).suffix.lower() not in SUPPORTED:
                            continue
                        abs_path = str(Path(dirpath, fname).resolve())
                        watched_paths.add(abs_path)

            # --- Step 1: source folders ---
            # Map name -> abs_path so we can exclude "own" name during collision check.
            name_to_path: dict[str, str] = {}
            for _k, v in self.state.items():
                if not _k.startswith('md:'):
                    name_to_path[v['name']] = _k

            # Track names claimed during this scan for new-file collision resolution.
            claimed_names: set[str] = set(name_to_path.keys())

            with tempfile.TemporaryDirectory() as tmp:
                for abs_path in sorted(watched_paths):
                    fname = Path(abs_path).name
                    try:
                        st = os.stat(abs_path)
                        sig = [st.st_mtime_ns, st.st_size]
                    except OSError as exc:
                        errors[fname] = str(exc)
                        continue

                    # Rule 1: skip unchanged files entirely
                    prev = self.state.get(abs_path)
                    if prev is not None and prev['sig'] == sig:
                        continue

                    # Rule 2: name resolution
                    # Existing path keeps its recorded name; new path gets filename
                    # (collision-resolved against OTHER tracked paths and earlier new paths).
                    if prev is not None:
                        name = prev['name']
                    else:
                        name = fname
                        # Collision only if a DIFFERENT tracked path uses that name
                        # A document uploaded by hand with the same name must not be
                        # overwritten (and later deleted) by the watcher.
                        taken = name in claimed_names or self.kb.md_path(name).exists()
                        if taken and name_to_path.get(name) != abs_path:
                            parent = Path(abs_path).parent.name
                            name = f'{parent}__{fname}'
                    claimed_names.add(name)

                    try:
                        # Copy to temp dir under the resolved name so kb.add uses it
                        target = Path(tmp) / name
                        target.write_bytes(Path(abs_path).read_bytes())
                        md = self.kb.add(target, self.build)
                        self._get_index().index_markdown(
                            name, md, self.build.get('kb.chunk_max_chars', 1200),
                        )
                    except Exception as exc:
                        errors[name] = str(exc)
                    finally:
                        # Rule 7: store sig even on failure so next scan skips
                        self.state[abs_path] = {'name': name, 'sig': sig}
                        # Rule 3: record MD signature immediately so step 3 skips it
                        md_filename = self.kb.md_path(name).name
                        try:
                            md_st = os.stat(str(self.kb.md_path(name)))
                            self.state['md:' + md_filename] = {'sig': [md_st.st_mtime_ns, md_st.st_size]}
                        except OSError:
                            pass

                    if prev is None:
                        added.append(name)
                    else:
                        updated.append(name)

            # --- Step 2: tracked files no longer present ---
            for key in list(self.state):
                if key.startswith('md:'):
                    continue
                if key not in watched_paths:
                    entry = self.state[key]
                    name = entry['name']
                    try:
                        self.kb.delete(name)
                        self._get_index().remove_doc(name)
                    except Exception:
                        pass
                    del self.state[key]
                    # Rule 3: also remove the MD signature key
                    md_filename = self.kb.md_path(name).name
                    md_key = 'md:' + md_filename
                    self.state.pop(md_key, None)
                    removed.append(name)

            # --- Step 3: hand-edited Markdown ---
            for md_file in sorted(self.kb.md_dir.glob('*.md')):
                try:
                    st = os.stat(str(md_file))
                    new_sig = [st.st_mtime_ns, st.st_size]
                except OSError:
                    continue

                md_key = 'md:' + md_file.name

                if md_key not in self.state:
                    # First sight — just record
                    self.state[md_key] = {'sig': new_sig}
                    continue

                if self.state[md_key]['sig'] == new_sig:
                    continue  # unchanged

                # Changed and not first scan -> reindex
                self.state[md_key] = {'sig': new_sig}

                try:
                    kb_entries = self.kb.list()
                    doc_name = None
                    for e in kb_entries:
                        if self.kb.md_path(e['name']).name == md_file.name:
                            doc_name = e['name']
                            break
                    if doc_name is None:
                        continue
                    md_text = self.kb.read(doc_name)
                    self._get_index().index_markdown(
                        doc_name, md_text, self.build.get('kb.chunk_max_chars', 1200),
                    )
                    reindexed_md.append(doc_name)
                except Exception:
                    pass

            # Clean up stale md: keys for files that no longer exist
            for md_key in list(self.state):
                if not md_key.startswith('md:'):
                    continue
                md_name = md_key[3:]
                if not (self.kb.md_dir / md_name).exists():
                    del self.state[md_key]

            self._save_state()
            self._last_scan_ts = time.time()
            if added or updated or removed or reindexed_md:
                self._last_change = self._last_scan_ts
            self._last_result = {
                'added': added,
                'updated': updated,
                'removed': removed,
                'reindexed_md': reindexed_md,
                'errors': errors,
            }
            return self._last_result.copy()

        except Exception as exc:
            self._last_error = str(exc)
            raise

    # ------------------------------------------------------------------
    # Daemon thread
    # ------------------------------------------------------------------

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        # Scan right away, then every interval_s seconds.
        while True:
            try:
                self.scan()
            except Exception as exc:
                self._last_error = str(exc)
            if self._stop_event.wait(timeout=self.interval_s):
                break

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def status(self) -> dict:
        file_count = sum(1 for k in self.state if not k.startswith('md:'))
        return {
            'running': self._thread is not None and self._thread.is_alive(),
            'paths': list(self.paths),
            'interval_s': self.interval_s,
            'last_scan': self._last_scan_ts,
            'last_change': self._last_change,
            'files': file_count,
            'last_error': self._last_error,
            'last_result': self._last_result,
        }
