import os
import shutil
from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget, QFileDialog, QApplication, QListWidgetItem, QAbstractItemView
from core.utils.path_utils import normalize_path

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.classify_page import ClassifyPage
from core import parse_text, parse_excel, match_songs, get_music_files
from core.utils.cleaner import clean_singer
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


# ===== 常量 =====
UserRole = Qt.ItemDataRole.UserRole
ItemIsUserCheckable = Qt.ItemFlag.ItemIsUserCheckable
Unchecked = Qt.CheckState.Unchecked
Checked = Qt.CheckState.Checked

# 歌单匹配控制器（文件匹配、列表展示、勾选导出）
class ClassifyMatchController(QObject):
    """歌单匹配控制器"""

    def __init__(self, page: ClassifyPage, parent_window: QWidget):
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window

        self.all_songs_data = []
        self.current_match_mode = "fuzzy"
        self.match_selections = {
            "fuzzy": {"checked": False, "items": {}},
            "strict": {"checked": False, "items": {}},
            "dedup": {"checked": False, "items": {}}
        }
        self.search_text = ""
        self._match_cancelled = False
        self._export_cancelled = False
        self._current_export_folder = ""
        self.music_files = []
        self.match_data = []

        self._bind_signals()

    def _bind_signals(self):
        """绑定页面信号到控制器方法"""
        self.page.match_playlist_signal.connect(self._choose_playlist_file)
        self.page.match_dir_signal.connect(self._choose_match_dir)
        self.page.match_start_signal.connect(self._start_match)
        self.page.match_cancel_signal.connect(self._cancel_match)
        self.page.match_export_signal.connect(self._export_match)

        self.page.match_select_all_signal.connect(self._on_select_all_toggled)
        self.page.match_mode_changed_signal.connect(self._on_match_mode_changed)
        self.page.match_show_best_signal.connect(self._on_show_best_changed)
        self.page.match_search_signal.connect(self._on_search_changed)
        self.page.match_playlist_item_clicked_signal.connect(self._on_playlist_item_clicked)
        self.page.match_matched_item_clicked_signal.connect(self._on_matched_item_clicked)
        self.page.match_export_cancel_signal.connect(self._cancel_export)
        self.page.match_open_export_folder_signal.connect(self._open_export_folder)
        self.page.match_matched_item_clicked_signal.connect(self._on_matched_group_clicked)
        logger.info("match_open_export_folder_signal 已连接到 _open_export_folder")

    # ============================================================
    # 1. 文件选择
    # ============================================================
    def _choose_playlist_file(self):
        path, _ = QFileDialog.getOpenFileName(self.parent, "选择歌单文件", "", "歌单文件 (*.txt *.xlsx *.xls *.csv)")
        if path:
            self.page.edit_playlist.setText(path)
            # 不再设置导出文件夹名称

    def _on_matched_group_clicked(self, data):
        logger.info(f"右侧点击触发，data: {data}")  # ← 添加这行
        if not data or not data.get("is_group"):
            return
        song_name = data.get("song_name")
        if not song_name:
            return

        for i in range(self.page.list_playlist.count()):
            list_item = self.page.list_playlist.item(i)
            item_data = list_item.data(UserRole)
            if item_data:
                song = item_data.get("playlist_song", {})
                if song.get("clean_name") == song_name:
                    self.page.list_playlist.scrollToItem(
                        list_item,
                        QAbstractItemView.ScrollHint.PositionAtCenter
                    )
                    self.page.list_playlist.setCurrentItem(list_item)
                    break

    def _choose_match_dir(self):
        path = QFileDialog.getExistingDirectory(self.parent, "选择音乐文件夹")
        if path:
            self.page.edit_match_dir.setText(path)

    # ============================================================
    # 2. 开始匹配
    # ============================================================
    def _start_match(self):
        pl_path = self.page.get_match_playlist_text()
        dir_path = self.page.get_match_dir_text()
        if not pl_path or not dir_path:
            FeedbackHelper.show_warn(self.parent, "请同时选择歌单文件和音乐文件夹")
            return

        self._match_cancelled = False
        self.page.set_match_buttons(False, True)
        self.page.set_match_select_all(False)

        playlist_basename = self._get_playlist_basename(pl_path)
        # 不再需要设置导出文件夹路径，导出时由 _export_match 弹出选择
        self._current_export_folder = ""  # 重置导出路径

        self.page.set_match_progress(0, "正在解析歌单...")

        try:
            if pl_path.lower().endswith((".xlsx", ".xls", ".csv")):
                with open(pl_path, "rb") as f:
                    songs, err = parse_excel(f.read(), pl_path)
                if err:
                    FeedbackHelper.show_error(self.parent, f"解析失败：{err}")
                    self._finish_match_cancel()
                    return
            else:
                with open(pl_path, "r", encoding="utf-8", errors="ignore") as f:
                    songs = parse_text(f.read())
            self.page.set_match_progress(20, "歌单解析完成")
            if self._match_cancelled:
                self._finish_match_cancel()
                return
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"歌单解析失败：{str(e)}")
            self._finish_match_cancel()
            return

        self.page.set_match_progress(40, "正在扫描音乐文件...")
        try:
            self.music_files = get_music_files(dir_path)
            self.page.set_match_progress(60, "文件扫描完成")
            if self._match_cancelled:
                self._finish_match_cancel()
                return
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"文件扫描失败：{str(e)}")
            self._finish_match_cancel()
            return

        self.page.set_match_progress(70, "正在匹配...")
        try:
            self.match_data = match_songs(songs, self.music_files)
            if not isinstance(self.match_data, list):
                self.match_data = []
            for item in self.match_data:
                if not isinstance(item, dict):
                    continue
                item.setdefault('playlist_song', {})
                item.setdefault('count', 0)
                item.setdefault('matched_files', [])
            for item in self.match_data:
                if 'playlist_song' not in item:
                    item['playlist_song'] = {}
                if 'count' not in item:
                    item['count'] = 0
                if 'matched_files' not in item:
                    item['matched_files'] = []
            if self._match_cancelled:
                self._finish_match_cancel()
                return
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"匹配失败：{str(e)}")
            self._finish_match_cancel()
            return

        self.all_songs_data = self.match_data[:]
        self.search_text = ""

        total = len(self.match_data)
        matched_count = sum(1 for item in self.match_data if item["count"] > 0)
        unmatched_count = total - matched_count
        playlist_name = os.path.basename(pl_path)
        self.page.set_playlist_stat(f"{playlist_name}：共 {total} 首，匹配成功 {matched_count} 首，未匹配 {unmatched_count} 首")
        self.page.set_match_progress(80, "渲染歌单列表...")

        self._display_playlist()
        if self._match_cancelled:
            self._finish_match_cancel()
            return

        self.page.set_match_progress(90, "渲染匹配结果...")
        self._display_matched()

        self.page.set_match_progress(100, "匹配完成")
        self.page.set_match_export_buttons(True, False, True)
        QTimer.singleShot(2000, self._finish_match)
        logger.info("[匹配] 全部流程完成")

    def _finish_match(self):
        # 显示完成状态，不隐藏进度条
        self.page.set_match_progress(100, "匹配完成")
        self.page.set_match_buttons(True, False)
        # 不再调用 reset_match_progress()

    def _finish_match_cancel(self):
        self.page.match_progress_bar.setProgress(0, "已取消")
        self.page.reset_match_progress()
        self.page.set_match_buttons(True, False)

    def _cancel_match(self):
        self._match_cancelled = True
        self.page.btn_cancel_match.setEnabled(False)
        self.page.match_progress_bar.setProgress(0, "正在取消...")

    # ============================================================
    # 3. 歌单列表显示
    # ============================================================
    def _display_playlist(self):
        self.page.list_playlist.blockSignals(True)
        self.page.list_playlist.clear()

        search_text = self.search_text.strip().lower()
        if search_text:
            items = []
            for item in self.all_songs_data:
                song = item.get("playlist_song", {})
                name = song.get('raw_name', '').lower()
                singer = song.get('raw_singer', '').lower()
                if search_text in name or search_text in singer:
                    items.append(item)
            self.page.set_playlist_stat(f"搜索 \"{search_text}\"：共 {len(items)} 首匹配")
        else:
            items = self.all_songs_data
            total = len(items)
            matched = sum(1 for item in items if item.get("count", 0) > 0)
            self.page.set_playlist_stat(f"歌单：共 {total} 首，匹配成功 {matched} 首，未匹配 {total - matched} 首")

        items.sort(key=lambda x: x.get("playlist_song", {}).get("clean_name", ""))

        for idx, item in enumerate(items, 1):
            song = item.get("playlist_song", {})
            is_matched = item.get("count", 0) > 0
            name = song.get('raw_name', '未知')
            singer = song.get('raw_singer', '未知')
            dup_marker = "   ‼️🔸" if self._is_duplicate_in_playlist(song) else ""
            star = " ★" if is_matched else " ☆"
            display_text = f"{idx}. {name} - {singer}{star}{dup_marker}"

            list_item = QListWidgetItem(display_text)
            list_item.setData(UserRole, item)
            if is_matched:
                list_item.setForeground(QColor("#1a5e9c"))
            else:
                list_item.setForeground(QColor("#999999"))
            self.page.list_playlist.addItem(list_item)

        self.page.list_playlist.blockSignals(False)

    def _is_duplicate_in_playlist(self, song):
        if not self.all_songs_data:
            return False
        name = song.get('raw_name', '').strip()
        count = 0
        for item in self.all_songs_data:
            if item["playlist_song"].get('raw_name', '').strip() == name:
                count += 1
                if count > 1:
                    return True
        return False

    # ============================================================
    # 4. 匹配结果显示
    # ============================================================
    def _display_matched(self):
        self.page.list_matched.blockSignals(True)
        self.page.list_matched.clear()

        mode = self.current_match_mode
        show_best = self.page.get_match_show_best()
        search_text = self.search_text.strip().lower()

        if search_text:
            items = [item for item in self.all_songs_data
                     if search_text in item.get("playlist_song", {}).get('raw_name', '').lower()
                     or search_text in item.get("playlist_song", {}).get('raw_singer', '').lower()]
        else:
            items = self.all_songs_data

        if not items:
            self.page.list_matched.blockSignals(False)
            return

        group_map = {}
        for item in items:
            song = item.get("playlist_song", {})
            song_clean_name = song.get('clean_name', '')
            matched_files = item.get("matched_files", [])
            if not matched_files:
                continue

            if mode == "strict":
                filtered = self._filter_strict_match(song, matched_files)
            elif mode == "dedup":
                filtered = self._filter_dedup(song, matched_files)
            else:
                filtered = matched_files

            if show_best and filtered:
                filtered = [filtered[0]]

            if filtered:
                if song_clean_name not in group_map:
                    group_map[song_clean_name] = {"files": [], "song_example": song}
                existing_paths = {f['path'] for f in group_map[song_clean_name]["files"]}
                for f in filtered:
                    if f['path'] not in existing_paths:
                        group_map[song_clean_name]["files"].append(f)
                        existing_paths.add(f['path'])

        group_index = 1
        for song_name, group_data in sorted(group_map.items()):
            song = group_data["song_example"]
            files = group_data["files"]
            dup_marker = " ◆" if self._is_duplicate_in_playlist(song) else ""
            title_text = f"{group_index}. 📂 {song.get('raw_name', '未知')} ★{dup_marker}"
            title_item = QListWidgetItem(title_text)
            title_item.setFlags(title_item.flags() & ~ItemIsUserCheckable)
            title_item.setForeground(QColor("#1a5e9c"))
            title_item.setData(UserRole, {"is_group": True, "song_name": song_name})
            self.page.list_matched.addItem(title_item)

            for f in files:
                checked = self._get_check_state(song, f)
                if self._is_singer_match(song, f):
                    status = "✅"
                    color = QColor("#000000")
                else:
                    status = "⚪（歌手不同）"
                    color = QColor("#999999")
                sub_text = f"    ├─ {f.get('name', '未知文件')} {status}"
                sub_item = QListWidgetItem(sub_text)
                sub_item.setFlags(sub_item.flags() | ItemIsUserCheckable)
                sub_item.setCheckState(Checked if checked else Unchecked)
                sub_item.setForeground(color)
                sub_item.setData(UserRole, {"song": song, "file": f})
                self.page.list_matched.addItem(sub_item)

            group_index += 1

        self.page.list_matched.blockSignals(False)

    def _filter_strict_match(self, song, files):
        song_clean_name = song.get('clean_name', '').strip()
        song_clean_singers = song.get('clean_singer', set())
        if not song_clean_name:
            return []

        strict_matches = []
        for f in files:
            file_clean_name = f.get('clean_name', '').strip()
            if file_clean_name != song_clean_name:
                continue
            raw_singer = f.get('singer', '')
            file_singers = clean_singer(raw_singer)
            if song_clean_singers.intersection(file_singers):
                strict_matches.append(f)
        return strict_matches

    def _filter_dedup(self, song, files):
        if not files:
            return []
        for f in files:
            if self._is_singer_match(song, f):
                return [f]
        return [files[0]]

    def _is_singer_match(self, song, file_info):
        song_singer = song.get('raw_singer', '').strip()
        if not song_singer:
            return True
        file_name = file_info.get('name', '')
        return song_singer in file_name

    # ============================================================
    # 5. 勾选状态管理
    # ============================================================
    def _get_check_state(self, song, file_info):
        mode = self.current_match_mode
        song_name = song.get('raw_name', '')
        file_path = file_info.get('path', '')
        items = self.match_selections.get(mode, {}).get("items", {})
        key = f"{song_name}|{file_path}"
        return items.get(key, False)

    def _save_check_state(self, song, file_info, checked):
        mode = self.current_match_mode
        song_name = song.get('raw_name', '')
        file_path = file_info.get('path', '')
        key = f"{song_name}|{file_path}"
        if mode not in self.match_selections:
            self.match_selections[mode] = {"checked": False, "items": {}}
        self.match_selections[mode]["items"][key] = checked

    def _on_matched_item_clicked(self, data):
        if not data or data.get("is_group"):
            return
        song = data.get("song")
        file_info = data.get("file")
        if not song or not file_info:
            return
        # 获取当前项状态
        # 由于信号不带item，我们需要通过list_matched找到当前选中的项
        current_item = self.page.list_matched.currentItem()
        if current_item:
            checked = (current_item.checkState() == Checked)
            self._save_check_state(song, file_info, checked)

    def _on_select_all_toggled(self, checked):
        check_state = Checked if checked else Unchecked
        mode = self.current_match_mode
        if mode not in self.match_selections:
            self.match_selections[mode] = {"checked": False, "items": {}}
        self.match_selections[mode]["checked"] = checked

        for i in range(self.page.list_matched.count()):
            item = self.page.list_matched.item(i)
            if item.flags() & ItemIsUserCheckable:
                item.setCheckState(check_state)
                data = item.data(UserRole)
                if data and isinstance(data, dict):
                    song = data.get("song")
                    file_info = data.get("file")
                    if song and file_info:
                        key = f"{song.get('raw_name', '')}|{file_info.get('path', '')}"
                        self.match_selections[mode]["items"][key] = checked

    def _save_current_selections(self):
        mode = self.current_match_mode
        if mode not in self.match_selections:
            self.match_selections[mode] = {"checked": False, "items": {}}
        self.match_selections[mode]["checked"] = self.page.check_select_all.isChecked()
        for i in range(self.page.list_matched.count()):
            item = self.page.list_matched.item(i)
            data = item.data(UserRole)
            if data and isinstance(data, dict):
                song = data.get("song")
                file_info = data.get("file")
                if song and file_info:
                    key = f"{song.get('raw_name', '')}|{file_info.get('path', '')}"
                    self.match_selections[mode]["items"][key] = (item.checkState() == Checked)

    def _restore_selections(self, mode):
        if mode not in self.match_selections:
            self.match_selections[mode] = {"checked": False, "items": {}}
        checked = self.match_selections[mode].get("checked", False)
        self.page.set_match_select_all(checked)
        for i in range(self.page.list_matched.count()):
            item = self.page.list_matched.item(i)
            data = item.data(UserRole)
            if data and isinstance(data, dict):
                song = data.get("song")
                file_info = data.get("file")
                if song and file_info:
                    key = f"{song.get('raw_name', '')}|{file_info.get('path', '')}"
                    is_checked = self.match_selections[mode]["items"].get(key, True)
                    item.setCheckState(Checked if is_checked else Unchecked)

    # ============================================================
    # 6. 模式/搜索切换
    # ============================================================
    def _on_match_mode_changed(self, mode_text):
        modes = ["模糊匹配", "严格匹配", "去重"]
        new_mode = ["fuzzy", "strict", "dedup"][modes.index(mode_text)] if mode_text in modes else "fuzzy"
        self._save_current_selections()
        self.current_match_mode = new_mode
        self._restore_selections(new_mode)
        self._display_playlist()
        self._display_matched()

    def _on_show_best_changed(self, checked):
        self._display_matched()

    def _on_search_changed(self, text):
        self.search_text = text
        self._display_playlist()
        self._display_matched()

    def _on_playlist_item_clicked(self, data):
        if not data:
            return
        song = data.get("playlist_song", {})
        song_clean_name = song.get('clean_name', '')
        if not song_clean_name:
            return

        for i in range(self.page.list_matched.count()):
            list_item = self.page.list_matched.item(i)
            item_data = list_item.data(UserRole)
            if item_data and item_data.get("is_group") and item_data.get("song_name") == song_clean_name:
                self.page.list_matched.scrollToItem(list_item, QAbstractItemView.ScrollHint.PositionAtCenter)
                self.page.list_matched.setCurrentItem(list_item)
                break

    # ============================================================
    # 7. 导出
    # ============================================================
    def _export_match(self):
        """导出选中的匹配歌曲"""
        selected_paths = []
        for i in range(self.page.list_matched.count()):
            item = self.page.list_matched.item(i)
            if item.flags() & ItemIsUserCheckable and item.checkState() == Checked:
                data = item.data(UserRole)
                if data and isinstance(data, dict):
                    file_info = data.get("file")
                    if file_info:
                        selected_paths.append(file_info['path'])

        if not selected_paths:
            FeedbackHelper.show_warn(self.parent, "请勾选需要导出的歌曲文件")
            return

        # ---- 获取歌单文件名和匹配模式（用于创建子文件夹名称） ----
        pl_path = self.page.get_match_playlist_text()
        if pl_path:
            playlist_name = os.path.splitext(os.path.basename(pl_path))[0]
        else:
            playlist_name = "歌单"

        # 获取当前匹配模式的中文名称
        mode_text = self.page.combo_match_mode.currentText()
        if not mode_text:
            mode_text = "匹配"

        folder_name = f"{playlist_name}-{mode_text}"

        # ---- 弹出文件夹选择对话框（选择根目录） ----
        root_dir = QFileDialog.getExistingDirectory(
            self.parent,
            f"选择导出根目录（将在其中创建「{folder_name}」文件夹）",
            os.path.join(os.getcwd(), "MusicTool_Exports")
        )
        if not root_dir:
            return

        # ---- 在根目录下创建歌单命名的子文件夹 ----
        target_folder = os.path.join(root_dir, folder_name)
        os.makedirs(target_folder, exist_ok=True)

        # 保存路径用于“打开文件夹”功能
        self._current_export_folder = target_folder
        logger.info(f"导出目标文件夹：{normalize_path(target_folder)}")

        self._export_cancelled = False
        self.page.set_match_export_buttons(False, True, False)
        self.page.set_match_progress(0, "正在导出...")

        total = len(selected_paths)
        count = 0
        errors = []

        # ---- 分段导出（每批500首） ----
        batch_size = 500
        if total > batch_size:
            num_batches = (total + batch_size - 1) // batch_size
            reply = FeedbackHelper.show_confirm(
                self.parent,
                "分段导出提示",
                f"当前导出 {total} 首歌曲，数量较大。\n\n"
                f"将按每 {batch_size} 首分 {num_batches} 批次导出到子文件夹。\n"
                f"确认继续？"
            )
            if not reply:
                self._finish_export()
                return

            for batch_idx in range(num_batches):
                if self._export_cancelled:
                    break
                start_idx = batch_idx * batch_size
                end_idx = min(start_idx + batch_size, total)
                batch_paths = selected_paths[start_idx:end_idx]
                batch_folder = os.path.join(target_folder, f"批次{batch_idx + 1}")
                os.makedirs(batch_folder, exist_ok=True)

                for idx, src_path in enumerate(batch_paths, 1):
                    if self._export_cancelled:
                        break
                    try:
                        if os.path.exists(src_path):
                            dest_path = os.path.join(batch_folder, os.path.basename(src_path))
                            if not os.path.exists(dest_path):
                                shutil.copy2(src_path, dest_path)
                            count += 1
                    except Exception as e:
                        errors.append(f"{src_path}: {str(e)}")
                    global_idx = start_idx + idx
                    progress = int(global_idx / total * 100)
                    self.page.set_match_progress(progress, f"批次 {batch_idx + 1}/{num_batches} ({global_idx}/{total})")
                    QApplication.processEvents()
        else:
            for idx, src_path in enumerate(selected_paths, 1):
                if self._export_cancelled:
                    break
                try:
                    if os.path.exists(src_path):
                        dest_path = os.path.join(target_folder, os.path.basename(src_path))
                        if not os.path.exists(dest_path):
                            shutil.copy2(src_path, dest_path)
                        count += 1
                except Exception as e:
                    errors.append(f"{src_path}: {str(e)}")
                progress = int(idx / total * 100)
                self.page.set_match_progress(progress, f"正在导出... {idx}/{total}")
                QApplication.processEvents()

        # ---- 导出完成 ----
        if self._export_cancelled:
            self.page.match_progress_bar.setProgress(0, "导出已取消")
            FeedbackHelper.show_warn(self.parent, "导出任务已被用户取消")
        else:
            self.page.set_match_progress(100, "导出完成")
            if errors:
                FeedbackHelper.show_warn(self.parent, f"成功导出 {count} 首，错误：\n" + "\n".join(errors[:5]))
            else:
                FeedbackHelper.show_success(self.parent, f"已成功导出 {count} 首歌曲到文件夹：\n{target_folder}")

            self.page.set_match_export_buttons(True, False, True)

        QTimer.singleShot(2000, self._finish_export)

    def _finish_export(self):
        self.page.reset_match_progress()
        self.page.set_match_export_buttons(True, False, True)

    def _cancel_export(self):
        self._export_cancelled = True
        self.page.btn_cancel_export.setEnabled(False)
        self.page.match_progress_bar.setProgress(0, "正在取消导出...")

    def _open_export_folder(self):
        logger.info("classify_match_controller._open_export_folder 被调用！")
        folder = getattr(self, "_current_export_folder", "")
        if not folder:
            FeedbackHelper.show_warn(self.parent, "尚未导出文件，请先导出")
            return

        # ===== 统一路径分隔符 =====
        folder = os.path.normpath(folder)  # 统一为系统标准分隔符
        # 或者
        # folder = folder.replace('\\', '/')
        # ==========================

        if not os.path.isabs(folder):
            folder = os.path.join(os.getcwd(), folder)
        if not os.path.exists(folder):
            FeedbackHelper.show_warn(self.parent, f"文件夹不存在：{folder}，请先导出文件")
            return

        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _get_playlist_basename(self, pl_path):
        return os.path.splitext(os.path.basename(pl_path))[0]