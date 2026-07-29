import os
import time
from dataclasses import dataclass
from core.utils.path_utils import normalize_path
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

# ---------- 不再在顶层导入 torch、whisper、numpy ----------
# 这些库会在实际使用时才导入

# MAIN_LANGS = {'zh', 'ja', 'ko', 'en'}
# INSTRUMENTAL_LANGS = {'km', 'sn', 'jw', 'si', 'br', 'nn'}

@dataclass
class AudioClassifyResult:
    is_instrumental: bool
    vocal_ratio: float
    language: str
    lang_confidence: float
    high_conf_ratio: float = 0.0
    # ===== 新增字段 =====
    duration: float = 0.0
    active_ratio: float = 0.0
    active_window_ratio: float = 0.0
    window_data: list = None
    window_count: int = 0  # 窗口数
    lang_distribution: dict = None
    lang_diversity: int = 0
    best_lang: str = ""
    best_conf: float = 0.0
    main_lang_ratio: float = 0.0
    trigger_step: str = ""  # 触发步骤
    transcribe_triggered: bool = False
    transcribe_text: str = ""  # 转录内容
    transcribe_length: int = 0  # 转录长度
    elapsed_time: float = 0.0

class AudioClassifier:
    def __init__(self, enable_transcribe: bool = False, model_name: str = "small", device: str = "auto"):
        self._whisper_model = None
        self.enable_transcribe = enable_transcribe
        self.model_name = model_name
        self.device = device

        # ===== 加载配置文件 =====
        from core.utils.config_loader import get_config
        cfg = get_config()
        t = cfg.get("thresholds", {})
        w = cfg.get("window", {})
        lang_cfg = cfg.get("language", {})

        # 语种列表
        self.main_langs = set(lang_cfg.get("main_langs", ["zh", "ja", "ko", "en"]))
        self.blacklist_langs = set(lang_cfg.get("blacklist_langs", ["km", "sn", "jw", "si", "br", "nn"]))
        self.other_langs = set(lang_cfg.get("other_langs", ["vi", "fr", "la", "es", "ru"]))

        # 阈值（base和small共用）
        self.instrumental_threshold = t.get("instrumental_threshold", 0.6)
        self.low_confidence_threshold = t.get("low_confidence_threshold", 0.3)
        self.transcribe_threshold = t.get("transcribe_threshold", 0.7)
        self.high_conf_ratio_threshold = t.get("high_conf_ratio_threshold", 0.3)
        self.high_conf_ratio_exemption = t.get("high_conf_ratio_exemption", 0.25)
        self.best_conf_exemption = t.get("best_conf_exemption", 0.7)
        self.active_ratio_exemption = t.get("active_ratio_exemption", 0.95)
        self.penalty_blacklist = t.get("penalty_blacklist", 0.4)
        self.main_lang_ratio_threshold = t.get("main_lang_ratio_threshold", 0.6)
        self.low_conf_activity_threshold = t.get("low_conf_activity_threshold", 0.6)
        self.high_activity_threshold = t.get("high_activity_threshold", 0.98)
        self.other_lang_min_conf = t.get("other_lang_min_conf", 0.6)
        self.other_lang_min_high_conf_ratio = t.get("other_lang_min_high_conf_ratio", 0.6)
        self.text_len_threshold = t.get("text_len_threshold", 3)

        # ===== 新增：兜底逻辑参数 =====
        self.fallback_min_high_conf_ratio = t.get("fallback_min_high_conf_ratio", 0.3)
        self.fallback_max_best_conf = t.get("fallback_max_best_conf", 0.5)
        # =================================

        # 窗口参数
        self.window_duration = w.get("window_duration", 30.0)
        self.max_windows = w.get("max_windows", 5)
        self.short_song_duration = w.get("short_song_duration", 60)
        self.short_song_windows = w.get("short_song_windows", 3)
        self.short_song_threshold = w.get("short_song_threshold", 0.2)
        self.ultra_short_duration = w.get("ultra_short_duration", 20)

        # 能量阈值
        self.energy_threshold = cfg.get("energy_threshold", 0.005)
        self.active_ratio_threshold = cfg.get("active_ratio_threshold", 0.20)
        self.active_window_ratio_threshold = cfg.get("active_window_ratio_threshold", 0.30)

        # 激进规则（仅small模型生效）
        self.enable_aggressive_rules = (model_name == "small")
        self._ffmpeg_patched = False  # ffmpeg无窗口补丁标记，全局仅执行一次

        self._deps_available = None
        self._dep_err_msg = ""

        # ---- 设置 Whisper 临时文件目录（确保打包环境可写） ----
        import tempfile
        import os
        import sys

        logger.info(f"系统临时目录: {normalize_path(tempfile.gettempdir())}")
        if getattr(sys, 'frozen', False):
            user_temp = os.path.join(os.path.expanduser("~"), "AppData", "Local", "MusicTool", "Temp")
            os.makedirs(user_temp, exist_ok=True)
            os.environ["TMPDIR"] = user_temp
            os.environ["TEMP"] = user_temp
            os.environ["TMP"] = user_temp
            os.environ["WHISPER_CACHE_DIR"] = user_temp
            logger.info(f"Whisper 临时目录已设置: {user_temp}")
        # --------------------------------

    def test_transcribe(self, audio_path: str) -> dict:
        """
        测试转录功能是否正常
        返回：{"success": True/False, "error": "错误信息", "text": "转录文本"}
        """
        import whisper
        import sys
        import traceback

        try:
            # 加载音频
            audio = whisper.load_audio(audio_path)
            sr = 16000

            # 取前30秒
            segment = audio[:30 * sr]
            if len(segment) < sr * 2:
                segment = audio

            # 尝试转录
            model = self._load_model()
            result = model.transcribe(segment, language=None, verbose=False, fp16=True)
            text = result.get("text", "").strip()

            if text:
                return {"success": True, "text": text, "error": ""}
            else:
                return {"success": False, "text": "", "error": "转录返回空文本"}

        except Exception as e:
            error_detail = traceback.format_exc()
            logger.error(f"转录测试失败:\n{error_detail}")
            return {"success": False, "text": "", "error": str(e)}

    def _check_deps(self) -> tuple[bool, str]:
        if self._deps_available is not None:
            return self._deps_available, self._dep_err_msg
        missing = []
        try:
            import whisper
        except ImportError:
            missing.append("openai-whisper")
        try:
            import torch
        except ImportError:
            missing.append("torch")
        if missing:
            self._deps_available = False
            self._dep_err_msg = f"缺少依赖：{', '.join(missing)}"
        else:
            self._deps_available = True
            self._dep_err_msg = ""
            # 依赖检查通过后，执行一次 ffmpeg 无窗口补丁
            self._patch_whisper_ffmpeg()
        logger.info(f"依赖检查：{'通过' if self._deps_available else '失败'}")
        return self._deps_available, self._dep_err_msg

    def _patch_whisper_ffmpeg(self):
        """
        给 Whisper 打全局补丁：替换 ffmpeg 调用逻辑，彻底隐藏 Windows 控制台弹窗
        全局仅执行一次，重复调用自动跳过
        """
        if self._ffmpeg_patched:
            return

        import whisper
        import subprocess
        import os
        import numpy as np

        def _load_audio_no_window(file: str, sr: int = whisper.audio.SAMPLE_RATE):
            cmd = [
                "ffmpeg",
                "-i", file,
                "-f", "wav",
                "-acodec", "pcm_s16le",
                "-ar", str(sr),
                "-ac", "1",
                "-loglevel", "error",  # 静默ffmpeg冗余输出，仅保留错误信息
                "-",
            ]
            # Windows 下隐藏控制台窗口，非 Windows 系统忽略该参数
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=creation_flags,
            )
            out, err = proc.communicate()
            if proc.returncode != 0:
                err_msg = err.decode("utf-8", errors="ignore").strip()
                raise RuntimeError(f"ffmpeg 解码失败: {err_msg}")
            # 跳过44字节标准WAV头，读取PCM音频数据
            audio_np = np.frombuffer(out, dtype=np.int16, offset=44).flatten().astype(np.float32) / 32768.0
            return audio_np

        # 同时替换两个引用，确保模块内、顶层调用路径全部生效
        whisper.audio.load_audio = _load_audio_no_window
        whisper.load_audio = _load_audio_no_window

        self._ffmpeg_patched = True
        logger.info("✅ Whisper ffmpeg 无窗口补丁已生效")

    def _get_device(self):
        """根据用户选择或自动检测返回设备字符串"""
        import torch  # 延迟导入
        if self.device == "cpu":
            return "cpu"
        if self.device == "cuda":
            if torch.cuda.is_available():
                return "cuda"
            else:
                logger.warning(f"用户选择CUDA但显卡不可用，回退到CPU")
                return "cpu"
        # auto
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _load_model(self):
        if self._whisper_model is None:
            import whisper
            import torch
            from pathlib import Path

            # ---- 检查文件完整性 ----
            cache_dir = Path.home() / ".cache" / "whisper"
            model_path = cache_dir / f"{self.model_name}.pt"
            if model_path.exists() and model_path.stat().st_size < 10 * 1024 * 1024:
                logger.warning(f"模型文件不完整（{model_path.stat().st_size // 1024}KB），正在删除...")
                model_path.unlink()
            # ----------------------------

            device = self._get_device()
            model_size = self.model_name

            # ===== 新增：打印模型加载信息 =====
            logger.info(f"正在加载 Whisper {model_size} 模型（设备: {device}）...")
            logger.info(f"当前 PATH 包含的目录: {os.environ.get('PATH', '')[:200]}...")
            # ===================================

            start = time.time()
            try:
                # ===== 新增：禁用 whisper 的进度条和 verbose 输出 =====
                # whisper 使用 tqdm，可以通过环境变量禁用
                # import os
                # os.environ["WHISPER_NO_PROGRESS"] = "1"  # 部分版本支持
                # 或者使用 whisper 的 verbose 参数（在 load_model 中无法直接禁用，需在 transcribe 中设置）
                self._whisper_model = whisper.load_model(model_size, device=device)
            except RuntimeError as e:
                if "out of memory" in str(e).lower() or "cuda" in str(e).lower():
                    logger.warning(f"显存不足，自动回退到CPU: {e}")
                    device = "cpu"
                    self._whisper_model = whisper.load_model(model_size, device=device)
                else:
                    raise
            logger.info(f"模型加载完成，耗时 {time.time() - start:.2f} 秒")
        return self._whisper_model

    def _compute_rms(self, segment):
        import numpy as np  # 延迟导入
        if len(segment) == 0:
            return 0.0
        return np.sqrt(np.mean(segment ** 2))

    def _detect_language_segment(self, audio, sr, offset, duration):
        import whisper  # 延迟导入
        start_sample = int(offset * sr)
        end_sample = int((offset + duration) * sr)
        if end_sample > len(audio):
            end_sample = len(audio)
        if start_sample >= len(audio):
            return "unknown", 0.0, 0.0
        segment = audio[start_sample:end_sample]
        if len(segment) == 0:
            return "unknown", 0.0, 0.0
        rms = self._compute_rms(segment)
        seg_trim = whisper.pad_or_trim(segment)
        mel = whisper.log_mel_spectrogram(seg_trim).to(self._load_model().device)
        _, probs = self._load_model().detect_language(mel)
        lang_code = max(probs, key=probs.get)
        max_prob = probs[lang_code]
        del mel
        return lang_code, max_prob, rms

    def _transcribe_segment(self, audio, sr, offset, duration):
        start_sample = int(offset * sr)
        end_sample = int((offset + duration) * sr)
        if end_sample > len(audio):
            end_sample = len(audio)
        if start_sample >= len(audio):
            return ""
        segment = audio[start_sample:end_sample]
        if len(segment) == 0:
            return ""
        result = self._load_model().transcribe(segment, language=None, verbose=False, fp16=True)
        return result.get("text", "").strip()

    def classify_file(self, audio_path: str) -> AudioClassifyResult:
        import whisper
        import torch
        import numpy as np

        ok, err = self._check_deps()
        if not ok:
            raise RuntimeError(err)
        if not os.path.exists(audio_path):
            return AudioClassifyResult(False, 0.0, "unknown", 0.0)

        file_name = os.path.basename(audio_path)
        logger.info(f"=== AudioClassifier 日志测试：开始处理 {file_name} ===")
        logger.info(f"开始处理：{file_name}")
        start_total = time.time()
        # ===== 新增：初始化转录相关变量 =====
        transcribe_text = ""
        transcribe_length = 0
        trigger_step = ""
        # ==================================

        try:
            audio = whisper.load_audio(audio_path)
            sr = 16000
            total_duration = len(audio) / sr
            logger.info(f"  音频时长：{total_duration:.1f}s")

            # 整体活动比例
            hop_length = 512
            frame_length = 2048
            rms_values = []
            for i in range(0, len(audio), hop_length):
                frame = audio[i:i + frame_length]
                if len(frame) < frame_length:
                    frame = np.pad(frame, (0, frame_length - len(frame)))
                rms = self._compute_rms(frame)
                rms_values.append(rms)
            rms_array = np.array(rms_values)
            total_frames = len(rms_array)
            active_frames = np.sum(rms_array > self.energy_threshold)
            active_ratio = active_frames / total_frames if total_frames > 0 else 0.0
            logger.info(f"  整体活动比例：{active_ratio:.2%}")

            if active_ratio < self.active_ratio_threshold:
                logger.info("  整体活动比例过低，判定为纯音乐")
                return AudioClassifyResult(True, 0.0, "instrumental", 0.0)

            # ============================================================
            # 策略6：短时长歌曲窗口策略
            # ============================================================
            local_max_windows = self.max_windows
            local_high_conf_threshold = self.high_conf_ratio_threshold

            if total_duration < self.ultra_short_duration:
                # <20秒：单窗口，用最高置信度判断（阈值0.6）
                local_max_windows = 1
                # 单窗口情况下，高置信度比例没有意义，我们后续用最高置信度>0.6判定
                # 这里将阈值设为0.6，以便后续 high_conf_ratio 计算时能正确反映
                local_high_conf_threshold = 0.6
                logger.info(f"  超短时长（<{self.ultra_short_duration}s），采用单窗口模式")
            elif total_duration < self.short_song_duration:
                # 20~60秒：固定3窗口，阈值降至20%
                local_max_windows = self.short_song_windows
                local_high_conf_threshold = self.short_song_threshold
                logger.info(
                    f"  短时长（<{self.short_song_duration}s），窗口数={local_max_windows}，阈值={local_high_conf_threshold:.0%}")

            # 窗口偏移
            if total_duration <= self.window_duration:
                offsets = [0.0]
            else:
                max_start = total_duration - self.window_duration
                if max_start <= 0:
                    offsets = [0.0]
                else:
                    offsets = np.linspace(0, max_start, min(local_max_windows, int(max_start / 5) + 1))
                    offsets = [float(x) for x in offsets]

            window_results = []
            for idx, offset in enumerate(offsets):
                dur = min(self.window_duration, total_duration - offset)
                if dur <= 0:
                    continue
                lang_code, conf, rms = self._detect_language_segment(audio, sr, offset, dur)
                window_results.append((lang_code, conf, rms, offset))
                logger.info(f"  窗口{idx + 1} (offset={offset:.1f}s)：{lang_code}，置信度 {conf:.3f}，RMS={rms:.4f}")

            # 活跃窗口比例
            active_windows = [1 if rms > self.energy_threshold else 0 for _, _, rms, _ in window_results]
            active_window_ratio = sum(active_windows) / len(window_results) if window_results else 0.0
            logger.info(f"  活跃窗口比例：{active_window_ratio:.2%}")
            if active_window_ratio < self.active_window_ratio_threshold:
                logger.info("  活跃窗口比例过低，判定为纯音乐")
                return AudioClassifyResult(True, 0.0, "instrumental", 0.0)

            # 统计分析
            best_lang = "unknown"
            best_conf = 0.0
            # best_offset 已移除（未使用）
            window_confs = []
            for lang, conf, _, off in window_results:
                window_confs.append(conf)
                if conf > best_conf:
                    best_conf = conf
                    best_lang = lang
                    best_offset = off

            unique_langs = set([lang for lang, _, _, _ in window_results if lang != "unknown"])
            lang_diversity = len(unique_langs)
            logger.info(f"  语种分布：{unique_langs}，多样性：{lang_diversity}")

            high_conf_windows = [1 if conf >= self.instrumental_threshold else 0 for _, conf, _, _ in window_results]
            high_conf_ratio = sum(high_conf_windows) / len(window_results) if window_results else 0.0
            logger.info(f"  高置信度窗口比例：{high_conf_ratio:.2%}")

            # ========== 步骤1：初步判定 ==========
            is_instrumental = False
            if best_lang == "unknown":
                is_instrumental = True
            else:
                # 黑名单检查（含策略7反否决）
                if best_lang in self.blacklist_langs:
                    # ============================================================
                    # 策略7：km黑名单增加反否决条件（仅对 main_langs 生效）
                    # ============================================================
                    if (high_conf_ratio >= self.high_conf_ratio_exemption and
                            best_conf >= self.best_conf_exemption and
                            active_ratio >= self.active_ratio_exemption and
                            best_lang in self.main_langs):
                        trigger_step = "策略7（反否决）"  # ===== 新增 =====
                        logger.info(f"  触发反否决，跳过黑名单惩罚（语种{best_lang}，置信度{best_conf:.3f}）")
                    else:
                        best_conf *= self.penalty_blacklist
                        logger.info(
                            f"  最佳语种 {best_lang} 在黑名单，应用惩罚系数 {self.penalty_blacklist}，新置信度 {best_conf:.3f}")

                if best_conf < self.instrumental_threshold:
                    if total_duration >= 60 and best_conf >= self.low_confidence_threshold:
                        if lang_diversity > 1 and best_conf < 0.7:
                            is_instrumental = True
                        else:
                            is_instrumental = False
                    else:
                        is_instrumental = True
                else:
                    if lang_diversity > 1 and best_conf < 0.7:
                        is_instrumental = True
                    else:
                        is_instrumental = False

            # ============================================================
            # 新增：初始化 skip_high_conf_filter 变量
            # ============================================================
            skip_high_conf_filter = False    # ← 添加这一行

            # ========== 步骤2：主次语种占比 ==========
            if self.enable_aggressive_rules and best_lang in self.main_langs:
                main_count = sum(1 for lang, _, _, _ in window_results if lang == best_lang)
                ratio = main_count / len(window_results) if window_results else 0
                if ratio >= self.main_lang_ratio_threshold and best_conf >= 0.7:
                    is_instrumental = False
                    skip_high_conf_filter = True
                    trigger_step = "步骤2（主次占比）"  # ===== 新增 =====
                    logger.info(f"  主次语种占比 {ratio:.2%} ≥ {self.main_lang_ratio_threshold:.0%}，强制判定有人声（跳过步骤6）")

            # ========== 步骤3：活动比例辅助 ==========
            if self.enable_aggressive_rules and is_instrumental and active_ratio >= 0.85 and best_conf >= 0.5 and best_lang in self.main_langs:
                is_instrumental = False
                skip_high_conf_filter = True
                trigger_step = "步骤3（活动辅助）"  # ===== 新增 =====
                logger.info(f"  整体活动比例{active_ratio:.2%}和置信度{best_conf:.3f}辅助判定为人声（跳过步骤6）")

            # ========== 步骤4：低置信度高活动跳过过滤 ==========
            # 只有在步骤2没有设置 skip_high_conf_filter 的情况下，才由步骤4控制
            if not skip_high_conf_filter and self.enable_aggressive_rules and not is_instrumental and active_ratio >= self.high_activity_threshold and best_conf >= self.low_conf_activity_threshold:
                main_count = sum(1 for lang, _, _, _ in window_results if lang == best_lang)
                ratio = main_count / len(window_results) if window_results else 0
                if ratio >= self.main_lang_ratio_threshold and best_lang in self.main_langs:
                    skip_high_conf_filter = True
                    logger.info(f"  高活动{active_ratio:.2%}且主语种占比{ratio:.2%}，跳过置信度比例过滤")

            # ============================================================
            # 策略1：置信度阈值下调至20%（增加豁免条件，仅对 main_langs 生效）
            # ============================================================
            if (high_conf_ratio >= self.high_conf_ratio_exemption and
                    best_conf >= self.best_conf_exemption and
                    active_ratio >= self.active_ratio_exemption and
                    best_lang in self.main_langs):
                skip_high_conf_filter = True
                # ===== 新增：叠加触发步骤 =====
                if trigger_step:
                    trigger_step += "+步骤1（豁免）"
                else:
                    trigger_step = "步骤1（豁免）"
                # ==============================
                logger.info(
                    f"  触发豁免条件（high_conf={high_conf_ratio:.2%}, best={best_conf:.3f}, active={active_ratio:.2%}），跳过步骤6")

            # ========== 步骤5：转录校验（保持不变） ==========
            if (not is_instrumental and self.enable_transcribe and
                    best_conf >= self.transcribe_threshold and
                    best_lang != "unknown" and best_lang in self.main_langs):
                logger.info("  触发转录校验（多窗口）")

                # ---- 如果这是第一次转录，执行测试检查 ----
                if not hasattr(self, '_transcribe_tested'):
                    test_result = self.test_transcribe(audio_path)
                    self._transcribe_tested = True
                    if not test_result["success"]:
                        logger.error(f"转录功能不可用，原因: {test_result['error']}")
                        # 继续执行，不阻塞分类
                # --------------------------------

                candidates = [(conf, lang, off) for lang, conf, _, off in window_results if
                              conf >= self.transcribe_threshold]
                candidates.sort(key=lambda x: x[0], reverse=True)
                for conf, lang, off in candidates[:3]:
                    logger.info(f"  尝试转录窗口 offset={off:.1f}s，语种 {lang}，置信度 {conf:.3f}")
                    trans_duration = min(10, total_duration - off)
                    transcript = self._transcribe_segment(audio, sr, off, trans_duration)
                    text_len = len(transcript.replace(" ", ""))
                    logger.info(f"  转录结果长度：{text_len}，内容：{transcript[:30]}...")
                    if text_len >= self.text_len_threshold:
                        best_lang = lang
                        best_conf = conf
                        best_offset = off
                        # ===== 新增：保存转录内容 =====
                        transcribe_text = transcript
                        transcribe_length = text_len
                        # ==============================
                        logger.info(f"  转录有效，采纳窗口，语种 {lang}")
                        break
                else:
                    logger.info("  所有窗口转录均无有效文本，判定为纯音乐")
                    is_instrumental = True

                if is_instrumental and best_lang in self.main_langs and best_conf >= 0.85 and high_conf_ratio >= 0.6:
                    is_instrumental = False
                    logger.info(f"  高置信度{best_conf:.3f}且主次语种比例{high_conf_ratio:.2%}，覆盖纯音乐判定")

            # ========== 步骤6：高置信度窗口比例过滤 ==========
            if not is_instrumental and high_conf_ratio < local_high_conf_threshold and best_lang in self.main_langs and not skip_high_conf_filter:
                is_instrumental = True
                trigger_step = "步骤6（高置信度过滤）"  # ===== 新增 =====
                logger.info(f"  高置信度窗口比例 {high_conf_ratio:.2%} < {local_high_conf_threshold:.0%}，判定为纯音乐")

            # ============================================================
            # ===== 新增：纯音乐兜底逻辑（与 reclassify_engine.py 同步） =====
            # 当 best_lang 是黑名单语种且 high_conf_ratio 较高但 best_conf 极低时，判定为纯音乐
            # 触发条件：
            #   1. best_lang 在黑名单（km/sn/jw/si/br/nn）
            #   2. 高置信度比例 >= fallback_min_high_conf_ratio（默认30%）
            #   3. 最高置信度 < fallback_max_best_conf（默认0.5）
            #   4. 没有触发任何有效判定步骤（trigger_step 为空）
            #   5. skip_high_conf_filter 为 False
            if not is_instrumental and best_lang in self.blacklist_langs and not skip_high_conf_filter:
                if high_conf_ratio >= self.fallback_min_high_conf_ratio and best_conf < self.fallback_max_best_conf and not trigger_step:
                    is_instrumental = True
                    final_lang = "instrumental"
                    trigger_step = "纯音乐兜底（黑名单低置信度）"
                    logger.info(
                        f"  触发纯音乐兜底：best_lang={best_lang}, best_conf={best_conf:.3f}, high_conf_ratio={high_conf_ratio:.2%}")

            # ============================================================
            # 策略5：人声覆盖采样防堵（针对错判）
            # ============================================================
            if not is_instrumental and best_lang in self.main_langs and not skip_high_conf_filter:  # ← 新增条件
                total_windows = len(window_results)
                high_conf_indices = [idx for idx, (_, conf, _, _) in enumerate(window_results) if
                                     conf >= self.instrumental_threshold]
                if len(high_conf_indices) > 0 and len(high_conf_indices) / total_windows <= 0.20:  # 从 0.25 改为 0.20
                    first_region = list(range(0, max(1, round(total_windows * 0.2))))
                    last_region = list(range(max(0, round(total_windows * 0.8)), total_windows))
                    if all(i in first_region or i in last_region for i in high_conf_indices):
                        other_confs = [conf for idx, (_, conf, _, _) in enumerate(window_results) if
                                       idx not in high_conf_indices]
                        if all(c < 0.55 for c in other_confs):
                            is_instrumental = True
                            trigger_step = "策略5（采样防堵）"  # ===== 新增 =====
                            logger.info(
                                f"  触发采样防堵，判为纯音乐（高置信窗口集中在边缘，占比{len(high_conf_indices) / total_windows:.2%}）")

            # ============================================================
            # 策略5扩展：开头/结尾采样专项检测（针对高置信占比20%~40%的采样歌曲）
            # ============================================================
            if not is_instrumental and best_lang in self.main_langs and not skip_high_conf_filter:   # ← 新增条件
                total_windows = len(window_results)
                if total_windows >= 3:
                    high_conf_indices = [idx for idx, (_, conf, _, _) in enumerate(window_results) if
                                         conf >= self.instrumental_threshold]
                    high_conf_ratio = len(high_conf_indices) / total_windows
                    # 条件1：高置信窗口占比在 20%~40% 之间（从25%改为20%）（覆盖原策略5漏掉的范围）
                    if len(high_conf_indices) > 0 and self.high_conf_ratio_exemption < high_conf_ratio <= 0.40:

                        # 条件2：最高置信度窗口在前20%或后20%区域
                        first_region = list(range(0, max(1, round(total_windows * 0.2))))
                        last_region = list(range(max(0, round(total_windows * 0.8)), total_windows))

                        # 找到最高置信度窗口的索引
                        best_idx = max(range(len(window_results)), key=lambda i: window_results[i][1])
                        best_in_edge = best_idx in first_region or best_idx in last_region

                        if best_in_edge:
                            # 条件3：高置信窗口不连续（至少间隔1个非高置信窗口）
                            high_conf_indices_sorted = sorted(high_conf_indices)
                            is_discontinuous = True
                            for i in range(len(high_conf_indices_sorted) - 1):
                                if high_conf_indices_sorted[i + 1] - high_conf_indices_sorted[i] <= 1:
                                    is_discontinuous = False
                                    break

                            if is_discontinuous:
                                # 条件4：其余窗口置信度均 < 0.55
                                other_confs = [conf for idx, (_, conf, _, _) in enumerate(window_results)
                                               if idx not in high_conf_indices]
                                if all(c < 0.55 for c in other_confs):
                                    # 条件5：检查高置信窗口的语种分布
                                    high_conf_langs = [lang for idx, (lang, conf, _, _) in enumerate(window_results)
                                                       if idx in high_conf_indices]
                                    # 如果最高置信窗口的语种与其他高置信窗口语种一致，且最高置信度窗口在边缘
                                    # 则判定为采样（真正的有词歌曲高置信窗口通常连续分布）
                                    is_instrumental = True
                                    logger.info(
                                        f"  触发开头/结尾采样专项检测，判为纯音乐（高置信占比{high_conf_ratio:.2%}，最高置信窗口在边缘，高置信窗口不连续）")

            # ============================================================
            # 策略2：其他语种映射（vi/fr/la/es/ru → “其他歌曲”）
            # ============================================================
            final_lang = "unknown"
            if not is_instrumental:
                if best_lang in self.other_langs:
                    if best_conf >= self.other_lang_min_conf and high_conf_ratio >= self.other_lang_min_high_conf_ratio:
                        final_lang = "other"
                        is_instrumental = False
                        logger.info(f"  识别为其他语种 {best_lang}，归入「其他歌曲」")
                    else:
                        # 置信度不足，仍判纯音乐
                        is_instrumental = True
                        final_lang = "instrumental"
                        logger.info(f"  其他语种 {best_lang} 置信度不足，判为纯音乐")
                elif best_lang in self.main_langs:
                    lang_map = {"zh": "chinese", "ja": "japanese", "ko": "korean", "en": "english"}
                    final_lang = lang_map.get(best_lang, "unknown")
                else:
                    # 不在任何列表中的语种，归为 unknown（最终也会进入“其他歌曲”Tab）
                    final_lang = "unknown"
                    is_instrumental = False  # 有声音但不属于主要语种，显示为“其他歌曲”
                    logger.info(f"  识别为未分类语种 {best_lang}，归入「其他歌曲」")
            else:
                final_lang = "instrumental"

            total_time = time.time() - start_total

            # 计算主次语种占比
            main_count = sum(1 for lang, _, _, _ in window_results if lang == best_lang)
            main_lang_ratio = main_count / len(window_results) if window_results else 0.0

            # 统计语种分布
            lang_dist = {}
            for lang, _, _, _ in window_results:
                if lang != "unknown":
                    lang_dist[lang] = lang_dist.get(lang, 0) + 1

            # 确定触发步骤（根据之前的日志判断）
            # trigger_step = ""
            # if skip_high_conf_filter:
            #     # 判断是哪个步骤设置了 skip
            #     # 简单处理：检查日志中记录的触发条件（但我们没有存储具体标志，可以基于条件判断）
            #     # 这里简化：根据执行路径推断
            #     pass  # 后续我们会用更精确的方式

            # 构造返回结果
            result = AudioClassifyResult(
                is_instrumental=(is_instrumental or final_lang == "instrumental"),
                vocal_ratio=best_conf,
                language=final_lang,
                lang_confidence=best_conf,
                high_conf_ratio=high_conf_ratio,
                duration=total_duration,
                active_ratio=active_ratio,
                active_window_ratio=active_window_ratio,
                window_data=window_results,
                window_count=len(window_results),  # ← 添加这行
                lang_distribution=lang_dist,
                lang_diversity=lang_diversity,
                best_lang=best_lang,
                best_conf=best_conf,
                main_lang_ratio=main_lang_ratio,
                trigger_step=trigger_step,
                transcribe_triggered=self.enable_transcribe and (best_conf >= self.transcribe_threshold),
                transcribe_text=transcribe_text,
                transcribe_length=transcribe_length,
                elapsed_time=total_time
            )

            if is_instrumental or final_lang == "instrumental":
                logger.info(f"  最终判定：纯音乐 (最高置信度 {best_conf:.3f}，活动比例 {active_ratio:.2%})")
            else:
                logger.info(f"  最终判定：有人声，语种 {final_lang} (最高置信度 {best_conf:.3f})")
            return result

        except Exception as e:
            logger.error(f"识别异常：{file_name}，错误：{e}")
            return AudioClassifyResult(False, 0.0, "unknown", 0.0)

    # ============================================================
    # 模型检测
    # ============================================================
    def check_model_exists(self, model_name: str = None) -> bool:
        """
        检查本地是否存在指定的 Whisper 模型
        :param model_name: 模型名称（small/base），默认使用 self.model_name
        :return: True 表示存在，False 表示不存在
        """
        import os
        import whisper
        from pathlib import Path

        if model_name is None:
            model_name = self.model_name

        # Whisper 默认缓存目录
        cache_dir = Path.home() / ".cache" / "whisper"
        model_path = cache_dir / f"{model_name}.pt"

        if model_path.exists():
            logger.info(f"模型 {model_name} 已存在: {model_path}")
            return True

        # 尝试通过 whisper 加载（如果存在则返回 True）
        try:
            whisper.load_model(model_name, device="cpu")
            return True
        except Exception:
            logger.info(f"模型 {model_name} 不存在，需要下载")
            return False

    def cleanup(self):
        """释放 Whisper 模型占用的 GPU 显存"""
        try:
            if self._whisper_model is not None:
                # 将模型移至 CPU 并释放
                try:
                    self._whisper_model = None
                except:
                    pass
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
        except Exception:
            pass

    def get_model_info(self, model_name: str = None) -> dict:
        """
        获取模型信息
        :return: {"name": "small", "size_mb": 460, "exists": True/False}
        """
        if model_name is None:
            model_name = self.model_name

        model_info = {
            "small": {"size_mb": 460, "description": "准确率更高，推荐大多数用户"},
            "base": {"size_mb": 140, "description": "体积更小，适合低配置电脑"},
        }

        info = model_info.get(model_name, {"size_mb": 300, "description": ""})
        info["name"] = model_name
        info["exists"] = self.check_model_exists(model_name)
        return info